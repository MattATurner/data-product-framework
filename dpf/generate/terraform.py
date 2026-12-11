"""Terraform renderer: everything the product needs around its models.

Datasets and dataset access (one ACL mechanism only: `google_bigquery_dataset_access`, so
authorised datasets are never clobbered), policy tags with data masking, BigQuery sharing
exchanges and listings, Dataform release and workflow configurations, freshness and volume checks as
scheduled queries, log-based metrics and alert policies, Knowledge Catalog data quality
scans, and the control tables the extractor writes. The module declares no providers; the
caller configures `google` and `google-beta`.
"""

from __future__ import annotations

import json
import re

from dpf.core import Product
from dpf.graph import ProductGraph
from dpf.generate.plan import Action
from dpf.generate.render import (dts_schedule, duration_minutes, is_timestamp, kebab_id, marker, project_vars,
                                 snake_id, timezone)

ROOT = "terraform"
ROLE_MAP = {"roles/bigquery.dataViewer": "READER", "roles/bigquery.dataEditor": "WRITER",
            "roles/bigquery.dataOwner": "OWNER"}
MASKING = {"always_null": "ALWAYS_NULL", "sha256": "SHA256", "default_masking_value": "DEFAULT_MASKING_VALUE"}
DAYS = {"SUN": 1, "MON": 2, "TUE": 3, "WED": 4, "THU": 5, "FRI": 6, "SAT": 7}
DATASET_PURPOSE = {
    "raw": "append-only raw landing, one table per source entity",
    "staging": "typed, deduplicated staging views with reject relations",
    "silver": "integration layer",
    "gold": "consumption layer read by the output ports",
    "share": "sharing dataset published as a BigQuery sharing listing",
    "assertions": "check results written by the pipeline's assertions",
    "control": "watermarks, landing manifests and the schema registry",
}
CONTROL_TABLES = {
    "extract_watermark": ("One row per committed batch; MAX(watermark_high) is the entity's watermark.", [
        ("source_system", "STRING", "NULLABLE"), ("entity", "STRING", "NULLABLE"),
        ("watermark_high", "TIMESTAMP", "NULLABLE"), ("batch_id", "STRING", "NULLABLE"),
        ("row_count", "INT64", "NULLABLE"), ("updated_at", "TIMESTAMP", "NULLABLE")], []),
    "landing_manifest": ("One landing-manifest.v1 per landed batch; a batch without a manifest is not consumable.", [
        ("batch_id", "STRING", "REQUIRED"), ("source_system", "STRING", "REQUIRED"), ("entity", "STRING", "REQUIRED"),
        ("ingest_ts", "TIMESTAMP", "REQUIRED"), ("row_count", "INT64", "REQUIRED"),
        ("watermark_low", "TIMESTAMP", "NULLABLE"), ("watermark_high", "TIMESTAMP", "NULLABLE"),
        ("schema_fingerprint", "STRING", "NULLABLE"), ("drift", "STRING", "NULLABLE"), ("status", "STRING", "REQUIRED"),
        ("manifest", "JSON", "NULLABLE"), ("recorded_at", "TIMESTAMP", "REQUIRED")], ["source_system", "entity"]),
    "schema_registry": ("Accepted schema per source entity; the latest recorded_at wins.", [
        ("source_system", "STRING", "REQUIRED"), ("entity", "STRING", "REQUIRED"), ("fingerprint", "STRING", "REQUIRED"),
        ("schema_json", "JSON", "NULLABLE"), ("recorded_at", "TIMESTAMP", "REQUIRED"), ("batch_id", "STRING", "NULLABLE")],
        ["source_system", "entity"]),
}


def q(s) -> str:
    """HCL quoted string with no interpolation."""
    s = json.dumps(str(s), ensure_ascii=False)
    return s.replace("${", "$${").replace("%{", "%%{")


def hcl_list(values: list[str]) -> str:
    return "[" + ", ".join(q(v) for v in values) + "]"


def reqs_of(*elements: dict) -> list[str]:
    out: list[str] = []
    for e in elements:
        out += list((e or {}).get("brd_requirement_id") or [])
    return sorted(set(out), key=lambda x: int(x.split("-")[1]))


def trace(elements: list[str] | None = None, satisfies: list[str] | None = None, implements: str | None = None,
          **extra) -> str:
    fields = {}
    if elements:
        fields["element"] = elements
    fields.update(extra)
    if satisfies:
        fields["satisfies"] = satisfies
    if implements:
        fields["implements"] = implements
    return marker(fields, "#")


class Module:
    def __init__(self, p: Product, g: ProductGraph, actions: list[Action], engine: str):
        self.p, self.g, self.actions, self.engine = p, g, actions, engine
        self.man = p.manifest
        self.ds = (self.man.get("deployment") or {}).get("datasets") or {}
        self.tz = timezone(p)
        self.variables: dict[str, dict] = {}
        self.files: dict[str, list[str]] = {}

    # ------------------------------------------------------------------ helpers
    def emit(self, file: str, header: str, block: str) -> None:
        self.files.setdefault(file, []).append(header + "\n" + block.strip("\n") + "\n")

    def var(self, name: str, description: str, default=None, has_default: bool = False,
            var_type: str = "string") -> str:
        if name not in self.variables:
            self.variables[name] = {
                "description": description,
                "default": default,
                "has_default": has_default,
                "type": var_type,
            }
        return f"var.{name}"

    def dataset_of(self, model: str) -> str:
        node = self.g.get(model)
        if node is None:
            return "gold"
        if node.kind == "raw":
            return "raw"
        if node.layer == "staging":
            return "staging"
        return node.model.get("dataset") or node.layer

    def ports_in(self, dataset_key: str) -> list[dict]:
        return [pt for pt in self.man.get("output_ports", []) or []
                if pt.get("model") and self.dataset_of(pt["model"]) == dataset_key]

    @property
    def prevent_destroy(self) -> bool:
        dep = self.man.get("deployment") or {}
        if "prevent_destroy" in dep:
            return bool(dep["prevent_destroy"])
        return self.man.get("status") != "prototype"

    def lifecycle_block(self) -> str:
        return f"\n  lifecycle {{\n    prevent_destroy = {str(self.prevent_destroy).lower()}\n  }}"

    @property
    def enforce_policy_tags(self) -> bool:
        return bool((self.man.get("deployment") or {}).get("enforce_policy_tags", True))

    @property
    def principals(self) -> dict[str, str]:
        return dict((self.man.get("deployment") or {}).get("principals") or {})

    @property
    def schedules_enabled(self) -> bool:
        return bool((self.man.get("deployment") or {}).get("schedules_enabled", True))

    # ------------------------------------------------------------------ sections
    def versions(self) -> None:
        self.emit("versions.tf", trace(implements="generate-artefacts", product=self.p.id), """
terraform {
  required_version = ">= 1.5"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = ">= 7.17, < 9.0"
    }
    google-beta = {
      source  = "hashicorp/google-beta"
      version = ">= 7.17, < 9.0"
    }
  }
}""")

    def base_variables(self) -> None:
        dep = self.man.get("deployment") or {}
        self.var("project_id", "Project hosting the product's datasets.", dep.get("gcp_project"), True)
        self.var("region", "BigQuery location and region for every regional resource.", dep.get("region"), True)

    def datasets(self) -> None:
        for key, name in self.ds.items():
            desc = f"{self.p.id}: {DATASET_PURPOSE.get(key, key)} (generated by dpf)."
            self.emit("datasets.tf", trace(implements="select-engine-and-storage", dataset=key), f"""
resource "google_bigquery_dataset" "{key}" {{
  project                    = var.project_id
  dataset_id                 = {q(name)}
  location                   = var.region
  description                = {q(desc)}
  delete_contents_on_destroy = false
  labels = {{
    dpf_product = {q(self.p.id)}
    dpf_layer   = {q(key)}
  }}{self.lifecycle_block()}
}}""")

    def access(self) -> None:
        gov = self.man.get("governance") or {}
        for a in gov.get("access", []) or []:
            pv = a["principal_var"]
            if pv in self.principals:
                self.var(pv, f"Google group email: {a.get('description', pv)}.", self.principals[pv], True)
            else:
                self.var(pv, f"Google group email: {a.get('description', pv)}.")
            for key in a.get("datasets", []) or []:
                if key not in self.ds:
                    continue
                ports = self.ports_in(key)
                hdr = trace([f"port:{pt['name']}" for pt in ports], reqs_of(*ports),
                            None if ports else "generate-artefacts", dataset=key)
                role = ROLE_MAP.get(a["role"], a["role"])
                self.emit("access.tf", hdr, f"""
resource "google_bigquery_dataset_access" "{key}_{snake_id(pv)}" {{
  project        = var.project_id
  dataset_id     = google_bigquery_dataset.{key}.dataset_id
  role           = {q(role)}
  group_by_email = var.{pv}
}}""")
        # Looker service account consumption grant when auth_mode == service_account.
        looker_cfg = ((self.man.get("semantic_layer") or {}).get("looker") or {})
        sa_var = looker_cfg.get("service_account_var")
        if sa_var:
            if sa_var in self.principals:
                self.var(sa_var, "Looker connection service account email granted READER on consumption datasets.",
                         self.principals[sa_var], True)
            else:
                self.var(sa_var, "Looker connection service account email granted READER on consumption datasets.")
            for key in [k for k in ("silver", "gold") if k in self.ds]:
                lports = [pt for pt in (self.man.get("output_ports") or [])
                          if pt.get("type") in ("looker_explore", "looker_dashboard")]
                hdr = trace([f"port:{pt['name']}" for pt in lports], reqs_of(*lports),
                            None if lports else "generate-artefacts", dataset=key)
                self.emit("access.tf", hdr, f"""
resource "google_bigquery_dataset_access" "{key}_looker_{snake_id(sa_var)}" {{
  project       = var.project_id
  dataset_id    = google_bigquery_dataset.{key}.dataset_id
  role          = "READER"
  user_by_email = var.{sa_var}
}}""")
        # Authorised datasets: consumer-facing views read other datasets without granting them.
        port_ds = {self.dataset_of(pt["model"]) for pt in self.man.get("output_ports", []) or [] if pt.get("model")}
        pairs: dict[tuple[str, str], list[str]] = {}
        for a in self.actions:
            if a.kind != "view" or a.dataset not in port_ds:
                continue
            for i in self.g.upstream(a.model, transitive=True):
                src = self.dataset_of(i)
                if src != a.dataset and src in self.ds:
                    pairs.setdefault((src, a.dataset), []).append(a.model)
        for (src, viewer), models in sorted(pairs.items()):
            ports = [pt for pt in self.man.get("output_ports", []) or [] if pt.get("model") in models]
            self.emit("access.tf", trace([f"port:{pt['name']}" for pt in ports], reqs_of(*ports),
                                         None if ports else "generate-artefacts"), f"""
resource "google_bigquery_dataset_access" "{src}_authorizes_{viewer}_views" {{
  project    = var.project_id
  dataset_id = google_bigquery_dataset.{src}.dataset_id
  dataset {{
    dataset {{
      project_id = var.project_id
      dataset_id = google_bigquery_dataset.{viewer}.dataset_id
    }}
    target_types = ["VIEWS"]
  }}
}}""")

    def policy_tags(self) -> None:
        if not self.enforce_policy_tags:
            return
        gov = self.man.get("governance") or {}
        tags = gov.get("policy_tags", []) or []
        if not tags:
            return
        allp = [f"policy:{t['id']}" for t in tags]
        shared_tax = (gov.get("catalog") or {}).get("taxonomy_ref") or (self.p.domain_record or {}).get("taxonomy_ref")
        if shared_tax:
            tax_expr = q(shared_tax)
        else:
            tax_expr = "google_data_catalog_taxonomy.product.id"
            self.emit("governance.tf", trace(allp, reqs_of(*tags)), f"""
resource "google_data_catalog_taxonomy" "product" {{
  project                = var.project_id
  region                 = var.region
  display_name           = {q(self.p.id)}
  description            = {q(f"Column policy tags for {self.p.id} (generated by dpf).")}
  activated_policy_types = ["FINE_GRAINED_ACCESS_CONTROL"]{self.lifecycle_block()}
}}""")
        done: set[str] = set()
        for t in tags:
            tag = t["tag"]
            if tag not in done:
                done.add(tag)
                users = [x for x in tags if x["tag"] == tag]
                desc = "; ".join(f"{x['model']}: {', '.join(x['columns'])} ({x['id']})" for x in users)
                self.emit("governance.tf", trace([f"policy:{x['id']}" for x in users], reqs_of(*users)), f"""
resource "google_data_catalog_policy_tag" "{tag}" {{
  taxonomy     = {tax_expr}
  display_name = {q(tag)}
  description  = {q(desc)}{self.lifecycle_block()}
}}""")
                for reader in sorted({r for x in users for r in x.get("fine_grained_readers") or []}):
                    if reader in self.principals:
                        self.var(reader, "Google group email allowed to read the unmasked values of tagged columns.",
                                 self.principals[reader], True)
                    else:
                        self.var(reader, "Google group email allowed to read the unmasked values of tagged columns.")
                    self.emit("governance.tf", trace([f"policy:{x['id']}" for x in users], reqs_of(*users)), f"""
resource "google_data_catalog_policy_tag_iam_member" "{tag}_reader_{snake_id(reader)}" {{
  policy_tag = google_data_catalog_policy_tag.{tag}.name
  role       = "roles/datacatalog.categoryFineGrainedReader"
  member     = "group:${{var.{reader}}}"
}}""")
            pid = snake_id(t["id"])
            self.emit("governance.tf", trace([f"policy:{t['id']}"], reqs_of(t)), f"""
resource "google_bigquery_datapolicy_data_policy" "{pid}" {{
  project          = var.project_id
  location         = var.region
  data_policy_id   = {q(snake_id(self.p.id, t["id"]))}
  policy_tag       = google_data_catalog_policy_tag.{tag}.name
  data_policy_type = "DATA_MASKING_POLICY"
  data_masking_policy {{
    predefined_expression = {q(MASKING[t["masking"]])}
  }}
}}""")
            for reader in t.get("masked_readers") or []:
                if reader in self.principals:
                    self.var(reader, "Google group email that sees masked values of tagged columns.",
                             self.principals[reader], True)
                else:
                    self.var(reader, "Google group email that sees masked values of tagged columns.")
                self.emit("governance.tf", trace([f"policy:{t['id']}"], reqs_of(t)), f"""
resource "google_bigquery_datapolicy_data_policy_iam_member" "{pid}_masked_{snake_id(reader)}" {{
  project        = var.project_id
  location       = var.region
  data_policy_id = google_bigquery_datapolicy_data_policy.{pid}.data_policy_id
  role           = "roles/bigquerydatapolicy.maskedReader"
  member         = "group:${{var.{reader}}}"
}}""")

    def catalog(self) -> None:
        """Knowledge Catalog Data Product, Data Assets, AccessGroups and optional Glossary resources."""
        from dpf.generate.docs import catalog_product_spec

        gov = self.man.get("governance") or {}
        if gov.get("register") != "knowledge_catalog":
            return
        gov_cat = gov.get("catalog") or {}
        publish_dp = gov_cat.get("publish_data_product")
        if publish_dp is None:
            publish_dp = not self.p.is_prototype
        if not publish_dp:
            return

        spec = catalog_product_spec(self.p, self.g)
        dom = spec["data_domain"]
        dp = spec["data_product"]
        owner_var = dp["owner_email_var"]
        self.var(
            owner_var,
            f"Business owner email for the Knowledge Catalog Data Product ({self.p.id}). "
            "Empty: skip Data Product provisioning until an owner email is supplied.",
            self.principals.get(owner_var, ""),
            True,
        )
        self.var(
            "enable_post_build_resources",
            "Enable table-dependent Knowledge Catalog Data Assets and Data Quality scans after the first pipeline build.",
            False,
            True,
            var_type="bool",
        )

        # Ensure every access group principal_var is registered (also covered by access()).
        ag_blocks: list[str] = []
        ag_roles_by_id: dict[str, list[str]] = {}
        for ag in spec["access_groups"]:
            pv = ag["principal_var"]
            if pv not in self.variables:
                if pv in self.principals:
                    self.var(pv, f"Google group email: {ag['description']}", self.principals[pv], True)
                else:
                    self.var(pv, f"Google group email: {ag['description']}")
            ag_roles_by_id[ag["id"]] = ag["iam_roles"]
            ag_blocks.append(
                f"  access_groups {{\n"
                f"    id           = {q(ag['id'])}\n"
                f"    group_id     = {q(ag['group_id'])}\n"
                f"    display_name = {q(ag['display_name'])}\n"
                f"    description  = {q(ag['description'])}\n"
                f"    principal {{\n"
                f"      google_group = var.{pv}\n"
                f"    }}\n"
                f"  }}"
            )
        ag_hcl = ("\n" + "\n".join(ag_blocks)) if ag_blocks else ""
        lbls = self._map([
            ("dpf_domain", q(kebab_id(dom["knowledge_catalog_domain_id"]))),
            ("dpf_product", q(self.p.id)),
            ("dpf_status", q(self.man.get("status", "draft"))),
        ])
        hdr = trace(
            [f"port:{pt['name']}" for pt in self.man.get("output_ports") or []],
            self.p.requirement_ids,
            "register-catalog-metadata",
        )
        self.emit("catalog.tf", hdr, f"""
resource "google_dataplex_data_product" "product" {{
  provider        = google-beta
  count           = var.{owner_var} != "" ? 1 : 0
  project         = var.project_id
  location        = var.region
  data_product_id = {q(dp["data_product_id"])}
  display_name    = {q(dp["display_name"])}
  description     = {q(dp["description"])}
  owner_emails    = [var.{owner_var}]
  labels = {{
{lbls}
  }}{ag_hcl}
}}""")

        for asset in spec["data_assets"]:
            ds_key = asset["dataset"]
            res_name = f"asset_{snake_id(asset['port_name'])}"
            ds_ref = (f"${{google_bigquery_dataset.{ds_key}.dataset_id}}"
                      if ds_key in self.ds else asset["dataset"])
            res_uri = f"//bigquery.googleapis.com/projects/${{var.project_id}}/datasets/{ds_ref}/tables/{asset['model']}"
            cfg_blocks: list[str] = []
            for ag_id in asset["access_groups"]:
                roles = ag_roles_by_id.get(ag_id) or ["roles/bigquery.dataViewer"]
                cfg_blocks.append(
                    f"  access_group_configs {{\n"
                    f"    access_group = {q(ag_id)}\n"
                    f"    iam_roles    = {hcl_list(roles)}\n"
                    f"  }}"
                )
            cfg_hcl = ("\n" + "\n".join(cfg_blocks)) if cfg_blocks else ""
            if ds_key in self.ds:
                dep_pad = "depends_on" if cfg_hcl else "depends_on     "
                dep_hcl = f"\n  {dep_pad} = [google_bigquery_dataset.{ds_key}]"
            else:
                dep_hcl = ""
            ports = [pt for pt in self.man.get("output_ports") or [] if pt.get("name") == asset["port_name"]]
            ahdr = trace([f"port:{asset['port_name']}"], reqs_of(*ports), "register-catalog-metadata")
            self.emit("catalog.tf", ahdr, f"""
resource "google_dataplex_data_product_data_asset" "{res_name}" {{
  provider        = google-beta
  count           = var.{owner_var} != "" && var.enable_post_build_resources ? 1 : 0
  project         = var.project_id
  location        = var.region
  data_product_id = google_dataplex_data_product.product[0].data_product_id
  data_asset_id   = {q(asset["data_asset_id"])}
  resource        = "{res_uri}"{cfg_hcl}{dep_hcl}
}}""")

        publish_glos = gov_cat.get("publish_glossary", True)
        glos = spec["glossary"]
        if publish_glos and glos["terms"]:
            self.var(
                "manage_glossary",
                "Provision the domain Business Glossary and bound terms in Knowledge Catalog via Terraform "
                "(false when reusing an existing enterprise glossary).",
                False,
                True,
                var_type="bool",
            )
            ghdr = trace(implements="register-catalog-metadata", glossary=glos["glossary_id"])
            self.emit("catalog.tf", ghdr, f"""
resource "google_dataplex_glossary" "domain" {{
  count        = var.manage_glossary ? 1 : 0
  project      = var.project_id
  location     = var.region
  glossary_id  = {q(glos["glossary_id"])}
  display_name = {q(f"{dom['display_name']} Business Glossary")}
  description  = {q(f"Business glossary for the {dom['display_name']} domain (generated by dpf).")}
}}""")
            for term in glos["terms"]:
                tres = f"term_{snake_id(term['term_id'])}"
                self.emit("catalog.tf", ghdr, f"""
resource "google_dataplex_glossary_term" "{tres}" {{
  count        = var.manage_glossary ? 1 : 0
  project      = var.project_id
  location     = var.region
  glossary_id  = google_dataplex_glossary.domain[0].glossary_id
  parent       = google_dataplex_glossary.domain[0].name
  term_id      = {q(term["term_id"])}
  display_name = {q(term["label"])}
  description  = {q(term["definition"] or term["label"])}
}}""")

    def sharing(self) -> None:
        exchanges: set[str] = set()
        for pt in self.man.get("output_ports", []) or []:
            sh = pt.get("sharing")
            if pt.get("access") != "sharing_listing" or not sh:
                continue
            ex, li = sh["exchange_id"], sh["listing_id"]
            ds_key = self.dataset_of(pt["model"])
            hdr = trace([f"port:{pt['name']}"], reqs_of(pt))
            if ex not in exchanges:
                exchanges.add(ex)
                self.emit("sharing.tf", hdr, f"""
resource "google_bigquery_analytics_hub_data_exchange" "{ex}" {{
  project          = var.project_id
  location         = var.region
  data_exchange_id = {q(ex)}
  display_name     = {q(ex)}
  description      = {q(f"{self.p.id}: external sharing exchange (generated by dpf).")}{self.lifecycle_block()}
}}""")
            node = self.g.get(pt["model"])
            grain = (node.model.get("grain_statement") if node else "") or ""
            self.emit("sharing.tf", hdr, f"""
resource "google_bigquery_analytics_hub_listing" "{li}" {{
  project          = var.project_id
  location         = var.region
  data_exchange_id = google_bigquery_analytics_hub_data_exchange.{ex}.data_exchange_id
  listing_id       = {q(li)}
  display_name     = {q(pt["name"])}
  description      = {q(f"{pt['name']}: {grain}.")}
  bigquery_dataset {{
    dataset = google_bigquery_dataset.{ds_key}.id
  }}
  restricted_export_config {{
    enabled               = true
    restrict_query_result = true
  }}
}}""")
            sv = sh.get("subscriber_var")
            if sv:
                default_sub = self.principals.get(sv, "")
                self.var(sv, "IAM member granted subscriber on the listing, e.g. group:analytics@partner.example. "
                             "Empty: no subscriber yet.", default_sub, True)
                self.emit("sharing.tf", hdr, f"""
resource "google_bigquery_analytics_hub_listing_iam_member" "{li}_subscriber" {{
  count            = var.{sv} == "" ? 0 : 1
  project          = var.project_id
  location         = var.region
  data_exchange_id = google_bigquery_analytics_hub_data_exchange.{ex}.data_exchange_id
  listing_id       = google_bigquery_analytics_hub_listing.{li}.listing_id
  role             = "roles/analyticshub.subscriber"
  member           = var.{sv}
}}""")

    def _cloud_run_job(self) -> None:
        self.var("runner_image", "Container image for the Cloud Run Job runner (must contain the generated engine tree "
                                 "and the dbt or Dataform CLI).")
        self.var("runner_service_account", "Service account the Cloud Run Job and Scheduler run as.")
        job_name = kebab_id("dpf", self.p.id, "runner")
        env_blocks: list[str] = []
        for k, v in project_vars(self.p).items():
            if k.startswith("policy_tag_") and self.enforce_policy_tags:
                tag = k.removeprefix("policy_tag_")
                env_blocks.append(f"""        env {{
          name  = {q("DPF_" + k.upper())}
          value = google_data_catalog_policy_tag.{tag}.name
        }}""")
            else:
                env_blocks.append(f"""        env {{
          name  = {q("DPF_" + k.upper())}
          value = {q(v)}
        }}""")
        env_hcl = ("\n" + "\n".join(env_blocks)) if env_blocks else ""
        self.emit("orchestration.tf", trace(implements="generate-artefacts"), f"""
resource "google_cloud_run_v2_job" "runner" {{
  project  = var.project_id
  location = var.region
  name     = {q(job_name)}
  template {{
    template {{
      service_account = var.runner_service_account
      containers {{
        image = var.runner_image{env_hcl}
      }}
    }}
  }}
}}""")

    def _dataform_release_config(self) -> None:
        auto_rel = "0 * * * *" if self.man.get("status") == "prototype" else ""
        self.var("dataform_repository", "Existing Dataform repository (name) whose default branch holds the generated "
                                        "dataform/ tree.")
        self.var("dataform_git_commitish", "Branch, tag or commit the release configuration compiles.", "main", True)
        self.var("dataform_release_schedule", "Cron for automatic release compilation. Defaults to empty on governed "
                                              "products so unreviewed Dataform workspace edits cannot auto-release "
                                              "(ADR-017), and hourly on prototypes.", auto_rel, True)
        self.var("dataform_service_account", "Service account workflow invocations run as (needed under strict act-as "
                                             "checks). Empty: the repository's default service account.", "", True)
        tags = (self.man.get("governance") or {}).get("policy_tags", []) or [] if self.enforce_policy_tags else []
        vars_ = dict(project_vars(self.p))
        width = max(len(k) for k in vars_)
        lines = []
        for k, v in vars_.items():
            if k.startswith("policy_tag_") and self.enforce_policy_tags:
                tag = k.removeprefix("policy_tag_")
                lines.append(f"      {k.ljust(width)} = google_data_catalog_policy_tag.{tag}.name")
            else:
                lines.append(f"      {k.ljust(width)} = {q(v)}")
        name = kebab_id(self.p.id)
        self.emit("orchestration.tf", trace([f"policy:{t['id']}" for t in tags], reqs_of(*tags),
                                            "generate-artefacts"), f"""
resource "google_dataform_repository_release_config" "product" {{
  provider      = google-beta
  project       = var.project_id
  region        = var.region
  repository    = var.dataform_repository
  name          = {q(name)}
  git_commitish = var.dataform_git_commitish
  cron_schedule = var.dataform_release_schedule == "" ? null : var.dataform_release_schedule
  time_zone     = {q(self.tz)}
  code_compilation_config {{
    default_database = var.project_id
    default_schema   = {q(self.ds.get("staging"))}
    default_location = var.region
    assertion_schema = {q(self.ds.get("assertions", "dpf_assertions"))}
    vars = {{
{chr(10).join(lines)}
    }}
  }}
}}""")

    def orchestration(self) -> None:
        orch = self.man.get("orchestration") or {}
        orch_engine = orch.get("engine") or self.engine
        if orch_engine == "cloud_run_jobs":
            self._cloud_run_job()
            if self.schedules_enabled:
                self.emit("orchestration.tf", trace(implements="generate-artefacts"), """
resource "google_cloud_run_v2_job_iam_member" "runner_invoker" {
  project  = var.project_id
  location = var.region
  name     = google_cloud_run_v2_job.runner.name
  role     = "roles/run.invoker"
  member   = "serviceAccount:${var.runner_service_account}"
}""")
                for s in orch.get("schedules", []) or []:
                    sid = snake_id(s["id"])
                    cmd_args = (["dbt", "build", "--select", f"tag:{s['id']}", "--exclude", "tag:acceptance"]
                                if self.engine == "dbt" else ["dataform", "run", "--tags", s["id"]])
                    self.emit("orchestration.tf",
                              trace([f"schedule:{s['id']}"], reqs_of(s), None if reqs_of(s) else "generate-artefacts"), f"""
resource "google_cloud_scheduler_job" "{sid}" {{
  project   = var.project_id
  region    = var.region
  name      = {q(kebab_id("dpf", self.p.id, s["id"]))}
  schedule  = {q(s["cron"])}
  time_zone = {q(self.tz)}
  http_target {{
    http_method = "POST"
    uri         = "https://${{var.region}}-run.googleapis.com/apis/run.googleapis.com/v1/namespaces/${{var.project_id}}/jobs/${{google_cloud_run_v2_job.runner.name}}:run"
    headers = {{
      "Content-Type" = "application/json"
    }}
    body = base64encode(jsonencode({{ overrides = {{ containerOverrides = [{{ args = {hcl_list(cmd_args)} }}] }} }}))
    oauth_token {{
      service_account_email = var.runner_service_account
    }}
  }}
}}""")
            return
        if orch_engine == "cloud_workflows":
            self.var("workflow_service_account", "Service account Cloud Workflows and Cloud Scheduler run as.")
            wf_name = kebab_id("dpf", self.p.id, "workflow")
            if self.engine == "dataform":
                self._dataform_release_config()
                wf_body = """    main:
      params: [args]
      steps:
        - create_compilation:
            call: http.post
            args:
              url: https://dataform.googleapis.com/v1beta1/projects/${var.project_id}/locations/${var.region}/repositories/${var.dataform_repository}/compilationResults
              auth:
                type: OAuth2
              body:
                releaseConfig: ${google_dataform_repository_release_config.product.id}
            result: compilation
        - invoke_dataform:
            call: http.post
            args:
              url: https://dataform.googleapis.com/v1beta1/projects/${var.project_id}/locations/${var.region}/repositories/${var.dataform_repository}/workflowInvocations
              auth:
                type: OAuth2
              body:
                compilationResult: '$${compilation.body.name}'
                invocationConfig:
                  includedTags: '$${[args.schedule]}'
                  transitiveDependenciesIncluded: false
                  fullyRefreshIncrementalTablesEnabled: false
            result: invocation
        - poll_invocation:
            call: http.get
            args:
              url: '$${"https://dataform.googleapis.com/v1beta1/" + invocation.body.name}'
              auth:
                type: OAuth2
            result: status
        - check_state:
            switch:
              - condition: '$${status.body.state == "RUNNING"}'
                steps:
                  - wait_retry:
                      call: sys.sleep
                      args:
                        seconds: 10
                  - retry_poll:
                      next: poll_invocation
              - condition: '$${status.body.state != "SUCCEEDED"}'
                raise: '$${status.body}'
        - return_result:
            return: '$${status.body}'"""
            else:
                self._cloud_run_job()
                wf_body = """    main:
      params: [args]
      steps:
        - invoke_runner:
            call: http.post
            args:
              url: https://${var.region}-run.googleapis.com/apis/run.googleapis.com/v1/namespaces/${var.project_id}/jobs/${google_cloud_run_v2_job.runner.name}:run
              auth:
                type: OAuth2
              body:
                overrides:
                  containerOverrides:
                    - args: '$${["dbt", "build", "--select", "tag:" + args.schedule, "--exclude", "tag:acceptance"]}'
            result: execution
        - return_result:
            return: '$${execution.body}'"""
            self.emit("orchestration.tf", trace(implements="generate-artefacts"), f"""
resource "google_workflows_workflow" "product" {{
  project         = var.project_id
  region          = var.region
  name            = {q(wf_name)}
  description     = {q(f"Orchestration workflow for {self.p.id} (generated by dpf).")}
  service_account = var.workflow_service_account
  source_contents = <<-YAML
{wf_body}
  YAML
}}""")
            wf_exec_role = "roles/dataform.editor" if self.engine == "dataform" else "roles/run.invoker"
            self.emit("orchestration.tf", trace(implements="generate-artefacts"), f"""
resource "google_project_iam_member" "workflow_runner" {{
  project = var.project_id
  role    = {q(wf_exec_role)}
  member  = "serviceAccount:${{var.workflow_service_account}}"
}}""")
            if self.schedules_enabled:
                self.emit("orchestration.tf", trace(implements="generate-artefacts"), """
resource "google_project_iam_member" "workflow_invoker" {
  project = var.project_id
  role    = "roles/workflows.invoker"
  member  = "serviceAccount:${var.workflow_service_account}"
}""")
                for s in orch.get("schedules", []) or []:
                    sid = snake_id(s["id"])
                    self.emit("orchestration.tf",
                              trace([f"schedule:{s['id']}"], reqs_of(s), None if reqs_of(s) else "generate-artefacts"), f"""
resource "google_cloud_scheduler_job" "{sid}" {{
  project   = var.project_id
  region    = var.region
  name      = {q(kebab_id("dpf", self.p.id, s["id"]))}
  schedule  = {q(s["cron"])}
  time_zone = {q(self.tz)}
  http_target {{
    http_method = "POST"
    uri         = "https://workflowexecutions.googleapis.com/v1/${{google_workflows_workflow.product.id}}/executions"
    headers = {{
      "Content-Type" = "application/json"
    }}
    body = base64encode(jsonencode({{ argument = jsonencode({{ schedule = {q(s["id"])} }}) }}))
    oauth_token {{
      service_account_email = var.workflow_service_account
    }}
  }}
}}""")
            return
        if self.engine != "dataform":
            return
        self._dataform_release_config()
        if orch_engine == "dataform" and self.schedules_enabled:
            for s in orch.get("schedules", []) or []:
                self.emit("orchestration.tf", trace([f"schedule:{s['id']}"], reqs_of(s), None if reqs_of(s) else "generate-artefacts"), f"""
resource "google_dataform_repository_workflow_config" "{snake_id(s['id'])}" {{
  provider       = google-beta
  project        = var.project_id
  region         = var.region
  repository     = var.dataform_repository
  name           = {q(kebab_id(self.p.id, s["id"]))}
  release_config = google_dataform_repository_release_config.product.id
  cron_schedule  = {q(s["cron"])}
  time_zone      = {q(self.tz)}
  invocation_config {{
    included_tags                            = [{q(s["id"])}]
    transitive_dependencies_included         = false
    fully_refresh_incremental_tables_enabled = false
    service_account                          = var.dataform_service_account == "" ? null : var.dataform_service_account
  }}
}}""")

    # ------------------------------------------------------------------ monitoring
    def _relation_parts(self, model: str) -> tuple[str, str, str]:
        node = self.g.get(model)
        if node is not None and node.kind == "upstream":
            dep_proj = (self.man.get("deployment") or {}).get("gcp_project")
            u_proj = node.model.get("_upstream_project")
            proj_expr = "${var.project_id}" if (not u_proj or u_proj == dep_proj) else u_proj
            return proj_expr, str(node.model.get("_upstream_dataset")), str(node.model.get("_phys_table") or model)
        return "${var.project_id}", str(self.ds.get(self.dataset_of(model))), model

    def _table(self, model: str) -> str:
        proj, ds, tbl = self._relation_parts(model)
        return f"`{proj}.{ds}.{tbl}`"

    def freshness_sql(self, ob: dict) -> str:
        model, max_min = ob["model"], duration_minutes(ob["max_staleness"])
        proj, ds, tbl = self._relation_parts(model)
        cal = ob.get("calendar")
        lines = [f"-- {ob['id']}: {model} must be no older than {max_min} minutes ({ob['max_staleness']})"
                 + (f", {' '.join(cal['days'])} {cal['start']}-{cal['end']} {cal['timezone']}." if cal else ", at all times."),
                 "-- A breach (or a missing table) fails the query, which fails the transfer run and raises the alert.",
                 "SELECT",
                 f"  IF(age_minutes IS NULL OR age_minutes > {max_min},",
                 f"     ERROR(FORMAT('dpf_freshness_breach {ob['id']} {self.p.id}.{model} age_minutes=%s max_minutes={max_min}',",
                 "                  IFNULL(CAST(age_minutes AS STRING), 'missing'))),",
                 "     'fresh') AS status",
                 "FROM (",
                 "  SELECT TIMESTAMP_DIFF(CURRENT_TIMESTAMP(), MAX(storage_last_modified_time), MINUTE) AS age_minutes",
                 f"  FROM `{proj}.region-${{var.region}}.INFORMATION_SCHEMA.TABLE_STORAGE`",
                 f"  WHERE table_schema = '{ds}' AND table_name = '{tbl}'",
                 ")"]
        if cal:
            days = ", ".join(str(DAYS[d]) for d in cal["days"])
            tz = cal["timezone"]
            lines += [f"WHERE EXTRACT(DAYOFWEEK FROM CURRENT_DATETIME('{tz}')) IN ({days})",
                      f"  AND CURRENT_TIME('{tz}') BETWEEN TIME '{cal['start']}:00' AND TIME '{cal['end']}:00'"]
        return "\n".join(lines)

    def volume_sql(self, ob: dict) -> str:
        model, exp, tol = ob["model"], int(ob["expected_rows"]), float(ob["tolerance_pct"])
        lo, hi = int(exp * (1 - tol / 100)), int(exp * (1 + tol / 100))
        days = max(1, duration_minutes(ob["window"]) // 1440)
        col = ob.get("date_column")
        if col:
            expr = f"DATE({col}, '{self.tz}')" if is_timestamp(col) else col
            where = (f"WHERE {expr} >= DATE_SUB(CURRENT_DATE('{self.tz}'), INTERVAL {days} DAY)\n"
                     f"    AND {expr} < CURRENT_DATE('{self.tz}')")
        else:
            where = ""
        return "\n".join([
            f"-- {ob['id']}: {model} should hold {exp} rows (+/-{tol:g}%) per {ob['window']} window"
            + (f" of {col}." if col else "."),
            f"SELECT IF(n BETWEEN {lo} AND {hi}, 'ok',",
            f"          ERROR(FORMAT('dpf_volume_breach {ob['id']} {self.p.id}.{model} rows=%d expected={exp} "
            f"tolerance_pct={tol:g}', n))) AS status",
            "FROM (",
            "  SELECT COUNT(*) AS n",
            f"  FROM {self._table(model)}",
            f"  {where}".rstrip(),
            ")"])

    def monitoring(self) -> None:
        obs = self.man.get("observability") or {}
        alerting = obs.get("alerting") or {}
        chan = alerting.get("notification_channel_var") or "alert_channel"
        self.var(chan, "Cloud Monitoring notification channel (projects/<p>/notificationChannels/<id>). Empty: "
                       "alert policies are created without a channel.", "", True)
        self.var("monitor_service_account", "Service account the scheduled checks run as. Empty: the caller's "
                                            "credentials.", "", True)
        runbook = alerting.get("runbook")
        checks: list[str] = []

        def transfer(rid: str, ob: dict, display: str, schedule: str, sql: str, elements: list[str]) -> None:
            checks.append(rid)
            sat = reqs_of(ob)
            safe_sql = re.sub(r"\$\{(?!var\.(?:project_id|region)\})", "$${", sql).replace("%{", "%%{")
            body = "\n".join("      " + line if line else "" for line in safe_sql.splitlines())
            self.emit("monitoring.tf", trace(elements, sat, ob.get("implements") if not sat else None), f"""
resource "google_bigquery_data_transfer_config" "{rid}" {{
  project              = var.project_id
  display_name         = {q(display)}
  location             = var.region
  data_source_id       = "scheduled_query"
  schedule             = {q(schedule)}
  service_account_name = var.monitor_service_account == "" ? null : var.monitor_service_account
  email_preferences {{
    enable_failure_email = true
  }}
  params = {{
    query = <<-SQL
{body}
    SQL
  }}
}}""")

        for ob in obs.get("freshness", []) or []:
            transfer(f"freshness_{snake_id(ob['id'])}", ob, f"dpf {self.p.id} {ob['id']} freshness of {ob['model']}",
                     dts_schedule(ob.get("check_every") or "PT1H"), self.freshness_sql(ob), [f"observability:{ob['id']}"])
        for ob in obs.get("volume", []) or []:
            transfer(f"volume_{snake_id(ob['id'])}", ob, f"dpf {self.p.id} {ob['id']} volume of {ob['model']}",
                     "every 24 hours", self.volume_sql(ob), [f"observability:{ob['id']}"])

        sources = self.man.get("sources", []) or []
        src_filter = " OR ".join(
            '\\"' + str(s["system_id"]).replace("\\", "\\\\").replace('"', '\\"') + '\\"'
            for s in sources
        )
        metrics: list[tuple[str, str, str, str, str, str]] = []  # id, filter, resource type, title, anchor, header
        if sources:
            self.var("extractor_log_resource_type", "Monitored resource type the extractor's logs arrive under "
                                                    "(generic_node for an agent beside the database, cloud_run_job, ...).",
                     "generic_node", True)
            if obs.get("schema_drift"):
                metrics.append(("schema_drift_breaking",
                                f'jsonPayload.dpf_alert=\\"schema_drift_breaking\\" AND jsonPayload.source_system=({src_filter})',
                                "${var.extractor_log_resource_type}", "breaking schema drift quarantined a batch",
                                "schema-drift",
                                trace(["observability:schema_drift"], reqs_of(obs["schema_drift"]),
                                      obs["schema_drift"].get("implements"))))
            metrics.append(("extract_failed",
                            f'jsonPayload.dpf_alert=\\"extract_failed\\" AND jsonPayload.source_system=({src_filter})',
                            "${var.extractor_log_resource_type}", "an extract failed and committed nothing",
                            "extract-failed",
                            trace([f"source:{s['system_id']}" for s in sources], reqs_of(*sources))))
        if self.engine == "dataform" and "dataform_repository" in self.variables:
            metrics.append(("pipeline_failed",
                            'resource.type=\\"dataform.googleapis.com/Repository\\" AND '
                            'resource.labels.repository_id=\\"${var.dataform_repository}\\" AND '
                            'jsonPayload.terminalState=\\"FAILED\\"',
                            "dataform.googleapis.com/Repository", "a scheduled Dataform invocation failed "
                            "(a blocking check stopped publication, or an action errored)", "pipeline-failed",
                            trace([f"schedule:{s['id']}" for s in (self.man.get("orchestration") or {}).get("schedules", [])],
                                  None, "monitor-data-product")))
        if obs.get("quality_scans"):
            qs_models = obs["quality_scans"].get("models") or []
            scan_ids = " OR ".join(f'\\"{kebab_id("dpf", self.p.id, m)}\\"' for m in qs_models)
            if scan_ids:
                metrics.append(("quality_scan_failed",
                                f'resource.type=\\"dataplex.googleapis.com/DataScan\\" AND '
                                f'resource.labels.datascan_id=({scan_ids}) AND severity>=ERROR',
                                "dataplex.googleapis.com/DataScan",
                                "a Knowledge Catalog data quality scan failed or breached a rule",
                                "quality-scan-failed",
                                trace(["observability:quality_scans"], reqs_of(obs["quality_scans"]),
                                      obs["quality_scans"].get("implements") or "enforce-data-quality")))
        if checks:
            cfgs = ", ".join(f"google_bigquery_data_transfer_config.{c}" for c in checks)
            self.emit("monitoring.tf", trace(implements="monitor-data-product"), f"""
locals {{
  monitor_check_filter = join(" OR ", [for c in [{cfgs}] : format("resource.labels.config_id=\\"%s\\"", reverse(split("/", c.name))[0])])
}}""")
            metrics.append(("monitor_check_failed",
                            'resource.type=\\"bigquery_dts_config\\" AND severity>=ERROR AND (${local.monitor_check_filter})',
                            "bigquery_dts_config", "a freshness or volume check failed", "freshness-or-volume-breach",
                            trace([f"observability:{o['id']}" for k in ("freshness", "volume") for o in obs.get(k, []) or []],
                                  reqs_of(*(obs.get("freshness") or [])), None)))

        for mid, flt, rtype, title, anchor, hdr in metrics:
            name = f"dpf_{self.p.id}_{mid}"
            doc = f"{self.p.id}: {title}."
            if runbook:
                doc += f" Runbook: {runbook}#{anchor}"
            self.emit("monitoring.tf", hdr, f"""
resource "google_logging_metric" "{mid}" {{
  project     = var.project_id
  name        = {q(name)}
  description = {q(doc)}
  filter      = "{flt}"
  metric_descriptor {{
    metric_kind = "DELTA"
    value_type  = "INT64"
  }}
}}

resource "google_monitoring_alert_policy" "{mid}" {{
  project      = var.project_id
  display_name = {q(f"dpf {self.p.id}: {title}")}
  combiner     = "OR"
  conditions {{
    display_name = {q(title)}
    condition_threshold {{
      filter          = "metric.type=\\"logging.googleapis.com/user/${{google_logging_metric.{mid}.name}}\\" AND resource.type=\\"{rtype}\\""
      comparison      = "COMPARISON_GT"
      threshold_value = 0
      duration        = "0s"
      aggregations {{
        alignment_period   = "300s"
        per_series_aligner = "ALIGN_SUM"
      }}
    }}
  }}
  notification_channels = var.{chan} == "" ? [] : [var.{chan}]
  documentation {{
    mime_type = "text/markdown"
    content   = {q(doc)}
  }}
}}""")

    def quality_scans(self) -> None:
        qs = (self.man.get("observability") or {}).get("quality_scans")
        if not qs:
            return
        self.var(
            "enable_post_build_resources",
            "Enable table-dependent Knowledge Catalog Data Assets and Data Quality scans after the first pipeline build.",
            False,
            True,
            var_type="bool",
        )
        rules_by_model: dict[str, list[dict]] = {}
        for r in (self.man.get("quality") or {}).get("rules", []) or []:
            if r.get("on_fail") != "quarantine":
                rules_by_model.setdefault(r["model"], []).append(r)
        for model in qs["models"]:
            node = self.g.get(model)
            if node is None:
                continue
            m = node.model
            grain = list(m.get("grain_columns") or [])
            rules: list[str] = []
            for c in grain:
                rules.append(self._rule(f"{c}-not-null", "COMPLETENESS", c, "non_null_expectation {}"))
            if len(grain) == 1:
                rules.append(self._rule("grain-unique", "UNIQUENESS", grain[0], "uniqueness_expectation {}"))
            else:
                cols = ", ".join(grain)
                rules.append(self._rule("grain-unique", "UNIQUENESS", None,
                                        f"sql_assertion {{\n        sql_statement = {q(f'SELECT {cols} FROM ${{data()}} GROUP BY {cols} HAVING COUNT(*) > 1')}\n      }}"))
            for ref in (m.get("attributes") or {}).get("dim_refs", []) or []:
                if ref.get("natural_key"):
                    rules.append(self._rule(f"{ref['natural_key']}-not-null", "COMPLETENESS", ref["natural_key"],
                                            "non_null_expectation {}"))
            for r in rules_by_model.get(model, []):
                rules.append(self._quality_rule(r))
            body = "\n".join(x for x in rules if x)
            proj, ds, tbl = self._relation_parts(model)
            ds_key = self.dataset_of(model)
            dep_hcl = f"\n  depends_on = [google_bigquery_dataset.{ds_key}]" if (node.kind != "upstream" and ds_key in self.ds) else ""
            export_hcl = ""
            if "assertions" in self.ds:
                export_uri = f"//bigquery.googleapis.com/projects/${{var.project_id}}/datasets/${{google_bigquery_dataset.assertions.dataset_id}}/tables/dq_scan_results"
                export_hcl = (
                    "\n    post_scan_actions {\n"
                    "      bigquery_export {\n"
                    f"        results_table = \"{export_uri}\"\n"
                    "      }\n"
                    "    }"
                )
            elem_ref = f"upstream:{node.source}" if node.kind == "upstream" else f"model:{model}"
            self.emit("quality.tf", trace(["observability:quality_scans", elem_ref],
                                          reqs_of(qs, *rules_by_model.get(model, [])), qs.get("implements")), f"""
resource "google_dataplex_datascan" "dq_{model}" {{
  count        = var.enable_post_build_resources ? 1 : 0
  project      = var.project_id
  location     = var.region
  data_scan_id = {q(kebab_id("dpf", self.p.id, model))}
  display_name = {q(f"dpf {self.p.id} {model}")}
  description  = {q(f"Knowledge Catalog data quality scan of {model}: grain, keys and quality rules (generated by dpf).")}
  data {{
    resource = "//bigquery.googleapis.com/projects/{proj}/datasets/{ds}/tables/{tbl}"
  }}
  execution_spec {{
    trigger {{
      schedule {{
        cron = {q(f"CRON_TZ={self.tz} {qs['schedule']}")}
      }}
    }}
  }}
  data_quality_spec {{
    catalog_publishing_enabled = true
    sampling_percent           = 100{export_hcl}
{body}
  }}{dep_hcl}
}}""")

    @staticmethod
    def _rule(name: str, dimension: str, column: str | None, expectation: str) -> str:
        col = f"\n      column    = {q(column)}" if column else ""
        thr = "\n      threshold = 1" if column else ""
        return (f"    rules {{\n      name      = {q(kebab_id(name))}\n      dimension = {q(dimension)}{col}{thr}\n"
                f"      {expectation}\n    }}")

    def _quality_rule(self, r: dict) -> str | None:
        t, col = r.get("type"), r.get("column")
        name = kebab_id(r["id"], t or "rule")
        if t == "not_null":
            return self._rule(name, "COMPLETENESS", col, "non_null_expectation {}")
        if t == "range":
            parts = []
            if r.get("min") is not None:
                parts.append(f"min_value = {q(r['min'])}")
            if r.get("max") is not None:
                parts.append(f"max_value = {q(r['max'])}")
            return self._rule(name, "VALIDITY", col, "range_expectation {\n        " + "\n        ".join(parts) + "\n      }")
        if t == "set_membership":
            return self._rule(name, "VALIDITY", col, f"set_expectation {{\n        values = {hcl_list(r.get('values') or [])}\n      }}")
        if t == "unique":
            cols = r.get("columns") or [col]
            if len(cols) == 1:
                return self._rule(name, "UNIQUENESS", cols[0], "uniqueness_expectation {}")
            c = ", ".join(cols)
            return self._rule(name, "UNIQUENESS", None, f"sql_assertion {{\n        sql_statement = "
                                                        f"{q(f'SELECT {c} FROM ${{data()}} GROUP BY {c} HAVING COUNT(*) > 1')}\n      }}")
        if t == "row_count":
            checks = []
            if r.get("min") is not None:
                checks.append(f"COUNT(*) < {int(r['min'])}")
            if r.get("max") is not None:
                checks.append(f"COUNT(*) > {int(r['max'])}")
            having = " OR ".join(checks) or "COUNT(*) = 0"
            return self._rule(name, "VOLUME", None,
                              f"sql_assertion {{\n        sql_statement = {q(f'SELECT COUNT(*) AS row_count FROM ${{data()}} HAVING {having}')}\n      }}")
        if t == "freshness":
            if r.get("expression"):
                stmt = f"SELECT 1 FROM ${{data()}} HAVING NOT COALESCE(({r['expression']}), FALSE)"
                return self._rule(name, "FRESHNESS", None, f"sql_assertion {{\n        sql_statement = {q(stmt)}\n      }}")
            if col and r.get("max") is not None:
                stmt = (f"SELECT MAX({col}) FROM ${{data()}} HAVING MAX({col}) IS NULL "
                        f"OR TIMESTAMP_DIFF(CURRENT_TIMESTAMP(), CAST(MAX({col}) AS TIMESTAMP), MINUTE) > {int(r['max'])}")
                return self._rule(name, "FRESHNESS", None, f"sql_assertion {{\n        sql_statement = {q(stmt)}\n      }}")
            return None
        if t == "referential" and r.get("expression"):
            return self._rule(name, "INTEGRITY", None,
                              f"row_condition_expectation {{\n        sql_expression = {q(r['expression'])}\n      }}")
        if t == "custom_sql" and r.get("expression"):
            return self._rule(name, "VALIDITY", None,
                              f"row_condition_expectation {{\n        sql_expression = {q(r['expression'])}\n      }}")
        return None

    def control(self) -> None:
        if "control" not in self.ds:
            return
        sources = self.man.get("sources", []) or []
        for table, (desc, cols, clustering) in CONTROL_TABLES.items():
            schema = ",\n".join(f"    {{ name = {q(n)}, type = {q(t)}, mode = {q(m)} }}" for n, t, m in cols)
            clus = f"\n  clustering          = {hcl_list(clustering)}" if clustering else ""
            self.emit("control.tf", trace([f"source:{s['system_id']}" for s in sources], reqs_of(*sources),
                                          "land-immutable-raw"), f"""
resource "google_bigquery_table" "{table}" {{
  project             = var.project_id
  dataset_id          = google_bigquery_dataset.control.dataset_id
  table_id            = {q(table)}
  description         = {q(desc)}
  deletion_protection = {str(self.prevent_destroy).lower()}{clus}
  schema = jsonencode([
{schema}
  ]){self.lifecycle_block()}
}}""")

    @staticmethod
    def _map(entries: list[tuple[str, str]]) -> str:
        """Render HCL map entries with `=` aligned the way `terraform fmt` does."""
        width = max((len(k) for k, _ in entries), default=0)
        return "\n".join(f"    {k.ljust(width)} = {v}" for k, v in entries)

    def conversational_agent_iam(self) -> None:
        from dpf.core import default_agent_id, sha256
        from dpf.generate.agent import _resolve_agent_access

        ca = self.man.get("conversational_agent")
        if not isinstance(ca, dict) or ca.get("enabled") is not True:
            return
        agent_id = str(ca.get("agent_id") or default_agent_id(self.p.id))
        el_ref = f"conversational_agent:{agent_id}"
        hdr = trace([el_ref], reqs_of(ca), implements=ca.get("implements") or "deploy-conversational-agent")
        access = _resolve_agent_access(self.p, ca)

        # Build deduplicated list of (resource_suffix, hcl_member_expr)
        entries: list[tuple[str, str]] = []
        seen_members: set[str] = set()
        used_keys: set[str] = set()

        def add_member(raw_key: str, member_expr: str) -> None:
            if member_expr in seen_members:
                return
            seen_members.add(member_expr)
            key = raw_key
            if key in used_keys:
                key = f"{raw_key}_{sha256(member_expr).split(':')[1][:6]}"
            used_keys.add(key)
            entries.append((key, member_expr))

        for pvar in access.get("principal_vars") or []:
            if pvar in self.principals:
                self.var(pvar, f"Google group email for conversational agent readers ({pvar}).",
                         self.principals[pvar], True)
            else:
                self.var(pvar, f"Google group email for conversational agent readers ({pvar}).")
            add_member(snake_id("pvar", pvar), f'"group:${{var.{pvar}}}"')

        for kind, prefix in (("users", "user"), ("groups", "group"), ("service_accounts", "serviceAccount")):
            for item in access.get(kind) or []:
                s = str(item).strip()
                if not s:
                    continue
                member = s if s.startswith(f"{prefix}:") else f"{prefix}:{s}"
                add_member(snake_id(kind, member), q(member))

        if not entries:
            self.emit("agent_iam.tf", hdr, f"""
locals {{
  conversational_agent_id = {q(agent_id)}
}}""")
            return

        for key, member_expr in entries:
            for role, rtag in (
                ("roles/geminidataanalytics.dataAgentUser", "agent_user"),
                ("roles/cloudaicompanion.user", "companion_user"),
                ("roles/bigquery.jobUser", "bq_job_user"),
            ):
                self.emit("agent_iam.tf", hdr, f"""
resource "google_project_iam_member" "{snake_id(agent_id)}_{rtag}_{key}" {{
  project = var.project_id
  role    = {q(role)}
  member  = {member_expr}
}}""")

    def outputs(self) -> None:
        if self.ds:
            ds = self._map([(k, f"google_bigquery_dataset.{k}.dataset_id") for k in self.ds])
            out = [f"""
output "datasets" {{
  description = "Dataset ids by deployment key."
  value = {{
{ds}
  }}
}}"""]
        else:
            out = ["""
output "datasets" {
  description = "Dataset ids by deployment key."
  value       = {}
}"""]
        tags = sorted({t["tag"] for t in (self.man.get("governance") or {}).get("policy_tags", []) or []})
        if tags and self.enforce_policy_tags:
            tv = self._map([(f"policy_tag_{t}", f"google_data_catalog_policy_tag.{t}.name") for t in tags])
            out.append(f"""
output "policy_tags" {{
  description = "Policy tag resource names: pass to dbt with --vars, or read by the Dataform release configuration."
  value = {{
{tv}
  }}
}}""")
        listings = [pt["sharing"]["listing_id"] for pt in self.man.get("output_ports", []) or []
                    if pt.get("access") == "sharing_listing" and pt.get("sharing")]
        if listings:
            lv = self._map([(li, f"google_bigquery_analytics_hub_listing.{li}.name") for li in listings])
            out.append(f"""
output "listings" {{
  description = "BigQuery sharing listing resource names."
  value = {{
{lv}
  }}
}}""")
        if "catalog.tf" in self.files:
            from dpf.generate.docs import catalog_domain_spec
            dom = catalog_domain_spec(self.p)
            kc_dom = str(dom["knowledge_catalog_domain_id"])
            dom_res_expr = (
                q(dom["resource_name"])
                if kc_dom.startswith("projects/")
                else f'"projects/${{var.project_id}}/locations/${{var.region}}/dataDomains/{kc_dom}"'
            )
            out.append(f"""
output "catalog_domain" {{
  description = "Target Knowledge Catalog Data Domain resolved from BRD + registry/domains.yaml."
  value = {{
    domain_id                   = {q(dom["id"])}
    knowledge_catalog_domain_id = {q(dom["knowledge_catalog_domain_id"])}
    resource_name               = {dom_res_expr}
  }}
}}

output "data_product" {{
  description = "Knowledge Catalog Data Product resource name (null when product_owner_email is empty)."
  value       = try(google_dataplex_data_product.product[0].name, null)
}}""")
        self.emit("outputs.tf", trace(implements="generate-artefacts"), "\n".join(out))

    def variables_tf(self) -> str:
        blocks = [trace(implements="generate-artefacts")]
        for name, v in self.variables.items():
            vtype = v.get("type", "string")
            lines = [f'variable "{name}" {{', f"  description = {q(v['description'])}", f"  type        = {vtype}"]
            if v["has_default"]:
                if vtype == "bool":
                    lines.append(f"  default     = {'true' if v['default'] else 'false'}")
                else:
                    lines.append(f"  default     = {q(v['default'] if v['default'] is not None else '')}")
            lines.append("}")
            blocks.append("\n".join(lines))
        return "\n\n".join(blocks) + "\n"

    def env_tfvars(self) -> dict[str, str]:
        dep = self.man.get("deployment") or {}
        envs = dep.get("environments") or {}
        out: dict[str, str] = {}
        active = getattr(self.p, "active_env", None)
        for env_name, ecfg in sorted(envs.items()):
            if active and env_name != active:
                continue
            lines = [
                trace(implements="generate-artefacts", product=self.p.id, environment=env_name),
                f"# Note: dataset_prefix, prevent_destroy and enforce_policy_tags are baked at generate time",
                f"# (`dpf generate {self.p.id} --env {env_name}`); this file supplies runtime Terraform variables.",
            ]
            lines.append(f"project_id = {q(ecfg.get('gcp_project') or dep.get('gcp_project'))}")
            lines.append(f"region     = {q(ecfg.get('region') or dep.get('region'))}")
            for pv, val in sorted((ecfg.get("principals") or {}).items()):
                lines.append(f"{pv} = {q(val)}")
            out[f"{ROOT}/envs/{env_name}.tfvars"] = "\n".join(lines) + "\n"
        return out

    def render(self) -> dict[str, str]:
        self.base_variables()
        self.versions()
        self.datasets()
        self.access()
        self.policy_tags()
        self.sharing()
        self.catalog()
        self.orchestration()
        self.monitoring()
        self.quality_scans()
        self.control()
        self.conversational_agent_iam()
        self.outputs()
        out = {f"{ROOT}/{name}": "\n".join(blocks) for name, blocks in self.files.items()}
        out[f"{ROOT}/variables.tf"] = self.variables_tf()
        out.update(self.env_tfvars())
        return dict(sorted(out.items()))


def render(p: Product, g: ProductGraph, actions: list[Action], engine: str) -> dict[str, str]:
    return Module(p, g, actions, engine).render()


TF_RESOURCE = re.compile(r'^resource\s+"([a-z0-9_]+)"\s+"([A-Za-z0-9_-]+)"', re.M)


def resources(text: str) -> list[tuple[str, str]]:
    return TF_RESOURCE.findall(text)

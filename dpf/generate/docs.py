"""Machine-readable product documents: the contracts the build emits besides engine code.

data-product.v1, catalog-registration.v1 (Knowledge Catalog entry, aspects, glossary
bindings, lineage), observability-policy.v1, quality-policy.v1, one semantic-model.v1 /
staging-model.v1 / raw-table.v1 per relation, the test specification and a README.
"""

from __future__ import annotations

import json

from dpf.core import Product, canonical, sha256
from dpf.design import stale_reasons
from dpf.graph import ProductGraph
from dpf.generate.plan import Action
from dpf.generate.render import kebab_id, timezone


def dumps(obj) -> str:
    return json.dumps(obj, indent=2, ensure_ascii=False) + "\n"


def semantics_signed(p: Product) -> bool:
    so = p.signoff
    signed_digest = (so or {}).get("playback_digest") or (so or {}).get("semantic_digest")
    return bool(so) and signed_digest == p.semantic_digest() and not [
        r for r in stale_reasons(p) if "sign" in r]


def grain_checksum(m: dict) -> str:
    return sha256(canonical({"model": m["name"], "grain_statement": m.get("grain_statement"),
                             "grain_columns": sorted(m.get("grain_columns") or [])}))


def table_ref(p: Product, g: ProductGraph, name: str) -> str:
    from dpf.generate.plan import relation_dataset
    node = g.get(name)
    if node is not None and node.kind == "upstream":
        return (f"{node.model.get('_upstream_project')}.{node.model.get('_upstream_dataset')}"
                f".{node.model.get('_phys_table') or name}")
    dep = p.manifest.get("deployment") or {}
    ds = (dep.get("datasets") or {}).get(relation_dataset(p, g, name))
    return f"{dep.get('gcp_project')}.{ds}.{name}"


def _reqs(*els: dict) -> list[str]:
    out = sorted({r for e in els for r in (e or {}).get("brd_requirement_id") or []}, key=lambda x: int(x.split("-")[1]))
    return out


def glossary_bindings(p: Product, g: ProductGraph) -> dict[str, dict[str, str]]:
    terms = p.registry.glossary_terms
    index: dict[str, str] = {}
    for t in terms:
        index[t["id"]] = t["id"]
        for a in t.get("aliases") or []:
            index.setdefault(a.lower().replace(" ", "_"), t["id"])
    out: dict[str, dict[str, str]] = {}
    for n in g.semantic_nodes:
        cols = g.output_columns(n.name) or []
        hits = {c: index[c] for c in cols if c in index}
        if hits:
            out[n.name] = hits
    return out


def _brd_assumptions(brd: dict) -> list[str]:
    """Collect active working assumptions from BRD open_questions (ADR-009) plus any legacy assumptions list."""
    out: list[str] = []
    for q in brd.get("open_questions") or []:
        if isinstance(q, dict) and q.get("assumption"):
            qid = q.get("id")
            out.append(f"{qid}: {q['assumption']}" if qid else str(q["assumption"]))
    for a in brd.get("assumptions") or []:
        out.append(a if isinstance(a, str) else (a.get("text") or a.get("assumption") or json.dumps(a)))
    return out


def data_product(p: Product) -> dict:
    man = p.manifest
    obs = man.get("observability") or {}
    assumptions = _brd_assumptions(p.brd)
    g = ProductGraph(p)
    ports = []
    for pt in man.get("output_ports", []) or []:
        port: dict = {"name": pt["name"], "type": pt["type"]}
        if pt.get("model"):
            port["model"] = pt["model"]
        if pt.get("explore"):
            port["explore"] = pt["explore"]
        if pt.get("dashboard"):
            port["dashboard"] = pt["dashboard"]
        port["access"] = pt["access"]
        if pt.get("model"):
            node = g.get(pt["model"])
            if node and node.model.get("grain_statement"):
                port["grain_statement"] = node.model.get("grain_statement")
        port["consumers"] = list(pt.get("consumers") or [])
        port["brd_requirement_id"] = list(pt.get("brd_requirement_id") or [])
        ports.append(port)
    fresh = []
    for ob in obs.get("freshness", []) or []:
        cal = ob.get("calendar")
        fresh.append(f"{ob['id']} {ob['model']} within {ob['max_staleness']}"
                     + (f" ({','.join(cal['days'])} {cal['start']}-{cal['end']} {cal['timezone']})" if cal else ""))
    q_cfg = man.get("quality") or {}
    gate_beh = q_cfg.get("gate_behaviour") or "block"
    q_desc = "warn-only checks do not block publication" if gate_beh == "warn" else "blocking checks stop publication"
    thr = []
    if q_cfg.get("max_reject_pct") is not None:
        thr.append(f"max_reject_pct={q_cfg['max_reject_pct']}%")
    if q_cfg.get("max_reject_rows") is not None:
        thr.append(f"max_reject_rows={q_cfg['max_reject_rows']}")
    if thr:
        q_desc += f" ({', '.join(thr)})"
    slo = {"freshness": "; ".join(fresh) or "not declared",
           "availability": f"{(obs.get('slo') or {}).get('objective', 'n/a')} over {(obs.get('slo') or {}).get('window', 'n/a')}",
           "quality": f"gate {gate_beh}: {q_desc}"}
    consumers = sorted({c for pt in man.get("output_ports", []) or [] for c in pt.get("consumers") or []})
    return {
        "product_id": p.id, "version": str(man.get("version")), "brd_id": man.get("brd_id"), "tdd_id": man.get("tdd_id"),
        "semantics_signed": semantics_signed(p),
        "status": "provisional" if assumptions else man.get("status", "draft"),
        "owner": man.get("owner"), "domain": man.get("domain"), "output_ports": ports, "slo": slo,
        "classification": man.get("classification"), "consumers": consumers, "assumptions": assumptions,
        "brd_requirement_id": p.requirement_ids,
    }


def catalog_domain_spec(p: Product) -> dict:
    """Resolve the enterprise Knowledge Catalog Data Domain binding from BRD + registry/domains.yaml."""
    man = p.manifest
    dep = man.get("deployment") or {}
    gov_cat = (man.get("governance") or {}).get("catalog") or {}
    dom_rec = p.domain_record or {}
    domain_id = str(man.get("domain") or p.brd.get("domain") or dom_rec.get("id") or "default").strip()
    kc_raw = str(
        gov_cat.get("domain_id")
        or dom_rec.get("knowledge_catalog_domain_id")
        or kebab_id(domain_id)
    ).strip()
    proj = dep.get("gcp_project") or "PROJECT_ID"
    loc = dep.get("region") or "us-central1"
    if kc_raw.startswith("projects/"):
        resource_name = kc_raw
        kc_short = kc_raw.rsplit("/", 1)[-1]
    else:
        kc_short = kebab_id(kc_raw)
        resource_name = f"projects/{proj}/locations/{loc}/dataDomains/{kc_short}"
    create_if_missing = (
        bool(gov_cat["create_domain_if_missing"])
        if "create_domain_if_missing" in gov_cat
        else bool(dom_rec.get("create_if_missing", False))
    )
    return {
        "id": domain_id,
        "display_name": str(dom_rec.get("display_name") or domain_id.replace("_", " ").replace("-", " ").title()),
        "knowledge_catalog_domain_id": kc_short,
        "resource_name": resource_name,
        "owner": dom_rec.get("owner") or man.get("owner"),
        "steward": dom_rec.get("steward") or man.get("steward"),
        "create_if_missing": create_if_missing,
    }


def catalog_product_spec(p: Product, g: ProductGraph) -> dict:
    """Build the canonical Knowledge Catalog Data Product, Data Assets, AccessGroups and Glossary spec."""
    from dpf.generate.plan import relation_dataset

    man = p.manifest
    dep = man.get("deployment") or {}
    ds_map = dep.get("datasets") or {}
    gov = man.get("governance") or {}
    gov_cat = gov.get("catalog") or {}
    dom_rec = p.domain_record or {}
    proj = dep.get("gcp_project") or "PROJECT_ID"
    loc = dep.get("region") or "us-central1"

    dp_id = str(gov_cat.get("data_product_id") or kebab_id(p.id))
    display_name = str(gov_cat.get("display_name") or p.id.replace("_", " ").replace("-", " ").title())
    desc = str(
        gov_cat.get("description")
        or f"{display_name} governed data product (domain: {man.get('domain')}, owner: {man.get('owner')}, version: {man.get('version')})."
    )
    owner_email_var = str(gov_cat.get("owner_email_var") or dom_rec.get("owner_email_var") or "product_owner_email")

    access_groups: list[dict] = []
    for a in gov.get("access") or []:
        pv = a["principal_var"]
        ag_id = kebab_id(pv)
        access_groups.append({
            "id": ag_id,
            "group_id": ag_id,
            "display_name": pv.replace("_", " ").title(),
            "description": str(a.get("description") or f"Consumer access group for {pv}."),
            "principal_var": pv,
            "iam_roles": [str(a.get("role") or "roles/bigquery.dataViewer")],
            "datasets": list(a.get("datasets") or []),
        })

    bq_port_types = {"bigquery_table", "bigquery_view", "materialized_view", "bigquery_sharing_listing"}
    data_assets: list[dict] = []
    for pt in man.get("output_ports") or []:
        if pt.get("type") not in bq_port_types or not pt.get("model"):
            continue
        model = pt["model"]
        ds_key = relation_dataset(p, g, model)
        ds_name = ds_map.get(ds_key) or ds_key
        matched_groups = [ag["id"] for ag in access_groups if ds_key in ag["datasets"]]
        data_assets.append({
            "data_asset_id": kebab_id(pt["name"]),
            "port_name": pt["name"],
            "model": model,
            "dataset": ds_key,
            "resource": f"//bigquery.googleapis.com/projects/{proj}/datasets/{ds_name}/tables/{model}",
            "access": pt["access"],
            "access_groups": matched_groups,
        })

    bindings = glossary_bindings(p, g)
    cols_by_term: dict[str, list[str]] = {}
    for model_name, col_map in sorted(bindings.items()):
        for col, tid in sorted(col_map.items()):
            cols_by_term.setdefault(tid, []).append(f"{model_name}.{col}")
    terms_by_id = {t["id"]: t for t in p.registry.glossary_terms}
    glossary_id = str(gov_cat.get("glossary_id") or dom_rec.get("glossary_id") or kebab_id(man.get("domain") or p.id, "glossary"))
    glossary_terms_detail = []
    for tid in sorted(cols_by_term):
        t = terms_by_id.get(tid) or {}
        glossary_terms_detail.append({
            "term_id": kebab_id(tid),
            "label": str(t.get("label") or tid.replace("_", " ").title()),
            "definition": str(t.get("definition") or ""),
            "owner": t.get("owner"),
            "columns": cols_by_term[tid],
        })

    return {
        "data_domain": catalog_domain_spec(p),
        "data_product": {
            "data_product_id": dp_id,
            "display_name": display_name,
            "description": desc,
            "location": loc,
            "owner": man.get("owner"),
            "owner_email_var": owner_email_var,
            "resource_name": f"projects/{proj}/locations/{loc}/dataProducts/{dp_id}",
        },
        "data_assets": data_assets,
        "access_groups": access_groups,
        "glossary": {
            "glossary_id": glossary_id,
            "resource_name": f"projects/{proj}/locations/{loc}/glossaries/{glossary_id}",
            "terms": glossary_terms_detail,
        },
    }


def catalog_registration(p: Product, g: ProductGraph) -> dict:
    man = p.manifest
    dep = man.get("deployment") or {}
    ds = dep.get("datasets") or {}
    obs = man.get("observability") or {}
    bindings = glossary_bindings(p, g)
    cat_spec = catalog_product_spec(p, g)
    edges = sorted({
        *(f"{i} -> {n.name}" for n in g.models for i in n.inputs),
        *(f"{n.source}.{n.model.get('_phys_table') or n.name} -> {n.name}" for n in g.upstream_nodes),
    })
    scans = [f"projects/{dep.get('gcp_project')}/locations/{dep.get('region')}/dataScans/{kebab_id('dpf', p.id, m)}"
             for m in (obs.get("quality_scans") or {}).get("models", []) or []]
    grain = {}
    explores = {e["name"]: e for e in ((man.get("semantic_layer") or {}).get("explores") or [])}
    for pt in man.get("output_ports", []) or []:
        mname = pt.get("model") or (explores.get(pt.get("explore") or "") or {}).get("from")
        node = g.get(mname) if mname else None
        if node and node.model.get("grain_statement") and node.model.get("grain_columns"):
            grain[pt["name"]] = {
                "statement": node.model.get("grain_statement"),
                "columns": node.model.get("grain_columns"),
            }
    cadence = "; ".join(f"{s['id']}: {s['cron']} ({timezone(p)})" for s in (man.get("orchestration") or {}).get("schedules", []) or [])
    root = p.ws.root
    brd_spec = p.brd_dir / "spec.md"
    tdd_spec = p.tdd_dir / "spec.md"
    pb_file = p.tdd_dir / "playback.md"
    sem_path = p.semantics_path
    entry_proj = dep.get("gcp_project") if ds.get("gold") else (
        (g.upstream_nodes[0].model.get("_upstream_project") if g.upstream_nodes else None) or dep.get("gcp_project"))
    entry_ds = ds.get("gold") or (g.upstream_nodes[0].model.get("_upstream_dataset") if g.upstream_nodes else p.id)
    brd_assumptions = _brd_assumptions(p.brd)
    out = {
        "entry_ref": f"bigquery.googleapis.com/projects/{entry_proj}/datasets/{entry_ds}",
        "aspects": {
            "owner": man.get("owner"), "domain": man.get("domain"), "classification": man.get("classification"),
            "service_levels": {"freshness": obs.get("freshness") or [], "slo": obs.get("slo") or {}},
            "grain": grain, "refresh_cadence": cadence or "on demand",
            "status": "provisional" if brd_assumptions else man.get("status", "draft"),
            "assumptions": brd_assumptions,
            "glossary_bindings": bindings,
            "data_product": {"product_id": p.id, "version": str(man.get("version")), "brd": man.get("satisfies")},
        },
        "glossary_terms": sorted({t for cols in bindings.values() for t in cols.values()}),
        "steward": man.get("steward"),
        "lineage_edges": edges,
        "quality_scan_ref": ", ".join(scans) or None,
        "brd_link": str(brd_spec.relative_to(root)) if not p.is_prototype or brd_spec.exists() else None,
        "tdd_link": str(tdd_spec.relative_to(root)) if not p.is_prototype or tdd_spec.exists() else None,
        "semantics_link": str(sem_path.relative_to(root)) if not p.is_prototype or sem_path.exists() else None,
        "registered_via": (man.get("governance") or {}).get("registered_via", "knowledge-catalog-mcp"),
        "data_domain": cat_spec["data_domain"],
        "data_product": cat_spec["data_product"],
        "data_assets": cat_spec["data_assets"],
        "access_groups": cat_spec["access_groups"],
        "glossary": cat_spec["glossary"],
        "brd_requirement_id": p.requirement_ids,
    }
    if pb_file.exists():
        out["playback_link"] = str(pb_file.relative_to(root))
    agf = (man.get("governance") or {}).get("agf") or {}
    if agf.get("enabled"):
        q_cfg = man.get("quality") or {}
        q_rules = q_cfg.get("rules") or []
        out["agf_aspects"] = {
            "governance-ownership-v1": {
                "owner": man.get("owner"),
                "steward": man.get("steward"),
                "domain": man.get("domain"),
                "accountability_status": "ASSIGNED" if man.get("owner") and man.get("steward") else "PENDING_STEWARD",
            },
            "catalog-registration-v1": {
                "product_id": p.id,
                "version": str(man.get("version")),
                "authoritative_provisioning_point": out["entry_ref"],
                "output_ports": [pt["name"] for pt in (man.get("output_ports") or [])],
                "purpose_codes": sorted(agf.get("purpose_codes") or []),
                "brd_satisfies": man.get("satisfies"),
                "semantics_signed": semantics_signed(p),
            },
            "sensitivity-classification-v1": {
                "product_classification": man.get("classification"),
                "classified_columns": dict(sorted((agf.get("classified_columns") or {}).items())),
                "policy_tag_bindings": [
                    {
                        "id": t["id"],
                        "model": t["model"],
                        "columns": sorted(t.get("columns") or []),
                        "tag": t["tag"],
                        "masking": t["masking"],
                    }
                    for t in sorted((man.get("governance") or {}).get("policy_tags") or [], key=lambda x: x["id"])
                ],
                "birth_quarantine_cleared": bool(
                    not p.is_prototype
                    and semantics_signed(p)
                    and man.get("status") == "published"
                ),
            },
            "cde-financial-governance-v1": {
                "cde_terms": sorted(agf.get("cde_terms") or []),
                "glossary_ref": agf.get("glossary_ref"),
                "gl_reconciliation_required": bool(agf.get("cde_terms")),
            },
            "lineage-governance-v1": {
                "design_lineage_edges": edges,
                "openlineage_verification": "REQUIRED",
                "brd_link": out["brd_link"],
                "tdd_link": out["tdd_link"],
            },
            "data-product-quality-v1": {
                "gate_behaviour": q_cfg.get("gate_behaviour", "block"),
                "blocking_rule_count": sum(1 for r in q_rules if r.get("severity") == "block"),
                "quality_scan_refs": scans,
                "freshness_slos": [
                    {"id": ob["id"], "model": ob["model"], "max_staleness": ob["max_staleness"]}
                    for ob in (obs.get("freshness") or [])
                ],
            },
            "retention-lifecycle-v1": {
                "retention_years": int(agf.get("retention_years") or 7),
                "legal_hold_default": bool(agf.get("legal_hold_default", False)),
                "allowed_regions": sorted(agf.get("allowed_regions") or ([dep["region"]] if dep.get("region") else [])),
                "purge_mode": "CRYPTOGRAPHIC_TOMBSTONE_WITH_HITL",
            },
        }
    return out


def observability_policy(p: Product) -> dict:
    pol = p.manifest.get("observability")
    if not pol and (p.is_prototype or p.manifest.get("upstream")):
        first_model = (next((m["name"] for _, m in p.models()), None)
                       or next((n.name for n in ProductGraph(p).semantic_nodes), "model"))
        pol = {
            "freshness": [{"id": "OB-1", "model": first_model, "max_staleness": "PT24H"}],
            "schema_drift": {"on_additive": "land_and_record", "on_breaking": "quarantine_and_alert"},
            "alerting": {"notification_channel_var": "alert_channel"},
            "slo": {"objective": 0.99, "window": "P7D"},
        }
    return {"product_id": p.id, "policy": pol or {}}


def quality_policy(p: Product, g: ProductGraph) -> dict:
    man = p.manifest
    q_cfg = man.get("quality") or {}
    rules = [dict(r) for r in q_cfg.get("rules", []) or []]
    for n in (*g.upstream_nodes, *g.models):
        if n.role == "ml_model":
            continue
        rules.append({"id": f"GR-{n.name}", "model": n.name, "type": "unique",
                      "columns": list(n.model.get("grain_columns") or []), "severity": "block",
                      "on_fail": "fail", "implements": "test-data-product"})
    out = {"product_id": p.id, "rules": rules, "gate_behaviour": q_cfg.get("gate_behaviour", "block")}
    for k in ("max_reject_pct", "warn_reject_pct", "max_reject_rows"):
        if q_cfg.get(k) is not None:
            out[k] = q_cfg[k]
    qs = (man.get("observability") or {}).get("quality_scans")
    if qs:
        out["scan_schedule"] = qs.get("schedule")
    return out


def semantic_model(p: Product, g: ProductGraph, name: str) -> dict:
    n = g.nodes[name]
    m = n.model
    lay = p.layer_cfg(n.layer)
    doc = {
        "model_ref": table_ref(p, g, name), "layer": n.layer, "methodology": n.pack, "role": n.role,
        "grain_statement": m.get("grain_statement"), "grain_columns": list(m.get("grain_columns") or []),
        "grain_checksum": grain_checksum(m), "engine": n.engine, "storage_format": lay.get("storage", "bigquery_native"),
        "materialisation": m.get("materialisation", "view"), "history_semantics": m.get("history_semantics"),
        "dataset": m.get("dataset") or n.layer, "inputs": list(n.inputs),
    }
    for k in ("natural_key", "surrogate_key", "partition_by", "cluster_by", "attributes", "brd_requirement_id", "implements"):
        if m.get(k) is not None:
            doc[k] = m[k]
    return doc


def staging_model(p: Product, g: ProductGraph, name: str) -> dict:
    n = g.nodes[name]
    m = n.model
    rules = g.quarantine_rules(name)
    doc = {
        "table_ref": table_ref(p, g, name), "engine": n.engine, "natural_key": list(m.get("natural_key") or []),
        "grain_columns": list(m.get("grain_columns") or []),
        "dedupe_strategy": f"latest version per natural key by {', '.join(m.get('dedupe_order') or [])}",
        "reject_table_ref": table_ref(p, g, f"{name}_rejects") if rules else None,
        "reject_rules": [r["id"] for r in rules],
        "quality_gate": (p.manifest.get("quality") or {}).get("gate_behaviour", "block"),
    }
    if m.get("brd_requirement_id"):
        doc["brd_requirement_id"] = m["brd_requirement_id"]
    return doc


def raw_table(p: Product, g: ProductGraph, name: str) -> dict:
    n = g.nodes[name]
    src = next((s for s in p.manifest.get("sources", []) or [] if s["system_id"] == n.source), {})
    lineage = (p.registry.defaults.get("naming") or {}).get("lineage_columns") or ["_ingest_ts", "_batch_id"]
    doc = {
        "table_ref": table_ref(p, g, name), "is_append_only": True,
        "storage_format": (p.layer_cfg("raw") or {}).get("storage", "bigquery_native"),
        "partition_spec": "DATE(_ingest_ts)", "cluster_spec": ["_source_pk_hash"], "lineage_columns": list(lineage),
        "op_semantics": "cdc_ops" if src.get("capture_mode") == "cdc" else "insert_only",
    }
    if src.get("brd_requirement_id"):
        doc["brd_requirement_id"] = src["brd_requirement_id"]
    return doc


def readme(p: Product, engine: str, actions: list[Action], files: list[str], digest: str) -> str:
    man = p.manifest
    count = lambda kind: sum(1 for a in actions if a.kind == kind)  # noqa: E731
    has_lookml = any(f.startswith("semantic_layer/lookml/") for f in files)
    prov = "prototype" if p.is_prototype and not man.get("satisfies") else f"{man.get('satisfies')}, {man.get('tdd_id')}"
    lines = [
        f"# {p.id} — generated build", "",
        f"Generated by `dpf generate` from `{p.rel_dir}/product.yaml` ({prov}). "
        "Do not edit: change the manifest, the authored SQL bodies or the generators, then regenerate. "
        "`MANIFEST.json` lists every file with its hash and the build digest that test evidence is bound to.", "",
        "| Path | What it is |", "|---|---|",
    ]
    if engine != "lookml":
        eng_dir = "dataform/" if engine == "dataform" else "dbt/"
        lines.append(
            f"| `{eng_dir}` | {engine} project: {count('declaration')} raw declarations, "
            f"{sum(1 for a in actions if a.kind not in ('declaration', 'assertion'))} models and helper views, "
            f"{count('assertion')} assertions |"
        )
    if has_lookml:
        lines.append(
            "| `semantic_layer/lookml/` | Governed LookML views, symmetric-aggregate keys, Explores and LookML dashboards |"
        )
    lines += [
        "| `terraform/` | Datasets, access, policy tags and masking, sharing, orchestration, checks, alerts, "
        "Knowledge Catalog quality scans, control tables |",
    ]
    if engine != "lookml":
        lines.append("| `semantic/`, `staging/`, `raw/` | One contract document per relation |")
    lines += [
        "| `test-spec.json` | Every check the product must pass (test-spec.v1) |",
        "| `data-product.json`, `catalog-registration.json` | Product descriptor and Knowledge Catalog registration |",
        "| `observability-policy.json`, `quality-policy.json` | Runtime service levels and quality rules |",
        "| `dag.json`, `dag.md` | The composed pipeline: skills per stage and typed edges |", "",
        "## Deploy", "",
        "1. `terraform apply` the `terraform/` module from a wrapper that configures the `google` and `google-beta` "
        "providers (see `examples/<product>/terraform`). Apply it before the first extract: it creates the control tables.",
    ]
    if engine == "dataform":
        lines.append("2. Push `dataform/` to the Dataform repository named in `dataform_repository` (governed products "
                     "disable hourly auto-release by default per ADR-017 so only reviewed G3 builds release; one "
                     "workflow configuration per schedule runs the actions tagged with that schedule).")
    elif engine == "lookml":
        lines.append("2. Push `semantic_layer/lookml/` to the Looker Git repository configured for this project "
                     "(ADR-018; override `GCP_PROJECT` and `DATASET_*` constants per environment as needed).")
    else:
        lines.append("2. Run the schedules in `dbt/orchestration.md` with `dbt build` (policy tag vars from "
                     "`terraform output policy_tags`).")
    lines += ["3. Load the fixture, build, then `dpf test run --live` to record evidence against this build digest.", "",
              f"Build digest: `{digest}`", ""]
    return "\n".join(lines)

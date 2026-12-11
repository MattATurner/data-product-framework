"""Register and verify Knowledge Catalog Data Domains, Data Products, Assets, and Glossary links.

Declarative Knowledge Catalog Data Products (`google_dataplex_data_product`), Data Assets
(`google_dataplex_data_product_data_asset`), Glossaries (`google_dataplex_glossary*`), and
Data Quality Scans (`google_dataplex_datascan`) live in `terraform/catalog.tf` and `quality.tf`.

This module bridges the remaining live Knowledge Catalog operations via `dataplex.googleapis.com/v1`:
1. Verifying an existing enterprise Knowledge Catalog Data Domain (creating one only when
   `create_if_missing: true` or `--create-domain` is explicitly passed) and binding the
   Data Product into that Data Domain.
2. Upserting column-level Business Glossary `definition` EntryLinks (`Schema.<column>`).
3. Enforcing the Gate G4 publication guardrail: refusing `--publish` (`status: published`)
   until all G4 automated checks and human attestations pass for the current build digest.
"""

from __future__ import annotations

import io
import json
import os
import re
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from dpf.core import Product, Report, Workspace, retarget_env
from dpf.generate import build
from dpf.generate.render import kebab_id

DATAPLEX_API = "https://dataplex.googleapis.com/v1"


def _access_token(impersonate_sa: str | None = None) -> str:
    cmd = ["gcloud", "auth", "print-access-token"]
    if impersonate_sa:
        cmd.append(f"--impersonate-service-account={impersonate_sa}")
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    if proc.returncode != 0 or not proc.stdout.strip():
        raise RuntimeError(
            "Unable to obtain Google Cloud access token via `gcloud auth print-access-token`: "
            + (proc.stderr or proc.stdout).strip()[:240]
        )
    return proc.stdout.strip()


def _http_json(
    method: str,
    url: str,
    *,
    token: str,
    quota_project: str,
    payload: dict[str, Any] | None = None,
) -> tuple[int, dict[str, Any]]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {
        "Authorization": f"Bearer {token}",
        "x-goog-user-project": quota_project,
        "Accept": "application/json",
    }
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, json.loads(raw) if raw.strip() else {}
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            body = json.loads(raw) if raw.strip() else {"error": raw}
        except json.JSONDecodeError:
            body = {"error": raw}
        return exc.code, body


def _poll_lro(op_name: str, *, token: str, quota_project: str, timeout_s: int = 120) -> dict[str, Any]:
    url = f"{DATAPLEX_API}/{op_name.lstrip('/')}"
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        status, body = _http_json("GET", url, token=token, quota_project=quota_project)
        if status >= 400:
            raise RuntimeError(f"Operation polling failed ({status}): {body}")
        if body.get("done"):
            if body.get("error"):
                raise RuntimeError(f"Operation failed: {body['error']}")
            return body
        time.sleep(2)
    raise RuntimeError(f"Timed out waiting for Knowledge Catalog operation {op_name}")


def _resolve_product(
    ws: Workspace,
    product_id: str,
    *,
    env: str | None = None,
) -> Product:
    p = ws.product(product_id)
    if env:
        p = retarget_env(p, env)
    return p


def plan_catalog_registration(
    p: Product,
    *,
    project_id: str | None = None,
    location: str | None = None,
    create_domain: bool = False,
    publish: bool = False,
) -> tuple[dict[str, Any], list[str]]:
    """Build a deterministic Knowledge Catalog registration plan from the compiled build."""
    problems: list[str] = []
    b = build(p, env=p.active_env)
    if not b.ok:
        return {}, [f"build failed: {m}" for m in b.problems]

    reg = json.loads(b.files["catalog-registration.json"])
    required_aspects = ("owner", "domain", "classification", "service_levels", "grain", "refresh_cadence", "status")
    missing_aspects = [k for k in required_aspects if not (reg.get("aspects") or {}).get(k)]
    if missing_aspects:
        problems.append(f"missing required catalog aspect(s): {', '.join(missing_aspects)}")

    if publish:
        from dpf.brd import check_brd
        from dpf.design import check_design
        from dpf.testing import check_evidence

        if p.is_prototype:
            problems.append(
                f"cannot publish prototype product '{p.id}'; promote it with `dpf proto promote {p.id}` first"
            )
        g0_report = Report(quiet=True, stream=io.StringIO())
        check_brd(p, g0_report)
        if g0_report.failures:
            problems.append(
                f"cannot publish product '{p.id}' as status=published before Gate G0 passes "
                f"({g0_report.failures} G0 failure(s))"
            )
        g1_report = Report(quiet=True, stream=io.StringIO())
        check_design(p, g1_report)
        if g1_report.failures:
            problems.append(
                f"cannot publish product '{p.id}' as status=published before Gate G1 passes "
                f"({g1_report.failures} G1 failure(s))"
            )
        ev_report = Report(quiet=True, stream=io.StringIO())
        check_evidence(p, ev_report, b=b, environment=p.active_env)
        if ev_report.failures:
            problems.append(
                f"cannot publish product '{p.id}' as status=published before Gate G4 passes "
                f"({ev_report.failures} G4 failure(s))"
            )

    dep = p.manifest.get("deployment") or {}
    project = project_id or os.environ.get("DPF_GCP_PROJECT") or dep.get("gcp_project")
    region = location or dep.get("region")
    dom = dict(reg.get("data_domain") or {})
    kc_dom = str(dom.get("knowledge_catalog_domain_id") or dom.get("id") or "default")
    if not kc_dom.startswith("projects/"):
        dom["resource_name"] = f"projects/{project}/locations/{region}/dataDomains/{kc_dom}"
    dp = dict(reg.get("data_product") or {})
    if dp.get("data_product_id"):
        dp["resource_name"] = f"projects/{project}/locations/{region}/dataProducts/{dp['data_product_id']}"
    glos = reg.get("glossary") or {}

    column_links: list[dict[str, Any]] = []
    ds_map = dep.get("datasets") or {}
    for term in glos.get("terms") or []:
        for col_ref in term.get("columns") or []:
            if "." not in col_ref:
                continue
            model_name, col_name = col_ref.split(".", 1)
            node = b.graph.get(model_name) if b.graph else None
            if node is None:
                continue
            ds_key = node.model.get("dataset") or node.layer
            ds_name = ds_map.get(ds_key) or ds_key
            link_id = kebab_id("def", model_name, col_name, term["term_id"])[:63]
            column_links.append({
                "entry_link_id": link_id,
                "model": model_name,
                "column": col_name,
                "term_id": term["term_id"],
                "source_entry": (
                    f"projects/{project}/locations/{region}/entryGroups/@bigquery/entries/"
                    f"bigquery.googleapis.com/projects/{project}/datasets/{ds_name}/tables/{model_name}"
                ),
                "target_term": (
                    f"projects/{project}/locations/{region}/entryGroups/@dataplex/entries/"
                    f"projects/{project}/locations/{region}/glossaries/{glos.get('glossary_id')}/terms/{term['term_id']}"
                ),
                "path": f"Schema.{col_name}",
            })

    plan = {
        "product_id": p.id,
        "build_digest": b.digest,
        "project": project,
        "location": region,
        "target_status": "published" if publish else (reg.get("aspects") or {}).get("status", "draft"),
        "data_domain": {
            **dom,
            "create_if_missing": bool(create_domain or dom.get("create_if_missing", False)),
        },
        "data_product": dp,
        "data_assets": reg.get("data_assets") or [],
        "access_groups": reg.get("access_groups") or [],
        "glossary_column_links": column_links,
        "quality_scan_ref": reg.get("quality_scan_ref"),
    }
    return plan, problems


def _project_number(proj: str, token: str, hint: str | None = None) -> str | None:
    """Resolve the numeric GCP project number required by Knowledge Catalog bindings & glossary entry IDs."""
    if hint:
        m = re.search(r"projects/(\d+)/", hint)
        if m:
            return m.group(1)
    st, body = _http_json(
        "GET",
        f"https://cloudresourcemanager.googleapis.com/v3/projects/{urllib.parse.quote(proj)}",
        token=token,
        quota_project=proj,
    )
    if st == 200:
        m = re.search(r"projects/(\d+)$", str(body.get("name") or ""))
        if m:
            return m.group(1)
    res = subprocess.run(
        ["gcloud", "projects", "describe", proj, "--format=value(projectNumber)"],
        capture_output=True,
        text=True,
        check=False,
    )
    val = res.stdout.strip()
    return val if val.isdigit() else None


def _is_domain_missing(status: int, body: dict[str, Any], dom_res: str, token: str, proj: str) -> bool:
    """Detect missing Knowledge Catalog Data Domains (handles 404 and IAM anti-enumeration 403)."""
    if status == 404:
        return True
    if status == 403 and "may not exist" in json.dumps(body).lower():
        parent = dom_res.rsplit("/dataDomains/", 1)[0]
        st_l, body_l = _http_json("GET", f"{DATAPLEX_API}/{parent}/dataDomains", token=token, quota_project=proj)
        if st_l == 200:
            names = {d.get("name") for d in (body_l.get("dataDomains") or [])}
            return dom_res not in names
    return False


def register_catalog(
    ws: Workspace,
    product_id: str,
    *,
    env: str | None = None,
    project_id: str | None = None,
    location: str | None = None,
    impersonate_sa: str | None = None,
    create_domain: bool = False,
    publish: bool = False,
    dry_run: bool = False,
    report: Report,
) -> dict[str, Any]:
    """Bind the Data Product into its Knowledge Catalog Data Domain and link glossary terms."""
    p = _resolve_product(ws, product_id, env=env)
    plan, problems = plan_catalog_registration(
        p, project_id=project_id, location=location, create_domain=create_domain, publish=publish
    )
    for prob in problems:
        report.fail(prob)
    if problems:
        return plan

    dom = plan["data_domain"]
    dp = plan["data_product"]
    proj = plan["project"]
    loc = plan["location"]
    dom_res = dom["resource_name"]
    dom_id = dom["knowledge_catalog_domain_id"]

    report.ok(
        f"Data Domain target: {dom_res} "
        f"({'create if missing' if dom['create_if_missing'] else 'bind to existing enterprise domain'})"
    )
    report.ok(
        f"Data Product: {dp['resource_name']} ({len(plan['data_assets'])} Data Asset(s), "
        f"{len(plan['access_groups'])} AccessGroup(s), {len(plan['glossary_column_links'])} column glossary link(s))"
    )
    if dry_run:
        if publish:
            report.ok(
                f"dry-run publish plan: would patch {dp['resource_name']} labels.dpf_status=published "
                f"(build_digest={plan['build_digest'][:19]}…)"
            )
        report.info("dry-run: no live Knowledge Catalog API calls were executed")
        return plan

    sa = impersonate_sa or os.environ.get("DPF_IMPERSONATE_SA")
    token = _access_token(sa)

    # 1. Verify existing Knowledge Catalog Data Domain (or create only if explicitly allowed).
    st, body = _http_json("GET", f"{DATAPLEX_API}/{dom_res}", token=token, quota_project=proj)
    dom_obj: dict[str, Any] = body if st == 200 else {}
    if _is_domain_missing(st, body, dom_res, token, proj):
        if not dom["create_if_missing"]:
            report.fail(
                f"Knowledge Catalog Data Domain '{dom_res}' does not exist; create it in your enterprise "
                "Knowledge Catalog or pass --create-domain (or set create_if_missing: true in registry/domains.yaml)"
            )
            return plan
        parent = dom_res.rsplit("/dataDomains/", 1)[0]
        create_url = f"{DATAPLEX_API}/{parent}/dataDomains?dataDomainId={urllib.parse.quote(dom_id)}"
        contact: dict[str, str] = {
            "contactName": str(dom.get("owner") or dom_id),
            "contactRole": "owner",
        }
        owner_email = next((e for e in (dp.get("owner_emails") or []) if "@" in str(e)), "")
        if owner_email:
            contact["contactId"] = str(owner_email)
        st_c, body_c = _http_json(
            "POST",
            create_url,
            token=token,
            quota_project=proj,
            payload={
                "displayName": dom.get("display_name") or dom_id,
                "description": f"Business Data Domain '{dom_id}' (owner: {dom.get('owner') or 'unassigned'}).",
                "contacts": {"identities": [contact]},
            },
        )
        if st_c >= 400:
            report.fail(f"failed to create Knowledge Catalog Data Domain ({st_c}): {body_c}")
            return plan
        if body_c.get("name") and "/operations/" in str(body_c.get("name")):
            _poll_lro(body_c["name"], token=token, quota_project=proj)
        _, dom_obj = _http_json("GET", f"{DATAPLEX_API}/{dom_res}", token=token, quota_project=proj)
        report.ok(f"created Knowledge Catalog Data Domain {dom_res}")
    elif st >= 400:
        report.fail(f"unable to inspect Knowledge Catalog Data Domain '{dom_res}' ({st}): {body}")
        return plan
    else:
        report.ok(f"verified existing Knowledge Catalog Data Domain {dom_res}")

    # 2. Verify Data Product exists (provisioned by terraform/catalog.tf) and bind into Data Domain.
    dp_res = dp["resource_name"]
    st_dp, body_dp = _http_json("GET", f"{DATAPLEX_API}/{dp_res}", token=token, quota_project=proj)
    if st_dp >= 400:
        report.fail(
            f"Knowledge Catalog Data Product '{dp_res}' not found ({st_dp}); "
            "apply terraform/ with product_owner_email set first"
        )
        return plan
    report.ok(f"verified live Knowledge Catalog Data Product {dp_res}")

    # Authorize the Data Domain's built-in resource principal on the Data Product before creating the binding.
    dom_principal = (dom_obj.get("policyMember") or {}).get("iamPolicyNamePrincipal")
    iam_updated = False
    if dom_principal:
        st_iam, policy = _http_json(
            "GET", f"{DATAPLEX_API}/{dp_res}:getIamPolicy", token=token, quota_project=proj
        )
        if st_iam == 200:
            bindings = list(policy.get("bindings") or [])
            role_name = "roles/dataplex.dataProductsAdmin"
            existing = next((b for b in bindings if b.get("role") == role_name), None)
            if existing is None:
                bindings.append({"role": role_name, "members": [dom_principal]})
                iam_updated = True
            elif dom_principal not in (existing.get("members") or []):
                existing["members"] = list(existing.get("members") or []) + [dom_principal]
                iam_updated = True
            if iam_updated:
                policy["bindings"] = bindings
                _http_json(
                    "POST",
                    f"{DATAPLEX_API}/{dp_res}:setIamPolicy",
                    token=token,
                    quota_project=proj,
                    payload={"policy": policy},
                )

    # Knowledge Catalog DataDomainBinding & @dataplex glossary EntryLinks require the numeric project number.
    proj_num = _project_number(proj, token, hint=str(dom_principal or ""))
    canonical_dp = str(body_dp.get("name") or dp_res)
    if proj_num and f"projects/{proj}/" in canonical_dp:
        canonical_dp = canonical_dp.replace(f"projects/{proj}/", f"projects/{proj_num}/", 1)

    bind_id = kebab_id("dp", p.id)[:63]
    bind_url = f"{DATAPLEX_API}/{dom_res}/bindings?dataDomainBindingId={urllib.parse.quote(bind_id)}"
    max_attempts = 5 if iam_updated else 1
    st_b, body_b = 0, {}
    for attempt in range(max_attempts):
        st_b, body_b = _http_json(
            "POST",
            bind_url,
            token=token,
            quota_project=proj,
            payload={"resource": f"//dataplex.googleapis.com/{canonical_dp}"},
        )
        if st_b == 403 and iam_updated and attempt < max_attempts - 1:
            time.sleep(10)
            continue
        break
    if st_b in (200, 201):
        if body_b.get("name") and "/operations/" in str(body_b.get("name")):
            _poll_lro(body_b["name"], token=token, quota_project=proj)
        report.ok(f"bound Data Product '{dp['data_product_id']}' into Data Domain '{dom_id}'")
    elif st_b == 409:
        report.ok(f"Data Product '{dp['data_product_id']}' is already bound to Data Domain '{dom_id}'")
    else:
        report.warn(f"Data Domain binding returned {st_b} (may require Console/IAM domain binding role): {body_b}")

    # 3. Upsert column-level Business Glossary definition EntryLinks.
    linked = 0
    for link in plan["glossary_column_links"]:
        link_url = (
            f"{DATAPLEX_API}/projects/{proj}/locations/{loc}/entryGroups/@bigquery/entryLinks"
            f"?entryLinkId={urllib.parse.quote(link['entry_link_id'])}"
        )
        src_entry = link["source_entry"]
        tgt_term = link["target_term"]
        if proj_num:
            # Outer entry parent and @dataplex glossary entry ID require numeric project number.
            if src_entry.startswith(f"projects/{proj}/"):
                src_entry = f"projects/{proj_num}/" + src_entry[len(f"projects/{proj}/"):]
            tgt_term = tgt_term.replace(f"projects/{proj}/", f"projects/{proj_num}/")
        payload = {
            "entryLinkType": "projects/dataplex-types/locations/global/entryLinkTypes/definition",
            "entryReferences": [
                {"name": src_entry, "path": link["path"], "type": "SOURCE"},
                {"name": tgt_term, "type": "TARGET"},
            ],
        }
        st_l, body_l = _http_json("POST", link_url, token=token, quota_project=proj, payload=payload)
        if st_l in (200, 201, 409):
            linked += 1
        else:
            report.warn(f"glossary link {link['model']}.{link['column']} -> {link['term_id']} returned {st_l}: {body_l}")
    if plan["glossary_column_links"]:
        report.ok(f"verified/created {linked}/{len(plan['glossary_column_links'])} column glossary definition link(s)")

    # 4. If --publish was requested (and G0/G1/G4 all passed), mark the live Data Product published.
    if publish and plan["target_status"] == "published":
        existing_labels = dict(body_dp.get("labels") or {})
        existing_labels["dpf_status"] = "published"
        digest_short = plan["build_digest"].replace("sha256:", "")[:12]
        if digest_short:
            existing_labels["dpf_build_digest"] = digest_short
        patch_url = f"{DATAPLEX_API}/{dp_res}?updateMask=labels"
        st_p, body_p = _http_json(
            "PATCH",
            patch_url,
            token=token,
            quota_project=proj,
            payload={"labels": existing_labels},
        )
        if st_p >= 400:
            report.fail(f"failed to mark Data Product '{dp_res}' published ({st_p}): {body_p}")
            return plan
        if body_p.get("name") and "/operations/" in str(body_p.get("name")):
            _poll_lro(body_p["name"], token=token, quota_project=proj)
        report.ok(f"published Knowledge Catalog Data Product {dp_res} (dpf_status=published, build={digest_short})")
    return plan


def verify_catalog(
    ws: Workspace,
    product_id: str,
    *,
    env: str | None = None,
    project_id: str | None = None,
    location: str | None = None,
    impersonate_sa: str | None = None,
    dry_run: bool = False,
    report: Report,
) -> dict[str, Any]:
    """Verify the Knowledge Catalog Data Domain, Data Product, and Data Assets exist live."""
    p = _resolve_product(ws, product_id, env=env)
    plan, problems = plan_catalog_registration(p, project_id=project_id, location=location)
    for prob in problems:
        report.fail(prob)
    if problems:
        return plan
    if dry_run:
        report.ok(
            f"dry-run verify plan: Data Domain {plan['data_domain']['resource_name']}, "
            f"Data Product {plan['data_product']['resource_name']}, "
            f"{len(plan['data_assets'])} Data Asset(s)"
        )
        return plan

    sa = impersonate_sa or os.environ.get("DPF_IMPERSONATE_SA")
    token = _access_token(sa)
    proj = plan["project"]

    st_dom, _ = _http_json("GET", f"{DATAPLEX_API}/{plan['data_domain']['resource_name']}", token=token, quota_project=proj)
    report.check(
        st_dom == 200,
        f"Knowledge Catalog Data Domain exists: {plan['data_domain']['resource_name']}",
        f"Knowledge Catalog Data Domain missing ({st_dom}): {plan['data_domain']['resource_name']}",
    )
    dp_res = plan["data_product"]["resource_name"]
    st_dp, _ = _http_json("GET", f"{DATAPLEX_API}/{dp_res}", token=token, quota_project=proj)
    report.check(
        st_dp == 200,
        f"Knowledge Catalog Data Product exists: {dp_res}",
        f"Knowledge Catalog Data Product missing ({st_dp}): {dp_res}",
    )
    bind_id = kebab_id("dp", p.id)[:63]
    bind_res = f"{plan['data_domain']['resource_name']}/bindings/{bind_id}"
    st_bind, _ = _http_json("GET", f"{DATAPLEX_API}/{bind_res}", token=token, quota_project=proj)
    report.check(
        st_bind == 200,
        f"Data Product bound to Data Domain: {bind_res}",
        f"Data Product binding missing ({st_bind}): {bind_res}",
    )
    for asset in plan["data_assets"]:
        ares = f"{dp_res}/dataAssets/{asset['data_asset_id']}"
        st_a, _ = _http_json("GET", f"{DATAPLEX_API}/{ares}", token=token, quota_project=proj)
        report.check(
            st_a == 200,
            f"Data Asset attached: {asset['data_asset_id']} ({asset['model']})",
            f"Data Asset missing ({st_a}): {ares}",
        )
    return plan

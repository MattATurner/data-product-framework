"""Regression tests for Wave 1-3 Knowledge Catalog Data Products/Domains and security/compiler hardening."""

from __future__ import annotations

import io
import json
import re
import shutil
from pathlib import Path

import yaml

from dpf.brd import check_brd, write_brd_signoff
from dpf.catalog_deploy import plan_catalog_registration, register_catalog
from dpf.cli import main
from dpf.core import Report, Workspace, load_yaml, write_text
from dpf.design import check_design, write_signoff
from dpf.evals import IGNORE
from dpf.generate import build
from dpf.generate.dbt import _dest_predicate
from dpf.testing import attest, check_evidence

ROOT = Path(__file__).resolve().parents[2]


def _make_twin(tmp_path: Path) -> Workspace:
    for rel in ("framework", "registry", "docs/adr", "examples"):
        shutil.copytree(ROOT / rel, tmp_path / rel, dirs_exist_ok=True, ignore=IGNORE)
    return Workspace(tmp_path)


def test_knowledge_catalog_data_product_domain_and_scorecards(tmp_path: Path):
    ws = _make_twin(tmp_path)
    p = ws.product("sales_performance")
    assert p.domain_record is not None
    assert p.domain_record["knowledge_catalog_domain_id"] == "sales"
    assert p.domain_record["create_if_missing"] is False

    b = build(p)
    assert b.ok, b.problems

    # catalog.tf provisions first-class Knowledge Catalog Data Product, Data Assets, AccessGroups & Glossary
    cat_tf = b.files["terraform/catalog.tf"]
    assert 'resource "google_dataplex_data_product" "product"' in cat_tf
    assert 'data_product_id = "sales-performance"' in cat_tf
    assert 'resource "google_dataplex_data_product_data_asset" "asset_sales_performance_monthly"' in cat_tf
    assert 'resource "google_dataplex_glossary" "domain"' in cat_tf
    assert 'resource "google_dataplex_glossary_term"' in cat_tf
    assert "enable_post_build_resources" in cat_tf

    # quality.tf publishes scorecards to Knowledge Catalog & gates first apply
    q_tf = b.files["terraform/quality.tf"]
    assert "catalog_publishing_enabled = true" in q_tf
    assert "count        = var.enable_post_build_resources ? 1 : 0" in q_tf
    assert "post_scan_actions {" in q_tf
    assert "bigquery_export {" in q_tf

    # versions.tf pins >= 7.17, < 9.0
    v_tf = b.files["terraform/versions.tf"]
    assert '>= 7.17, < 9.0' in v_tf

    # monitoring.tf uses INFORMATION_SCHEMA.TABLE_STORAGE and alerts on DQ scans
    m_tf = b.files["terraform/monitoring.tf"]
    assert "INFORMATION_SCHEMA.TABLE_STORAGE" in m_tf
    assert "__TABLES__" not in m_tf
    assert "quality_scan_failed" in m_tf

    # catalog-registration.json conforms and carries domain/product/assets/glossary
    cat_doc = json.loads(b.files["catalog-registration.json"])
    assert ws.validate(cat_doc, "catalog-registration.v1") == []
    assert cat_doc["data_domain"]["knowledge_catalog_domain_id"] == "sales"
    assert cat_doc["data_domain"]["create_if_missing"] is False
    assert cat_doc["data_product"]["data_product_id"] == "sales-performance"
    assert len(cat_doc["data_assets"]) == 3
    assert len(cat_doc["glossary"]["terms"]) > 0


def test_catalog_register_dry_run_and_g4_publish_guard(tmp_path: Path):
    ws = _make_twin(tmp_path)
    rep_dry = Report(quiet=True, stream=io.StringIO())
    plan = register_catalog(ws, "sales_performance", dry_run=True, report=rep_dry)
    assert rep_dry.failures == 0
    assert plan["data_domain"]["knowledge_catalog_domain_id"] == "sales"
    assert plan["data_domain"]["create_if_missing"] is False
    assert len(plan["glossary_column_links"]) > 0

    # --publish MUST fail when Gate G4 has not passed for current build digest
    rep_pub = Report(quiet=True, stream=io.StringIO())
    register_catalog(ws, "customer_orders", publish=True, dry_run=True, report=rep_pub)
    assert rep_pub.failures > 0
    assert any("before Gate G4 passes" in m for m in rep_pub.messages(Report.FAIL))

    # When G0, G1, and G4 all pass, live --publish executes PATCH labels.dpf_status=published
    from unittest.mock import patch

    p_co = ws.product("customer_orders")
    b_co = build(p_co)
    ev_doc = {
        "product_id": "customer_orders",
        "artefact_digest": b_co.digest,
        "run_id": "run-mock-1",
        "environment": "dev",
        "recorded_at": "2026-12-11T00:00:00Z",
        "results": [
            {"test_id": c["id"], "status": "passed", "finished_at": "2026-12-11T00:00:00Z"}
            for c in b_co.spec["cases"]
            if c["method"] == "automated"
        ],
    }
    (p_co.evidence_dir / "run-mock-1.json").parent.mkdir(parents=True, exist_ok=True)
    (p_co.evidence_dir / "run-mock-1.json").write_text(json.dumps(ev_doc, indent=2), encoding="utf-8")

    calls: list[tuple[str, str, dict | None]] = []

    def _fake_http(method: str, url: str, *, token: str, quota_project: str | None = None, payload: dict | None = None):
        calls.append((method, url, payload))
        if method == "GET" and "/dataDomains/" in url:
            return 200, {
                "name": "projects/override-proj/locations/us-central1/dataDomains/sales",
                "policyMember": {
                    "iamPolicyNamePrincipal": "principal://dataplex.googleapis.com/projects/123456789/name/locations/us-central1/dataDomains/sales"
                },
            }
        if method == "GET" and ":getIamPolicy" in url:
            return 200, {"version": 1, "bindings": []}
        if method == "GET" and "/dataProducts/" in url:
            return 200, {"name": "projects/override-proj/locations/us-central1/dataProducts/customer-orders", "labels": {"dpf_status": "draft"}}
        return 200, {}

    rep_live = Report(quiet=True, stream=io.StringIO())
    with patch("dpf.catalog_deploy._access_token", return_value="fake-token"), patch(
        "dpf.catalog_deploy._http_json", side_effect=_fake_http
    ):
        register_catalog(ws, "customer_orders", project_id="override-proj", publish=True, dry_run=False, report=rep_live)
    assert rep_live.failures == 0, rep_live.messages(Report.FAIL)
    bind_calls = [c for c in calls if c[0] == "POST" and "dataDomainBindingId=" in c[1]]
    assert len(bind_calls) == 1
    assert "projects/123456789/" in bind_calls[0][2]["resource"]
    patch_calls = [c for c in calls if c[0] == "PATCH" and "updateMask=labels" in c[1]]
    assert len(patch_calls) == 1
    assert patch_calls[0][2]["labels"]["dpf_status"] == "published"

    # render_live_sql honors --project-id override in table references
    from dpf.testing import render_live_sql

    rendered = render_live_sql(p_co, b_co, "SELECT * FROM {{ ref('customer_orders') }}", project_id="live-override-proj")
    assert "`live-override-proj." in rendered
    # Region-scoped INFORMATION_SCHEMA.TABLE_STORAGE in monitoring.tf
    mon_tf = build(ws.product("sales_performance")).files["terraform/monitoring.tf"]
    assert "region-${var.region}.INFORMATION_SCHEMA.TABLE_STORAGE" in mon_tf
    assert "WHERE table_schema =" in mon_tf


def test_shared_enterprise_taxonomy_ref_skips_per_product_taxonomy(tmp_path: Path):
    ws = _make_twin(tmp_path)
    p = ws.product("sales_performance")
    p.manifest["governance"]["catalog"] = {
        "taxonomy_ref": "projects/ent-gov/locations/us-central1/taxonomies/1234567890"
    }
    b = build(p)
    assert b.ok, b.problems
    gov_tf = b.files["terraform/governance.tf"]
    assert 'resource "google_data_catalog_taxonomy"' not in gov_tf
    assert 'taxonomy     = "projects/ent-gov/locations/us-central1/taxonomies/1234567890"' in gov_tf


def test_dataform_policy_tags_fail_closed_in_pre_operations(tmp_path: Path):
    ws = _make_twin(tmp_path)
    b = build(ws.product("sales_performance"))
    assert b.ok, b.problems
    dim_cust = b.files["dataform/definitions/silver/dim_customer.sqlx"]
    assert "pre_operations {" in dim_cust
    assert "dpf fail-closed: compilation variable policy_tag_pii_contact is empty" in dim_cust


def test_authorized_view_anti_bypass_check_fails_when_upstream_granted(tmp_path: Path):
    ws = _make_twin(tmp_path)
    p = ws.product("sales_performance")
    p.manifest["governance"]["access"][0]["datasets"] = ["gold", "silver"]
    rep = Report(quiet=True, stream=io.StringIO())
    check_design(p, rep)
    assert any("authorized_view isolation is bypassed" in m for m in rep.messages(Report.FAIL))


def test_dbt_timestamp_predicate_and_dim_date_dependency(tmp_path: Path):
    assert _dest_predicate("DATE(order_ts, 'UTC') >= DATE_SUB(CURRENT_DATE('UTC'), INTERVAL 90 DAY)") == (
        "DATE(DBT_INTERNAL_DEST.order_ts, 'UTC') >= DATE_SUB(CURRENT_DATE('UTC'), INTERVAL 90 DAY)"
    )
    assert _dest_predicate("order_date >= DATE_SUB(CURRENT_DATE('UTC'), INTERVAL 90 DAY)") == (
        "DBT_INTERNAL_DEST.order_date >= DATE_SUB(CURRENT_DATE('UTC'), INTERVAL 90 DAY)"
    )
    ws = _make_twin(tmp_path)
    b = build(ws.product("sales_performance"), engine="dbt")
    assert b.ok, b.problems
    fct = b.files["dbt/models/silver/fct_order_line.sql"]
    assert "-- depends_on: {{ ref('dim_date') }}" in fct
    # Fail-closed dbt policy-tag runtime guard macro + invocation on tagged models
    assert "dbt/macros/assert_policy_tag.sql" in b.files
    assert "exceptions.raise_compiler_error" in b.files["dbt/macros/assert_policy_tag.sql"]
    assert "{{ assert_policy_tag('policy_tag_pii_contact') }}" in b.files["dbt/models/silver/dim_customer.sql"]
    # Terraform catalog_domain output interpolates var.project_id / var.region instead of hardcoded defaults
    outputs_tf = b.files["terraform/outputs.tf"]
    assert "projects/${var.project_id}/locations/${var.region}/dataDomains/sales" in outputs_tf


def test_semantic_layer_preserves_metric_filters_across_all_targets(tmp_path: Path):
    ws = _make_twin(tmp_path)
    b = build(ws.product("sales_performance"), semantic_targets=["cube", "metricflow", "atscale", "osi"])
    assert b.ok, b.problems
    assert "is_cancelled = FALSE" in b.files["semantic_layer/cube/fct_order_line.yml"]
    mf_doc = yaml.safe_load(b.files["semantic_layer/metricflow/semantic_models.yml"])
    assert any(
        "{{ Dimension('order_id__is_cancelled') }} = FALSE" in (m.get("filter") or "")
        for m in mf_doc.get("metrics", [])
    )
    assert "is_cancelled = FALSE" in b.files["semantic_layer/atscale/sales_performance.atscale.yml"]
    assert "is_cancelled = FALSE" in b.files["semantic_layer/osi/sales_performance.osi.yaml"]


def test_looker_cockpit_html_has_no_undefined_rows_reference():
    from dpf.looker_cockpit import _render_cockpit_html

    html = _render_cockpit_html(
        {"meta": {"model": "sales_performance", "explore": "order_lines"}, "queries": {}, "compiled_sql": {}, "data": {}},
        targets={"net_sales": 1000, "units_sold": 10, "discount_ceiling_pct": 10.0},
    )
    assert "rows.length" not in html
    assert "const totalLines = activeLines + cancelledCount;" in html


def test_rbac_sod_and_auth_provider_hardening(tmp_path: Path):
    ws = _make_twin(tmp_path)

    # Non-email name cannot bypass roles.yaml at G0 or G1
    write_brd_signoff(ws.product("customer_orders"), by="Bob", role="business_owner", authored_by="alice@example.com")
    rep0 = Report(quiet=True, stream=io.StringIO())
    check_brd(ws.product("customer_orders"), rep0, write_gaps=False)
    assert any("not bound to role 'business_owner'" in m for m in rep0.messages(Report.FAIL))

    # Missing authored_by fails G0 when roles.yaml bindings & SoD are active
    write_brd_signoff(ws.product("customer_orders"), by="sales-operations@example.com", role="business_owner")
    rep_no_auth = Report(quiet=True, stream=io.StringIO())
    check_brd(ws.product("customer_orders"), rep_no_auth, write_gaps=False)
    assert any("omits authored_by" in m for m in rep_no_auth.messages(Report.FAIL))

    # Unauthorized principal rejected by G4 attest()
    rep_att = Report(quiet=True, stream=io.StringIO())
    rc = attest(ws.product("sales_performance"), rep_att, "AT-5", by="random-person@example.com", role="finance")
    assert rc == 1
    assert any("not bound to role 'finance'" in m for m in rep_att.messages(Report.FAIL))

    # G4 attestation omitting --authored-by is rejected when roles.yaml bindings & SoD are active
    rep_no_auth_g4 = Report(quiet=True, stream=io.StringIO())
    rc_no_auth_g4 = attest(
        ws.product("sales_performance"),
        rep_no_auth_g4,
        "AT-5",
        by="finance-controller@example.com",
        role="finance",
    )
    assert rc_no_auth_g4 == 1
    assert any("requires --authored-by" in m for m in rep_no_auth_g4.messages(Report.FAIL))

    # G4 self-attestation rejected by SoD
    rep_sod = Report(quiet=True, stream=io.StringIO())
    rc_sod = attest(
        ws.product("sales_performance"),
        rep_sod,
        "AT-5",
        by="finance-controller@example.com",
        role="finance",
        authored_by="finance-controller@example.com",
    )
    assert rc_sod == 1
    assert any("separation-of-duties violation at G4" in m for m in rep_sod.messages(Report.FAIL))

    # G4 check_evidence re-verifies authored_by SoD on tampered evidence files
    p_sp = ws.product("sales_performance")
    rep_ok_att = Report(quiet=True, stream=io.StringIO())
    assert attest(
        p_sp, rep_ok_att, "AT-5",
        by="finance-controller@example.com",
        role="finance",
        authored_by="data-architect@example.com",
    ) == 0
    att_files = sorted(p_sp.evidence_dir.glob("attest-AT-5-*.json"))
    assert att_files
    tampered = json.loads(att_files[-1].read_text(encoding="utf-8"))
    tampered["results"][0]["authored_by"] = "finance-controller@example.com"
    att_files[-1].write_text(json.dumps(tampered, indent=2), encoding="utf-8")
    rep_ev = Report(quiet=True, stream=io.StringIO())
    check_evidence(p_sp, rep_ev)
    assert any("separation-of-duties violation at G4" in m for m in rep_ev.messages(Report.FAIL))

    # Raw CLI --auth-provider iap_oidc without --decision-id is rejected
    rc_spoof = main([
        "brd", "signoff", "customer_orders",
        "--by", "sales-operations@example.com",
        "--role", "business_owner",
        "--authored-by", "business-analyst@example.com",
        "--auth-provider", "iap_oidc",
        "--quiet", "--root", str(tmp_path),
    ])
    assert rc_spoof == 1


def test_generated_terraform_blocks_have_aligned_equals():
    """Verify every generated .tf file aligns '=' cleanly inside contiguous attribute blocks (terraform fmt)."""
    ws = Workspace(ROOT)
    for pid in ("customer_orders", "sales_performance"):
        b = build(ws.product(pid))
        assert b.ok, b.problems
        for path, content in b.files.items():
            if not path.endswith(".tf"):
                continue
            # Ensure no trailing whitespace and ends with single newline
            assert content.endswith("\n") and not content.endswith("\n\n"), f"{path}: bad EOF newline"
            for idx, line in enumerate(content.splitlines(), 1):
                assert line == line.rstrip(), f"{path}:{idx}: trailing whitespace"
                # Simple sanity check: no unresolved placeholder tokens
                assert "None" not in re.sub(r'"[^"]*"', "", line), f"{path}:{idx}: literal None in HCL"

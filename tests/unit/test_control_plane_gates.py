"""Unit tests for ADR-021: G0 brd-signoff.v1, brd_digest, roles.yaml, SoD, and provenance fields."""

from __future__ import annotations

import io
from pathlib import Path
import shutil
import yaml

from dpf.brd import check_brd, write_brd_signoff
from dpf.cli import main
from dpf.core import Report, Workspace, load_yaml, write_text
from dpf.design import check_design, write_signoff
from dpf.evals import IGNORE
from dpf.testing import attest

ROOT = Path(__file__).resolve().parents[2]


def _make_twin(tmp_path: Path) -> Workspace:
    for rel in ("framework", "registry", "docs/adr", "examples"):
        shutil.copytree(ROOT / rel, tmp_path / rel, dirs_exist_ok=True, ignore=IGNORE)
    return Workspace(tmp_path)


def test_brd_digest_stable_across_status_change_and_invalidates_on_edit(tmp_path: Path):
    ws = _make_twin(tmp_path)
    p = ws.product("sales_performance")
    original_digest = p.brd_digest()
    assert original_digest.startswith("sha256:")

    # Changing status alone must NOT change brd_digest
    brd_path = tmp_path / "examples/sales_performance/specs/brd/brd.yaml"
    doc = load_yaml(brd_path)
    doc["status"] = "draft"
    write_text(brd_path, yaml.safe_dump(doc, sort_keys=False))
    assert ws.product("sales_performance").brd_digest() == original_digest

    # Restoring status=approved passes G0 with stamped brd/signoff.yaml
    doc["status"] = "approved"
    write_text(brd_path, yaml.safe_dump(doc, sort_keys=False))
    rep_ok = Report(quiet=True, stream=io.StringIO())
    check_brd(ws.product("sales_performance"), rep_ok, write_gaps=False)
    assert rep_ok.failures == 0

    # Tampering with BRD content after sign-off immediately invalidates G0
    doc["residency"] = "Australia"
    write_text(brd_path, yaml.safe_dump(doc, sort_keys=False))
    rep_bad = Report(quiet=True, stream=io.StringIO())
    check_brd(ws.product("sales_performance"), rep_bad, write_gaps=False)
    assert rep_bad.failures > 0
    assert any("BRD signature is invalid" in m for m in rep_bad.messages(Report.FAIL))


def test_g0_separation_of_duties_and_role_binding_enforcement(tmp_path: Path):
    ws = _make_twin(tmp_path)
    p = ws.product("customer_orders")

    # 1. Self-approval violation (authored_by == signed_by) fails G0
    write_brd_signoff(
        p,
        by="sales-operations@example.com",
        role="business_owner",
        authored_by="sales-operations@example.com",
        decision_id="dec-sod-1",
        auth_provider="iap_oidc",
    )
    rep_sod = Report(quiet=True, stream=io.StringIO())
    check_brd(ws.product("customer_orders"), rep_sod, write_gaps=False)
    assert any("separation-of-duties violation at G0" in m for m in rep_sod.messages(Report.FAIL))

    # 2. Unauthorized email not bound in examples/registry/roles.yaml fails G0
    write_brd_signoff(
        ws.product("customer_orders"),
        by="unauthorized-person@example.com",
        role="business_owner",
        authored_by="analyst@example.com",
        decision_id="dec-rbac-1",
        auth_provider="iap_oidc",
    )
    rep_rbac = Report(quiet=True, stream=io.StringIO())
    check_brd(ws.product("customer_orders"), rep_rbac, write_gaps=False)
    assert any("not bound to role 'business_owner'" in m for m in rep_rbac.messages(Report.FAIL))

    # 3. Authorized delegate bound in examples/registry/roles.yaml passes G0
    write_brd_signoff(
        ws.product("customer_orders"),
        by="sales-ops-delegate@example.com",
        role="business_owner",
        authored_by="analyst@example.com",
        decision_id="dec-ok-1",
        auth_provider="iap_oidc",
        workflow_execution_id="exec-123",
        goldfish_digest="sha256:" + "a" * 64,
    )
    rep_ok = Report(quiet=True, stream=io.StringIO())
    check_brd(ws.product("customer_orders"), rep_ok, write_gaps=False)
    assert rep_ok.failures == 0


def test_g0_require_signed_brd_policy_enforces_presence(tmp_path: Path):
    ws = _make_twin(tmp_path)
    (tmp_path / "examples/customer_orders/specs/brd/signoff.yaml").unlink()

    # Enable strict G0 signed BRD requirement in platform-defaults.yaml
    defaults_path = tmp_path / "registry/platform-defaults.yaml"
    defaults = load_yaml(defaults_path)
    defaults["gates"]["g0_require_signed_brd"] = True
    write_text(defaults_path, yaml.safe_dump(defaults, sort_keys=False))

    rep = Report(quiet=True, stream=io.StringIO())
    check_brd(ws.product("customer_orders"), rep, write_gaps=False)
    assert any("not signed with a content digest" in m for m in rep.messages(Report.FAIL))


def test_g1_and_g4_provenance_and_sod_checks(tmp_path: Path):
    ws = _make_twin(tmp_path)

    # G1 SoD check when author signs own playback
    write_signoff(
        ws.product("customer_orders"),
        by="sales-operations@example.com",
        role="business_owner",
        authored_by="sales-operations@example.com",
        decision_id="dec-g1-sod",
        auth_provider="iap_oidc",
    )
    rep_g1 = Report(quiet=True, stream=io.StringIO())
    check_design(ws.product("customer_orders"), rep_g1)
    assert any("separation-of-duties violation at G1" in m for m in rep_g1.messages(Report.FAIL))

    # G1 passes with distinct author + authorized owner + full provenance
    rc = main([
        "signoff", "customer_orders",
        "--by", "sales-operations@example.com",
        "--role", "business_owner",
        "--authored-by", "data-architect@example.com",
        "--decision-id", "dec-g1-ok",
        "--auth-provider", "iap_oidc",
        "--workflow-execution-id", "exec-g1-1",
        "--goldfish-digest", "sha256:" + "b" * 64,
        "--quiet", "--root", str(tmp_path),
    ])
    assert rc == 0
    rep_g1_ok = Report(quiet=True, stream=io.StringIO())
    check_design(ws.product("customer_orders"), rep_g1_ok)
    assert rep_g1_ok.failures == 0

    # G4 attestation accepts provenance fields and validates against test-evidence.v1
    rep_att = Report(quiet=True, stream=io.StringIO())
    rc_att = attest(
        ws.product("sales_performance"),
        rep_att,
        test="AT-5",
        by="finance-controller@example.com",
        role="finance",
        note="Verified GL net sales tie-out",
        environment="prod",
        decision_id="dec-g4-at5",
        auth_provider="iap_oidc",
        workflow_execution_id="exec-g4-1",
        authored_by="data-architect@example.com",
    )
    assert rc_att == 0
    assert rep_att.failures == 0


def test_registry_roles_yaml_merges_overlay_without_mutating_build_digest(tmp_path: Path):
    ws = _make_twin(tmp_path)
    p = ws.product("sales_performance")
    assert "business_owner" in p.registry.roles
    assert "sales-operations@example.com" in p.registry.authorized_principals("sales_performance", "sales", "business_owner")

    digest_before = p.build_digest()
    roles_overlay = tmp_path / "examples/registry/roles.yaml"
    data = load_yaml(roles_overlay)
    data["bindings"][0]["delegates"].append("new-backup@example.com")
    write_text(roles_overlay, yaml.safe_dump(data, sort_keys=False))

    digest_after = ws.product("sales_performance").build_digest()
    assert digest_before == digest_after, "Rotating human approvers in roles.yaml must not churn build_digest"

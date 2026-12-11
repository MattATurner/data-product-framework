"""Unit and end-to-end tests for Conversational Analytics agent plane (ADR-020)."""

from __future__ import annotations

import io
import json
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest
import yaml

from dpf import agent_deploy
from dpf.cli import main as cli_main
from dpf.compose import compose
from dpf.core import Report, Workspace, default_agent_id, load_yaml, retarget_env
from dpf.design import check_design
from dpf.generate import build
from dpf.testing import run_static
from dpf.trace import artefact_links
from tests.unit.test_wave1_security_and_gates import ROOT, _make_twin


def _enable_agent(ws: Workspace, product_id: str = "customer_orders", **overrides) -> None:
    p = ws.product(product_id)
    man = load_yaml(p.path)
    cfg = {
        "enabled": True,
        "agent_id": f"{product_id.replace('_', '-')}-agent",
        "display_name": f"{product_id} Analyst",
        "location": "global",
        "python_interpreter": True,
        "sample_questions": [
            {
                "question": "What is the total net sales by customer?",
                "expected_tables": ["gold.customer_orders"],
                "brd_requirement_id": ["R-1"],
            }
        ],
        "brd_requirement_id": ["R-1"],
        "implements": "deploy-conversational-agent",
    }
    cfg.update(overrides)
    man["conversational_agent"] = cfg
    p.path.write_text(yaml.safe_dump(man, sort_keys=False), encoding="utf-8")


def test_generate_conversational_agent_glossary_iam_trace_and_static_check(tmp_path: Path) -> None:
    ws = _make_twin(tmp_path)
    _enable_agent(ws, "sales_performance")
    p = ws.product("sales_performance")

    rep = Report(quiet=True, stream=io.StringIO())
    ok, dag = compose(p, rep, write=False)
    assert ok, rep.messages(Report.FAIL)
    assert any(n["skill"] == "deploy-conversational-agent" for n in dag["nodes"])

    b1 = build(p)
    b2 = build(p)
    assert b1.ok, b1.problems
    assert b1.files == b2.files

    for path in (
        "agent/agent-spec.json",
        "agent/data-agent-api.json",
        "agent/system-instruction.md",
        "agent/eval-questions.json",
        "terraform/agent_iam.tf",
    ):
        assert path in b1.files

    # Glossary terms populated from p.registry.glossary_terms (not empty!)
    spec = json.loads(b1.files["agent/agent-spec.json"])
    assert len(spec["glossary_terms"]) > 0
    assert not ws.validate(spec, "conversational-agent.v1")
    assert not ws.validate(json.loads(b1.files["agent/eval-questions.json"]), "conversational-agent-eval.v1")

    api_payload = json.loads(b1.files["agent/data-agent-api.json"])
    ctx = api_payload["dataAnalyticsAgent"]["publishedContext"]
    refs = ctx["datasourceReferences"]["bq"]["tableReferences"]
    assert any(r["tableId"] == "sales_performance_monthly" for r in refs)
    assert ctx["options"]["analysis"]["python"]["enabled"] is True
    assert len(ctx["glossaryTerms"]) == len(spec["glossary_terms"])

    # governance.access list fallback emits Terraform var.<principal_var> bindings
    iam_tf = b1.files["terraform/agent_iam.tf"]
    assert "roles/geminidataanalytics.dataAgentUser" in iam_tf
    assert "roles/cloudaicompanion.user" in iam_tf
    assert "roles/bigquery.jobUser" in iam_tf
    assert "var." in iam_tf

    # Traceability links agent/* artefacts and static check passes
    links = artefact_links(b1)
    assert "agent/agent-spec.json" in links
    assert "R-1" in links["agent/agent-spec.json"]["requirements"]
    static = run_static(b1)
    assert static["conversational_agent:sales-performance-agent"] == []


def test_knowledge_catalog_grounding_false_excludes_glossary(tmp_path: Path) -> None:
    ws = _make_twin(tmp_path)
    _enable_agent(ws, "sales_performance", knowledge_catalog_grounding=False)
    b = build(ws.product("sales_performance"))
    assert b.ok, b.problems
    spec = json.loads(b.files["agent/agent-spec.json"])
    api = json.loads(b.files["agent/data-agent-api.json"])
    assert spec["glossary_terms"] == []
    assert "glossaryTerms" not in api["dataAnalyticsAgent"]["publishedContext"]


def test_terraform_dedupes_and_disambiguates_colliding_principals(tmp_path: Path) -> None:
    ws = _make_twin(tmp_path)
    _enable_agent(
        ws,
        "customer_orders",
        access={
            "users": ["a.b@example.com", "a_b@example.com"],
            "groups": ["team@example.com", "group:team@example.com"],
        },
    )
    b = build(ws.product("customer_orders"))
    assert b.ok, b.problems
    iam_tf = b.files["terraform/agent_iam.tf"]
    # Extract all Terraform resource addresses and verify zero duplicates
    import re
    addrs = re.findall(r'^resource\s+"google_project_iam_member"\s+"([^"]+)"', iam_tf, re.M)
    assert len(addrs) == len(set(addrs))
    assert "group:group:" not in iam_tf
    assert len(addrs) == 9  # 3 unique principals * 3 roles


def test_g1_catches_bad_ports_bad_sample_req_and_agf_residency(tmp_path: Path) -> None:
    ws = _make_twin(tmp_path)
    p = ws.product("customer_orders")
    man = load_yaml(p.path)
    man.setdefault("governance", {})["agf"] = {"enabled": True, "allowed_regions": ["australia-southeast1"]}
    man["conversational_agent"] = {
        "enabled": True,
        "location": "global",
        "ports": ["nonexistent_port"],
        "sample_questions": [{"question": "Q?", "brd_requirement_id": ["R-999"]}],
        "implements": "deploy-conversational-agent",
    }
    p.path.write_text(yaml.safe_dump(man, sort_keys=False), encoding="utf-8")

    rep = Report(quiet=True, stream=io.StringIO())
    check_design(ws.product("customer_orders"), rep)
    fails = rep.messages(Report.FAIL)
    assert any("nonexistent_port" in f for f in fails)
    assert any("R-999" in f for f in fails)
    assert any("AGF C10" in f and "conversational_agent.location" in f for f in fails)


def test_semantic_digest_and_retarget_env_namespace_agent(tmp_path: Path) -> None:
    ws = _make_twin(tmp_path)
    _enable_agent(ws, "customer_orders", system_instruction="Initial guidance.")
    p1 = ws.product("customer_orders")
    d1 = p1.semantic_digest()

    _enable_agent(ws, "customer_orders", system_instruction="Changed metric rules.")
    p2 = ws.product("customer_orders")
    d2 = p2.semantic_digest()
    assert d1 != d2

    # Shared-project env with dataset_prefix namespaces agent_id
    man = load_yaml(p2.path)
    man.setdefault("deployment", {})["environments"] = {
        "dev": {"gcp_project": man["deployment"]["gcp_project"], "dataset_prefix": "dev_"}
    }
    p2.path.write_text(yaml.safe_dump(man, sort_keys=False), encoding="utf-8")
    p_dev = retarget_env(ws.product("customer_orders"), "dev")
    assert p_dev.manifest["conversational_agent"]["agent_id"].startswith("dev-")
    assert default_agent_id("123_sales").startswith("a-")


def test_cli_agent_check_tools_and_deploy_dry_run_json(tmp_path: Path, capsys) -> None:
    ws = _make_twin(tmp_path)
    _enable_agent(ws, "customer_orders")

    with patch.object(
        agent_deploy,
        "check_data_cloud_tools",
        return_value={
            "python_sdk_installed": True,
            "gemini_cli": None,
            "gemini_extension_installed": False,
            "agy_cli": None,
            "agy_extension_installed": False,
            "installed_now": [],
            "warnings": [],
            "ok": True,
        },
    ):
        rc = cli_main(["agent", "check-tools", "--json", "--root", str(tmp_path)])
    assert rc == 0
    # Must parse as a SINGLE valid JSON object (no duplicate report.finish())
    payload = json.loads(capsys.readouterr().out)
    assert payload["failures"] == 0

    rc_dry = cli_main(["agent", "deploy", "customer_orders", "--dry-run", "--json", "--root", str(tmp_path)])
    assert rc_dry == 0
    dry_payload = json.loads(capsys.readouterr().out)
    assert dry_payload["failures"] == 0

    # Missing product argument must exit cleanly with code 2 / SystemExit error
    rc_missing = cli_main(["agent", "deploy", "--root", str(tmp_path)])
    assert rc_missing != 0


def test_check_data_cloud_tools_auto_installs_non_interactively() -> None:
    calls: list[list[str]] = []

    def fake_run(cmd: list[str], *, timeout: int = 180):
        calls.append(cmd)
        if cmd[1:3] == ["extensions", "list"]:
            return True, "no extensions"
        return True, "ok"

    sdk_checks = iter([False, True])

    with (
        patch.object(agent_deploy, "_has_python_sdk", side_effect=lambda: next(sdk_checks)),
        patch.object(agent_deploy.shutil, "which", side_effect=lambda name: f"/usr/bin/{name}" if name == "gemini" else None),
        patch.object(agent_deploy, "_run_cmd", side_effect=fake_run),
    ):
        status = agent_deploy.check_data_cloud_tools(install=True)

    assert status["ok"] is True
    assert "google-cloud-geminidataanalytics" in status["installed_now"]
    assert "bigquery-conversational-analytics" in status["installed_now"]
    assert any("--consent" in c and agent_deploy.DATA_AGENT_KIT_GEMINI_EXT in c for c in calls)


def test_deploy_lro_patch_error_handling_and_verify_drift(tmp_path: Path) -> None:
    ws = _make_twin(tmp_path)
    _enable_agent(ws, "customer_orders")

    # 1. Non-404 GET (403) must FAIL rather than blindly POST
    with (
        patch.object(agent_deploy, "check_data_cloud_tools", return_value={"ok": True, "installed_now": [], "warnings": []}),
        patch.object(agent_deploy, "_gcloud_access_token", return_value="tok"),
        patch.object(agent_deploy, "_api_request", return_value=(403, {"error": {"message": "denied"}})) as mock_req,
    ):
        ok_403, _ = agent_deploy.deploy_agent(ws, "customer_orders", project_id="demo-proj")
    assert ok_403 is False
    assert mock_req.call_count == 1

    # 2. POST on 404 omits body.name, sends x-goog-user-project, and polls LRO to done=True
    post_calls: list[tuple] = []

    def fake_api(method, url, token, payload=None, *, quota_project=None):
        post_calls.append((method, url, payload, quota_project))
        if method == "GET" and "/operations/" not in url:
            return 404, {}
        if method == "POST":
            return 200, {"name": "projects/demo-proj/locations/global/operations/op-1", "done": False}
        return 200, {"name": "projects/demo-proj/locations/global/operations/op-1", "done": True, "response": {"ok": True}}

    with (
        patch.object(agent_deploy, "check_data_cloud_tools", return_value={"ok": True, "installed_now": [], "warnings": []}),
        patch.object(agent_deploy, "_gcloud_access_token", return_value="tok"),
        patch.object(agent_deploy, "_api_request", side_effect=fake_api),
        patch.object(agent_deploy.time, "sleep", return_value=None),
    ):
        ok_create, res_create = agent_deploy.deploy_agent(ws, "customer_orders", project_id="demo-proj")
    assert ok_create is True
    assert res_create["action"] == "created"
    post_req = [c for c in post_calls if c[0] == "POST"][0]
    assert "name" not in post_req[2]
    assert post_req[3] == "demo-proj"

    # 3. PATCH on 200 includes updateMask
    patch_urls: list[str] = []

    def fake_patch(method, url, token, payload=None, *, quota_project=None):
        if method == "GET":
            return 200, {"name": "existing"}
        patch_urls.append(url)
        return 200, {"name": "projects/demo-proj/locations/global/operations/op-2", "done": True}

    with (
        patch.object(agent_deploy, "check_data_cloud_tools", return_value={"ok": True, "installed_now": [], "warnings": []}),
        patch.object(agent_deploy, "_gcloud_access_token", return_value="tok"),
        patch.object(agent_deploy, "_api_request", side_effect=fake_patch),
    ):
        ok_upd, res_upd = agent_deploy.deploy_agent(ws, "customer_orders", project_id="demo-proj")
    assert ok_upd is True
    assert res_upd["action"] == "updated"
    assert "updateMask=" in patch_urls[0]

    # 4. verify_agent detects live publishedContext drift
    live_drifted = {
        "dataAnalyticsAgent": {
            "publishedContext": {
                "datasourceReferences": {"bq": {"tableReferences": []}},
                "systemInstruction": "different",
                "options": {"analysis": {"python": {"enabled": False}}},
            }
        }
    }
    with (
        patch.object(agent_deploy, "_gcloud_access_token", return_value="tok"),
        patch.object(agent_deploy, "_api_request", return_value=(200, live_drifted)),
    ):
        ok_ver, ver_res = agent_deploy.verify_agent(ws, "customer_orders", project_id="demo-proj")
    assert ok_ver is False
    assert ver_res["drifts"]


def test_bootstrap_includes_data_cloud_apis_and_valid_installer_script() -> None:
    apis_tf = (ROOT / "bootstrap/modules/apis-batch-enable/main.tf").read_text(encoding="utf-8")
    assert "geminidataanalytics.googleapis.com" in apis_tf
    assert "cloudaicompanion.googleapis.com" in apis_tf

    sa_tf = (ROOT / "bootstrap/modules/service-account/main.tf").read_text(encoding="utf-8")
    assert "roles/geminidataanalytics.dataAgentEditor" in sa_tf

    proc = subprocess.run(
        ["bash", "-n", str(ROOT / "bootstrap/install-data-cloud-tools.sh")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr

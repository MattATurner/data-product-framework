"""Deploy and verify Conversational Analytics agents (ADR-020).

Validates the deterministic product build first, checks for and installs required
Google Data Cloud tools non-interactively at deploy time unless `--skip-install`
is passed, upserts the `DataAgent` via `geminidataanalytics.googleapis.com/v1beta`
with AIP-134 `updateMask`, `x-goog-user-project`, and LRO polling, and verifies
live `publishedContext` parity against `agent/data-agent-api.json`.
"""

from __future__ import annotations

import copy
import importlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from dpf.core import Product, Report, Workspace, retarget_env
from dpf.generate import build

DATA_AGENT_KIT_GEMINI_EXT = "https://github.com/gemini-cli-extensions/bigquery-conversational-analytics"
DATA_AGENT_KIT_PLUGIN_REPO = "https://github.com/GoogleCloudPlatform/data-agent-kit-plugin"
SDK_PACKAGE = "google-cloud-geminidataanalytics"
PATCH_UPDATE_MASK = "displayName,description,dataAnalyticsAgent.publishedContext"


def _has_python_sdk() -> bool:
    importlib.invalidate_caches()
    return importlib.util.find_spec("google.cloud.geminidataanalytics") is not None


def _run_cmd(cmd: list[str], *, timeout: int = 180) -> tuple[bool, str]:
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"
    try:
        proc = subprocess.run(
            cmd,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=env,
        )
        out = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
        return proc.returncode == 0, out
    except Exception as exc:
        return False, str(exc)


def check_data_cloud_tools(*, install: bool = False) -> dict[str, Any]:
    """Check (and optionally install non-interactively) Google Data Cloud tools."""
    status: dict[str, Any] = {
        "python_sdk_installed": _has_python_sdk(),
        "gemini_cli": shutil.which("gemini"),
        "gemini_extension_installed": False,
        "agy_cli": shutil.which("agy"),
        "agy_extension_installed": False,
        "installed_now": [],
        "warnings": [],
    }

    if not status["python_sdk_installed"] and install:
        ok, out = _run_cmd([sys.executable, "-m", "pip", "install", "--quiet", SDK_PACKAGE])
        if ok and _has_python_sdk():
            status["python_sdk_installed"] = True
            status["installed_now"].append(SDK_PACKAGE)
        else:
            status["warnings"].append(f"Could not auto-install {SDK_PACKAGE}: {out[:200]}")

    gemini_bin = status["gemini_cli"]
    if gemini_bin:
        ok, out = _run_cmd([gemini_bin, "extensions", "list"], timeout=30)
        low = out.lower()
        if ok and any(tok in low for tok in ("bigquery-conversational-analytics", "bigquery-data-analytics", "data-agent-kit")):
            status["gemini_extension_installed"] = True
        elif install:
            ok_inst, out_inst = _run_cmd(
                [gemini_bin, "extensions", "install", "--consent", DATA_AGENT_KIT_GEMINI_EXT],
                timeout=180,
            )
            if ok_inst:
                status["gemini_extension_installed"] = True
                status["installed_now"].append("bigquery-conversational-analytics")
            else:
                status["warnings"].append(
                    f"Could not auto-install Gemini CLI Data Cloud extension: {out_inst[:200]}"
                )

    agy_bin = status["agy_cli"]
    if agy_bin:
        ok, out = _run_cmd([agy_bin, "plugin", "list"], timeout=30)
        if ok and "data-agent-kit" in out.lower():
            status["agy_extension_installed"] = True
        elif install:
            ok_inst, out_inst = _run_cmd([agy_bin, "plugin", "install", DATA_AGENT_KIT_PLUGIN_REPO], timeout=180)
            if ok_inst:
                status["agy_extension_installed"] = True
                status["installed_now"].append("data-agent-kit-plugin")
            else:
                status["warnings"].append(f"Could not auto-install Antigravity Data Agent Kit plugin: {out_inst[:200]}")

    checks = [status["python_sdk_installed"]]
    if gemini_bin:
        checks.append(status["gemini_extension_installed"])
    if agy_bin:
        checks.append(status["agy_extension_installed"])
    status["ok"] = all(checks)
    return status


def resolve_target_product(
    ws: Workspace,
    product_id: str,
    *,
    env: str | None = None,
    project_id: str | None = None,
) -> Product:
    p = ws.product(product_id)
    if env:
        p = retarget_env(p, env)
    override_proj = project_id or os.environ.get("DPF_GCP_PROJECT")
    if override_proj:
        man = copy.deepcopy(p.manifest)
        man.setdefault("deployment", {})["gcp_project"] = override_proj
        clone = Product(p.ws, p.id, p.path)
        clone.active_env = p.active_env
        clone.__dict__["manifest"] = man
        p = clone
    return p


def _gcloud_access_token(impersonate_sa: str | None = None) -> str | None:
    gcloud = shutil.which("gcloud")
    if not gcloud:
        return None
    sa = impersonate_sa or os.environ.get("DPF_IMPERSONATE_SA")
    cmd = [gcloud, "auth", "print-access-token"]
    if sa:
        cmd.append(f"--impersonate-service-account={sa}")
    ok, out = _run_cmd(cmd, timeout=30)
    return out.strip() if ok and out.strip() else None


def _api_request(
    method: str,
    url: str,
    token: str,
    payload: dict | None = None,
    *,
    quota_project: str | None = None,
) -> tuple[int, dict[str, Any]]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }
    if quota_project:
        headers["x-goog-user-project"] = quota_project
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            body = resp.read().decode("utf-8")
            return resp.status, (json.loads(body) if body.strip() else {})
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        try:
            parsed = json.loads(body)
        except Exception:
            parsed = {"error": {"message": body}}
        return exc.code, parsed
    except urllib.error.URLError as exc:
        return 0, {"error": {"message": f"network error contacting Conversational Analytics API: {exc.reason}"}}


def _poll_operation(
    base: str,
    op_body: dict[str, Any],
    token: str,
    *,
    quota_project: str | None = None,
    max_polls: int = 30,
    poll_interval: float = 2.0,
) -> tuple[bool, dict[str, Any]]:
    """Poll a google.longrunning.Operation to completion when returned by POST/PATCH."""
    op_name = str(op_body.get("name") or "")
    if "/operations/" not in op_name and "done" not in op_body:
        return True, op_body
    cur = op_body
    for _ in range(max_polls):
        if cur.get("done") is True:
            if cur.get("error"):
                return False, cur
            return True, cur.get("response") or cur
        if not op_name:
            return False, {"error": {"message": "LRO missing operation name"}}
        time.sleep(poll_interval)
        code, cur = _api_request("GET", f"{base}/{op_name}", token, quota_project=quota_project)
        if code != 200:
            return False, {"error": {"message": f"LRO poll returned HTTP {code}", "body": cur}}
    return False, {"error": {"message": f"LRO {op_name} did not complete within {max_polls} polls"}}


def deploy_agent(
    ws: Workspace,
    product_id: str,
    *,
    env: str | None = None,
    project_id: str | None = None,
    location: str | None = None,
    impersonate_sa: str | None = None,
    dry_run: bool = False,
    auto_install: bool = True,
    report: Report | None = None,
) -> tuple[bool, dict[str, Any]]:
    """Build deterministic agent artefacts, ensure tools are installed, and upsert DataAgent."""
    p = resolve_target_product(ws, product_id, env=env, project_id=project_id)
    ca = p.manifest.get("conversational_agent")
    if not isinstance(ca, dict) or ca.get("enabled") is not True:
        msg = f"{p.id}: conversational_agent is not enabled in product.yaml"
        if report:
            report.fail(msg)
        return False, {"error": msg}

    # Always validate the deterministic build BEFORE mutating local tool installations.
    b = build(p)
    if not b.ok or b.problems:
        errs = "; ".join(b.problems) or "build failed"
        if report:
            report.fail(f"{p.id}: {errs}")
        return False, {"error": errs}

    api_payload = json.loads(b.files["agent/data-agent-api.json"])
    spec = json.loads(b.files["agent/agent-spec.json"])
    loc = location or spec["location"]
    proj = spec["gcp_project"]
    agent_id = spec["agent_id"]

    q_proj = urllib.parse.quote(proj, safe="")
    q_loc = urllib.parse.quote(loc, safe="")
    q_aid = urllib.parse.quote(agent_id, safe="")
    resource_name = f"projects/{q_proj}/locations/{q_loc}/dataAgents/{q_aid}"

    if dry_run:
        if report:
            report.ok(f"dry-run: validated DataAgent payload for {resource_name}")
        return True, {"dry_run": True, "resource": resource_name, "payload": api_payload}

    if auto_install:
        tool_status = check_data_cloud_tools(install=True)
        if report:
            for pkg in tool_status.get("installed_now") or []:
                report.ok(f"installed Google Data Cloud tool: {pkg}")
            for w in tool_status.get("warnings") or []:
                report.warn(w)

    token = _gcloud_access_token(impersonate_sa=impersonate_sa)
    if not token:
        msg = "No gcloud access token available. Run `gcloud auth login` first."
        if report:
            report.fail(msg)
        return False, {"error": msg}

    base = "https://geminidataanalytics.googleapis.com/v1beta"
    get_code, get_body = _api_request("GET", f"{base}/{resource_name}", token, quota_project=proj)
    if get_code == 200:
        patch_payload = dict(api_payload)
        patch_payload["name"] = resource_name
        mask = urllib.parse.quote(PATCH_UPDATE_MASK, safe=",")
        code, body = _api_request(
            "PATCH",
            f"{base}/{resource_name}?updateMask={mask}",
            token,
            patch_payload,
            quota_project=proj,
        )
        action = "updated"
    elif get_code == 404:
        parent = f"projects/{q_proj}/locations/{q_loc}"
        create_payload = {k: v for k, v in api_payload.items() if k != "name"}
        code, body = _api_request(
            "POST",
            f"{base}/{parent}/dataAgents?dataAgentId={q_aid}",
            token,
            create_payload,
            quota_project=proj,
        )
        action = "created"
    else:
        msg = f"Failed to inspect existing DataAgent {resource_name} (HTTP {get_code}): {json.dumps(get_body)[:300]}"
        if report:
            report.fail(msg)
        return False, {"error": msg, "status": get_code, "response": get_body}

    if code not in (200, 201):
        msg = f"Conversational Analytics API returned HTTP {code}: {json.dumps(body)[:300]}"
        if report:
            report.fail(msg)
        return False, {"error": msg, "status": code, "response": body}

    lro_ok, final_body = _poll_operation(base, body, token, quota_project=proj)
    if not lro_ok:
        msg = f"Conversational Analytics operation failed for {resource_name}: {json.dumps(final_body)[:300]}"
        if report:
            report.fail(msg)
        return False, {"error": msg, "response": final_body}

    if report:
        report.ok(f"{action} DataAgent {resource_name}")
    return True, {"action": action, "resource": resource_name, "response": final_body}


def _diff_published_context(expected_api: dict[str, Any], live_body: dict[str, Any]) -> list[str]:
    """Compare local generated `publishedContext` against the live DataAgent returned by GET."""
    drifts: list[str] = []
    exp_ctx = (expected_api.get("dataAnalyticsAgent") or {}).get("publishedContext") or {}
    live_ctx = (live_body.get("dataAnalyticsAgent") or {}).get("publishedContext") or {}

    exp_refs = sorted(
        (r.get("projectId"), r.get("datasetId"), r.get("tableId"))
        for r in (((exp_ctx.get("datasourceReferences") or {}).get("bq") or {}).get("tableReferences") or [])
    )
    live_refs = sorted(
        (r.get("projectId"), r.get("datasetId"), r.get("tableId"))
        for r in (((live_ctx.get("datasourceReferences") or {}).get("bq") or {}).get("tableReferences") or [])
    )
    if exp_refs != live_refs:
        drifts.append(f"tableReferences mismatch: expected {exp_refs}, live {live_refs}")

    exp_instr = str(exp_ctx.get("systemInstruction") or "").strip()
    live_instr = str(live_ctx.get("systemInstruction") or "").strip()
    if exp_instr != live_instr:
        drifts.append("systemInstruction differs between local agent spec and live DataAgent")

    exp_py = bool(((exp_ctx.get("options") or {}).get("analysis") or {}).get("python", {}).get("enabled", False))
    live_py = bool(((live_ctx.get("options") or {}).get("analysis") or {}).get("python", {}).get("enabled", False))
    if exp_py != live_py:
        drifts.append(f"python.enabled mismatch: expected {exp_py}, live {live_py}")
    return drifts


def verify_agent(
    ws: Workspace,
    product_id: str,
    *,
    env: str | None = None,
    project_id: str | None = None,
    location: str | None = None,
    impersonate_sa: str | None = None,
    report: Report | None = None,
) -> tuple[bool, dict[str, Any]]:
    """Verify that the deployed DataAgent exists and matches the generated publishedContext."""
    p = resolve_target_product(ws, product_id, env=env, project_id=project_id)
    b = build(p)
    if not b.ok or "agent/agent-spec.json" not in b.files or "agent/data-agent-api.json" not in b.files:
        msg = f"{p.id}: conversational_agent spec could not be built"
        if report:
            report.fail(msg)
        return False, {"error": msg}

    spec = json.loads(b.files["agent/agent-spec.json"])
    expected_api = json.loads(b.files["agent/data-agent-api.json"])
    loc = location or spec["location"]
    proj = spec["gcp_project"]
    agent_id = spec["agent_id"]

    q_proj = urllib.parse.quote(proj, safe="")
    q_loc = urllib.parse.quote(loc, safe="")
    q_aid = urllib.parse.quote(agent_id, safe="")
    resource_name = f"projects/{q_proj}/locations/{q_loc}/dataAgents/{q_aid}"

    token = _gcloud_access_token(impersonate_sa=impersonate_sa)
    if not token:
        msg = "No gcloud access token available. Run `gcloud auth login` first."
        if report:
            report.fail(msg)
        return False, {"error": msg}

    base = "https://geminidataanalytics.googleapis.com/v1beta"
    code, body = _api_request("GET", f"{base}/{resource_name}", token, quota_project=proj)
    if code != 200:
        msg = f"DataAgent {resource_name} not found or unreachable (HTTP {code})"
        if report:
            report.fail(msg)
        return False, {"error": msg, "status": code, "response": body}

    drifts = _diff_published_context(expected_api, body)
    if drifts:
        msg = f"DataAgent {resource_name} drifted from generated spec: {'; '.join(drifts)}"
        if report:
            report.fail(msg)
        return False, {"resource": resource_name, "drifts": drifts, "response": body}

    if report:
        report.ok(f"verified DataAgent {resource_name} matches generated spec")
    return True, {"resource": resource_name, "response": body}

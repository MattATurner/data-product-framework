"""Monitor plane (`dpf monitor`): evaluate observed run state against the observability policy.

The deployed product checks itself (generated scheduled queries, Knowledge Catalog data
quality scans, log-based alerts). `dpf monitor` is the same policy evaluated offline from a
run-evidence.v1 document, so a breach can be reproduced, tested and turned into work:
with `--open-change` it opens a structured change brief under `changes/` that quotes the
breach and links the runbook, so the fix flows back through the gates.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from dpf.core import Product, Report, write_text
from dpf.generate.render import duration_minutes

DAYS = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]
RUNBOOK_ANCHOR = {"freshness": "freshness-or-volume-breach", "volume": "freshness-or-volume-breach",
                  "check": "pipeline-failed", "schema-drift": "schema-drift"}


@dataclass
class Breach:
    kind: str                      # freshness | volume | check | schema-drift
    policy: str                    # OB-n, check id, or entity
    summary: str
    observed: str = ""
    threshold: str = ""
    requirements: list[str] = field(default_factory=list)


_FRACTION = re.compile(r"(\d{2}:\d{2}:\d{2})\.(\d+)")


def parse_ts(value: str) -> datetime:
    """RFC 3339 -> aware datetime (naive means UTC). Python 3.10 parses only 3- or 6-digit
    fractions, so pad or cut the fraction to microseconds first."""
    text = _FRACTION.sub(lambda m: f"{m.group(1)}.{(m.group(2) + '000000')[:6]}",
                         value.strip().replace("Z", "+00:00"), count=1)
    dt = datetime.fromisoformat(text)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def in_calendar(at: datetime, cal: dict | None) -> bool:
    if not cal:
        return True
    local = at.astimezone(ZoneInfo(cal.get("timezone") or "UTC"))
    if DAYS[local.weekday()] not in cal.get("days", DAYS):
        return False
    hm = local.strftime("%H:%M")
    return cal.get("start", "00:00") <= hm <= cal.get("end", "23:59")


def evaluate(p: Product, ev: dict) -> tuple[list[Breach], list[str]]:
    """Breaches and notes for one run-evidence document."""
    obs = p.manifest.get("observability") or {}
    at = parse_ts(ev["observed_at"])
    models = {m["name"]: m for m in ev.get("models", [])}
    breaches: list[Breach] = []
    notes: list[str] = []
    for ob in obs.get("freshness", []) or []:
        reqs = list(ob.get("brd_requirement_id") or [])
        limit = duration_minutes(ob["max_staleness"])
        if not in_calendar(at, ob.get("calendar")):
            cal = ob["calendar"]
            notes.append(f"{ob['id']}: {at.isoformat()} is outside the business calendar "
                         f"({' '.join(cal['days'])} {cal['start']}-{cal['end']} {cal['timezone']}); not evaluated")
            continue
        m = models.get(ob["model"])
        if m is None:
            breaches.append(Breach("freshness", ob["id"], f"{ob['model']} was not observed", "not observed",
                                   f"{limit} min", reqs))
            continue
        age = int((at - parse_ts(m["last_built_at"])).total_seconds() // 60)
        if age > limit:
            breaches.append(Breach("freshness", ob["id"], f"{ob['model']} is {age} minutes old (limit {limit})",
                                   f"{age} min", f"{limit} min ({ob['max_staleness']})", reqs))
        else:
            notes.append(f"{ob['id']}: {ob['model']} is {age} minutes old (limit {limit})")
    for ob in obs.get("volume", []) or []:
        m = models.get(ob["model"])
        n = m.get("rows_in_window") if m else None
        exp, tol = int(ob["expected_rows"]), float(ob["tolerance_pct"])
        lo, hi = int(exp * (1 - tol / 100)), int(exp * (1 + tol / 100))
        if n is None:
            notes.append(f"{ob['id']}: no row count observed for {ob['model']}; not evaluated")
        elif not lo <= n <= hi:
            breaches.append(Breach("volume", ob["id"], f"{ob['model']} holds {n} rows per {ob['window']} "
                                   f"(expected {lo}–{hi})", str(n), f"{lo}–{hi}", list(ob.get("brd_requirement_id") or [])))
        else:
            notes.append(f"{ob['id']}: {ob['model']} holds {n} rows (expected {lo}–{hi})")
    for c in ev.get("checks", []) or []:
        if c["status"] == "failed":
            breaches.append(Breach("check", c["id"], f"check {c['id']} failed" + (f": {c['detail']}" if c.get("detail") else ""),
                                   "failed", "passed"))
    drift = obs.get("schema_drift") or {}
    for d in ev.get("drift_events", []) or []:
        changes = "; ".join(d.get("changes") or [])
        if d["classification"] == "breaking":
            breaches.append(Breach("schema-drift", d["entity"],
                                   f"breaking schema change on {d['entity']} ({changes}); batch "
                                   f"{d.get('batch_id', '?')} quarantined, watermark held", changes,
                                   drift.get("on_breaking", "quarantine_and_alert")))
        else:
            notes.append(f"schema drift on {d['entity']} is additive ({changes}): {drift.get('on_additive', 'land_and_record')}")
    return breaches, notes


def _kebab(s: str) -> str:
    return re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", s.lower())).strip("-")


def open_change(p: Product, ev: dict, breaches: list[Breach]) -> Path:
    """Write a single-file Markdown change brief under changes/ that turns the breach into tracked work."""
    at = parse_ts(ev["observed_at"])
    kinds = sorted({b.kind for b in breaches})
    kind = kinds[0] if len(kinds) == 1 else "incident"
    cid = _kebab(f"monitor-{p.id}-{kind}-{at.strftime('%Y%m%d-%H%M')}")
    brief = p.ws.root / "changes" / f"{cid}.md"
    obs = p.manifest.get("observability") or {}
    runbook = (obs.get("alerting") or {}).get("runbook") or f"{p.rel_dir}/RUNBOOK.md"
    from dpf.sql import id_sort_key
    reqs = sorted({r for b in breaches for r in b.requirements}, key=id_sort_key)
    anchors = sorted({RUNBOOK_ANCHOR[b.kind] for b in breaches})
    brd = f"{p.brd.get('brd_id')}@{p.brd.get('version')}"
    rows = "\n".join(f"| {b.kind} | {b.policy} | {b.observed} | {b.threshold} | {', '.join(b.requirements) or '—'} |"
                     for b in breaches)
    req_yaml = "[" + ", ".join(reqs) + "]"
    runbook_links = "\n".join(f"- `{runbook}#{a}`" for a in anchors)
    write_text(brief, f"""---
product_id: {p.id}
created: {at.date().isoformat()}
kind: {kind}
run_id: {ev.get('run_id', 'n/a')}
observed_at: {ev['observed_at']}
requirements_at_risk: {req_yaml}
requires_spec_change: false
---

# Breach brief: restore {p.id} ({kind})

`dpf monitor` found {len(breaches)} breach(es) of the observability policy at {ev['observed_at']}
(run `{ev.get('run_id', 'n/a')}`), affecting `{p.id}` ({brd}){f' — requirements at risk: {", ".join(reqs)}' if reqs else ''}.

| Kind | Policy | Observed | Threshold | Requirements |
|---|---|---|---|---|
{rows}

## Runbook

{runbook_links}

## Action checklist

- [ ] **Investigate:** confirm the breach in the deployed project and follow the runbook section(s) above.
- [ ] **Fix:** apply the operational fix (re-run, backfill, or accept a reviewed schema change with `--accept-schema`).
- [ ] **Spec / design update (only if needed):** if the root cause is a design gap, update `specs/brd/` or `specs/tdd/`, set `requires_spec_change: true`, and re-sign `playback.md` (`dpf signoff {p.id}`) if the semantic digest changes.
- [ ] **Verify:** run `dpf monitor {p.id} --evidence <new run-evidence.json>` (0 breaches). If code or manifest changed, run `dpf check {p.id} --gate G3` and record live evidence for G4 (`dpf test run {p.id} --live`).
""")
    return brief


def collect(p: Product, *, environment: str | None = None) -> dict:
    """Observe the deployed product (needs google-cloud-bigquery and credentials)."""
    from google.cloud import bigquery  # type: ignore

    from dpf.core import retarget_env
    from dpf.generate.plan import relation_dataset
    from dpf.generate.render import is_timestamp, timezone as business_tz
    from dpf.graph import ProductGraph
    from dpf.testing import DEFAULT_MAX_BYTES_BILLED, DEFAULT_QUERY_TIMEOUT_MS

    envs = (p.manifest.get("deployment") or {}).get("environments") or {}
    target_p = retarget_env(p, environment) if (environment and environment in envs) else p
    dep = target_p.manifest.get("deployment") or {}
    project, datasets = dep.get("gcp_project"), dep.get("datasets") or {}
    region = dep.get("region") or None
    tz = business_tz(target_p)
    g = ProductGraph(target_p)
    client = bigquery.Client(project=project, location=region)
    job_cfg = bigquery.QueryJobConfig(
        maximum_bytes_billed=DEFAULT_MAX_BYTES_BILLED,
        job_timeout_ms=DEFAULT_QUERY_TIMEOUT_MS,
    )
    obs = target_p.manifest.get("observability") or {}
    names = sorted({o["model"] for k in ("freshness", "volume") for o in obs.get(k, []) or []})
    models = []
    for name in names:
        node = g.get(name)
        if node is not None and node.kind == "upstream":
            q_proj = node.model.get("_upstream_project") or project
            ds = node.model.get("_upstream_dataset")
            tbl = node.model.get("_phys_table") or name
        else:
            q_proj = project
            ds = datasets.get(relation_dataset(target_p, g, name))
            tbl = name
        if not ds:
            continue
        row = list(client.query(
            f"SELECT MAX(storage_last_modified_time) AS t FROM `{q_proj}.{ds}.INFORMATION_SCHEMA.TABLE_STORAGE` "
            f"WHERE table_name = '{tbl}'",
            job_config=job_cfg,
        ).result())
        if not row or row[0]["t"] is None:
            continue
        entry = {"name": name, "last_built_at": row[0]["t"].isoformat().replace("+00:00", "Z")}
        vol = next((o for o in obs.get("volume", []) or [] if o["model"] == name), None)
        if vol:
            days = max(1, duration_minutes(vol["window"]) // 1440)
            col = vol.get("date_column")
            expr = f"DATE({col}, '{tz}')" if is_timestamp(col) else col
            where = (f"WHERE {expr} >= DATE_SUB(CURRENT_DATE('{tz}'), INTERVAL {days} DAY) "
                     f"AND {expr} < CURRENT_DATE('{tz}')") if col else ""
            n = list(client.query(f"SELECT COUNT(*) AS n FROM `{q_proj}.{ds}.{tbl}` {where}", job_config=job_cfg).result())
            entry["rows_in_window"] = int(n[0]["n"])
        models.append(entry)
    now = datetime.now(timezone.utc).replace(microsecond=0)
    return {"product_id": p.id, "observed_at": now.isoformat().replace("+00:00", "Z"),
            "run_id": now.strftime("observe-%Y%m%dT%H%M%SZ"), "models": models}


def monitor(p: Product, report: Report, evidence: dict | None = None, open_change_on_breach: bool = False,
            environment: str | None = None) -> int:
    report.head(f"monitor — {p.id}" + (f" [{environment}]" if environment else ""), gate="monitor")
    if evidence is None:
        try:
            evidence = collect(p, environment=environment)
        except ImportError:
            report.fail("pass --evidence <run-evidence.json>, or install google-cloud-bigquery to observe the deployed product")
            return 1
        except Exception as exc:  # noqa: BLE001 - clean failure under --json too
            report.fail(f"failed to collect live observability telemetry: {exc}")
            return 1
    errs = p.ws.validate(evidence, "run-evidence.v1")
    if errs:
        report.fail(f"evidence does not conform to run-evidence.v1: {'; '.join(errs[:3])}")
        return 1
    if evidence["product_id"] != p.id:
        report.fail(f"evidence is for {evidence['product_id']}, not {p.id}")
        return 1
    breaches, notes = evaluate(p, evidence)
    for n in notes:
        report.ok(n)
    for b in breaches:
        report.fail(f"{b.kind} {b.policy}: {b.summary}" + (f" [{', '.join(b.requirements)}]" if b.requirements else ""))
    if not breaches:
        report.ok(f"no breach of the observability policy at {evidence['observed_at']}")
        return 0
    if open_change_on_breach:
        brief = open_change(p, evidence, breaches)
        report.info(f"opened change brief {brief.relative_to(p.ws.root)} (verify fixes with `dpf check {p.id} --gate G3`)")
    return 1


def load(path: str) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))

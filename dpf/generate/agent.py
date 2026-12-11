"""Deterministic Conversational Analytics agent generator (ADR-020).

Renders `agent/agent-spec.json`, `agent/data-agent-api.json`,
`agent/system-instruction.md`, and `agent/eval-questions.json` from
`product.yaml`, `glossary.yaml`, and the product's BigQuery output ports.
Never calls network APIs during `dpf generate`.
"""

from __future__ import annotations

import json
import re
from typing import Any

from dpf.core import Product, default_agent_id
from dpf.graph import ProductGraph

BQ_PORT_TYPES = {"bigquery_table", "bigquery_view", "materialized_view"}
AGENT_ID_RE = re.compile(r"^[a-z]([a-z0-9-]{0,61}[a-z0-9])?$")


def resolve_data_sources(p: Product, g: ProductGraph, cfg: dict[str, Any]) -> tuple[list[dict[str, str]], list[str]]:
    """Resolve BigQuery table/view/materialized_view references from declared output_ports."""
    dep = p.manifest.get("deployment") or {}
    project_id = str(dep.get("gcp_project") or "").strip()
    datasets = dep.get("datasets") or {}
    wanted_ports = list(cfg.get("ports") or [])
    wanted_set = set(wanted_ports)
    ports = p.manifest.get("output_ports") or []

    sources: list[dict[str, str]] = []
    problems: list[str] = []
    seen_ports: set[str] = set()
    invalid_wanted: set[str] = set()

    for pt in ports:
        pname = str(pt.get("name") or "")
        ptype = str(pt.get("type") or "")
        if wanted_set and pname not in wanted_set:
            continue
        if ptype not in BQ_PORT_TYPES:
            if wanted_set and pname in wanted_set:
                invalid_wanted.add(pname)
                problems.append(
                    f"conversational_agent.ports references '{pname}' of type '{ptype}', "
                    f"which is not a BigQuery relation port ({', '.join(sorted(BQ_PORT_TYPES))})"
                )
            continue
        seen_ports.add(pname)
        model_name = pt.get("model")
        node = g.get(model_name) if model_name else None
        ds_key = (node.model.get("dataset") or node.layer) if node else "gold"
        dataset_id = str(datasets.get(ds_key) or ds_key)
        table_id = str(model_name or pname)
        desc = str(
            pt.get("notes")
            or (node.model.get("grain_statement") if node else "")
            or ""
        ).strip()
        sources.append({
            "port": pname,
            "project_id": project_id,
            "dataset_id": dataset_id,
            "table_id": table_id,
            "description": desc,
        })

    if wanted_set:
        missing = sorted(wanted_set - seen_ports - invalid_wanted)
        if missing:
            problems.append(f"conversational_agent.ports references unknown output port(s): {', '.join(missing)}")

    if not sources and not problems:
        problems.append(
            "conversational_agent is enabled, but the product has no BigQuery output_ports "
            "(bigquery_table, bigquery_view, or materialized_view) to ground on"
        )
    return sources, problems


def _glossary_entries(p: Product) -> list[dict[str, Any]]:
    """Extract canonical business glossary definitions from `p.registry.glossary_terms`."""
    terms = getattr(p.registry, "glossary_terms", None) or []
    entries: list[dict[str, Any]] = []
    for item in terms:
        if not isinstance(item, dict):
            continue
        term = str(item.get("name") or item.get("term") or item.get("id") or "").strip()
        definition = str(item.get("definition") or item.get("description") or "").strip()
        if not term or not definition:
            continue
        syns = [str(s).strip() for s in (item.get("aliases") or item.get("synonyms") or []) if str(s).strip()]
        entries.append({"term": term, "definition": definition, "synonyms": sorted(set(syns))})
    return sorted(entries, key=lambda e: e["term"].lower())


def _resolve_agent_access(p: Product, cfg: dict[str, Any]) -> dict[str, list[str]]:
    """Resolve explicit `conversational_agent.access` or inherit reader `principal_vars` from `governance.access`."""
    explicit = cfg.get("access")
    if isinstance(explicit, dict) and any(explicit.get(k) for k in ("users", "groups", "service_accounts", "principal_vars")):
        return {
            k: [str(v).strip() for v in (explicit.get(k) or []) if str(v).strip()]
            for k in ("users", "groups", "service_accounts", "principal_vars")
            if explicit.get(k)
        }
    gov_access = (p.manifest.get("governance") or {}).get("access")
    if isinstance(gov_access, list):
        pvars: list[str] = []
        for grant in gov_access:
            if not isinstance(grant, dict):
                continue
            role = str(grant.get("role") or "")
            pvar = str(grant.get("principal_var") or "").strip()
            if pvar and (role in ("reader", "roles/bigquery.dataViewer") or "viewer" in role.lower()):
                if pvar not in pvars:
                    pvars.append(pvar)
        if pvars:
            return {"principal_vars": pvars}
    return {}


def _build_instruction(
    p: Product,
    g: ProductGraph,
    cfg: dict[str, Any],
    sources: list[dict[str, str]],
    glossary: list[dict[str, Any]],
    *,
    kc_grounding: bool,
) -> str:
    product_name = str(p.manifest.get("product_id") or p.id)
    owner = str(p.manifest.get("owner") or "").strip()
    lines = [
        f"You are the Conversational Analytics agent for the '{product_name}' data product.",
    ]
    if owner:
        lines.append(f"Accountable owner: {owner}")
    lines.append("")
    lines.append("Grounded BigQuery data sources (query ONLY these published output ports):")
    for src in sources:
        fqn = f"{src['project_id']}.{src['dataset_id']}.{src['table_id']}"
        desc = f" — {src['description']}" if src["description"] else ""
        lines.append(f"- {fqn} (port: {src['port']}){desc}")

    grain_lines: list[str] = []
    for src in sources:
        node = g.get(src["table_id"])
        if node and node.model:
            gcols = node.model.get("grain_columns") or []
            gstmt = str(node.model.get("grain_statement") or "").strip()
            if gcols or gstmt:
                cols_txt = f" [{', '.join(gcols)}]" if gcols else ""
                grain_lines.append(f"- {src['table_id']}{cols_txt}: {gstmt}")
    if grain_lines:
        lines.append("")
        lines.append("Declared grain rules (never fan-out or double-count across these keys):")
        lines.extend(grain_lines)

    if kc_grounding and glossary:
        lines.append("")
        lines.append("Knowledge Catalog business glossary definitions (use these exact definitions):")
        for entry in glossary:
            syn = f" (aliases: {', '.join(entry['synonyms'])})" if entry["synonyms"] else ""
            lines.append(f"- {entry['term']}{syn}: {entry['definition']}")

    extra = str(cfg.get("system_instruction") or "").strip()
    if extra:
        lines.append("")
        lines.append("Additional product guidance:")
        lines.append(extra)

    lines.append("")
    lines.append(
        "Guardrails: Do not invent tables or metrics outside the grounded BigQuery ports above. "
        "Respect BigQuery column-level policy tags and row-level access controls."
    )
    return "\n".join(lines).strip() + "\n"


def render(p: Product, g: ProductGraph, build_digest: str) -> tuple[dict[str, str], list[str]]:
    """Render deterministic `agent/*` artefacts when `conversational_agent.enabled` is True."""
    cfg = p.manifest.get("conversational_agent")
    if not isinstance(cfg, dict) or cfg.get("enabled") is not True:
        return {}, []

    sources, problems = resolve_data_sources(p, g, cfg)
    agent_id = str(cfg.get("agent_id") or default_agent_id(p.id))
    if not AGENT_ID_RE.match(agent_id):
        problems.append(f"conversational_agent.agent_id '{agent_id}' does not match {AGENT_ID_RE.pattern}")
    if problems:
        return {}, problems

    dep = p.manifest.get("deployment") or {}
    gcp_project = str(dep.get("gcp_project") or "").strip()
    display_name = str(cfg.get("display_name") or f"{p.id} Data Agent")
    description = str(
        cfg.get("description")
        or f"Conversational Analytics agent for {p.id} grounded in BigQuery and Knowledge Catalog."
    )
    location = str(cfg.get("location") or "global")
    kc_grounding = bool(cfg.get("knowledge_catalog_grounding", True))
    python_interp = bool(cfg.get("python_interpreter", False))

    glossary = _glossary_entries(p) if kc_grounding else []
    instruction = _build_instruction(p, g, cfg, sources, glossary, kc_grounding=kc_grounding)
    access = _resolve_agent_access(p, cfg)

    spec: dict[str, Any] = {
        "schema_version": "conversational-agent.v1",
        "product": p.id,
        "agent_id": agent_id,
        "display_name": display_name,
        "description": description,
        "gcp_project": gcp_project,
        "location": location,
        "knowledge_catalog_grounding": kc_grounding,
        "python_interpreter": python_interp,
        "system_instruction": instruction,
        "data_sources": sources,
        "glossary_terms": glossary,
        "sample_questions": list(cfg.get("sample_questions") or []),
        "build_digest": build_digest,
    }
    if access:
        spec["access"] = access
    if cfg.get("brd_requirement_id"):
        spec["brd_requirement_id"] = list(cfg["brd_requirement_id"])
    if cfg.get("implements"):
        spec["implements"] = cfg["implements"]

    # Conversational Analytics API (geminidataanalytics.googleapis.com/v1beta) DataAgent payload
    published_context: dict[str, Any] = {
        "datasourceReferences": {
            "bq": {
                "tableReferences": [
                    {
                        "projectId": s["project_id"],
                        "datasetId": s["dataset_id"],
                        "tableId": s["table_id"],
                    }
                    for s in sources
                ]
            }
        },
        "systemInstruction": instruction,
        "options": {
            "analysis": {
                "python": {
                    "enabled": python_interp,
                }
            }
        },
    }
    if kc_grounding and glossary:
        published_context["glossaryTerms"] = [
            {
                "displayName": entry["term"],
                "description": entry["definition"],
                **({"labels": entry["synonyms"]} if entry["synonyms"] else {}),
            }
            for entry in glossary
        ]

    api_payload = {
        "displayName": display_name,
        "description": description,
        "dataAnalyticsAgent": {
            "publishedContext": published_context,
        },
    }

    eval_questions = {
        "schema_version": "conversational-agent-eval.v1",
        "product": p.id,
        "agent_id": agent_id,
        "build_digest": build_digest,
        "questions": list(cfg.get("sample_questions") or [
            {
                "question": f"What tables and key metrics are available in {p.id}?",
                "expected_tables": [f"{s['project_id']}.{s['dataset_id']}.{s['table_id']}" for s in sources],
            }
        ]),
    }

    files = {
        "agent/agent-spec.json": json.dumps(spec, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        "agent/data-agent-api.json": json.dumps(api_payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        "agent/system-instruction.md": instruction,
        "agent/eval-questions.json": json.dumps(eval_questions, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
    }
    return files, []

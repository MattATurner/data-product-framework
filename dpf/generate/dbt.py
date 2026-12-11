"""dbt adapter: renders the same engine-neutral plan as a dbt-bigquery project.

Parity with the Dataform adapter: identical SQL and semantic models; raw relations become
sources; blocking checks become singular tests that `dbt build` runs after the model they
depend on, so a failure skips every downstream model (the reject-gate test also depends on
the staging model itself, not only on its reject view, for exactly that reason).
"""

from __future__ import annotations

import re

import yaml

from dpf.core import Product
from dpf.graph import ProductGraph
from dpf.generate.plan import INCREMENTAL_MARKER, MODEL_TARGET_MARKER, Action
from dpf.generate.render import is_timestamp, marker, project_vars, py_list, sub_refs, timezone

ROOT = "dbt"
MATERIALIZED = {"view": "view", "table": "table", "incremental": "incremental",
                "materialized_view": "materialized_view", "operations": "bqml_model"}


def _source_key(src: str, database: str | None, schema_literal: str | None) -> str:
    """Unique dbt source name when an upstream product exposes multiple BigQuery datasets."""
    if not schema_literal:
        return src
    clean_schema = re.sub(r"[^a-z0-9_]+", "_", schema_literal.lower()).strip("_")
    return f"{src}__{clean_schema}" if clean_schema else src


def _ref(g: ProductGraph, name: str, source_map: dict[str, str] | None = None) -> str:
    node = g.get(name)
    if node is not None and node.kind in ("raw", "upstream"):
        src_name = (source_map or {}).get(name, node.source)
        return f"{{{{ source('{src_name}', '{name}') }}}}"
    return f"{{{{ ref('{name}') }}}}"


def _dest_predicate(pred: str) -> str:
    """Prefix the column inside an incremental predicate with DBT_INTERNAL_DEST safely."""
    m = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\s*\(\s*([A-Za-z_][A-Za-z0-9_]*)(.*)$", pred.strip())
    if m:
        return f"{m.group(1)}(DBT_INTERNAL_DEST.{m.group(2)}{m.group(3)}"
    return f"DBT_INTERNAL_DEST.{pred}"


def _config(a: Action) -> str:
    items = [f"materialized='{MATERIALIZED[a.kind]}'", f"schema=var('{a.dataset}_dataset')"]
    if a.tags:
        items.append(f"tags={py_list(a.tags)}")
    if a.kind == "incremental":
        items += ["incremental_strategy='merge'", f"unique_key={py_list(a.unique_key)}"]
    if a.partition_by and a.kind in ("table", "incremental", "materialized_view"):
        dtype = "timestamp" if is_timestamp(a.partition_by) else "date"
        gran = ", 'granularity': 'day'" if dtype == "timestamp" else ""
        items.append(f"partition_by={{'field': '{a.partition_by}', 'data_type': '{dtype}'{gran}}}")
    if a.cluster_by and a.kind in ("table", "incremental", "materialized_view"):
        items.append(f"cluster_by={py_list(a.cluster_by)}")
    if a.kind == "incremental" and a.incremental_predicate:
        items.append(f'incremental_predicates=["{_dest_predicate(a.incremental_predicate)}"]')
    if a.kind not in ("view", "operations"):
        items.append("persist_docs={'relation': true, 'columns': true}")
    return "{{ config(\n    " + ",\n    ".join(items) + "\n) }}\n"


def model_sql(g: ProductGraph, a: Action, source_map: dict[str, str] | None = None, *, enforce_tags: bool = True) -> str:
    referenced: set[str] = set()

    def _track_ref(n: str) -> str:
        referenced.add(n)
        return _ref(g, n, source_map)

    sql = sub_refs(a.sql, _track_ref)
    if MODEL_TARGET_MARKER in sql:
        sql = sql.replace(MODEL_TARGET_MARKER, "{{ this }}")
    if INCREMENTAL_MARKER in sql:
        pred = a.incremental_predicate
        sql = sql.replace(INCREMENTAL_MARKER, f"{{% if is_incremental() %}}WHERE {pred}{{% endif %}}" if pred else "")
    extra_deps = []
    for dep in a.dependencies or []:
        node = g.get(dep)
        if node is not None and node.kind == "model" and dep not in referenced:
            extra_deps.append(f"-- depends_on: {{{{ ref('{dep}') }}}}")
    dep_block = ("\n".join(extra_deps) + "\n") if extra_deps else ""
    guard_lines = []
    if enforce_tags and a.columns and a.kind in ("table", "incremental"):
        for tag_var in sorted({s["policy_tag_var"] for s in a.columns.values() if s.get("policy_tag_var")}):
            guard_lines.append(f"{{{{ assert_policy_tag('{tag_var}') }}}}")
    guard_block = ("\n".join(guard_lines) + "\n") if guard_lines else ""
    return _config(a) + guard_block + marker(a.header) + "\n" + dep_block + sql.rstrip() + "\n"


def test_sql(g: ProductGraph, a: Action, source_map: dict[str, str] | None = None) -> str:
    cfg = []
    if a.severity == "warn":
        cfg.append("severity='warn'")
    if a.tags:
        cfg.append(f"tags={py_list(a.tags)}")
    hdr = dict(a.header)
    if a.severity != "block":
        hdr["severity"] = a.severity
    out = ("{{ config(" + ", ".join(cfg) + ") }}\n" if cfg else "") + marker(hdr) + "\n"
    if a.case_id and a.case_id.startswith("reject_gate:") and a.model:
        out += f"-- depends_on: {{{{ ref('{a.model}') }}}}\n"
    return out + sub_refs(a.sql, lambda n: _ref(g, n, source_map)).rstrip() + "\n"


def project_yml(p: Product) -> str:
    ds = (p.manifest.get("deployment") or {}).get("datasets") or {}
    doc = {
        "name": p.id,
        "version": str(p.manifest.get("version")),
        "config-version": 2,
        "require-dbt-version": ">=1.8.0",
        "profile": f"dpf_{p.id}",
        "model-paths": ["models"],
        "test-paths": ["tests"],
        "macro-paths": ["macros"],
        "vars": project_vars(p),
        "data_tests": {p.id: {"+store_failures": True, "+schema": ds.get("assertions", "dpf_assertions")}},
    }
    head = (marker({"product": p.id, "engine": "dbt", "implements": "generate-artefacts"}, "#") + "\n"
            "# policy_tag_* vars are REQUIRED before building tables with tagged columns: pass them with\n"
            "# --vars from `terraform output policy_tags`. An empty tag fails the build rather than\n"
            "# publishing unprotected columns.\n")
    return head + yaml.safe_dump(doc, sort_keys=False, allow_unicode=True, width=1000)


def _build_source_groups(g: ProductGraph, actions: list[Action]) -> tuple[list[tuple[str, list[Action]]], dict[str, str]]:
    """Group declarations by (source, database, schema_literal) so multi-dataset upstreams stay accurate."""
    raw_by_src: dict[str, list[Action]] = {}
    for a in actions:
        if a.kind == "declaration":
            raw_by_src.setdefault(g.nodes[a.name].source, []).append(a)
    groups: list[tuple[str, list[Action]]] = []
    source_map: dict[str, str] = {}
    for src, acts in raw_by_src.items():
        first_node = g.nodes[acts[0].name]
        if first_node.kind != "upstream":
            groups.append((src, acts))
            for a in acts:
                source_map[a.name] = src
            continue
        by_ds: dict[tuple[str | None, str | None], list[Action]] = {}
        for a in acts:
            by_ds.setdefault((a.database, a.schema_literal), []).append(a)
        if len(by_ds) == 1:
            groups.append((src, acts))
            for a in acts:
                source_map[a.name] = src
        else:
            for (db, sch), sub_acts in by_ds.items():
                sname = _source_key(src, db, sch)
                groups.append((sname, sub_acts))
                for a in sub_acts:
                    source_map[a.name] = sname
    return groups, source_map


def sources_yml(p: Product, g: ProductGraph, actions: list[Action]) -> str:
    groups, _ = _build_source_groups(g, actions)
    sources_list = []
    for sname, acts in groups:
        first_node = g.nodes[acts[0].name]
        if first_node.kind == "upstream":
            s_obj: dict = {"name": sname, "description": f"Upstream foundation {first_node.source}."}
            if acts[0].database:
                s_obj["database"] = acts[0].database
            s_obj["schema"] = acts[0].schema_literal or "{{ var('raw_dataset') }}"
            s_obj["tables"] = [
                {
                    "name": a.name,
                    **({"identifier": a.phys_name} if a.phys_name and a.phys_name != a.name else {}),
                    "description": a.description,
                }
                for a in acts
            ]
            sources_list.append(s_obj)
        else:
            sources_list.append({
                "name": sname,
                "description": f"Raw, append-only landing of source system {sname}.",
                "schema": "{{ var('raw_dataset') }}",
                "tables": [{"name": a.name, "description": a.description} for a in acts],
            })
    doc = {"version": 2, "sources": sources_list}
    return marker({"product": p.id, "implements": "land-immutable-raw"}, "#") + "\n" + \
        yaml.safe_dump(doc, sort_keys=False, allow_unicode=True, width=1000)


def schema_yml(p: Product, actions: list[Action]) -> str:
    models = []
    for a in actions:
        if a.kind in ("declaration", "assertion"):
            continue
        entry = {"name": a.name, "description": a.description}
        if a.columns and a.kind in ("table", "incremental"):
            entry["columns"] = [{"name": c, "description": s["description"],
                                 "policy_tags": [f"{{{{ var('{s['policy_tag_var']}') }}}}"]}
                                for c, s in a.columns.items()]
        models.append(entry)
    return marker({"product": p.id, "implements": "generate-artefacts"}, "#") + "\n" + \
        yaml.safe_dump({"version": 2, "models": models}, sort_keys=False, allow_unicode=True, width=1000)


def profiles_example(p: Product) -> str:
    dep = p.manifest.get("deployment") or {}
    envs = dep.get("environments") or {}
    if envs:
        outputs = {}
        for env_name, ecfg in envs.items():
            prefix = ecfg.get("dataset_prefix") or ""
            base_stg = (dep.get("datasets") or {}).get("staging", "")
            stg = (ecfg.get("datasets") or {}).get("staging") or f"{prefix}{base_stg}"
            outputs[env_name] = {
                "type": "bigquery", "method": "oauth",
                "project": ecfg.get("gcp_project") or dep.get("gcp_project"),
                "dataset": stg,
                "location": ecfg.get("region") or dep.get("region"),
                "threads": 4, "job_execution_timeout_seconds": 900,
            }
        default_target = "dev" if "dev" in outputs else next(iter(outputs))
        doc = {f"dpf_{p.id}": {"target": default_target, "outputs": outputs}}
    else:
        doc = {f"dpf_{p.id}": {"target": "dev", "outputs": {"dev": {
            "type": "bigquery", "method": "oauth", "project": dep.get("gcp_project"),
            "dataset": (dep.get("datasets") or {}).get("staging"), "location": dep.get("region"),
            "threads": 4, "job_execution_timeout_seconds": 900}}}}
    return "# Copy to ~/.dbt/profiles.yml (or set DBT_PROFILES_DIR). Generated by dpf.\n" + \
        yaml.safe_dump(doc, sort_keys=False)


GENERATE_SCHEMA = """{#- dpf: the dataset named in each model's config is used verbatim (no target prefix). -#}
{% macro generate_schema_name(custom_schema_name, node) -%}
  {%- if custom_schema_name is none -%}{{ target.schema }}{%- else -%}{{ custom_schema_name | trim }}{%- endif -%}
{%- endmacro %}
"""

ASSERT_POLICY_TAG = """{#- dpf: fail-closed runtime guard ensuring policy_tag_* vars are set during dbt run/build (offline dbt parse has execute=false). -#}
{% macro assert_policy_tag(var_name) -%}
  {%- if execute and var('enforce_policy_tags', true) and (var(var_name, '') | string | trim == '') -%}
    {{ exceptions.raise_compiler_error("dpf fail-closed: dbt var '" ~ var_name ~ "' is empty. Pass --vars from `terraform output policy_tags` before building tagged tables.") }}
  {%- endif -%}
{%- endmacro %}
"""

BQML_MODEL_MACRO = """{#- dpf: custom materialisation that executes CREATE OR REPLACE MODEL DDL directly. -#}
{% materialization bqml_model, adapter='bigquery' -%}
  {%- set target_relation = this.incorporate(type='table') -%}
  {% call statement('main') -%}
    {{ sql }}
  {%- endcall %}
  {{ return({'relations': [target_relation]}) }}
{%- endmaterialization %}
"""


def orchestration_md(p: Product) -> str:
    orch = p.manifest.get("orchestration") or {}
    tz = timezone(p)
    enforce_tags = bool((p.manifest.get("deployment") or {}).get("enforce_policy_tags", True))
    tags = ([f"policy_tag_{t['tag']}" for t in (p.manifest.get("governance") or {}).get("policy_tags", []) or []]
            if enforce_tags else [])
    vars_arg = (" --vars '{" + ", ".join(f"{t}: <terraform output>" for t in tags) + "}'") if tags else ""
    lines = [f"# Orchestration — {p.id} (dbt)", "",
             "dbt has no scheduler of its own. Run each schedule below from Cloud Composer, Cloud Run jobs "
             "or Workflows with the given cron, in the business timezone. `dbt build` runs every model's tests "
             "straight after the model and skips everything downstream of a failed blocking test; acceptance "
             "tests are excluded from scheduled runs.", "",
             "| Schedule | Cron | Timezone | Command |", "|---|---|---|---|"]
    for s in orch.get("schedules", []) or []:
        lines.append(f"| `{s['id']}` | `{s['cron']}` | {tz} | `dbt build --select tag:{s['id']} --exclude tag:acceptance{vars_arg}` |")
    lines += ["", "Acceptance (against the seeded fixture, never scheduled):", "",
              "```bash", f"dbt build --exclude tag:acceptance{vars_arg}", "dbt test --select tag:acceptance", "```", "",
              "Warn-level tests report but never skip downstream models.", ""]
    return "\n".join(lines)


def render(p: Product, g: ProductGraph, actions: list[Action]) -> dict[str, str]:
    _, source_map = _build_source_groups(g, actions)
    enforce_tags = bool((p.manifest.get("deployment") or {}).get("enforce_policy_tags", True))
    has_tagged = enforce_tags and any(a.columns and a.kind in ("table", "incremental") for a in actions)
    files = {
        f"{ROOT}/dbt_project.yml": project_yml(p),
        f"{ROOT}/profiles.yml.example": profiles_example(p),
        f"{ROOT}/macros/generate_schema_name.sql": GENERATE_SCHEMA,
        f"{ROOT}/models/sources.yml": sources_yml(p, g, actions),
        f"{ROOT}/models/schema.yml": schema_yml(p, actions),
        f"{ROOT}/orchestration.md": orchestration_md(p),
    }
    if has_tagged:
        files[f"{ROOT}/macros/assert_policy_tag.sql"] = ASSERT_POLICY_TAG
    if any(a.kind == "operations" for a in actions):
        files[f"{ROOT}/macros/materializations/bqml_model.sql"] = BQML_MODEL_MACRO
    for a in actions:
        if a.kind == "declaration":
            continue
        if a.kind == "assertion":
            files[f"{ROOT}/tests/{a.name}.sql"] = test_sql(g, a, source_map)
        else:
            files[f"{ROOT}/models/{a.subdir}/{a.name}.sql"] = model_sql(g, a, source_map, enforce_tags=enforce_tags)
    return files

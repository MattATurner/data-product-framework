---
id: ADR-020
title: Conversational Analytics agent plane grounded in BigQuery and Knowledge Catalog
status: accepted
date: '2026-11-20'
scope: platform
decides: conversational_agent
---

# ADR-020: Conversational Analytics agent plane grounded in BigQuery and Knowledge Catalog

## Context

Business consumers increasingly query published data products through natural-language
conversational interfaces rather than static dashboards alone. Without a governed,
specification-driven agent plane, ad-hoc conversational agents suffer from three failure
modes:

- **Ungrounded SQL generation:** agents guess table names, join keys, and metric
  formulas without consulting the product's declared grain, business glossary, or
  Knowledge Catalog metadata.
- **Governance bypass:** agents created outside the product's Terraform/IAM plane lack
  least-privilege bindings (`roles/geminidataanalytics.dataAgentUser`,
  `roles/cloudaicompanion.user`, `roles/bigquery.jobUser`) or diverge from BigQuery
  policy tags and row-level access policies.
- **Missing developer/operator tooling:** teams deploying conversational agents depend on
  the Google Data Cloud tools (Google Cloud Data Agent Kit / `data-cloud-plugins` for
  Gemini CLI and IDE workflows, plus the `google-cloud-geminidataanalytics` SDK), which
  may not be pre-installed on a fresh workstation or CI runner.

## Decision

1. **DPF retains deterministic design authority.**
   Products may declare an optional `conversational_agent` block in `product.yaml`
   citing `brd_requirement_id` or `implements: deploy-conversational-agent`.
   `dpf generate` deterministically renders four `generated/<product>/agent/` artefacts
   (`agent-spec.json`, `data-agent-api.json`, `system-instruction.md`,
   `eval-questions.json`) and least-privilege IAM bindings in
   `generated/<product>/terraform/agent_iam.tf` so build digests (`MANIFEST.json`) and
   golden snapshots remain byte-identical.
2. **Grounding in BigQuery and Knowledge Catalog.**
   Deployed Conversational Analytics agents (`geminidataanalytics.googleapis.com`)
   ground exclusively against the product's declared BigQuery consumption/output ports
   (`bigquery_table`, `bigquery_view`, `materialized_view`), compiled `glossary.yaml`
   definitions, and Knowledge Catalog aspects (`catalog-registration.json`). Changes to
   `conversational_agent` ports, instructions, or grounding options invalidate
   `semantic_digest()` and require fresh business sign-off.
3. **Google Data Cloud tools dependency & automatic installation at initial deploy.**
   Layer-0 bootstrap (`bootstrap/deploy.sh`, `bootstrap/deploy-existing-project.sh`,
   `bootstrap/install-data-cloud-tools.sh`) and `dpf agent deploy` check for Google
   Data Cloud tools (`bigquery-conversational-analytics` / `bigquery-data-analytics`
   Gemini CLI extensions, `data-agent-kit-plugin` for Antigravity/Claude Code, and the
   `google-cloud-geminidataanalytics` Python SDK) and install any missing components
   non-interactively at initial deploy time (unless explicitly skipped).
4. **Tier-3 managed agent deployment and verification.**
   `dpf agent deploy` validates the product build first, upserts the `DataAgent`
   resource against `geminidataanalytics.googleapis.com/v1beta` with AIP-134
   `updateMask`, `x-goog-user-project`, and LRO polling, and `dpf agent verify` checks
   that the live agent's `publishedContext` matches `agent/data-agent-api.json`.

## Consequences

- Data products can expose governed natural-language Q&A alongside BigQuery tables,
  Knowledge Catalog entries, and Looker dashboards under the same G0–G4 gates.
- Existing products without a `conversational_agent` block emit zero `agent/` or
  `terraform/agent_iam.tf` artefacts.
- Fresh workspaces automatically receive the required Google Data Cloud tools and APIs
  (`geminidataanalytics.googleapis.com`, `cloudaicompanion.googleapis.com`) during
  initial Layer-0 deployment or first `dpf agent deploy`.

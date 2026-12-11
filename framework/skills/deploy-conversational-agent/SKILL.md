---
name: deploy-conversational-agent
description: Generate, deploy, and verify a Conversational Analytics data agent (geminidataanalytics.googleapis.com) grounded in BigQuery output ports and Knowledge Catalog glossaries, ensuring Google Data Cloud tools are installed at deploy time.
metadata:
  dpf:
    skill_id: deploy-conversational-agent
    stage: publish
    scope: product
    selects_when:
      product.conversational_agent.enabled: [true]
    implements: deploy-conversational-agent
    consumes:
    - product-manifest.v1
    - data-product.v1
    produces:
    - conversational-agent.v1
    tool_tier: 3
    tool: conversational-analytics-api
    adr: ADR-020
    gcp:
    - BigQuery
    - Knowledge Catalog
    - Conversational Analytics API
    needs:
    - natural_language_query
    - data_qa
---

# Deploy Conversational Agent

```bash
dpf generate <product>                  # renders generated/<product>/agent/*
dpf agent check-tools --install         # ensures Google Data Cloud tools are installed
dpf agent deploy <product> --env prod   # validates build, installs missing tools, upserts DataAgent
dpf agent verify <product> --env prod   # verifies live DataAgent matches agent/data-agent-api.json
```

| Output | Contents |
|---|---|
| `agent/agent-spec.json` | Canonical DPF `conversational-agent.v1` specification grounded in BigQuery output ports and business glossary terms |
| `agent/data-agent-api.json` | Conversational Analytics API (`geminidataanalytics.googleapis.com/v1beta`) `DataAgent` request payload |
| `agent/system-instruction.md` | Compiled plain-English system instruction with product purpose, declared grains, and glossary terms |
| `agent/eval-questions.json` | Grounded `conversational-agent-eval.v1` verification questions linked to BRD requirement IDs |

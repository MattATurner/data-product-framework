# Contributing to Data Product Framework (DPF)

Contributions are welcome — from new methodology packs and engine adapters to bug fixes, documentation improvements, and behavioural evals.

## Development Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

## Required Verification Before Opening a Pull Request

Run the full offline verification suite (identical to `.github/workflows/ci.yml`):

```bash
dpf check --all --gate G3
dpf generate --all --check --no-write
dpf eval
pytest
```

If your change intentionally alters generated outputs, regenerate and review the golden diff:

```bash
dpf generate --all --update-golden --no-write
git diff tests/golden/
```

## Contribution Guidelines

1. **Specs are the source of truth:** Never hand-edit files inside `generated/` or `tests/golden/`. Update the generators or product manifests, regenerate, and inspect the golden diff.
2. **Preserve DPF golden rules:** Keep BRDs free of modelling/technology vocabulary, cite requirement IDs or platform capabilities on every design element, and never fabricate G4 evidence.
3. **Follow the tool-tier policy:** Prefer Tier 1–3 MCP servers and managed APIs where they cover the capability (`registry/mcp_servers.yaml`); Tier 5 bespoke code requires an ADR.
4. **Use current Google Cloud product names in prose:** Say **Knowledge Catalog**, **Gemini Platform**, and **BigQuery sharing** (`dpf lint` checks this automatically). Keep legacy API/Terraform identifiers inside code spans.
5. **No secrets or environment-specific data:** Never commit personal paths, emails, live GCP project IDs/numbers, `terraform.tfstate`, or `terraform.tfvars`.

---
name: register-knowledge-catalog
description: Register the Data Product, Data Assets, AccessGroups, Glossary terms, aspects, and Data Domain binding in Knowledge Catalog using generated Terraform (`catalog.tf`), Knowledge Catalog MCP, and `dpf catalog register`.
metadata:
  dpf:
    skill_id: register-knowledge-catalog
    stage: register
    scope: product
    implements: register-catalog-metadata
    consumes:
    - data-product.v1
    produces:
    - catalog-registration.v1
    tool_tier: 1
    tool: knowledge-catalog-mcp
    needs:
    - catalog_entries
    - aspects
    - entry_links
    gcp:
    - Knowledge Catalog
---

# Register in Knowledge Catalog

Publishing a governed Data Product into Knowledge Catalog spans two complementary surfaces:

1. **Declarative Terraform (`generated/<product>/terraform/catalog.tf` & `quality.tf`):**
   - Provisions the first-class Knowledge Catalog **Data Product** (`google_dataplex_data_product`) with `owner_emails` and consumer `access_groups`.
   - Attaches each BigQuery output port as a **Data Asset** (`google_dataplex_data_product_data_asset`) with `access_group_configs` once tables exist (`enable_post_build_resources = true`).
   - Optionally provisions domain **Business Glossary & Terms** (`google_dataplex_glossary*` when `manage_glossary = true`) and publishes **Data Quality Scorecards** (`catalog_publishing_enabled = true`).
2. **Domain Binding, Entry Links & Aspects (`dpf catalog register` / Knowledge Catalog MCP):**
   - Binds the Data Product into the **pre-existing enterprise Knowledge Catalog Data Domain** declared in the BRD and `registry/domains.yaml` (creating a domain only when `create_if_missing: true` or `--create-domain` is explicitly opted in).
   - Attaches Business Glossary terms to BigQuery columns (`Schema.<column>`) via `definition` EntryLinks and attaches product aspects using the Tier-1 Knowledge Catalog MCP server (`https://dataplex.googleapis.com/mcp`) or `dpf catalog register <product>`.

## Inputs

- `generated/<product>/terraform/catalog.tf` and `quality.tf`
- `generated/<product>/catalog-registration.json` (contract `catalog-registration.v1`): Data Domain binding, Data Product, Data Assets, AccessGroups, Glossary terms, required aspects, lineage edges, BRD/TDD/semantics links.

## Steps

1. Apply `terraform/` with `product_owner_email` set to create the Data Product and datasets.
2. Run the first Dataform or dbt build, then apply `terraform/` with `enable_post_build_resources = true` to attach every output port Data Asset and activate Knowledge Catalog Data Quality Scorecards.
3. Run `dpf catalog register <product> --dry-run` to inspect the Data Domain binding and column glossary link plan, then execute `dpf catalog register <product>` (or use Knowledge Catalog MCP for entry/aspect/link upserts).
4. Only after **G4 passes**, run `dpf catalog register <product> --publish` to mark the product `published` in Knowledge Catalog.

## Must

- Bind to the existing enterprise Data Domain resolved from the BRD and `registry/domains.yaml`; never silently create duplicate domains per product.
- Block publication when a required aspect is missing.
- Never register a product as `published` before G4 passes (`dpf catalog register --publish` enforces this automatically).

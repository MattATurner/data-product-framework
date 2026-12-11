# Data Product Framework (DPF)

A spec-driven, composable data engineering toolkit for building **data products** on
Google Cloud. Product specifications live beside each product (`products/<id>/specs/`), platform
capability specs live under `framework/specs/`, and a small Python CLI, `dpf`, checks a machine
gate at every stage and generates everything that can be generated.

![Operating model — 6 human-gated steps. A one-time Opportunity Funnel enters Step 01 Prioritise (Funded Use-Case Brief), crosses the Portfolio Gate into the continuous product lifecycle: Step 02 Describe (Business Requirements Doc) -> G0 Validate Rubric -> Step 03 Design (Design & 1-Page Playback) -> G1 Verify Playback -> Step 04 Build (Compiled Pipelines & BI) -> G2–G3 Deterministic Build -> Step 05 Accept (Attested Live Data Product) -> G4 Published Live -> Step 06 Monitor & Evolve (Live SLA Status & Change Brief), with the Virtuous Loop returning amendments directly to Step 02.](docs/images/dpf-lifecycle.svg)

The cycle runs across **six human-gated steps**. **Discover & Prioritise** starts before the
BRD: the business describes each candidate use case, scores it for value and ease, and
chooses what to build, with the [templates](framework/templates/README.md). The `assess-use-case`
agent skill checks each filled use case against its template before the panel scores it.
**Describe** captures the funded need in plain business English, **Design** grounds it in
organisational context and locks business playback sign-off to a semantic digest, **Build**
composes skills and generates every cloud plane into a reviewed golden copy, **Accept**
proves live outcomes and domain attestations per build digest, and **Monitor** watches
working-hours SLAs so every subsequent change goes round the same gates and leaves new
evidence.

The **data product is the atomic unit**. Every BRD scopes one, every TDD resolves one,
every artefact traces back to one of its requirements.

## What each gate proves

| Step | Gate | Passes when | Command |
|---|---|---|---|
| **1. Discover & Prioritise** | Portfolio | Candidate use case is complete (`assess-use-case`) and scored for value and ease | [templates](framework/templates/README.md) |
| **2. Describe** | **G0** | The BRD answers the rubric, is approved (with digest-bound `specs/brd/signoff.yaml` and separation of duties per `ADR-021`), and uses no modelling vocabulary | `dpf brd validate <product>` · `dpf brd signoff <product>` |
| **3. Design** | **G1** | The TDD and manifest resolve every active requirement; methodology, grain and history are justified; the business sign-off matches the semantic digest | `dpf check <product> --gate G1` (or `--gate design`) |
| **4. Build** *(Compose)* | **G2** | Each stage selects a skill and an implemented engine adapter; every business scenario (AX) maps to an acceptance test (AT) | `dpf check <product> --gate G2` (or `--gate compose`) |
| **4. Build** *(Generate)* | **G3** | Artefacts generate deterministically, match the reviewed golden copy, and every requirement reaches a decision, an artefact and a test | `dpf check <product> --gate G3` (or `--gate build`) |
| **5. Accept** | **G4** | Every test and human attestation has passing evidence for the **current** build digest | `dpf check <product> --gate G4` (or `--gate accept`) |
| **5b. Publish** | Catalog | Product binds to its pre-existing Knowledge Catalog Data Domain (`registry/domains.yaml`), registers assets, and publishes only after G4 passes | `dpf catalog register <product>` · `dpf catalog verify <product>` |
| **6. Monitor** | Day 2 | The deployed product meets its observability policy; a breach opens a change brief under `changes/` | `dpf monitor <product>` |

Gates are cumulative (`--gate G3` or `--gate build` runs G0–G3), and accept either the number (`G0`–`G4`) or the stage name (`describe`/`define`, `design`, `compose`, `build`, `accept`/`test`). Exit code 0 means pass, 1 fail, 2 usage error, and `--json` gives a machine-readable report, so the same commands run locally and in CI.

**What is a golden copy?** A [golden copy](tests/golden/README.md) (`tests/golden/<product>/`) is the committed, human-reviewed snapshot of `dpf generate` output. At G3, `dpf` builds the product twice in memory to prove generation is deterministic, then compares the output against `tests/golden/<product>/` so any unintended change to generated SQL, Terraform or tests is caught in pull-request review.

**What is a Goldfish check?** Deterministic gates (`dpf check`) prove schema conformance, vocabulary rules, traceability and byte-identical generation, but they cannot catch semantic blind spots when the *same* long-lived coding-agent session interviews the business, resolves the TDD, writes `semantics.md` (`playback.md`) and authors custom SQL. Borrowing from Google's [Elephant-Goldfish Model](https://github.com/google/elephant-goldfish-model), DPF pairs **the Elephant** (your context-rich session that remembers every requirement and trade-off) with **Goldfish checks** ([`.agents/skills/goldfish-verify`](.agents/skills/goldfish-verify/SKILL.md))—fresh, zero-context subagents handed *only* the artefacts under test and none of the conversation:

- **G0 · Describe** — reads `checks.json` or the draft BRD cold to flag vague measures and disguised design choices that slipped past the static word list.
- **G1 · Design** — reads *only* `product.yaml` and `products/<id>/sql/*.sql` (never the BRD or `semantics.md`) to reconstruct a blind business-language playback (`generated/<id>/goldfish-playback.md`), surfacing silent design drift before `dpf signoff`.
- **G3 · Build** — audits custom SQL and acceptance queries cold for offline traps (`HAVING` alias collisions, grain-multiplying joins, vacuous zero-row assertions) that `compile` and `parse` cannot see before updating `tests/golden/`.

## Quick start

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install '.[dev]'                        # installs `dpf` (use `pip install -e '.[dev]'` if editing dpf itself;
                                            # add [gcp] for live tests/monitoring, or `make install` for CI hash pins)

dpf check --all --gate G3                   # both worked examples, G0 to G3: all pass (also accepts `--gate build`)
dpf generate sales_performance              # writes generated/sales_performance/
dpf trace sales_performance --print         # requirement -> decision -> element -> artefact -> test -> evidence
dpf test plan sales_performance             # every test case and what it satisfies
dpf catalog register sales_performance --dry-run  # preview Knowledge Catalog Data Domain & Data Product binding
dpf check sales_performance --gate G4       # fails honestly until deployed and tested live (`dpf test run --live`)
dpf monitor sales_performance --evidence tests/evals/monitor-breach/run-evidence.json
dpf eval                                    # 26 behavioural evals
make ci                                     # what CI runs
```

Starting a new workspace or cloud environment (`bootstrap/deploy.sh`):

- **Agentic fast path**: click **Use this template** on GitHub, open the repo in Gemini CLI, Antigravity, Claude Code, or Cursor, and run `@bootstrap/onboarding-prompt.md` for a guided 5-question setup.
- **Two-layer separation**: **Layer 0** (`bootstrap/terraform/`, run once per environment) provisions or attaches to your Google Cloud project; **Layer 1..N** (`generated/<product>/terraform/`, owned by `dpf generate`) remains 100% compiled per data product.

```bash
# 1a. New GCP project — Workshop / Demo mode (keeps worked examples & re-stamps goldens)
./bootstrap/deploy.sh \
  --project-id my-dpf-demo \
  --region us-central1 \
  --timezone UTC \
  --relax-domain-policy

# 1b. New GCP project — Clean customer workspace (strips worked examples & demo decks first)
./bootstrap/deploy.sh \
  --clean-examples \
  --project-id acme-dpf \
  --region us-central1 \
  --timezone America/New_York

# 2. Existing customer GCP project (non-Org-Admin: skips project creation & Org Policies)
./bootstrap/deploy-existing-project.sh \
  --clean-examples \
  --project-id my-existing-gcp-project \
  --region us-central1 \
  --timezone Europe/London

# 3. Offline-only hydration or fresh local scaffold (no Terraform / cloud credentials needed)
python3 bootstrap/hydrate_workspace.py --offline --region us-central1 --timezone UTC
dpf init ../my-workspace                    # copies framework + bootstrap/ with zero example material
```

What `bootstrap/deploy.sh` automates end-to-end (full flag reference in [`bootstrap/README.md`](bootstrap/README.md)):

1. **Identity, Org/Folder & Billing auto-discovery** — detects your active `gcloud` user, 12-digit Organization ID (or accepts `--org-id` / `--folder-id`), and open Billing Account (`--billing-account`), appending a 4-char collision-free suffix to the project ID by default (`--no-random-suffix` for exact IDs; `--yes` / `-y` for non-interactive runs).
2. **Keyless Layer-0 foundation** — batch-enables required Google Cloud APIs (BigQuery, BigQuery Data Policy, BigQuery sharing, BigQuery Data Transfer, Data Catalog, Dataform, Knowledge Catalog, Logging, Monitoring, Storage, IAM), configures keyless Service Account Impersonation (`dpf-deployer@<project>.iam.gserviceaccount.com` — zero exported JSON keys), provisions Google-managed service identities plus `dataform-runner` and `dpf-monitor` service accounts, creates the `gs://<project>-dpf-state` bucket and initial Dataform repository (`--dataform-repo`), and backs up `tf-output.json` and `terraform.tfstate` to GCS.
3. **Workspace & golden-copy hydration (`bootstrap/hydrate_workspace.py`)** — prompts once on first run for an optional Presentation Server URL (`--presentation-server-url` / `DPF_PRESENTATION_SERVER_URL`, plus `--fhd-server-url` / `DPF_FHD_SERVER_URL`), writes resolved IDs and service accounts into `registry/agent-config.json` and `registry/platform-defaults.yaml`, pre-populates `examples/sales_performance/terraform/terraform.tfvars` (when examples are retained), and re-stamps worked-example golden copies (`dpf generate --all --update-golden`) so `dpf check --all --gate G3` passes immediately for your project, region, and timezone.

## How it fits together

![Plain-English Intent + Organisational Context -> Four Synchronised Cloud Outcomes](docs/images/dpf-context-compiler.svg)

| Plane | Decides | Where |
|---|---|---|
| **Bootstrap (Layer 0)** | One-time Google Cloud project creation (or existing-project attachment), API enablement, keyless SA impersonation, state bucket, and workspace hydration | `bootstrap/` |
| **Specs** | What the business needs (BRD) and how it is met (TDD, `playback.md`, sign-off), plus platform capability rules | `products/<id>/specs/`, `framework/specs/` |
| **Templates** | Which use cases go ahead (scored and chosen before any BRD), and the starting shape of each Define and Design document | `framework/templates/` |
| **Manifest** | The resolved design: sources, models, grain, history, quality, ports, schedules, governance, observability | `products/<id>/product.yaml` |
| **Methodology** | What *shape* the data takes. Optional and pluggable: [`direct`](framework/methodologies/direct/METHODOLOGY.md) (default: stage, type and expose business views/tables directly with declared grain—no star-schema ceremony) or [`kimball`](framework/methodologies/kimball/METHODOLOGY.md) (conformed dimensions and facts) | `framework/methodologies/` |
| **Engine adapters** | What runs the transforms: Dataform and dbt implemented; Dataflow and Spark planned | `framework/engines/` |
| **Skills** | 30 composable platform & pipeline stage skills, selected per stage by `selects_when` | `framework/skills/`, `framework/methodologies/*/skills/` |
| **Agent skills** | Which skills a coding agent loads: the 12 framework skills wired in `.agents/skills.json` plus 2 workspace-only skills (`assess-use-case` and `goldfish-verify`) | `.agents/` |
| **Contracts** | 27 JSON Schemas (Draft 2020-12) for every handoff, from BRD and digest-bound G0/G1 sign-offs to foundation bindings, Knowledge Catalog registration, semantic layers and run evidence | `framework/contracts/` |
| **Generators** | Manifest + SQL bodies → Dataform or dbt, LookML views/explores/dashboards, Terraform (including `catalog.tf` Knowledge Catalog Data Products & Data Assets), tests, docs | `dpf/generate/` |

What one manifest generates, per product: the engine project (staging with quarantine
and reject views, Type 1/2 dimensions, facts, gold views, grain / history / reject-gate /
acceptance assertions), Terraform (datasets, access, policy tags and masking, BigQuery
sharing, Knowledge Catalog Data Products, Data Assets, Business Glossary terms & quality
scans, orchestration, freshness and volume checks, alerts, control tables), contract
documents, `test-spec.json` and a `MANIFEST.json` whose build digest binds test evidence to
exactly this build.

## Core rules

1. **The BRD contains no modelling vocabulary.** A business SME writes it. Grain, history
   and conformance are *derived* in the TDD and played back in `semantics.md`, which the
   business signs. The signature is bound to a digest, so editing the semantics voids it.
2. **A methodology is a cost paid for a benefit.** `direct` is the default. Departing from
   it needs an ADR, and G1 compares the choice with what the BRD signals recommend:
   figures that must agree with another team, or past figures that keep the values that
   applied at the time.
3. **Prefer MCP servers and existing agents over bespoke code.** Every skill declares a
   tool tier; `dpf lint` fails tier 4–5 work that a tier 1–3 server covers, and bespoke
   code must cite an ADR.
4. **Nothing is built that cannot be traced to a requirement**, and nothing is accepted
   without evidence for the build being accepted.
5. **Generated artefacts are never edited by hand.** Change the inputs, regenerate, and
   review the golden diff. When source data is messy, write custom SQL cleansing, casting
   and joins in `products/<id>/sql/*.sql`; `dpf` wraps your SQL with deduplication,
   quarantine routing and assertions.

## Common design questions

- **Why `product.yaml` instead of writing dbt or Dataform directly?** One rule in
  `product.yaml` (such as a quarantine rule `QR-1` or policy tag `PT-1`) coordinates
  multiple planes at once: it generates the staging `_valid` and `_rejects` views and
  blocking assertion in Dataform or dbt, the datasets, IAM grants, policy tags and
  Knowledge Catalog quality scans in Terraform, the G4 test case, and the requirement trace
  matrix. Meanwhile, messy source cleansing stays in plain SQL (`products/<id>/sql/*.sql`),
  so you never lose SQL control.
- **How does DPF relate to existing observability (Slack, PagerDuty) and engine tests?**
  DPF generates Cloud Monitoring alert policies wired to your existing Slack or PagerDuty
  notification channel (`var.alert_channel`) and compiles automated acceptance SQL into
  native Dataform assertions or dbt tests. What DPF adds is **business-calendar evaluation**
  (for example, checking freshness only during Perth working hours), **attestations** for
  checks SQL cannot prove, and **requirement traceability** so a breach can open a pre-filled
  structured change brief (`dpf monitor --open-change`, written to `changes/`) naming the exact BRD requirement at risk.
- **How are product specifications structured and validated?** Each product co-locates its
  business-language BRD (`products/<id>/specs/brd/spec.md` + `brd.yaml`) and technical TDD
  (`products/<id>/specs/tdd/spec.md` + `playback.md` + `signoff.yaml`) right beside
  `product.yaml`, while platform capability specs live in `framework/specs/<capability>/spec.md`.
  Specs use a lightweight Markdown grammar (`## Purpose`, `## Requirements`, `### Requirement:`
  with `SHALL`/`MUST`, `#### Scenario:` with bold `WHEN`/`THEN` steps, and traceable metadata
  lines such as `**ID:** R-1` and `**Decision:** D-3`), enforced natively by `dpf validate`
  alongside machine gates G0–G4 — with zero external Node/npm specification CLI required.
- **How does DPF integrate with Dataform's native Data Engineering Agent?** DPF keeps
  control-plane semantics, cross-plane orchestration and gate enforcement outside the engine,
  treating Dataform's native agent as a bounded Tier 3 leaf worker ([ADR-017](docs/adr/ADR-017-engine-native-agents.md))
  for messy source SQL wrangling, runtime failure diagnosis and rapid prototyping
  (`dpf proto import-dataform <product> --from <dir>`). Every Dataform build emits a
  deterministic `dataform/GEMINI.md` guardrail file, attaches BigQuery table labels for
  Knowledge Catalog discovery, and disables hourly auto-release schedules on governed
  products so unreviewed console edits cannot silently reach production.
- **How does DPF govern Looker Explores and Dashboards — including when a Looker request
  arrives after the BigQuery foundation already exists?** LookML views, surrogate-key
  Explores, aggregate-awareness tables and Stephen Few `.dashboard.lookml` dashboards are
  first-class governed artefacts ([ADR-018](docs/adr/ADR-018-looker-semantic-and-presentation-plane.md)).
  Products can be **coupled** (generating Dataform/dbt + LookML in one lifecycle, like
  `sales_performance`) or **decoupled** (`upstream:` binding an existing DPF product or a
  pre-existing BigQuery dataset from `registry/foundations.yaml` with zero `sources` or
  `staging` ceremony, plus optional thin `gold` views). G1 blocks Looker PDTs unless backed
  by an ADR, enforces surrogate-key joins on SCD2 dimensions, checks field resolution across
  Explores and tiles, and enforces zero-baseline bars; `dpf proto import-looker <product> --from <dir>`
  imports existing LookML projects into prototype mode.
- **How does DPF publish data products into pre-existing Knowledge Catalog Data Domains?**
  Enterprise Data Domains usually already exist under a Domain Owner before any individual
  data product is built. DPF threads domain ownership end-to-end: declare your existing
  domains once in `registry/domains.yaml` (with `knowledge_catalog_domain_id`, `owner`,
  `owner_email_var`, and `create_if_missing: false` by default), validate the BRD's `domain`
  against that registry at G0 and enforce BRD-to-manifest owner parity at G1, generate
  native `catalog.tf` Terraform resources (`google_dataplex_data_product`,
  `google_dataplex_data_product_data_asset` gated by `enable_post_build_resources`, and
  optional `google_dataplex_glossary*`), and run `dpf catalog register <product>` /
  `dpf catalog verify <product>` to bind the product into its existing Knowledge Catalog
  Data Domain, attach aspects/entries, and gate `--publish` strictly on a green G4.
- **How does DPF ensure enterprise governance (PII, data contracts, purpose-based access,
  retention) without reinventing a governance platform?** DPF acts as the deterministic
  build-time factory and defines a symbiotic contract with the optional Agentic Data
  Governance Framework (`AGF` / `ADG-00`, [ADR-019](docs/adr/ADR-019-symbiotic-agentic-governance-framework.md))
  using Knowledge Catalog as the shared contract bus. This repository ships the build-time
  checks and contract payloads: when `governance.agf.enabled: true` is set in `product.yaml`,
  G1 enforces compile-time policy-tag coverage on `RESTRICTED` columns, blocks `RESTRICTED`
  columns from external BigQuery sharing ports, validates sovereign deployment regions, and
  emits all seven canonical `ADG-00` Single-Writer Aspect payloads in
  `catalog-registration.json`. The continuous run-time estate guardian agents
  (`ADG-01`–`ADG-05`) are an optional companion runtime architecture deployed separately.

  ![How the Data Product Framework (DPF) and Agentic Governance (AGF) Work Together](docs/images/dpf-agf-symbiosis.svg)
- **How does work pass across business and engineering roles without forcing SMEs into Git?**
  DPF is **self-contained for standalone Git/CLI/CI adoption**: `dpf brd signoff`, `dpf signoff`,
  `dpf test attest`, `registry/roles.yaml`, and SHA-256 digest-bound separation-of-duties
  checks all run locally with zero external services. For larger organisations that want
  non-technical approvers out of Git, [ADR-021](docs/adr/ADR-021-multi-role-orchestration-and-decision-ledger.md)
  documents an **optional companion three-plane reference architecture** (deployed separately
  outside this repository):
  1. **Gemini Enterprise (Business Glass):** Optional role-scoped ADK agents
     (`use_case_readiness`, `brd_facilitator`, `dpf_approval_agent`) for business intake,
     plain-English BRD authoring, G0/G1 approvals, parallel G4 attestations, and Day-2
     consumption via the published Conversational Analytics Data Agent
     ([ADR-020](docs/adr/ADR-020-conversational-analytics-agent-plane.md)).
  2. **Companion Serverless Control Plane Spine:** Optional Cloud Workflows, Cloud Firestore
     Native, and BigQuery decision ledger enforcing SSO identity, non-linear G1→G0 bounces,
     and Git contract projections (`specs/brd/signoff.yaml`, `specs/tdd/signoff.yaml`,
     `evidence/`).
  3. **Engineering Factory (IDE / coding agent + `dpf` CLI):** Works from TDD resolution
     through `dpf generate`, live deployment, `dpf catalog register`, and G4 verification.

  ![Three-Plane Multi-Role Operating Model — Gemini Enterprise, Serverless Control Plane, and Antigravity](docs/images/dpf-control-plane-operating-model.svg)

## Template or example?

| | Paths |
|---|---|
| **Template** (copied by `dpf init`) | `AGENTS.md` (+ agent symlinks), `bootstrap/` (Layer-0 Terraform + onboarding), `.agents/` (skill wiring, `assess-use-case`, `goldfish-verify`); `framework/` (`contracts/`, `specs/`, `project.md`, `methodologies/`, `engines/`, `skills/`, `templates/`); `registry/`, `products/README.md`, `docs/adr/`, `docs/user-guide.md`, `dpf/`, `pyproject.toml`, `Makefile`, `LICENSE`, `.gitignore`, `.github/` (CI + hash-locked requirements), contract tests, eval and golden READMEs |
| **Example** (not copied) | `examples/` (`customer_orders/`, `sales_performance/`, `use-case-portfolio/`, `registry/`), `tests/golden/*`, `docs/fhd/`, `docs/presentation/`, `docs/training/`, and `docs/demo-walkthrough.md` |

**`registry/` ships without project content by design**: the data-domain (`domains.yaml`),
source-system, glossary, entity, conformance, and role-binding catalogues are empty, so a
new project never inherits someone else's. The examples declare `registry_overlay: examples/registry`
in their manifests and read that overlay without changing `registry/`. Framework configuration
ships populated: `platform-defaults.yaml` and `agent-config.json` (hydrated automatically by
`bootstrap/deploy.sh` or `bootstrap/hydrate_workspace.py` with your project ID/number, region,
business time zone, service accounts, state bucket, and optional Presentation/FHD Server URLs),
the BRD rubric and vocabulary (`brd-rubric.yaml`, `brd-vocabulary.yaml`), and the MCP catalogue
(`mcp_servers.yaml`).

## Worked examples

| | `customer_orders` | `sales_performance` |
|---|---|---|
| Path | `direct` | Kimball silver, `direct` gold |
| Source | object-store CSV | on-premises PostgreSQL 16 (`pg_local`), 15-min outbound watermark extract (ADR-015) |
| Define | none | UC-SALES-001: use case, scorecard (a quick win), prioritisation and BRD as filled PDFs |
| BRD | BRD-SALES-001 @ 1.1.0 | BRD-SALES-002 @ 1.2.0 |
| Shows | the minimum: every gate, no modelling ceremony | Type 2 history, quarantine + reject gate (R-11), masking (R-12), partner sharing (R-13), Knowledge Catalog domain & product registration, LookML Explore + dashboard (ADR-018), monitoring |

UC-SALES-001 ([`examples/sales_performance/define/`](examples/sales_performance/define/README.md))
was written after the product to show the chain from use case to design, so its scores are
illustrative. [`examples/use-case-portfolio/`](examples/use-case-portfolio/README.md) scores
the three use cases of the seed template on the same scorecard.

`sales_performance` also shows the framework catching a real constraint: the source cannot
be reached inbound from Google Cloud, so the 15-minute freshness requirement was **raised
back to the business** rather than quietly downgraded. They accepted hourly, and the BRD
moved to 1.1.0 with the reason recorded. See `examples/sales_performance/RUNBOOK.md`.

**Status of the examples:** G0–G3 pass for both (`dpf check --all --gate G3`). Neither example
ships pre-recorded sandbox G4 evidence (`examples/sales_performance/evidence/README.md`), so
`dpf check --all --gate G4` fails honestly until you deploy to your own Google Cloud project
and execute `dpf test run <product> --live` plus human attestations (`dpf test attest`). The
example sign-offs in `specs/brd/signoff.yaml` and `specs/tdd/signoff.yaml` use illustrative
`@example.com` principals paired with `examples/registry/roles.yaml`.

## Verified with the real tools

The Layer-0 bootstrap Terraform, the golden copies, and the example Terraform wrapper are checked in CI
(`.github/workflows/ci.yml`, pinned tool versions): Terraform 1.9.8 `fmt -check` and `validate`
(`bootstrap/`, all three golden modules, and the example wrapper), Dataform CLI 3.0.71 `compile`
(both products, 0 errors), dbt 1.12.5 `parse` (the dbt rendering of `sales_performance`), shell
syntax verification (`bash -n`), and LookML view/Explore/dashboard validation across every
semantic-layer golden copy.

## What DPF does not cover yet (Roadmap)

DPF is production-minded for batch BigQuery + Dataform/dbt + LookML + Knowledge Catalog data
products, and intentionally transparent about capabilities not yet implemented in this repo:

- **Streaming & CDC engines:** Dataflow and Spark engine adapters are declared in
  `framework/engines/` as stubs; built-in production CDC/streaming pipeline generation is planned.
- **Additional modelling packs:** Data Vault 2.0, bridge/hierarchy tables, and periodic/accumulating
  snapshot facts are not yet implemented (only `direct` and Kimball `transaction` facts compose today).
- **Row-Level Security (RLS) & CMEK:** Column-level policy tags and dynamic masking are generated
  natively, while BigQuery Row-Level Access Policies and Customer-Managed Encryption Keys (CMEK)
  are planned extensions.
- **FinOps budgets & automated breaking-change deprecation:** Cost-attribution labels are emitted,
  while slot/bytes budget enforcement and automated v1→v2 deprecation windows are not yet automated.
- **GitOps CD promotion & companion runtimes:** Multi-environment CI/CD promotion pipelines, the
  `ADR-021` serverless Control Plane, and the `ADR-019` `ADG-01`–`ADG-05` runtime estate guardians
  are companion architectures outside this repository.

## Documentation

| | |
|---|---|
| **Technical whitepaper** | [`docs/presentation/dpf-whitepaper.html`](docs/presentation/dpf-whitepaper.html) (open from disk, or `{presentation_server_url}/p/dpf-whitepaper` when configured in `registry/agent-config.json`) |
| **User guide & Demo walkthrough** | [`docs/user-guide.md`](docs/user-guide.md), [`docs/demo-walkthrough.md`](docs/demo-walkthrough.md), and [`bootstrap/README.md`](bootstrap/README.md) |
| **Define and Design templates** | [`framework/templates/README.md`](framework/templates/README.md): use case, scorecard, prioritisation, BRD or PRD (fillable PDFs); TDD, semantics, manifest and ADR (Markdown and YAML) |
| **Define worked examples** (filled PDFs) | UC-SALES-001: [use case](examples/sales_performance/define/use-case.pdf), [scorecard](examples/sales_performance/define/scorecard.pdf), [prioritisation](examples/sales_performance/define/prioritisation.pdf), [BRD](examples/sales_performance/define/brd.pdf). The seed's three use cases: [scorecard](examples/use-case-portfolio/scorecard.pdf), [prioritisation](examples/use-case-portfolio/prioritisation.pdf) |
| **Presentation** | [`docs/presentation/index.html`](docs/presentation/index.html) (open from disk) |
| **2-Day Enablement Course** | [`docs/training/README.md`](docs/training/README.md): role-split curriculum for Business Leaders (Track A) and Architects/Engineers (Track B), [`student-preflight.md`](docs/training/student-preflight.md), [`labs-workbook.md`](docs/training/labs-workbook.md), [`facilitator-guide.md`](docs/training/facilitator-guide.md), and Day 1 / Day 2 HTML decks |
| **Connecting an on-premises source** | [`docs/local-source-connectivity.md`](docs/local-source-connectivity.md) |
| **Agent rules & platform context** | [`AGENTS.md`](AGENTS.md) and [`framework/project.md`](framework/project.md) |
| **Functional Hierarchy (`DPF-00`)** | [`docs/fhd/DPF_Functional_Hierarchy_Dictionary.md`](docs/fhd/DPF_Functional_Hierarchy_Dictionary.md) and [`docs/fhd/dpf-data-product-framework-fhd.html`](docs/fhd/dpf-data-product-framework-fhd.html) (open from disk) |
| **Decisions** | [`docs/adr/`](docs/adr/README.md) |
| **Contributing & Security** | [`CONTRIBUTING.md`](CONTRIBUTING.md), [`SECURITY.md`](SECURITY.md), [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md), and [`LICENSE`](LICENSE) |

## Repository structure & `DPF-00` capability map

The root is organised into **eight clean directories** (plus `.agents/` and `.github/`), separating **how the framework and Layer-0 bootstrap run** (`dpf/`, `framework/`, `bootstrap/`), **what product teams author** (`registry/`, `products/` — clean of example pollution, with each product co-locating its `specs/` beside `product.yaml`), and **self-contained worked examples, documentation & verification** (`examples/`, `docs/`, `tests/`):

```
data-product-framework/
├── dpf/                     [DPF-02..06] Python CLI & multi-plane compiler (`dpf` / `python -m dpf`)
├── framework/               [All stages] Declarative framework packs, specs & starter templates:
│   ├── contracts/                        27 Draft 2020-12 JSON Schemas for every stage, sign-off & catalog handoff
│   ├── specs/                            18 platform capability specifications (`spec-conventions`, ...)
│   ├── engines/                          execution adapters (`dataform`, `dbt`; `dataflow`, `spark` planned)
│   ├── methodologies/                    modelling packs (`direct` default, `kimball`), rules & 8 pack skills
│   ├── skills/                           22 composable platform & pipeline stage skills (30 total with pack skills)
│   └── templates/                        Define-stage fillable PDF scorecards & Design starter scaffolds
├── bootstrap/               [Layer 0]    GCP workspace foundation Terraform, hydration & onboarding scripts
│
├── registry/                [DPF-02..03] Organisational context: `domains.yaml`, defaults, `agent-config.json`, glossary, `roles.yaml`, MCP
├── products/                [DPF-02..04] Workspace products (`products/<id>/product.yaml`, `specs/`, `sql/`)
│
├── examples/                [DPF-01..05] Self-contained worked examples (`customer_orders/`, `sales_performance/`)
├── docs/                    [Docs]       User guide, walkthrough, `adr/` (ADR-001..021), `fhd/`, decks & SVGs
├── tests/                   [DPF-04..06] Unit tests, contract checks, `golden/` snapshots & 26 `evals/`
│
├── .agents/                 [DPF-01..04] Coding-agent skill wiring (`skills.json`), `assess-use-case`, `goldfish-verify`
└── .github/                 [CI]         GitHub Actions workflows & hash-locked Python pins (`requirements/`)
```
*(Running `dpf generate`, `dpf test run`, and `dpf monitor --open-change` in a workspace creates `generated/`, `evidence/`, and `changes/` on demand.)*

# Data Product Framework user guide

This guide shows you how to build a data product with the Data Product Framework (DPF). You
start from business requirements and end with a tested, monitored product on Google Cloud.
One worked example, `sales_performance`, goes through every stage with real command output.

> [!NOTE]
> **Template or example?** This guide links to the worked examples in `examples/`
> and `tests/golden/`. They exist only in the
> framework repository. `dpf init` copies this guide into a new workspace but not the
> examples, so those links do not work there. Read the examples in the framework repository.

> [!IMPORTANT]
> All output in this guide is real. It was captured with `python -m dpf` (dpf 0.3.0) from the
> repository root, which runs the same code as the `dpf` command. Long output is trimmed with
> `…`. Your build digests will differ from the ones shown, because a digest changes when any
> input changes. Some failures were caused on purpose in a scratch copy of the workspace. The
> text says so each time.

## Contents

1. [What DPF is and is not](#1-what-dpf-is-and-is-not)
2. [Key terms](#2-key-terms)
3. [Install DPF and run the first check](#3-install-dpf-and-run-the-first-check)
4. [Find your way around the repository](#4-find-your-way-around-the-repository)
5. [Take one product from BRD to monitoring](#5-take-one-product-from-brd-to-monitoring)
6. [Write the product documents](#6-write-the-product-documents)
7. [Understand what the generators produce](#7-understand-what-the-generators-produce)
8. [Test the build and record evidence](#8-test-the-build-and-record-evidence)
9. [Monitor and operate the product](#9-monitor-and-operate-the-product)
10. [Change a product safely](#10-change-a-product-safely)
11. [Keep the framework itself correct](#11-keep-the-framework-itself-correct)
12. [Extend the framework](#12-extend-the-framework)
13. [CLI reference](#13-cli-reference)
14. [Fix common failures](#14-fix-common-failures)
15. [Limitations and roadmap](#15-limitations-and-roadmap)

## 1. What DPF is and is not

DPF builds data products from specs. You write what the business needs and how you will meet
it. A small Python CLI, `dpf`, checks each stage with a gate. It also generates everything that
can be generated: the Dataform or dbt project, the Terraform module, the tests and the
documents.

The **data product** is the unit of work. One BRD scopes it, one TDD designs it, one manifest
resolves it, and every generated file traces back to one of its requirements.

```mermaid
flowchart LR
  BRD["BRD (business)"] -->|G0| TDD["TDD, semantics.md, sign-off"]
  TDD -->|G1| CMP["compose: one skill per stage"]
  CMP -->|G2| GEN["generate: engine project, Terraform, tests"]
  GEN -->|G3| EVD["deploy and record evidence"]
  EVD -->|G4| MON["monitor the observability policy"]
  MON -->|breach| CHG["Change brief (changes/)"]
  CHG -.->|"spec update, if needed"| BRD
```

| Gate | Stage | Passes when | Command |
|---|---|---|---|
| **G0 · Describe** | Describe *(Define)* | The BRD answers every rubric question, is approved, and uses no modelling or technology words | `dpf brd validate <product>` (or `--gate describe`) |
| **G1 · Design** | Design | The TDD and manifest resolve every active requirement. Methodology, grain and history are justified. The business signature matches the current semantics | `dpf check <product> --gate G1` (or `--gate design`) |
| **G2 · Compose** | Build *(Compose)* | Each pipeline stage selects exactly one skill and an implemented engine adapter. Every business scenario (AX) has an acceptance test (AT) | `dpf check <product> --gate G2` (or `--gate compose`) |
| **G3 · Build** | Build *(Generate)* | Generation is deterministic and matches the reviewed golden copy. Every requirement reaches a decision, a generated file and a test | `dpf check <product> --gate G3` (or `--gate build`) |
| **G4 · Accept** | Accept *(Test)* | Every test case and human attestation has passing evidence for the current build digest | `dpf check <product> --gate G4` (or `--gate accept`) |
| **Monitor** | Monitor | The deployed product meets its observability policy. A breach can open a structured change brief under `changes/` | `dpf monitor <product>` |

Gates are cumulative: `--gate G3` (or `--gate build`) runs G0 to G3, and `--gate` accepts either the gate code (`G0`–`G4`) or the stage name (`describe`/`define`, `design`, `compose`, `build`, `accept`/`test`). At G3 and G4, `dpf check` also runs `dpf validate` and `dpf lint` first.

### Who uses DPF

`dpf` runs standalone in Git/CLI/CI with zero external control-plane services. For larger organisations that want non-technical approvers out of Git, [ADR-021](adr/ADR-021-multi-role-orchestration-and-decision-ledger.md) defines an **optional companion three-plane architecture** (deployed separately outside this repository) pairing **Gemini Enterprise** (business glass), a **Serverless Control Plane** (Cloud Workflows + Cloud Firestore Native + BigQuery decision ledger), and the **Engineering Factory** (IDE / coding agent + `dpf` CLI).

| Role | Primary surface (standalone / optional ADR-021) | Writes or runs | Main files |
|---|---|---|---|
| Business owner / SME / Analyst | Git PRs or optional **Gemini Enterprise** (`use_case_readiness`, `brd_facilitator`, `dpf_approval_agent`) | Candidate use case, plain-English BRD, digest-bound G0 BRD approval, G1 `playback.md` sign-off | `specs/brd/spec.md`, `specs/brd/brd.yaml`, `specs/brd/signoff.yaml`, `specs/tdd/playback.md` |
| Data engineer or architect | Local IDE / coding agent (`dpf` CLI) | The TDD, manifest, SQL bodies, acceptance mapping, G1→G0 feasibility bounces, and gates G1–G4 | `specs/tdd/spec.md`, `product.yaml`, `sql/*.sql`, `acceptance.yaml` |
| Domain attestor (Finance, Merchandising) | `dpf test attest` or optional **Gemini Enterprise** (`dpf_approval_agent`) | Non-SQL G4 domain reconciliations (`AT-5`, `AT-8`) | `evidence/<product>/attest-*.json` |
| Platform / SecOps / Domain Owners | Git PRs / CI | Methodology packs, engine adapters, skills, contracts, golden PR review, `registry/domains.yaml`, and `registry/roles.yaml` | `framework/`, `registry/`, `tests/golden/` |
| Operator | CLI / Cloud Monitoring | Deploys, runs `dpf catalog register`, records live evidence, responds to business-calendar alerts | the product runbook, `evidence/`, `dpf monitor` |
| Coding agent | Local IDE / CI | Follows the same rules as people | [`AGENTS.md`](../AGENTS.md) |

### What DPF does not do

- **It does not run your pipeline.** Dataform or dbt builds the tables. Dataform workflow
  configurations, or a scheduler you choose for dbt, run them.
- **It does not deploy.** It writes a Terraform module. You run `terraform apply`.
- **It does not touch BigQuery in G0 to G3.** These gates run offline, with no BigQuery dry
  run. Only `dpf test run --live`, `dpf catalog register` (without `--dry-run`), and
  `dpf monitor` (without `--evidence`) call Google Cloud APIs.
- **It is not a catalog.** It generates native Knowledge Catalog Terraform resources
  (`catalog.tf`) plus `catalog-registration.json`, and provides `dpf catalog register` /
  `dpf catalog verify` to bind into pre-existing Knowledge Catalog Data Domains and publish
  after G4 passes.
- **It never invents evidence.** G4 stays red until a deployed run records results for the
  current build.
- **It does not force a methodology.** `direct` is the default. Kimball is optional, and you
  must justify it with BRD signals and an ADR.

## 2. Key terms

| Term | Meaning | Where |
|---|---|---|
| Data product | The unit of work: one BRD, one TDD, one manifest, one set of generated files | `products/<id>/` |
| BRD | Business requirements document. Requirements (`R-n`) and acceptance scenarios (`AX-n`) in business language, plus structured rubric answers | `products/<id>/specs/brd/` |
| Rubric | The questions every BRD must answer, in groups A to K | `registry/brd-rubric.yaml` |
| TDD | Technical design document. Decisions (`D-n`), each citing the requirements it satisfies | `.../tdd/spec.md` |
| `semantics.md` | The design told back in business language: what the figures mean, how history behaves, timing | `.../tdd/semantics.md` |
| Sign-off | The business owner's signature on `semantics.md`, bound to the semantic digest | `.../tdd/signoff.yaml` |
| Semantic digest | A sha256 over `semantics.md` and each model's grain and history. Changing either voids the signature | `signoff.yaml` |
| Manifest | The resolved design: sources, models, grain, history, quality, ports, schedules, monitoring, governance | `products/<id>/product.yaml` |
| Acceptance mapping | Maps each `AX-n` to an acceptance test (`AT-n`): automated SQL, a static check or an attestation | `products/<id>/acceptance.yaml` |
| Grain | What one row means (grain statement) and the columns that make a row unique (grain columns) | manifest, TDD |
| History semantics | How attribute changes behave: `current_only` (latest values) or `point_in_time` (values at the event date) | manifest |
| Methodology pack | A modelling style with roles, rules and skills: [`direct`](../framework/methodologies/direct/METHODOLOGY.md) (default: stage, type and expose business views/tables directly with declared grain—no star-schema split) or [`kimball`](../framework/methodologies/kimball/METHODOLOGY.md) (conformed dimensions and facts) | `framework/methodologies/` |
| Engine adapter | Declares which roles an engine implements. Dataform and dbt are implemented; Dataflow and Spark are planned | `framework/engines/` |
| Skill | One unit of work for one pipeline stage, selected by its `selects_when` conditions | `framework/skills/`, `framework/methodologies/*/skills/` |
| Tool tier | How a skill does its work, from 1 (managed remote MCP server) to 5 (bespoke code, needs an ADR) | `registry/mcp_servers.yaml` |
| Contract | A JSON Schema for one hand-off, for example `product-manifest.v1`. There are 27 | `framework/contracts/` |
| Registry | Platform defaults and shared catalogues: data domains (`domains.yaml`), roles (`roles.yaml`), source systems, glossary, entities, conformed dimensions, MCP servers | `registry/` |
| Build digest | A sha256 over every input to the build. Evidence counts only for the digest it was recorded against | `MANIFEST.json` |
| Golden copy | The reviewed, committed snapshot of `dpf generate` output (`tests/golden/<product>/`). G3 builds twice in memory to prove determinism and diffs against the golden copy so PR reviews catch any unintended change | [`tests/golden/`](../tests/golden/README.md) |
| Trace matrix | Requirement → decision → element → artefact → test → evidence | `generated/<product>/trace.md` |
| Evidence | A `test-evidence.v1` file with test results for one build digest | `evidence/<product>/*.json` |
| Attestation | A recorded human confirmation for a test that SQL cannot check | `dpf test attest` |
| Static check | A check that `dpf` runs on the manifest and the generated files, for example `freshness_policy` | `acceptance.yaml` |
| Quarantine and reject gate | Staging moves rows that fail a blocking quality rule (`QR-n`) to a `_rejects` view. A reject-gate assertion then stops every downstream refresh | generated staging |
| Change brief | A single-file Markdown breach brief with front-matter, breach table, runbook links and checklist | `changes/<id>.md` |

## 3. Install DPF and run the first check

### Requirements

| You need | Version | For |
|---|---|---|
| Python | 3.10 or later | `dpf` itself (including spec validation and gates G0–G4) |
| `google-cloud-bigquery` | 3.20 or later (the `[gcp]` extra) | `dpf test run --live`, `dpf monitor` without `--evidence`, the example extractor |
| Terraform | 1.5 or later (CI uses 1.9.8) | applying the generated module |
| Dataform CLI | `@dataform/cli@3.0.71` through `npx` (CI pin) | compiling or running the Dataform project |
| dbt | `dbt-core` 1.12.5 and `dbt-bigquery` 1.12.1 (`.github/requirements/dbt.txt`) | the dbt rendering only |

### Install

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install '.[dev]'           # dpf plus pytest (use `pip install -e '.[dev]'` if editing dpf itself)
pip install '.[dev,gcp]'       # also google-cloud-bigquery, for live tests and monitoring
make install                   # or: the hash-locked versions that CI uses
```

`make install` runs `pip install --require-hashes -r .github/requirements/dev.txt` and then
`pip install --no-deps -e .`. `make lock` re-pins `.github/requirements/dev.txt` and
`.github/requirements/dbt.txt` with `uv pip compile`. Without an install, run `python -m dpf`
from the repository root (inside `.venv`).

`dpf` finds the workspace by walking up from the current folder to the first folder that has
both `framework/contracts/` and `framework/specs/`. Use `--root <path>` to point at another workspace.

### Run the first check

```text
$ dpf check --all --gate G3 --quiet

G1 · design resolves the BRD — customer_orders
warn | TDD omits recommended narrative section(s): ...
warn | TDD embeds no visual diagrams under assets/ ...

all checks passed (2 warning(s))
```

This runs framework validation, lint and G0 to G3 for both examples. Without `--quiet` it
prints one line per check, about 200 lines.
[Section 5](#5-take-one-product-from-brd-to-monitoring) runs every other command on one
example.

### Expect G4 to fail until the business attests

```text
$ dpf check sales_performance --gate G4 --quiet

G4 · evidence — sales_performance
FAIL | acceptance:AT-5 (attestation): no evidence for build sha256:fd95e365e03e… (`dpf test attest sales_performance AT-5 --by <name> --role finance`)
FAIL | acceptance:AT-8 (attestation): no evidence for build sha256:fd95e365e03e… (`dpf test attest sales_performance AT-8 --by <name> --role merchandising`)

2 failure(s), 0 warning(s)
```

`sales_performance` was deployed to a sandbox project on 5 October 2026
([section 5.6](#56-deploy-the-product)). 41 of its 43 test cases pass: 36 SQL cases with
committed evidence and 5 static checks. The two left are attestations: a person from Finance
and one from Merchandising must check the figures. `customer_orders` has not been deployed,
so it fails G4 with 14 missing results. Each failure names the command that would produce
the missing evidence.

### Read a report

Each line starts with `ok`, `warn` or `FAIL`. A line with no label is information, for
example a file that was written. A warning keeps the exit code at 0. Exit codes: `0` pass,
`1` at least one failure, `2` usage error. `--quiet` prints only failures and warnings.
`--json` prints a machine-readable report (see [CLI reference](#13-cli-reference)).

## 4. Find your way around the repository

```text
dpf/            the CLI and multi-plane compiler: gates, compose, generate/, looker_deploy, agent_deploy, trace, testing, monitor, lint, evals
framework/      declarative framework packs, specs and starter templates:
  contracts/      27 JSON Schemas, one for each stage, conversational agent, catalog registration, and AGF hand-off
  specs/          18 platform capability specifications (`spec-conventions`, `brd-completeness`, `deploy-conversational-agent`, ...)
  project.md      platform context, Google Cloud naming policy and non-negotiables
  engines/        engine adapters: dataform and dbt implemented; dataflow and spark planned
  methodologies/  modelling packs direct (default) and kimball: roles, rules, skills
  skills/         composable platform and pipeline stage skills (Agent Skills format plus dpf metadata)
  templates/      Define-stage forms (fillable PDFs) and Design-stage templates (Markdown and YAML)
registry/       platform defaults, domains (`domains.yaml`), roles (`roles.yaml`), MCP servers, foundations, BRD rubric and vocabulary, empty catalogues
products/       product manifests, co-located specs (`specs/brd/`, `specs/tdd/`), SQL bodies, acceptance mappings, product ADRs
examples/       example registry overlay, PostgreSQL simulator and extractor, seed fixtures, Terraform wrapper, runbook, evidence
docs/           this guide, adr/ (ADR-001 to ADR-021), fhd/, presentation, walkthrough, connectivity notes
tests/          unit and contract tests, golden copies, 26 behavioural evals
.agents/        coding-agent skill wiring (skills.json), assess-use-case, goldfish-verify
.github/        CI workflows and hash-locked dependency pins (.github/requirements/)
generated/      build output (gitignored, created on demand by dpf generate)
evidence/       test evidence per product (created on demand by dpf test)
changes/        structured breach/change briefs (created on demand by dpf monitor --open-change)
```

### Template and example material

| Template: copied by `dpf init` | Example: not copied |
|---|---|
| `AGENTS.md` (+ agent symlinks), `bootstrap/`, `framework/` (`contracts/`, `specs/`, `project.md`, `methodologies/`, `engines/`, `skills/`, `templates/`), `.agents/`, `registry/`, `docs/adr/` | `products/*`, `examples/` (including `examples/evidence/`) |
| `dpf/`, `pyproject.toml`, `.github/` (`workflows/ci.yml`, `requirements/`), `Makefile`, `.gitignore` | `generated/`, `evidence/`, `tests/golden/*` |
| `tests/contracts`, the eval and golden READMEs, `docs/user-guide.md` | `docs/fhd/`, `docs/presentation/`, `docs/demo-walkthrough.md` |

### The registry

| File | Holds | In a new workspace |
|---|---|---|
| `platform-defaults.yaml` | `region`, `gcp_project`, `billing_project`, `business_timezone`, the default methodology (`direct`) and engine (`dataform`) per layer, naming patterns, gate settings | populated; defaults to `UTC` and `us-central1` — set them for your platform |
| `domains.yaml` | pre-existing Knowledge Catalog Data Domains (`knowledge_catalog_domain_id`, `owner`, `owner_email_var`, `create_if_missing: false`, `glossary_id`) | empty list with commented template |
| `mcp_servers.yaml` | the tool catalogue by tier, and needs that have no MCP option yet | populated |
| `brd-rubric.yaml` | rubric groups A to K, their questions, and how each answer drives a design decision | populated |
| `brd-vocabulary.yaml` | modelling and technology words that fail G0 | populated |
| `roles.yaml` | governance roles, principal/group bindings, and separation-of-duties rules (`ADR-021`, excluded from `build_digest`) | role catalogue populated; `bindings: []` empty by design |
| `source_systems.yaml`, `glossary.yaml`, `entities.yaml`, `conformance.yaml` | your systems, agreed terms, entities and conformed dimensions | empty lists with commented templates |

> [!NOTE]
> `platform-defaults.yaml` ships with `business_timezone: UTC` and
> `region: us-central1`. Run `bootstrap/hydrate_workspace.py` (or edit the file) to set your
> organisation's project, region, and business timezone.

The examples do not add their source systems or glossary to `registry/`. Instead each
manifest sets `registry_overlay: examples/registry`. `dpf` reads `registry/*.yaml` first and
then the overlay file with the same name. Lists merge by their id field and other keys are
replaced. `registry/` itself does not change.

### Start a new workspace

The target path below is shortened to `../my-workspace`:

```text
$ dpf init ../my-workspace

init — ../my-workspace
  ok | AGENTS.md
  ok | bootstrap
  ok | framework
…
  ok | .github/requirements
  ok | Makefile
…
  ok | docs/user-guide.md
     | not copied (example material): examples/, generated/, evidence/, tests/golden/*, docs/fhd/, docs/presentation/, docs/demo-walkthrough.md

all checks passed (0 warning(s))
```

The target folder must be empty. Otherwise `dpf init` fails with
`../my-workspace exists and is not empty`. A new workspace passes
`dpf check --all --gate G3` at once, because it has no products yet. Its README lists the
first steps. Set `gcp_project`, `region` and `business_timezone` in
`registry/platform-defaults.yaml` and add your source systems and glossary terms. Then follow
[section 5](#5-take-one-product-from-brd-to-monitoring) and [Add a product](#add-a-product).

## 5. Take one product from BRD to monitoring

This section follows `sales_performance` through every gate. `customer_orders` is the smaller
example: one object-store source, `direct` only, and current state only.

### 5.1 The example at a glance

| Item | `sales_performance` |
|---|---|
| BRD | BRD-SALES-002 @ 1.2.0: 13 requirements, 14 acceptance scenarios |
| Source | on-premises PostgreSQL 16 `pg_local`, read every 15 minutes by an outbound watermark extractor (ADR-015, tool tier 5) |
| Silver layer | `kimball`: `dim_customer` and `dim_product` (Type 2), `dim_date`, `fct_order_line` |
| Gold layer | `direct`: `sales_performance_monthly` (table), `sales_order_line_detail` (view), `sales_performance_partner_extract` (table in the share dataset) |
| Bad data | QR-1 (no customer) and QR-2 (negative quantity) quarantine rows and stop publication (R-11) |
| Protection | PT-1: tag `pii_contact` on customer email and phone, null mask for analysts (R-12) |
| Sharing | BigQuery sharing listing `sales_performance_monthly_extract` for the partner (R-13) |
| Schedules | `hourly` at `10 * * * *` and `monthly` at `0 7 2 * *`, Australia/Perth |
| Service levels | OB-1: gold at most 90 minutes old, Monday to Friday 08:00 to 18:00 Perth time. OB-2: partner extract at most 32 days old. OB-3: 16,000 to 64,000 order lines per day |
| Files | [BRD](../examples/sales_performance/specs/brd/spec.md), [BRD answers](../examples/sales_performance/specs/brd/brd.yaml), [TDD](../examples/sales_performance/specs/tdd/spec.md), [semantics.md](../examples/sales_performance/specs/tdd/semantics.md), [signoff.yaml](../examples/sales_performance/specs/tdd/signoff.yaml), [product.yaml](../examples/sales_performance/product.yaml), [sql/](../examples/sales_performance/sql/), [acceptance.yaml](../examples/sales_performance/acceptance.yaml), [product ADRs](../examples/sales_performance/adr/), [RUNBOOK.md](../examples/sales_performance/RUNBOOK.md) |

### 5.2 G0: check that the BRD is complete

```text
$ dpf brd validate sales_performance

G0 · BRD completeness — sales_performance
  ok | brd.yaml conforms to brd.v1
  ok | spec and answers agree on id BRD-SALES-002
  ok | spec and answers agree on version 1.2.0
  ok | 13 requirements, 14 acceptance scenarios
  ok | group A (Purpose and consumers) answered
…
  ok | group K (Scope) answered
  ok | no modelling vocabulary in the BRD
  ok | no technology choices in the BRD
  ok | every figure and attribute is defined in the glossary
  ok | BRD is approved by the business owner
  ok | brd/signoff.yaml conforms to brd-signoff.v1
  ok | BRD signature matches BRD-SALES-002@1.2.0
  ok | BRD signature matches current content digest (sha256:947cae80ced0…)

all checks passed (0 warning(s))
```

`dpf brd validate` also writes `generated/sales_performance/gaps.md`, which here says "No
gaps." Group J (acceptance examples) has no line of its own. It is the check that every
requirement has a scenario.

**Digest-bound G0 BRD approval (`brd-signoff.v1`, ADR-021).** Record a tamper-evident SME
approval with `dpf brd signoff <product> --by <email> --role business_owner` (or automatically
via the `dpf-control-plane` Approval Concierge in Gemini Enterprise). `brd_digest` hashes
`spec.md` plus `brd.yaml` (excluding `status`), so flipping `status` from `draft` to `approved`
preserves the SME's signature while any post-approval edit immediately invalidates G0. When
`authored_by` is present, G0 enforces separation of duties (`authored_by != signed_by`) and
validates email signers against `registry/roles.yaml`. Set `gates.g0_require_signed_brd: true`
in `registry/platform-defaults.yaml` to require `specs/brd/signoff.yaml` on every product.

**Failure: design words in the BRD.** In a scratch copy, one requirement was changed to say
"from a fact table with a Type 2 SCD on customer":

```text
$ dpf check sales_performance --gate G0
…
FAIL | BRD contains modelling vocabulary that belongs in the TDD: scd, fact table
  ok | no technology choices in the BRD
…
1 failure(s), 0 warning(s)
```

**Failure: an unanswered question.** In a scratch copy, `level_of_detail` was removed from the
`customer_orders` answers:

```text
$ dpf brd validate customer_orders

G0 · BRD completeness — customer_orders
FAIL | brd.yaml does not conform to brd.v1: (root): 'level_of_detail' is a required property
…
FAIL | group C (Level of detail) unanswered: level_of_detail.drill_to, level_of_detail.distinct_by
…
2 failure(s), 0 warning(s)
```

The gap register then holds the question for the business owner:

```markdown
| Group | Field | Question | Context |
|---|---|---|---|
| C | level_of_detail.drill_to, level_of_detail.distinct_by | What is the finest level of detail you need to drill down to, and what makes each one distinct? | Level of detail |
```

### 5.3 G1: check that the design resolves the BRD

**Step 1. See what each business answer drives.**

```text
$ dpf tdd resolve sales_performance
# Resolution guide — BRD-SALES-002 → TDD-SALES-002
…
| BRD answer | Value | Derives |
|---|---|---|
| `level_of_detail.drill_to` | an individual line on a customer order | grain statement |
| `level_of_detail.distinct_by` | each line on each order counts once, at its latest amended values | grain columns and the uniqueness check |
…
**Methodology recommendation:** `kimball`

- AG-1: figures must agree with finance on net sales / revenue for a period
- AG-2: figures must agree with merchandising on product category definitions
- HB-1: past figures keep the customer segment that applied at the time
…
```

The recommendation is `kimball` because the figures must agree with two other teams (AG-1,
AG-2) and past figures must keep old values (HB-1 to HB-3). Without these signals, `direct`
would be correct and cheaper.

**Step 2. Write the design.** Write the TDD, `semantics.md`, `product.yaml`, the SQL bodies and
`acceptance.yaml` ([section 6](#6-write-the-product-documents)). The departure from `direct`
needs a product ADR whose front matter says `decides: methodology` (here ADR-SALES-002-01).

**Step 3. Get the business signature.** The business owner reads `semantics.md`, and you
record the signature. Shown in a scratch copy, because it rewrites `signoff.yaml`:

```text
$ dpf signoff sales_performance --by "Jane Doe" --role business_owner

sign-off — sales_performance
  ok | signed BRD-SALES-002@1.2.0 semantics by Jane Doe (business_owner); covers AX-1, AX-2, AX-3, AX-4, AX-5, AX-6, AX-7, AX-8, AX-9, AX-10, AX-11, AX-12, AX-13, AX-14; digest sha256:aa36075261e6…

all checks passed (0 warning(s))
```

**Step 4. Run G1.**

```text
$ dpf check sales_performance --gate G1
…
  ok | D-3: fct_order_line grain matches the TDD
…
  ok | external readers are served by a sharing listing
  ok | restricted attributes are protected by policy tags
  ok | access grants are declared
  ok | bad data stops publication (blocking quality gate)
  ok | restatement window of 90 days is declared
  ok | departure from the 'direct' default is recorded (ADR-SALES-002-01)
…
G1 · design rules — sales_performance
  ok | direct/grain-declared-and-asserted: 10 model(s) comply
…
G1 · semantics sign-off — sales_performance
  ok | signoff.yaml conforms to signoff.v1
  ok | signature matches current semantics (sha256:aa36075261e6…)
  ok | signed against BRD-SALES-002@1.2.0
  ok | signature covers all 14 acceptance scenarios
```

G1 checks, in order: currency with the BRD version, decisions and grain, orphan elements,
roles, output ports, references, BRD derivations (sharing, policy tags, blocking gate,
restatement window), methodology, history, capture mode, staging deduplication,
observability, methodology envy, pack rules, and the sign-off.

**Failure: the manifest grain drifts from the TDD.** In a scratch copy, the grain of
`fct_order_line` was changed from `[order_id, order_line_no]` to `[order_id]`:

```text
$ dpf check sales_performance --gate G1
…
FAIL | D-3: TDD grain (order_id, order_line_no) differs from manifest grain (order_id) for fct_order_line
…
FAIL | signature is invalid: semantics.md or a model's grain/history changed since sign-off
…
2 failure(s), 0 warning(s)
```

One edit caused two failures. The grain no longer matches decision D-3, and the grain is part
of the semantic digest, so the signature is void. A grain change is a business change: it
needs a BRD and TDD delta and a new signature.

### 5.4 G2: compose the pipeline

```text
$ dpf compose sales_performance

G2 · compose pipeline — sales_performance
  ok | composed 21 nodes and 45 typed edges across 13 stages
     | tier 5 (bespoke code): extract-rdbms-watermark (bespoke-code)

G2 · acceptance mapping — sales_performance
  ok | every business scenario is verified by an acceptance test (14 AX, 14 AT)
     | acceptance tests: 2 attestation, 7 automated, 5 static

all checks passed (0 warning(s))
```

Compose walks 13 stages in order: `extract`, `land`, `stage`, `integrate`, `consume`, `govern`,
`test`, `assemble`, `render`, `orchestrate`, `publish`, `register`, `monitor`. Each source and
model must match exactly one skill. The engine adapter must implement the model's role, and
the pack must list that engine for the role. Compose writes `dag.json` and `dag.md`, a Mermaid
graph whose nodes are skills and whose edges name the contract they carry.

### 5.5 G3: generate the files and trace every requirement

```text
$ dpf generate sales_performance

G3 · generate artefacts — sales_performance
  ok | rendered 93 files (36 assertions, 43 test cases); build digest sha256:fd95e365e03e…
     | wrote generated/sales_performance/

all checks passed (0 warning(s))
```

`dpf check --gate G3` adds two checks. It builds twice and reports
`generation is deterministic (two runs are byte-identical)`, and it compares the build with
the golden copy: `matches golden copy tests/golden/sales_performance/ (93 files)`.

Then it traces. Every requirement must reach a TDD decision, a generated file and a test.
Generated files are linked to requirements by their `dpf:` marker lines.

```text
$ dpf trace sales_performance --print

G3 · traceability — sales_performance
  ok | trace matrix conforms to trace-matrix.v1
  ok | every requirement has a TDD decision (13)
  ok | every requirement reaches a generated artefact (13)
  ok | every requirement is verified by at least one test (13)
     | evidence by requirement: 2 missing, 11 passed (evaluated at G4)
     | wrote generated/sales_performance/trace.md and trace.json
…
| Requirement | Scenarios | Decisions | Elements | Artefacts | Tests | Evidence |
|---|---|---|---|---|---|---|
| R-1 Segment performance | AX-1 | D-2, D-7, D-15 | 3 | 4 | 5 | passed |
…
| R-5 Agreement with Finance | AX-5 | D-1, D-6 | 1 | 1 | 5 | missing |
| R-6 Agreement with the product range | AX-7, AX-8 | D-1, D-5, D-6 | 2 | 5 | 8 | missing |
…
| R-10 Hourly availability during the working day | AX-11 | D-10, D-11, D-18 | 3 | 3 | 1 | passed |
…
```

After the table, `trace.md` has one section per requirement that lists its decisions, design
elements, artefacts, tests and evidence. With the sandbox evidence, 11 requirements show
"passed". R-5 and R-6 show "missing" until AT-5 and AT-8 are attested. R-10's only test is
the static check AT-11, which `dpf` evaluates without a deployment.

**Failure: the build no longer matches the golden copy.** In a scratch copy, one comment line
was added to the end of `sql/sales_performance_monthly.sql`. G4 includes G3, so it shows the
problem:

```text
$ dpf check sales_performance --gate G4
…
  ok | rendered 93 files (36 assertions, 43 test cases); build digest sha256:9de2bf2abc6b…
  ok | generation is deterministic (two runs are byte-identical)
FAIL | differs from golden copy: differs README.md; differs dataform/definitions/gold/sales_performance_monthly.sqlx; differs test-spec.json; differs MANIFEST.json
…
```

The SQL body changed one generated file, and the new build digest changed three more. Review
the diff. If it is what you intended, accept it with
`dpf generate sales_performance --update-golden` and commit the golden copy with the change.

### 5.6 Deploy the product

`dpf` does not deploy. The [runbook](../examples/sales_performance/RUNBOOK.md) has the full
procedure. It was run end to end on 5 October 2026 in a sandbox project
(`data-product-framework`, `us-central1`) with Terraform 1.9.8 and the `google` and
`google-beta` providers 8.5.0.

**Prerequisites, once per project.** The module creates none of these. The
[wrapper README](../examples/sales_performance/terraform/README.md) lists the APIs and roles.

- the APIs, and the service agents for Knowledge Catalog, Dataform and BigQuery Data Transfer
- the three groups named in `terraform.tfvars`
- a Dataform service account and a monitor service account
- the Dataform repository

```bash
dpf generate sales_performance                     # the module and the Dataform project
cd examples/sales_performance/terraform            # the wrapper root module
cp terraform.tfvars.example terraform.tfvars       # groups, repository, service accounts
terraform init && terraform apply                  # before the first extract
```

1. Push `generated/sales_performance/dataform/` to the default branch of the repository.
2. Release it. The workflow configurations run only the current release. A Git-connected
   repository compiles the default branch every hour. A Dataform-hosted repository rejects
   automatic release under strict act-as checks: set `dataform_release_schedule = ""` and
   run the two API calls in runbook step 1 after every push.
3. Load data: the seed fixtures, or the start/stop PostgreSQL 16 simulator (`postgres-sim/demo_ctl.sh`) and outbound extractor.
4. Build with a full refresh. The seed dates are fixed (March to June 2026), and an
   incremental run restates only the last 90 days of `fct_order_line`.
5. Run `terraform apply` again. The two quality scans need their tables, so the first apply
   cannot create them.

What the sandbox run produced:

| Step | Result |
|---|---|
| `terraform apply`, twice | 37 resources |
| seed phases 1 and 2, full-refresh build | 54 of 54 actions succeeded (18 tables, 36 assertions) |
| `dpf test run --live` | 41 of 41 cases passed ([section 5.7](#57-g4-record-evidence-for-the-current-build)) |
| seed phase 3, `hourly` run | the reject gate failed; `fct_order_line`, the gold views and their assertions were skipped |
| seed phase 4, `hourly` run | 44 of 44 actions succeeded |
| seed phase 4, full refresh | 54 of 54 actions succeeded; SO-1005 in gold under C-002, no rejects |

Each seed phase is one landing, as the extractor would deliver it. Raw keeps every landed
version and the dimensions rebuild from `stg_<entity>_history`, so the history is the same
whether you build between phases or once after both: the full refresh kept both versions of
C-001. Load phase 3 (a line with no customer) only after you record evidence, then phase 4
(the corrected order) to recover.

The deployment also found four problems that the offline gates cannot see.
[Section 15](#15-limitations-and-roadmap) lists them with their fixes.

### 5.7 G4: record evidence for the current build

```text
$ dpf test plan sales_performance
Test specification — sales_performance (43 cases, build sha256:fd95e365e03e…)

case                                                       method      sev   satisfies / verifies
grain:stg_customers                                        automated   block R-4
…
reject_gate:stg_order_lines                                automated   block R-11
…
integrity:fct_order_line:dim_customer:late_arrival         automated   warn  R-2,R-3,R-7,R-8,R-9
…
acceptance:AT-5                                            attestation block R-5 / AX-5
…
acceptance:AT-14                                           static      block R-13 / AX-14
```

Without `--live`, `dpf test run` evaluates only the five static cases (AT-10 to AT-14) and
writes no evidence. On a deployed and seeded build, run the SQL cases, record the two
attestations, and check:

```bash
dpf test run sales_performance --live --env test
dpf test attest sales_performance AT-5 --by "<name>" --role finance
dpf test attest sales_performance AT-8 --by "<name>" --role merchandising
dpf check sales_performance --gate G4
```

The live run against the sandbox, after seed phases 1 and 2 and a full-refresh build:

```text
$ dpf test run sales_performance --live --env test

test run — sales_performance
  ok | acceptance:AT-10 passed
…
  ok | grain:stg_customers: 0 failing row(s)
…
  ok | reject_gate:stg_order_lines: 0 failing row(s)
…
  ok | acceptance:AT-9: 0 failing row(s)
     | recorded evidence/sales_performance/run-20261005T224325Z.json

all checks passed (0 warning(s))
```

G4 then ends with `evidence: 2 missing, 41 passed` and `2 failure(s), 0 warning(s)`: only
the attestations are missing ([section 3](#expect-g4-to-fail-until-the-business-attests)).

**Attestation, step by step (scratch copy).** The role must match `attested_by_role`:

```text
$ dpf test attest sales_performance AT-5 --by "Jane Doe" --role sales
…
FAIL | AT-5 must be attested by role 'finance', not 'sales'

$ dpf test attest sales_performance AT-5 --by "Jane Doe" --role finance --note "Reconciled March net sales to the GL"

attest — sales_performance AT-5
  ok | recorded attestation of AT-5 by Jane Doe (finance) for build sha256:fd95e365e03e…

all checks passed (0 warning(s))
```

This wrote `evidence/sales_performance/attest-AT-5-20261005T230940Z.json` (contract
`test-evidence.v1`), shown here with the result on one line:

```json
{
  "product_id": "sales_performance",
  "artefact_digest": "sha256:fd95e365e03eed9594a297522851eb28d9cf553f8e12d2a566277ca023b17cbe",
  "run_id": "attest-AT-5-20261005T230940Z",
  "environment": "test",
  "recorded_at": "2026-10-05T23:09:40Z",
  "results": [
    {"test_id": "acceptance:AT-5", "status": "passed", "attested_by": "Jane Doe (finance)", …}
  ]
}
```

G4 then reports `ok | acceptance:AT-5 (attestation) passed` and
`evidence: 1 missing, 42 passed`. Jane Doe is a made-up name, and this attestation exists
only in the scratch copy.

**Failure: evidence for an older build.** After the attestation, the comment line from
[section 5.5](#55-g3-generate-the-files-and-trace-every-requirement) was added to the SQL body
in the same scratch copy. The build digest changed, so neither the sandbox run nor the
attestation counts any more:

```text
$ dpf check sales_performance --gate G4
…
FAIL | acceptance:AT-5 (attestation): evidence is for an older build digest; re-run against the current build
…
     | evidence: 1 missing, 5 passed, 37 stale

39 failure(s), 0 warning(s)
```

The 39 failures are the 37 stale results, the missing AT-8 and the golden-copy difference.
Stale results fail even for the two warn-level cases. This is deliberate. Evidence proves that
one exact build works. A change to any input makes a new build that needs new evidence.

### 5.8 Monitor the deployed product

`dpf monitor` checks run evidence against the observability policy in the manifest. The eval
fixture [run-evidence.json](../tests/evals/monitor-breach/run-evidence.json) describes a run
observed at 03:00 UTC on Wednesday 7 October 2026, which is 11:00 in Perth:

```text
$ dpf monitor sales_performance --evidence tests/evals/monitor-breach/run-evidence.json

monitor — sales_performance
  ok | OB-2: sales_performance_partner_extract is 7680 minutes old (limit 46080)
  ok | OB-3: fct_order_line holds 41250 rows (expected 16000–64000)
FAIL | freshness OB-1: sales_performance_monthly is 150 minutes old (limit 90) [R-10]

1 failure(s), 0 warning(s)
```

With `--open-change`, the breach becomes a single-file Markdown change brief under `changes/` (scratch copy):

```text
$ dpf monitor sales_performance --evidence tests/evals/monitor-breach/run-evidence.json --open-change
…
FAIL | freshness OB-1: sales_performance_monthly is 150 minutes old (limit 90) [R-10]
     | opened change brief changes/monitor-sales-performance-freshness-20261007-0300.md (verify fixes with `dpf check sales_performance --gate G3`)
```

The Markdown file carries YAML front-matter (`requires_spec_change: false`), quotes the
breach (OB-1, 150 min against a 90 min limit, R-10), links the runbook section
`#freshness-or-volume-breach`, and includes a verification checklist. An operational fix needs
no spec edit until the investigation shows that a requirement or decision must change.

Without `--evidence`, `dpf monitor` reads the deployed tables. Against the sandbox, at 06:45
on a Tuesday in Perth:

```text
$ dpf monitor sales_performance

monitor — sales_performance
  ok | OB-1: 2026-10-05T22:45:13+00:00 is outside the business calendar (MON TUE WED THU FRI 08:00-18:00 Australia/Perth); not evaluated
  ok | OB-2: sales_performance_partner_extract is 4 minutes old (limit 46080)
FAIL | volume OB-3: fct_order_line holds 0 rows per P1D (expected 16000–64000)

1 failure(s), 0 warning(s)
```

The OB-3 breach is expected: `fct_order_line` held five seed lines, all dated March to June
2026, so none was dated yesterday.

## 6. Write the product documents

| File | Written by | Checked at | Start from |
|---|---|---|---|
| Use case, scorecard, prioritisation, and a BRD or PRD (fillable PDFs) | the business | no gate; the `assess-use-case` skill reviews a use case | `templates/define/` |
| `products/<id>/specs/brd/spec.md` and `brd.yaml` | business analyst | G0 | the approved BRD or PRD |
| `products/<id>/specs/tdd/spec.md` | data engineer | G1 | `framework/templates/design/tdd-spec.md` |
| `products/<id>/specs/tdd/playback.md` (`semantics.md`) and `signoff.yaml` | data engineer; signed by the business owner | G1 | `framework/templates/design/semantics.md` |
| `products/<id>/product.yaml` | data engineer | validate, G1, G2 | `framework/templates/design/product.yaml` |
| `products/<id>/adr/ADR-*.md` | data engineer | validate, G1 | `framework/templates/design/adr.md` |
| `products/<id>/sql/*.sql` | data engineer | G1 rules, G3 | |
| `products/<id>/acceptance.yaml` | data engineer with the business | G2, G4 | |

The manifest links the two specs with `specs.brd` and `specs.tdd`, relative to
`products/<id>/` (conventionally `specs/brd` and `specs/tdd`). [Section 6.7](#67-templates-for-the-define-and-design-stages) describes
the templates.

### 6.1 The BRD

`spec.md` holds requirements and scenarios. `brd.yaml` holds the structured rubric answers.
Neither may use modelling words (fact table, SCD, grain and similar) or technology choices
such as products or cloud regions. The word lists are in `registry/brd-vocabulary.yaml`.

```markdown
**BRD:** BRD-SALES-002 · **Version:** 1.2.0 · **Status:** approved · **Owner:** Sales Operations · **Steward:** Data Analytics

### Requirement: Segment performance
**ID:** R-1

Users SHALL be able to see net sales by customer segment, product category and region, for
any period.

#### Scenario: Quarterly segment review
**ID:** AX-1
- **GIVEN** sales recorded in two different quarters
- **WHEN** a manager asks which customer segments grew net sales between them
- **THEN** they get net sales per segment for both quarters, worked out the same way
```

G0 checks that:

- each requirement has an `**ID:** R-n` line, uses SHALL or MUST, and has at least one scenario
  with an `**ID:** AX-n` line, a WHEN step and a THEN step. A requirement that is being captured
  early for a later release can add `· **Status:** deferred` on its `**ID:**` line: G0 still
  validates its wording and scenarios, while G1–G4 exclude it from design and test coverage
  until `**Status:** deferred` is removed (or changed to `active`)
- the id and version agree between `spec.md` and `brd.yaml`, and `product_id` matches
- every rubric group is answered, and `status` is `approved` (not `draft`, `in_review` or
  `superseded`)
- each open question has an owner, a due date and a recorded assumption (ADR-009). A BRD that
  goes ahead on an assumption gets a warning, and the product stays provisional

Glossary coverage is a warning only.

| Group | Topic | Question to the business |
|---|---|---|
| A | Purpose and consumers | What questions must this answer, who needs the answers, and what decision do they support? |
| B | Required outputs | What exactly do you want to see, with which figures and slices? |
| C | Level of detail | What is the finest level of detail you need to drill down to, and what makes each one distinct? |
| D | History behaviour | If a value such as a segment or category changes, should past figures follow it or stay as they were? |
| E | Timeliness and volume | How fresh does this need to be, and what decision depends on that freshness? |
| F | Exceptions and edge cases | What happens with cancellations, refunds, amendments or late corrections? |
| G | Fitness and bad data | What would make a record unusable to you, and should bad data stop publication? |
| H | Sources believed | Which systems do you believe hold this data, and which is authoritative? |
| I | Protection and access | How sensitive is this, who may see it, and is anything restricted? |
| J | Acceptance examples | Can you give a worked example of a correct answer for this requirement? |
| K | Scope | What is explicitly out of scope? |

`brd.yaml` also answers four questions that drive design choices: agreement with other teams
(`agreement_with_other_teams`), totalling (`totalling`), protection (`protection`) and external
readers (`external_readers`). `dpf tdd resolve` shows how each answer maps to a decision.

### 6.2 The TDD

A DPF Technical Design Document (`specs/tdd/spec.md`) serves two audiences in one file:

1. **Plain-English architecture & visual design (Sections 1–8):** Executive Design Summary
   (including a complete *How Business Requirements Drive the Design* table mapping each BRD
   requirement `R-n` to its technical choice and ruled-out alternatives), Solution Architecture
   (`assets/architecture.png` + `.svg`), Modular Functional Breakdown
   (`assets/functional-hierarchy.png` + `.svg`/`.html`), End-to-End Runtime Data Flow
   (`assets/data-flow.png` + `.svg`), Data Model & Entity Relationships
   (`assets/entity-model.png` + `.svg`/`.html`), Consumer Experience & Dashboard Mockups
   (`assets/dashboard-mockup.png`, when BI is in scope), Security & Governance, and Operational
   Readiness & Feasibility.
2. **Machine-verifiable requirements & technical appendices (Appendices A–D):** Formal `D-n`
   decisions in `## Appendix A — Normative Technical Requirements` (or `## Requirements` for
   lightweight legacy TDDs), Traceability & Derivations, Physical Implementation Reference,
   and ADRs / Source Feasibility Evidence.

G1 emits non-blocking warnings when recommended narrative sections or diagrams are omitted,
and **hard-fails** whenever an embedded local image path (`assets/...`) points to a missing
file or any Appendix A requirement check fails.

Each normative design decision is a `### Requirement:` block. Its first line holds metadata in
the form `**Key:** value · **Key:** value`. Keys are not case-sensitive.

```markdown
**TDD:** TDD-SALES-002 · **Satisfies:** BRD-SALES-002@1.2.0 · **Version:** 1.2.0 · **Owner:** Data Analytics

### Requirement: Order line grain
**Decision:** D-3 · **Satisfies:** R-2, R-3 · **Model:** fct_order_line · **Grain:** order_id, order_line_no

`fct_order_line` SHALL hold one row per order line at its latest amended values. A uniqueness
check on the grain columns SHALL block publication when duplicates exist.

#### Scenario: Duplicate order line
- **GIVEN** two rows for the same order line
- **WHEN** the fact is built
- **THEN** the grain check SHALL fail and gold SHALL NOT be refreshed
```

| Key | Example | What G1 checks |
|---|---|---|
| `Satisfies` (Purpose line) | `BRD-SALES-002@1.2.0` | equals the current BRD id and version; otherwise the TDD is stale |
| `Decision` | `D-3` | unique; the trace matrix links requirements to it |
| `Satisfies` | `R-2, R-3` | names existing requirements; every requirement needs at least one decision |
| `Model`, `Grain` | `fct_order_line`, `order_id, order_line_no` | the grain equals the model's `grain_columns` |
| `Layer`, `Methodology` | `silver`, `kimball` | equal `layers.<layer>.methodology` in the manifest |
| `ADR` | `ADR-SALES-002-01` | the ADR exists |

Steps may use `GIVEN`, `WHEN`, `THEN`, `AND` and `BECAUSE`. Every consumption model's grain must
be decided in the TDD.

### 6.3 semantics.md and the sign-off

`semantics.md` tells the business what they will receive, in their own words: what the figures
mean, how history behaves, what is included and excluded, timing, and known limits.

```markdown
## How history behaves

- Sales stay with the **customer segment and region that applied on the date of the sale**.
  If a customer is reclassified in June, their March sales still report under the old segment.
```

`dpf signoff <product> --by <name> --role <role> [--date YYYY-MM-DD] [--note <text>] [--link <url>]` writes
`signoff.yaml` (pass `--link` one or more times to attach links to approval emails, Confluence pages or tickets):

```yaml
product_id: sales_performance
signed_by: Sales Operations (example)
role: business_owner
date: '2026-10-05'
brd: BRD-SALES-002@1.2.0
tdd: TDD-SALES-002
covers:
- AX-1
# … AX-2 to AX-14
semantic_digest: sha256:aa36075261e649fa985d186f36fbd715f5886d25f47919a25ccfefee5c901a92
```

The semantic digest covers the normalised text of `semantics.md` and, for each model, its name,
grain statement, grain columns and history semantics. The signature is void after:

- any edit to `semantics.md`
- a change to a model's grain or history semantics, or a new or renamed model
- a new BRD version, because the signature names the version it was given against

SQL bodies, schedules, partitioning and the engine are not in the semantic digest. Changing
them needs no new signature.

> [!WARNING]
> The example signatures are by "Sales Operations (example)". They are not real approvals.

### 6.4 The manifest: product.yaml

Every element cites the requirement it satisfies (`brd_requirement_id`) or the platform
capability that requires it (`implements`). G1 fails an element that cites neither.

| Section | Declares | Checked at |
|---|---|---|
| `product_id`, `version`, `status`, `owner`, `steward`, `domain`, `classification` | identity and ownership. `status` is `draft`, `provisional`, `published` or `deprecated` | validate |
| `registry_overlay` | an optional registry overlay folder | – |
| `specs`, `brd_id`, `tdd_id`, `satisfies`, `adrs`, `acceptance` | links to the specs. `satisfies` must equal the current BRD id and version | G1 |
| `deployment` | non-empty `gcp_project`, `region` (confirmed before design/build), and one dataset per purpose: `raw`, `staging`, `silver`, `gold`, `share`, `assertions`, `control` | proto, G1, G3 |
| `sources` | `system_id`, `engine`, `capture_mode`, watermark settings, `schedule`, `entities` | G1, G2 |
| `layers.<layer>` | `methodology`, `engine`, `storage`, `models` for `raw`, `staging`, `silver`, `gold` | G1, G2 |
| `output_ports` | `model`, `type`, `access` (`dataset_grant`, `authorized_view`, `sharing_listing`), `consumers`, `sharing` | G1 |
| `quality` | `gate_behaviour` (`block` or `warn`) and rules `QR-n` with `type`, `column`, `severity`, `on_fail` | G1, G3 |
| `orchestration` | `engine`, `timezone`, and `schedules` with `id` and `cron` | G2, G3 |
| `observability` | `freshness`, `volume`, `schema_drift`, `quality_scans`, `alerting`, `slo` | G1, monitor |
| `governance` | catalog registration, `access` grants, `policy_tags` with `masking` (`always_null`, `sha256`, `default_masking_value`) | G1, static checks |

| Model key | Meaning |
|---|---|
| `name`, `role` | the model and its role in the layer's pack (or `staging`) |
| `grain_statement`, `grain_columns` | what one row means, and the columns that make it unique |
| `natural_key`, `dedupe_order` | staging: the key to deduplicate on, and the sort order that picks the winner |
| `history_semantics` | `current_only` or `point_in_time` in the examples; the contract also lists `full_history` and `append_only` |
| `materialisation` | `view`, `materialized_view`, `table` or `incremental_table` |
| `body` | path of the SQL body (staging and gold). Kimball models have no body |
| `surrogate_key`, `conformed_as` | Kimball dimensions |
| `attributes` | role settings, for example `scd_type`, `tracked` and `current` for a dimension, or `dim_refs` and `measures` for a fact |
| `partition_by`, `cluster_by` | BigQuery table layout |
| `dataset`, `schedule` | put the model in another dataset (for example `share`), or build it on one schedule only |

The fact in the example, with several keys and list items left out:

```yaml
      - name: fct_order_line
        role: fact
        grain_statement: one row per order line at its latest amended values
        grain_columns: [order_id, order_line_no]
        materialisation: incremental_table
        attributes:
          fact_type: transaction
          source: stg_order_lines
          restatement_window_days: 90
          dim_refs:
            - {dimension: dim_customer, natural_key: customer_id, as_at: order_date}
          measures:
            - {name: net_amount, additivity: additive}
        brd_requirement_id: [R-2, R-3, R-7, R-8, R-9]
```

G1 rules that often catch people out:

- A layer that departs from the default methodology needs an ADR with `decides: methodology`.
  G1 warns when the choice differs from the BRD recommendation.
- A `direct` product must not build dimensional structures by hand ("methodology envy"):
  `dim_` or `fct_` names, `valid_from` or surrogate keys fail G1. Adopt `kimball` instead.
- If the BRD says bad data must stop publication, `quality.gate_behaviour` must be `block`.
  Quarantine needs a row-level rule with `on_fail: quarantine`.
- A freshness policy must target a table, an incremental table or a materialized view. A view
  has no build time to observe.
- Restricted attributes in the BRD need policy tags. External readers need a sharing listing.

### 6.5 SQL bodies

A body is a plain `SELECT` with business logic only. Refer to models and raw tables with
`{{ ref('name') }}` and to variables with `{{ var('name') }}`. The Dataform generator rewrites
these to `${ref("name")}`; dbt reads them as they are.

```sql
-- Closed months only, by month, product category and region (D-14, R-13).
SELECT d.year_month, p.product_category, c.region,
  SUM(f.net_amount) AS net_sales, SUM(f.quantity) AS units_sold
FROM {{ ref('fct_order_line') }} AS f
JOIN {{ ref('dim_date') }}     AS d ON d.date_key = f.date_key
JOIN {{ ref('dim_customer') }} AS c ON c.sk_customer = f.sk_customer
JOIN {{ ref('dim_product') }}  AS p ON p.sk_product = f.sk_product
WHERE NOT f.is_cancelled
  AND f.order_date < DATE_TRUNC(CURRENT_DATE('{{ var('business_timezone') }}'), MONTH)
GROUP BY d.year_month, p.product_category, c.region
```

This is `sales_performance_partner_extract.sql`, reformatted to save space.

| Body for | Write | Do not write |
|---|---|---|
| a staging model | type casts, renames, joins to headers; select `source_modified_ts` and `_ingest_ts` | deduplication or bad-row filters: the generator adds both |
| a gold business view | the full query; it is used as it is | config blocks or engine syntax |
| a Kimball dimension, fact or calendar | nothing: the pack generates the SQL | – |

### 6.6 acceptance.yaml

Every business scenario (`AX-n`) maps to one acceptance test (`AT-n`):

| Method | What it is | How it passes |
|---|---|---|
| `automated` | engine-neutral SQL that returns rows only on failure. Tagged `acceptance`, never scheduled | `dpf test run --live` finds zero rows on the deployed, seeded build |
| `static` | a named check that `dpf` runs on the manifest and the generated files | at every `dpf test run` and G4 |
| `attestation` | a human confirms what SQL cannot check | `dpf test attest` by someone with the `attested_by_role` |

```yaml
  - id: AT-3
    verifies: [AX-3]
    method: automated
    model: fct_order_line
    description: SO-1001 line 2, landed three times, appears once with quantity 6 and net amount 810.00.
    sql: |
      SELECT COUNT(*) AS line_rows, MAX(quantity) AS quantity, MAX(net_amount) AS net_amount
      FROM {{ ref('fct_order_line') }}
      WHERE order_id = 'SO-1001' AND order_line_no = 2
      HAVING COUNT(*) != 1 OR MAX(quantity) != 6 OR MAX(net_amount) != 810

  - id: AT-5
    verifies: [AX-5]
    method: attestation
    attested_by_role: finance

  - id: AT-11
    verifies: [AX-11]
    method: static
    check: freshness_policy
    element: observability:OB-1
```

(AT-5 and AT-11 also have a `description`.) Static checks available today:

| `check` | `element` | Verifies |
|---|---|---|
| `restatement_window` | `model:<fact>` | incremental builds rewrite only dates inside the restatement window |
| `freshness_policy` | `observability:OB-n` | a scheduled freshness check exists with the declared limit and calendar |
| `reject_gate_blocks_publication` | `model:<gold model>` | a rejected row blocks every downstream refresh |
| `policy_tag_masking` | `policy:PT-n` | tagged columns carry the tag and mask, and no gold view exposes them |
| `sharing_listing_only` | `port:<port>` | the consumer gets a listing subscription only, with no customer columns |
| `current_state_only` | `model:<model>` | every model is current-state and none keeps attribute history |
| `access_limited` | `port:<port>` | only the declared groups can read the data, and there is no sharing |

The `fixture:` key says how to seed the build before the live run.

### 6.7 Templates for the Define and Design stages

`framework/templates/` holds a template for every document from a candidate use case to G1. Read
[`framework/templates/README.md`](../framework/templates/README.md) for the detail.

| Stage | Template | Use it to | Worked example |
|---|---|---|---|
| Define 1 | [`define/1-use-case.pdf`](../framework/templates/define/1-use-case.pdf) | describe one candidate use case | [UC-SALES-001](../examples/sales_performance/define/use-case.pdf) |
| Define 2 | [`define/2-scorecard.pdf`](../framework/templates/define/2-scorecard.pdf) | score up to five use cases for value and ease | [UC-SALES-001](../examples/sales_performance/define/scorecard.pdf); [seed portfolio](../examples/use-case-portfolio/scorecard.pdf) |
| Define 3 | [`define/3-prioritisation.pdf`](../framework/templates/define/3-prioritisation.pdf) | place them on the matrix and record a signed decision | [UC-SALES-001](../examples/sales_performance/define/prioritisation.pdf); [seed portfolio](../examples/use-case-portfolio/prioritisation.pdf) |
| Define 4 | [`define/4a-brd.pdf`](../framework/templates/define/4a-brd.pdf) or [`define/4b-prd.pdf`](../framework/templates/define/4b-prd.pdf) | write the business or product requirements | [BRD-SALES-002](../examples/sales_performance/define/brd.pdf) (no PRD example yet) |
| Design | [`design/tdd-spec.md`](../framework/templates/design/tdd-spec.md), [`semantics.md`](../framework/templates/design/semantics.md), [`product.yaml`](../framework/templates/design/product.yaml), [`adr.md`](../framework/templates/design/adr.md) | write the documents that G1 checks | [TDD-SALES-002](../examples/sales_performance/specs/tdd/spec.md), [`semantics.md`](../examples/sales_performance/specs/tdd/semantics.md), [`product.yaml`](../examples/sales_performance/product.yaml), [ADRs](../examples/sales_performance/adr/) |

The Define templates are fillable PDFs written in business language. `dpf` does not read
them and no gate checks them. In the framework repository, the `assess-use-case` agent skill
([`.agents/skills/assess-use-case/`](../.agents/skills/assess-use-case/SKILL.md)) checks a
filled use case against its template before the panel scores it: every section complete,
answers specific and in business language, and the evidence for each scorecard criterion.
The scorecard uses 11 weighted criteria scored from 1 to 5:
seven for value and four for ease, including data readiness and delivery risk. The
prioritisation matrix splits each axis at 3.0 into four quadrants: quick win, strategic bet,
fill-in and deprioritise. Change the default weights in `framework/templates/scoring.yaml`, then run
`make templates`.

The business writes either a BRD or a PRD. Both answer the same rubric, and the
`author-brd` skill records either one as the BRD in the repository. A PRD keeps its number
(`PRD-SALES-003` is recorded as `BRD-SALES-003`) and the Purpose line names it with
`**Source:**`. Name the approved use case on the same line with `**Use case:**`.

Two worked examples show the templates filled in:
[`examples/use-case-portfolio/`](../examples/use-case-portfolio/README.md) scores the three
use cases of the seed template, and
[`examples/sales_performance/define/`](../examples/sales_performance/define/README.md) traces
UC-SALES-001 through BRD-SALES-002 to the decisions of TDD-SALES-002.

## 7. Understand what the generators produce

One manifest, its SQL bodies and the packs produce every file in `generated/<product>/`.
Never edit generated files. Change the inputs and generate again.

| Folder or file | Contents |
|---|---|
| `dataform/` | `workflow_settings.yaml` and `definitions/{sources,staging,silver,gold,assertions}/*.sqlx` |
| `dbt/` (with `--engine dbt`) | `dbt_project.yml`, `profiles.yml.example`, `macros/`, `models/`, `tests/`, `orchestration.md` |
| `terraform/` | a module with no provider blocks (see below) |
| `test-spec.json` | every test case, its method, severity and requirements |
| `dag.json`, `dag.md` | the composed pipeline |
| `data-product.json`, `catalog-registration.json` | the product description and the Knowledge Catalog registration document |
| `observability-policy.json`, `quality-policy.json` | the policies in contract form |
| `raw/`, `staging/`, `semantic/` | one contract document per raw table, staging model and modelled table |
| `README.md`, `MANIFEST.json` | a summary, and the sha256 of every file plus the build digest |

`gaps.md` (from `dpf brd validate`) and `trace.md` and `trace.json` (from `dpf trace`) land in
the same folder but are not part of the build.

### What a staging model becomes

One staging body becomes a chain of views. The reject gate makes bad rows stop publication
instead of disappearing.

```mermaid
flowchart LR
  RAW["raw_order_lines (append-only)"] --> CAND["stg_order_lines__candidates: body, ROW_NUMBER dedupe, _reject_reason"]
  CAND --> CUR["stg_order_lines: rank 1 and no reject reason"]
  CAND --> REJ["stg_order_lines_rejects: rank 1 with a reject reason"]
  REJ --> GATE["assert_stg_order_lines_no_rejects"]
  GATE -->|"must pass before"| DOWN["dimensions, fact, gold views"]
  CUR --> DOWN
```

The candidates view ranks rows with `ROW_NUMBER()` over the natural key, latest
`dedupe_order` first. It sets `_reject_reason` to the first quarantine rule that fails
(`QR-1` or `QR-2` in the example). A `_history` view is added only when a Type 2 dimension
reads the staging model.

### Kimball output

- **Type 2 dimension.** The surrogate key is `FARM_FINGERPRINT` of the natural key and the
  version number. The first version opens at `1900-01-01`, so older facts find it. Later
  versions open at the source change time. The current version closes at `9999-12-31`. An
  unknown member with key `-1` catches facts whose dimension row has not arrived.
- **Transaction fact.** It joins each dimension as at the start of the event date in the
  business timezone: `TIMESTAMP(s.order_date, 'Australia/Perth')`. A missing member becomes
  `COALESCE(sk, -1)`, so the row is kept and reported, never dropped. An incremental fact
  rewrites only the restatement window (`updatePartitionFilter` in Dataform).
- **Calendar.** One row per day from `start_date` to `end_date`.

### Markers, assertions and blocking

Every generated SQL file carries one `dpf:` marker line, which the trace matrix reads:

```sql
-- dpf: model=fct_order_line layer=silver role=fact skill=kimball/model-transaction-fact satisfies=R-2,R-3,R-7,R-8,R-9
```

Each automated test case becomes an assertion (Dataform) or a singular test (dbt). Blocking
non-acceptance assertions become dependencies of every downstream non-staging action, so
`fct_order_line` lists the grain, history and reject-gate assertions in its `dependencies`.
Acceptance assertions are tagged `acceptance` and are not scheduled.

### Dataform and dbt differences

| Topic | Dataform | dbt |
|---|---|---|
| Project file | `workflow_settings.yaml`, `dataformCoreVersion: 3.0.0` | `dbt_project.yml`, dbt 1.8 or later |
| Schedules | `orchestration.tf` creates a release configuration and one workflow configuration per schedule | dbt has no scheduler. `orchestration.md` gives one `dbt build --select tag:<schedule> --exclude tag:acceptance` command per schedule, to run from Cloud Composer, Cloud Run jobs or Workflows |
| Policy tag variables | `policy_tag_*` may stay empty for offline `dataform compile`; at runtime a `pre_operations` guard fails closed unless `enforce_policy_tags` is explicitly disabled | `policy_tag_*` are required. An empty tag fails the build instead of publishing unprotected columns |
| Failed rows | assertion views in the assertions dataset | `store_failures` into the assertions dataset |
| Pipeline-failed alert | yes | no |

### The Terraform module and the wrapper

The generated module has no provider blocks. Files appear only when the manifest needs them:
`customer_orders` has no `governance.tf`, `sharing.tf` or `quality.tf`.

| File | Creates |
|---|---|
| `versions.tf`, `variables.tf`, `outputs.tf` | Terraform 1.5 or later, `google` and `google-beta` `>= 7.17, < 9.0`; inputs; outputs for datasets, policy tags, listings, and Knowledge Catalog Data Product / Domain IDs |
| `datasets.tf` | one dataset per purpose in `deployment.datasets` |
| `access.tf` | dataset access grants and transitive authorised views (`google_bigquery_dataset_access`) |
| `governance.tf` | taxonomy (or shared enterprise `taxonomy_ref`), policy tag, data masking policy, masked-reader and fine-grained-reader grants |
| `catalog.tf` | Knowledge Catalog Data Product (`google_dataplex_data_product`), Data Assets (`google_dataplex_data_product_data_asset`, gated by `enable_post_build_resources`), and optional Business Glossary (`google_dataplex_glossary*`, gated by `manage_glossary`) |
| `sharing.tf` | BigQuery sharing exchange and listing with restricted query results (`google_bigquery_analytics_hub_*`), and an optional subscriber |
| `orchestration.tf` | Dataform only: a release configuration (default `dataform_release_schedule = ""` on governed products per ADR-017 so releases occur only on reviewed deploys), and one workflow configuration per schedule |
| `monitoring.tf` | scheduled freshness (`INFORMATION_SCHEMA.TABLE_STORAGE`) and volume queries that raise `ERROR()` on breach; log-based metrics and alert policies that link the runbook (including quality scan failure alerts) |
| `quality.tf` | Knowledge Catalog data quality scans (`google_dataplex_datascan`, gated by `enable_post_build_resources`, with `catalog_publishing_enabled = true`) for `observability.quality_scans` |
| `control.tf` | control tables `extract_watermark`, `landing_manifest`, `schema_registry` |

The example [Terraform wrapper](../examples/sales_performance/terraform/main.tf) is a root
module. It sets the providers and passes inputs to `../../../generated/sales_performance/terraform`.
To change infrastructure, change the manifest and generate again.

### MANIFEST.json and the build digest

`MANIFEST.json` records the `dpf_version`, the `engine`, the `build_digest` and the sha256 of
every generated file.

The build digest covers the dpf version, the generator code (`dpf/generate/*.py`), the engine
choice, the manifest, the acceptance mapping, the sign-off, the BRD version, the SQL bodies,
the registry with any overlay, and the packs, rules and adapters. It does not cover skills or
the text of the spec files. The dbt rendering of the same product has its own digest
(`sha256:9ba387ecb6b4…` today), because the engine is an input.

### Golden copies and determinism

The golden copies in `tests/golden/` are the reviewed output: `customer_orders`,
`sales_performance` and `sales_performance--dbt`.

| Command | Does |
|---|---|
| `dpf generate <p>` | writes `generated/<p>/` |
| `dpf generate <p> --engine dbt` | writes `generated/<p>--dbt/`. The declared engine gives the normal build |
| `dpf generate <p> --check` | builds twice, requires identical bytes, and compares with `tests/golden/<p>/` |
| `dpf generate --all --check --no-write` | the same for every product, plus each engine with a `tests/golden/<p>--<engine>/` folder |
| `dpf generate <p> --update-golden` | replaces the golden copy with this build. Review the diff first |

A new product has no golden copy, so G3 fails until you create one with
`dpf generate <p> --update-golden`.

## 8. Test the build and record evidence

### Test cases

`dpf generate` writes `test-spec.json` with every case:

| Case id | Checks | Method | Severity |
|---|---|---|---|
| `grain:<model>` | the grain columns are unique | automated | block |
| `grain_not_null:<model>` | the grain columns are not null | automated | block |
| `reject_gate:<staging model>` | the `_rejects` view is empty | automated | block |
| `scd_overlap:<dimension>` | Type 2 versions do not overlap | automated | block |
| `scd_current:<dimension>` | exactly one current version per key | automated | block |
| `integrity:<fact>:<column>:not_null` | fact keys are present | automated | block |
| `integrity:<fact>:<dimension>:late_arrival` | facts that resolved to the unknown member | automated | warn |
| `quality:QR-n` | quality rules that do not quarantine | automated | the rule's severity |
| `acceptance:AT-n` | `acceptance.yaml` | as declared | block |

### Evidence rules

- Evidence lives in `evidence/<product>/*.json` (contract `test-evidence.v1`).
  `dpf test run --live` writes `run-<UTC time>.json`. `dpf test attest` writes
  `attest-AT-n-<UTC time>.json`.
- A result counts only when its `artefact_digest` equals the current build digest. Results for
  any other digest are stale. For each test id, the latest result wins.
- Static cases need no evidence file. `dpf` evaluates them again at every G4 run.
- A missing or stale result always fails, even for a warn-level case. A warn-level case that
  ran on this build and failed is only a warning.
- Commit the evidence files. They are the acceptance pack for that build.

### How a live run works

`dpf test run <p> --live` needs `google-cloud-bigquery` and uses your Application Default
Credentials. For each automated case it replaces each `{{ ref('x') }}` with the table in
`deployment`, runs `SELECT COUNT(*) AS n FROM (<case SQL>)`, and records `passed` when `n` is
0. Otherwise it records `failed` with the count. `--only <case id> ...` runs some cases;
`--env <name>` labels the environment (default `test`). Without the library, the run fails
with `--live needs google-cloud-bigquery (pip install google-cloud-bigquery)`.

## 9. Monitor and operate the product

### What runs in the deployed project

| Signal | Source | Alert |
|---|---|---|
| Freshness (`OB-n`) | scheduled query on `INFORMATION_SCHEMA.TABLE_STORAGE`, every `check_every`, inside the calendar | `dpf_<product>_monitor_check_failed` |
| Volume | scheduled query that counts rows per `window` by `date_column` | `dpf_<product>_monitor_check_failed` |
| Breaking schema drift | extractor log line with `dpf_alert: schema_drift_breaking` | `dpf_<product>_schema_drift_breaking` |
| Extract failure | extractor log line with `dpf_alert: extract_failed` | `dpf_<product>_extract_failed` |
| Failed build | failed Dataform workflow invocation | `dpf_<product>_pipeline_failed` (Dataform only) |
| Data quality | Knowledge Catalog data quality scans on `quality_scans.schedule` | `dpf_<product>_quality_scan_failed` |

Each alert policy links a runbook section: `#freshness-or-volume-breach`, `#schema-drift`,
`#extract-failed` or `#pipeline-failed`.

### Evaluate a run with dpf monitor

`dpf monitor <p> --evidence <file>` reads a `run-evidence.v1` file, such as the
[fixture](../tests/evals/monitor-breach/run-evidence.json) in
[section 5.8](#58-monitor-the-deployed-product). The file has `observed_at`, a `run_id`, and
one entry per model with `name`, `last_built_at` and, for volume, `rows_in_window`. It can
also list `checks` and `drift_events`.

- **Freshness.** Age is `observed_at` minus `last_built_at`. A policy with a `calendar` is
  evaluated only inside its days and hours, start and end included. Outside, `dpf` notes that
  it did not evaluate the check.
- **Volume.** `rows_in_window` must be inside `expected_rows` ± `tolerance_pct`. For OB-3 that
  is 40,000 ± 60%, so 16,000 to 64,000.
- **Checks and drift.** A failed entry in `checks`, or an entry in `drift_events` with
  `classification: breaking`, is a breach.

Without `--evidence`, `dpf monitor` reads the deployed tables in BigQuery. Without the
library it stops with this message:
`pass --evidence <run-evidence.json>, or install google-cloud-bigquery to observe the deployed product`.

`--open-change` writes `changes/monitor-<product>-<kind>-<YYYYMMDD-HHMM>.md`. The kind
is `freshness`, `volume`, `check`, `schema-drift`, or `incident` for a mix.

### Respond to an alert

The [runbook](../examples/sales_performance/RUNBOOK.md) has one section per alert:

| Alert | First step | Fix |
|---|---|---|
| Freshness or volume breach | check the extractor (`landing_manifest`, latest ingest time), then the Dataform invocations | re-run or backfill; `dpf monitor` must then report no breach |
| Pipeline failed | find the failed assertion | reject gate: fix the data at the source and re-run. Grain or history: treat as a defect and open a change |
| Schema drift (breaking) | read `changes` in the log entry; agree the change with the source owner | migrate the raw table if a type changed, then run the extractor with `--accept-schema` |
| Extract failed | read `stage` and `error` in the log entry | fix credentials, network or quota, then re-run; the lookback window re-reads late rows |

Never delete an assertion to get a refresh through.

### The example extractor

[extract_postgres.py](../examples/sales_performance/extract/extract_postgres.py) runs beside the
database and makes outbound HTTPS calls only (ADR-015). It lands rows at least once in raw;
staging deduplication makes them count once. Each batch commits raw rows, the watermark and the
landing manifest in one BigQuery transaction, so a failed run commits nothing. Exit codes: `0`
success or no new rows, `1` failure or breaking drift, `2` config or usage error. See
[extract/README.md](../examples/sales_performance/extract/README.md).

## 10. Change a product safely

All changes after the first release flow through a normal Git pull request — and when a
monitor breach triggers work, `dpf monitor --open-change` writes a concise single-file
Markdown breach brief (`changes/<id>.md`) quoting the breach, affected requirements, runbook
link and checklist. Because every product co-locates its specs beside
`product.yaml` (`products/<id>/specs/{brd,tdd}/`), Git diffs show requirement changes, design
changes, SQL changes and golden-copy diffs together in one review, while `dpf validate` and
`dpf check --gate G3` enforce spec structure and traceability mechanically.

### Which specs a change touches

| Change | BRD update | TDD update | Business re-approval |
|---|---|---|---|
| New measure or attribute requested | Yes | Yes | Yes |
| Grain or history behaviour changes | Yes | Yes | Yes: `playback.md` (`semantics.md`) is signed again (`dpf signoff`) |
| Re-partitioning, reservation sizing, engine swap | No | Yes | No: engineering lead only |
| Methodology graduation with unchanged semantics | No | Yes | No |
| Operational fix after a monitor breach | No | No | No (`requires_spec_change: false`) |

### A BRD version bump makes the design stale

In a scratch copy, the BRD version was raised from 1.2.0 to 1.3.0 in both BRD files:

```text
$ dpf tdd stale

TDD currency
  ok | customer_orders: TDD, manifest and sign-off are current with BRD-SALES-001@1.1.0
FAIL | sales_performance: TDD satisfies BRD-SALES-002@1.2.0 but the BRD is now BRD-SALES-002@1.3.0
FAIL | sales_performance: product.yaml satisfies BRD-SALES-002@1.2.0 but the BRD is now BRD-SALES-002@1.3.0
FAIL | sales_performance: sign-off was given against BRD-SALES-002@1.2.0, the BRD is now BRD-SALES-002@1.3.0

3 failure(s), 0 warning(s)
```

G1 shows the same three failures. Update the TDD `Satisfies` line and the manifest
`satisfies` key, get a new signature, and run the gates again.

### Order of work for a change

1. Open a branch and, if responding to a monitoring breach, generate the single-file breach brief (`changes/monitor-<product>-<kind>-<YYYYMMDD-HHMM>.md`) with `dpf monitor <product> --open-change`.
2. Update the BRD (`specs/brd/`), the TDD (`specs/tdd/`), or both directly in Git. If the BRD changed, re-sign G0 (`dpf brd signoff <product>`).
3. Update `product.yaml`, the SQL bodies and `acceptance.yaml`.
4. If the semantic digest changed, update `playback.md` (`semantics.md`) and get a new G1 signature (`dpf signoff <product>`).
5. Run `dpf check <product> --gate G3`. Review the golden diff and accept it with `dpf generate <product> --update-golden`.
6. Deploy, run `dpf catalog register <product>`, record new G4 evidence, and run `dpf check <product> --gate G4`.
7. Merge the pull request.

## 11. Keep the framework itself correct

### Validate and lint

```text
$ dpf validate

validate · contracts
  ok | 27 contracts are valid JSON Schema 2020-12 and every $ref resolves
…
  ok | 2 packs and 4 adapters conform; every claimed role × engine is implemented
…
  ok | 23 ADRs carry id/status/decides; all 5 cited ADRs exist
…
$ dpf lint

lint · tool tiers
  ok | 30 skills: tiers match the registry, no tier 4/5 skill bypasses an MCP server, bespoke skills cite ADRs
…
lint · terminology
  ok | prose uses current product names (Knowledge Catalog, BigQuery sharing, ...)
```

The terminology check reads Markdown, registry YAML and the HTML docs. It ignores code blocks,
inline code and URLs, so API names such as `google_dataplex_datascan` may appear there.

### Behavioural evals

Each eval copies the workspace to a temporary folder, breaks one thing on purpose, runs one
command and checks the result. `dpf eval` runs all 26 in about a minute. `dpf eval --id <id>`
runs one. [tests/evals/README.md](../tests/evals/README.md) states what each eval asserts.

| Command | Evals |
|---|---|
| `brd validate`, `check` G0 | `incomplete-brd`, `modelling-vocabulary` |
| `check` G1 | `fitness-warn`, `governance-gate`, `grain-violation`, `history-semantics`, `no-methodology-envy`, `orphan-design`, `port-without-model`, `signoff-invalidated`, `stale-tdd` |
| `compose` | `compose-selects-extract`, `unimplemented-adapter`, `unsupported-engine` |
| `generate` | `idempotency` |
| `check` G4 | `reject-gate-required`, `stale-evidence` |
| `lint` | `tool-tier` |
| `monitor` | `monitor-breach` |

### CI and make targets

| CI job | Runs |
|---|---|
| `gates` | installs `.github/requirements/dev.txt` with hashes, then `dpf check --all --gate G3` (including native spec validation), `dpf generate --all --check --no-write`, `dpf eval`, `python -m pytest` |
| `artefacts` | for Layer-0 `bootstrap/`, every golden copy, and the example wrapper: `terraform fmt -check`, `init -backend=false` and `validate` (Terraform 1.9.8); `npx @dataform/cli@3.0.71 compile`; `dbt parse` with `.github/requirements/dbt.txt`; LookML validation |

The `artefacts` job is the only place where generated code meets the real tools before a
deployment.

| Target | Runs |
|---|---|
| `make install` / `make lock` | hash-locked install as CI does / re-pin `.github/requirements/*.txt` (needs `uv`) |
| `make check` | `dpf check $(PRODUCT) --gate G3`; `PRODUCT` defaults to `--all` |
| `make gates` | the same at G4 (fails until deployed-run evidence exists) |
| `make golden` | `dpf generate --all --update-golden` (review the diff) |
| `make evals`, `make test` | `dpf eval`; `pytest` on `tests/unit` and `tests/contracts` |
| `make ci` | `check`, `evals`, `test`, then `dpf generate --all --check` |

## 12. Extend the framework

### Add a product

1. Add registry entries (source systems, glossary terms, entities, conformed dimensions) to
   `registry/` or to an overlay folder named by `registry_overlay`.
2. Write the BRD in `products/<id>/specs/brd/`. Pass G0.
3. Write the TDD and `playback.md` (`semantics.md`) in `products/<id>/specs/tdd/`.
4. Write `products/<id>/product.yaml`, `sql/`, `acceptance.yaml` and any product ADRs in
   `products/<id>/adr/`. Get the signature with `dpf signoff`.
5. Pass G2. Generate, review the output, create the golden copy with
   `dpf generate <id> --update-golden`, and pass G3.
6. Commit the specs, the manifest, the bodies and the golden copy together.

### Add a skill

Create `skills/<id>/SKILL.md`, or `methodologies/<pack>/skills/<id>/SKILL.md`. It uses the
Agent Skills front matter with a `metadata.dpf` block. From `extract-rdbms-watermark`, with
lists folded onto one line and a few keys left out:

```yaml
---
name: extract-rdbms-watermark
description: Pull changed rows from a relational source that Google Cloud cannot reach, ...
metadata:
  dpf:
    skill_id: extract-rdbms-watermark
    stage: extract
    scope: source
    selects_when:
      source.engine: [oracle, postgres, mysql, sqlserver]
      source.capture_mode: watermark
    tool_tier: 5
    tool: bespoke-code
    adr: ADR-015
    needs: [outbound_batch_extract]
---
```

- `dpf validate` checks the file against `skill.v1`.
- `dpf lint` checks that `tool` is in `registry/mcp_servers.yaml` with the same tier. A tier 4
  or 5 skill must not have a need that a tier 1 to 3 server covers, and each need must be in a
  tool's `covers` or in `no_mcp_option_yet`. A tier 5 skill must cite an existing ADR.
- G2 needs each source or model to match exactly one skill. Overlapping `selects_when`
  conditions fail as ambiguous.

Code under `examples/` or `products/` that imports a cloud SDK or a database driver needs a
marker such as `# dpf: skill=extract-rdbms-watermark tier=5 adr=ADR-015`, or `dpf lint` fails
it. Test fixtures use `# dpf: role=fixture` instead.

### Add a rule or a methodology pack

A rule is a YAML file in `methodologies/<pack>/rules/` (contract `rule.v1`) with `id`,
`severity`, `applies_to` (roles), `description` and `check`. For example, the Kimball rule
`additivity-declared` has `severity: block`, `applies_to: [fact]` and
`check: additivity_declared`. `check` names a Python function in `RULE_CHECKS` in
[dpf/methodology.py](../dpf/methodology.py). A new rule needs a new function there.

A pack is `methodologies/<id>/methodology.yaml` (contract `methodology-pack.v1`) plus
`METHODOLOGY.md`, `skills/` and `rules/`. It declares `roles` (each with a skill, the contract
it emits, its layers and required attributes), `planned_roles`, and `supported_engines` per
role. `dpf validate` fails a pack that lists an engine whose adapter does not implement the
role. The generators must also know how to render each new role (`dpf/generate/plan.py`).

### Add an engine adapter

An adapter is `engines/<id>/adapter.yaml` (contract `engine-adapter.v1`) with `engine_id`,
`status` (`implemented` or `planned`), `implemented_roles`, `renders`, `tool_tier` and `tool`.
The `dataflow` and `spark` adapters are `planned` with no roles, so compose fails any model
that uses them. To implement an engine, write a renderer in `dpf/generate/`, list its roles,
add a golden copy `tests/golden/<product>--<engine>/` so `dpf generate --all --check` covers
it, and add the real tool to the CI `artefacts` job.

### Add a static check

Add a function to `STATIC_CHECKS` in [dpf/testing.py](../dpf/testing.py) that returns a list
of problems. Then name it in `acceptance.yaml` with `check:` and `element:`.

### Add an eval

Create `tests/evals/<id>/eval.yaml` with an `id`, an `asserts` sentence, the mutations to
apply, the command to run and the expected result.
[tests/evals/README.md](../tests/evals/README.md) shows a full example.

| Part | Options |
|---|---|
| `mutate` | `set`, `delete`, `replace`, `append`, `write`, `remove` |
| `run.command` | `check` (with `gate`), `brd`, `lint`, `validate`, `compose`, `generate`, `trace`, `monitor` (with `evidence`, `open_change`) |
| `expect` | `outcome`, `messages`, `level`, `absent`, `files`, `dag_node` |

Run it with `dpf eval --id <id>`. It passes when the command gives the expected result.

## 13. CLI reference

```text
$ dpf --help
usage: dpf [-h] [--version]
           {validate,lint,brd,tdd,signoff,compose,generate,trace,test,monitor,check,proto,looker,agent,eval,init} ...
```

`dpf --version` prints `dpf 0.3.0`. The common flags `--json`, `--quiet` and `--root <path>`
go **after** the subcommand, for example `dpf check --all --gate G3 --json`.

| Command | Arguments | Writes | Notes |
|---|---|---|---|
| `validate` | – | – | contracts, skills, packs and adapters, ADRs, product documents |
| `lint` | – | – | tool tiers, bespoke-code markers, ADR references, terminology |
| `brd validate` | `[product] [--all] [--no-write]` | `generated/<p>/gaps.md` | G0 completeness, vocabulary, `brd/signoff.yaml` digest & SoD |
| `brd signoff` | `<product> --by <principal> [--role business_owner] [--date] [--note] [--link URL ...] [--decision-id ID] [--auth-provider P] [--workflow-execution-id ID] [--goldfish-digest SHA] [--authored-by P]` | `specs/brd/signoff.yaml` | G0 digest-bound BRD approval (`brd-signoff.v1`, ADR-021) |
| `tdd stale` | – | – | every product against its BRD version |
| `tdd resolve` | `<product>` | – | prints the resolution guide and methodology recommendation |
| `signoff` | `<product> --by <name> --role <role> [--date] [--note] [--link URL ...] [--decision-id ID] [--auth-provider P] [--workflow-execution-id ID] [--goldfish-digest SHA] [--authored-by P]` | `specs/tdd/signoff.yaml` | records G1 semantics playback signature with optional Control Plane provenance |
| `compose` | `[product] [--all] [--no-write]` | `dag.json`, `dag.md` | G2 · Compose |
| `generate` | `[product] [--all] [--engine E] [--env ENV] [--semantic-layer ...] [--check] [--update-golden] [--no-write]` | `generated/<p>/` | G3 · Build ([section 7](#7-understand-what-the-generators-produce)) |
| `trace` | `[product] [--all] [--no-write] [--print]` | `trace.json`, `trace.md` | G3 traceability |
| `test plan` | `<product>` | – | prints the cases; with `--json`, the test spec |
| `test run` | `<product> [--live] [--env E] [--project-id P] [--only ID ...]` | `evidence/<p>/run-*.json` (live only) | static checks only without `--live` |
| `test attest` | `<product> <AT-n> --by <name> --role <role> [--authored-by P] [--note] [--link URL ...] [--env] [--decision-id ID] [--auth-provider P] [--workflow-execution-id ID]` | `evidence/<p>/attest-*.json` | enforces `attested_by_role`, `roles.yaml` bindings, and SoD |
| `catalog` | `{register,verify} <product> [--env E] [--project-id P] [--location L] [--dry-run] [--create-domain] [--publish]` | Knowledge Catalog Data Domain / Data Product / Assets | binds into pre-existing domain (`registry/domains.yaml`); `--publish` hard-gated on G4 |
| `monitor` | `<product> [--env E] [--evidence FILE] [--open-change]` | `changes/monitor-*.md` (with `--open-change`) | observability policy (`INFORMATION_SCHEMA.TABLE_STORAGE`) |
| `check` | `[product] [--all] [--gate proto\|G0-G4\|define..test]` | as the gates do, except `gaps.md` | default gate G3 (`build`); cumulative |
| `proto` | `{init,import-dataform,import-looker,promote} <product> ...` | `products/<p>/` (+ specs on `promote`) | fast-path prototyping (ADR-016..018) |
| `looker` | `{deploy,verify,cockpit} <product> [--env E] [--project-id P] [--profile PROF] [--publish] [--presentation-server-url URL] ...` | Looker connection, project, UDD, HTML cockpit | deploys LookML via `looker-cli`, verifies tile queries, and builds/publishes a LookML-backed Stephen Few cockpit (asks for Presentation Server URL on first run) |
| `agent` | `{check-tools,deploy,verify} [<product>] [--env E] [--project-id P] [--location L] [--dry-run] [--skip-install]` | live `DataAgent` (`geminidataanalytics.googleapis.com`) | checks/installs Google Data Cloud tools non-interactively, upserts grounded Conversational Analytics agents, and verifies remote `publishedContext` parity |
| `eval` | `[--id ID ...]` | temporary copies only | behavioural evals |
| `init` | `<target>` | the new workspace | the target must be empty |

| Exit code | Meaning | Example |
|---|---|---|
| 0 | every check passed (warnings allowed) | `all checks passed (0 warning(s))` |
| 1 | at least one failure | `2 failure(s), 0 warning(s)` |
| 2 | usage error | `unknown product 'nope' (known: customer_orders, sales_performance)` |

With `--json`, the report is one JSON object with `failures`, `warnings` and `entries`. In
`dpf check --json`, each entry has `gate`, `section`, `level` (`ok`, `warn`, `fail` or `info`)
and `message`.

## 14. Fix common failures

All messages below are real output from this guide's runs.

| Message | Cause | Fix |
|---|---|---|
| `BRD contains modelling vocabulary that belongs in the TDD: scd, fact table` | design words in the BRD | say what the business needs; move grain and history to the TDD |
| `group C (Level of detail) unanswered: level_of_detail.drill_to, level_of_detail.distinct_by` | a rubric answer is missing | ask the business owner the question in `gaps.md` |
| `brd.yaml does not conform to brd.v1: (root): 'level_of_detail' is a required property` | a required key is missing | add the key |
| `TDD is stale: it satisfies BRD-SALES-002@1.2.0 but the BRD is BRD-SALES-002@1.3.0` | the BRD version went up | update the TDD `Satisfies` line, the manifest `satisfies` and the signature |
| `D-3: TDD grain (order_id, order_line_no) differs from manifest grain (order_id) for fct_order_line` | the manifest and the TDD disagree on grain | fix the wrong side; a real grain change needs a BRD and TDD delta |
| `signature is invalid: semantics.md or a model's grain/history changed since sign-off` | the semantic digest changed | show the change to the business owner and sign again |
| `differs from golden copy: differs README.md; differs …` | the build changed | review the diff; accept it with `dpf generate <p> --update-golden` |
| `no evidence for build sha256:…` | no result for the current build | run the command named in the message on a deployed build |
| `evidence is for an older build digest; re-run against the current build` | an input changed after the test ran | run the tests or attestations again on the new build |
| `AT-5 must be attested by role 'finance', not 'sales'` | wrong role | ask someone with the role in `attested_by_role` |
| `--live needs google-cloud-bigquery (pip install google-cloud-bigquery)` | the `[gcp]` extra is missing | `pip install -e '.[gcp]'` |
| `pass --evidence <run-evidence.json>, or install google-cloud-bigquery to observe the deployed product` | `dpf monitor` has no data source | pass `--evidence` or install the `[gcp]` extra |
| `freshness OB-1: sales_performance_monthly is 150 minutes old (limit 90) [R-10]` | a breach of the observability policy | follow the runbook; use `--open-change` to track the fix |
| `../my-workspace exists and is not empty` | `dpf init` into a used folder | choose an empty folder |
| `unknown product 'nope' (known: customer_orders, sales_performance)` | a wrong product id (exit code 2) | use a known id |
| `name a product or pass --all` | no product given (exit code 2) | add the product id or `--all` |
| `Aggregations of aggregations are not allowed at [20:29]` (Dataform assertion `acceptance_at_3`) | a select alias had the same name as a column used in `HAVING`, so BigQuery read `MAX(quantity)` as `MAX(MAX(quantity))` | give each aggregate its own alias. G3 cannot catch SQL meaning; only a deployed run does |
| `Automatic release is not supported in first-party repositories that enabled strictActAsChecks.` | a cron schedule on the release configuration of a Dataform-hosted repository | set `dataform_release_schedule = ""` and release on each deploy (runbook step 1) |
| `git_commitish is not specified` | the release PATCH body had only `releaseCompilationResult` | send `gitCommitish` in the body too |
| `Error creating Datascan: … The source BigQuery table of the data scan is not found` | the first `terraform apply` on a new project runs before the tables exist | build once, then apply again |

If a check fails in CI but not locally, compare `dpf --version` and the build digest. A
different generator version gives a different digest.

## 15. Limitations and roadmap

### Known limitations

- **G4 needs a real deployment and real people.** Neither worked example ships pre-recorded
  sandbox G4 evidence (`examples/sales_performance/evidence/README.md`), so `dpf check --all --gate G4`
  fails honestly until you deploy to your own Google Cloud project, run `dpf test run <product> --live`,
  and capture domain attestations (`dpf test attest`). The example sign-offs use illustrative
  `@example.com` principals paired with `examples/registry/roles.yaml`.
- **No BigQuery dry run in G3.** G0 to G3 run offline. Dataform `compile` and dbt `parse`
  check syntax and references, not what the SQL means. The sandbox found an AT-3 query that
  compiled cleanly and failed in BigQuery. Only a deployed run catches this.
- **Seeded environments need a full refresh.** The seed dates are fixed (March to June 2026)
  and an incremental run restates only the last 90 days, so older seed lines never reach the
  fact without a full refresh.
- **The module assumes a prepared project.** APIs, service agents, groups, service accounts
  and the Dataform repository must exist first. Set `enable_post_build_resources = false` on
  the initial `terraform apply` before tables exist, run Dataform/dbt once, then flip
  `enable_post_build_resources = true` to create Knowledge Catalog data assets and quality scans.
- **Freshness measures rebuild time.** The checks read `INFORMATION_SCHEMA.TABLE_STORAGE.storage_last_modified_time`. A
  healthy hourly build over a stalled extract looks fresh. The volume check and the
  `extract_failed` alert cover that case.
- **Warn-level assertions still fail a Dataform invocation.** They block nothing downstream,
  but Dataform marks the invocation failed, so the `pipeline_failed` alert fires. Check which
  assertion failed before you act.
- **Policy tag variables fail closed at runtime.** Pass `policy_tag_*` from
  `terraform output policy_tags`. In dbt, an empty tag fails immediately; in Dataform, offline
  `dataform compile` succeeds for CI, while `pre_operations` fails closed at execution time
  unless `enforce_policy_tags` is explicitly disabled.
- **As-at joins use the start of the day.** Facts use the dimension version that was valid at
  the start of the event date in the business timezone. A change made during a day applies to
  that day's facts only from the next day.
- **Type 2 history starts at go-live** in the example, because the source keeps no segment
  history. `semantics.md` says so.
- **`dpf` does not change the product status.** The generated `data-product.json` shows
  `provisional` while BRD assumptions are open (ADR-009). Otherwise it copies the manifest
  `status`. The status is part of the build digest, so publish as a release build: set
  `status: published`, regenerate and deploy, then record evidence for that build (see the
  runbook, section 5).

### Found by the sandbox deployment

| Problem | Why the offline gates missed it | Fix |
|---|---|---|
| AT-3 used `quantity` and `net_amount` as aliases, so `HAVING MAX(quantity)` became an aggregate of an aggregate | compile and parse do not run SQL | aliases `max_quantity` and `max_net_amount`. In BigQuery the corrected query passes on the seed and fails when the expected quantity is changed to 7 |
| A Dataform-hosted repository rejects a cron on the release configuration (strict act-as checks) | `terraform validate` cannot know the repository type | new variable `dataform_release_schedule`. Set it to `""` and release on each deploy |
| The BigQuery sharing listing failed with user credentials that had no quota project | the provider decides this at apply time | the wrapper sets `billing_project` and `user_project_override` |
| The quality scans need their tables | the order spans two tools: Terraform, then Dataform | apply again after the first build |

The deployment also corrected a documentation claim. The runbook said that loading both seed
phases before building loses the first version of a Type 2 row. It does not: raw keeps every
landed version, the dimensions rebuild from `stg_<entity>_history`, and the sandbox full
refresh kept both versions of C-001.

### Verified with the real tools

The maintainers ran these tools on the current golden copies. CI repeats the tool checks on
every push (the `artefacts` job). The sandbox rows come from the deployment on 5 October
2026; CI does not repeat them.

| Tool and version | Result |
|---|---|
| Dataform CLI 3.0.71, `compile` | 0 errors. `sales_performance`: 18 tables, 36 assertions, 4 declarations. `customer_orders`: 10, 14 and 3. Run locally with `@dataform/core` 3.0.71; CI lets the CLI install the pinned core 3.0.0 |
| `dbt-core` 1.12.5 with `dbt-bigquery` 1.12.1, `parse` | the dbt rendering of `sales_performance`: 18 models, 36 tests, 4 sources |
| Terraform 1.9.8, `fmt -check` and `validate` | pass for all three golden modules (one per product, plus the dbt rendering) and for the example wrapper around the generated module |
| `dpf validate` (spec & contract validator) | all 22 specifications, 27 contracts (including `brd-signoff.v1`), 30 framework skills, 2 packs and 23 ADRs pass |
| `pytest` | full unit & regression test suite passes (including G0/G1/G4 RBAC & SoD, Knowledge Catalog `catalog.tf` & `dpf catalog`, dbt/Dataform/semantic-layer hardening) |
| Optional companion Control Plane (`ADR-021`) | Reference architecture deployed outside this repository: Cloud Run API & Approval Workbench, Firestore Native, BigQuery `dpf_control.decision_ledger`, Eventarc, Cloud Workflows, and Gemini Enterprise A2A agents |
| Sandbox reference run: Terraform 1.9.8, Dataform & `dpf test run --live` | Verified end-to-end against a sandbox BigQuery project (Terraform apply, full refresh & hourly Dataform runs, reject-gate stop test, live SQL acceptance checks, and `dpf monitor`) |

### Planned

| Area | Planned work |
|---|---|
| Engines | Dataflow and Spark adapters (declared, no roles yet) |
| Kimball & Modelling | Data Vault 2.0, bridge and hierarchy tables, periodic snapshot facts, accumulating snapshot facts (today `direct` and Kimball `fact_type: transaction` compose) |
| Capture | CDC for the example source once a network route exists. This is a TDD-only change: compose then selects `extract-rdbms-cdc` |
| Security & FinOps | BigQuery Row-Level Access Policies (RLS), Customer-Managed Encryption Keys (CMEK), FinOps slot/bytes budgets, and automated breaking-change deprecation windows |
| Companion Control Plane (`ADR-021`) | Optional production Cloud Run IAP + per-user OAuth (`--authorization-id`) reference deployment outside this repository |

## Related documents

| Document | Purpose |
|---|---|
| [README.md](../README.md) | overview and quick start |
| [AGENTS.md](../AGENTS.md) | rules for coding agents |
| [framework/project.md](../framework/project.md) | platform context, naming policy and non-negotiables |
| [RUNBOOK.md](../examples/sales_performance/RUNBOOK.md) | deploy and operate the example |
| [local-source-connectivity.md](local-source-connectivity.md) | connect an on-premises source |
| [docs/adr/README.md](adr/README.md) | platform decisions |
| [tests/evals/README.md](../tests/evals/README.md), [tests/golden/README.md](../tests/golden/README.md) | evals and golden copies |

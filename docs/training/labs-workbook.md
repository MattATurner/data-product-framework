# Hands-On Lab Workbook — Labs 1 to 7 + Timed Break-Fix Capstone

Every lab below tags the owning roles (`[Track A: Business Leaders & SMEs]` vs. `[Track B: Architects, Engineers & Governance Leads]`), states the learning objective, walks through exact commands verified live against Google Cloud, and ends with an automated self-check checkpoint.

Work inside a fresh scratch branch (`git checkout -b workshop-lab`) or a scratch copy of the repository so you can reset cleanly between labs.

---

## Lab 1 — Portfolio Triage & Candidate Use-Case Scoring (60 min)

**Roles:** `[Track A Leads]` Business Leaders, Domain Owners, Business Analysts · `[Track B Supports]` Data Architects  
**Surface:** Fillable PDFs (`framework/templates/define/`) + optional `assess-use-case` CLI check  
**Goal:** Stop weak or vague ideas before engineering writes a line of SQL — by verifying business-case readiness and scoring Value vs. Ease objectively.

### Scenario

A regional retail director proposes a new analytics product: *"Give us an executive sales dashboard with real-time BigQuery fact tables so we can grow revenue."* Your Portfolio Panel must evaluate whether this idea is ready to score and compare it against three competing proposals.

### Step 1.1 — Inspect a Weak Submission vs. a Ready Submission

Run the mechanical readiness checker on both included fixtures:

```bash
python3 .agents/skills/assess-use-case/scripts/check_use_case.py \
  .agents/skills/assess-use-case/fixtures/weak-use-case.yaml \
  --format md
```

Observe the **Blocking** findings: vague business questions without named decisions, missing data-readiness evidence, and modelling jargon sneaking into a business proposal.

Now inspect the worked retail example (`UC-SALES-001`):

```bash
python3 .agents/skills/assess-use-case/scripts/check_use_case.py \
  examples/sales_performance/define/use-case.yaml \
  --format md
```

### Step 1.2 — Score Value vs. Ease as a Human Portfolio Panel (25 min)

Open the fillable Define templates (or their worked examples):

- `framework/templates/define/2-scorecard.pdf` (11 weighted criteria: 7 Value, 4 Ease)
- `framework/templates/define/3-prioritisation.pdf` (2×2 matrix split at 3.0: Quick Win, Strategic Bet, Fill-In, Deprioritise)
- Reference worked portfolio: `examples/use-case-portfolio/scorecard.pdf` and `examples/use-case-portfolio/prioritisation.pdf`

**Group Exercise (Track A leads):**

1. Take the candidate use case from your own business domain (or use the retail proposal above).
2. Answer three critical readiness questions in plain commercial English:
   - *Which concrete decision changes when this figure moves?*
   - *Who is the single accountable Domain Owner?*
   - *What is the honest data-readiness and delivery risk (1–5)?*
3. Score all 11 criteria as a table (notice `assess-use-case` deliberately **refuses** to invent numeric scores — humans own funding priorities).

### Lab 1 Checkpoint

- You can articulate why **Value ≥ 3.0 and Ease ≥ 3.0** lands in the **Quick Win** quadrant (`UC-SALES-001`: Value `3.05`, Ease `3.33`, `107/170`).
- Every blocking gap in the weak fixture is converted into a plain-English question for the sponsor — never guessed by an engineer.

---

## Lab 2 — Domain Ownership & Plain-English BRD Authoring: Gate G0 (90 min)

**Roles:** `[Track A Leads]` Business Leaders, Domain Owners, SMEs · `[Track B Observes]` Architects & Governance Leads  
**Goal:** Bind a data product to a pre-existing enterprise Data Domain, prove the modelling-jargon firewall works, and lock Gate G0 with Separation of Duties (`author != approver`).

### Step 2.1 — Inspect Pre-Existing Enterprise Data Domains

Data Domains usually exist in Knowledge Catalog *before* any single data product is proposed. Open `examples/registry/domains.yaml`:

```bash
cat examples/registry/domains.yaml
```

Notice four critical governance controls:

1. `knowledge_catalog_domain_id: sales` maps the product's business domain directly to an existing Knowledge Catalog Data Domain.
2. `owner: sales-operations` names the accountable Domain Owner.
3. `create_if_missing: false` guarantees product teams **bind into existing enterprise domains** instead of spawning duplicate shadow domains.
4. `glossary_id: sales-glossary` anchors shared business terms across every product in the domain.

### Step 2.2 — Run Clean Gate G0 Validation

```bash
dpf brd validate sales_performance
```

Confirm all rubric groups (`A`–`K`), domain registration, glossary definitions, zero modelling jargon, and digest-bound `specs/brd/signoff.yaml` pass cleanly.

### Step 2.3 — Deliberate Failure Drill #1: Trip the Jargon Firewall

Create a scratch copy of `sales_performance` under `products/` (or run inside a temporary directory) and sneak two engineering phrases into the BRD:

```bash
mkdir -p /tmp/dpf-lab2 && cp -r framework registry docs examples /tmp/dpf-lab2/
# Inject "fact table" and "SCD" into the plain-English BRD:
python3 -c '
from pathlib import Path
p = Path("/tmp/dpf-lab2/examples/sales_performance/specs/brd/spec.md")
p.write_text(p.read_text() + "\nStore order lines in a BigQuery fact table with SCD Type 2 partitions.\n")
'
dpf brd validate sales_performance --root /tmp/dpf-lab2
```

**Observe two simultaneous failures:**

1. `BRD contains modelling vocabulary that belongs in the TDD` (blocks engineering jargon in business specs).
2. `BRD signature is invalid` (editing a single sentence after G0 approval immediately invalidates the SHA-256 `brd_digest`).

### Step 2.4 — Deliberate Failure Drill #2: Trip Separation of Duties (SoD) & Role RBAC

Try to self-approve a BRD where author and approver are the same person, and try signing as an unauthorised principal:

```bash
# 1. Self-approval MUST fail (author == approver):
dpf brd signoff sales_performance \
  --by sales-operations@example.com \
  --role business_owner \
  --authored-by sales-operations@example.com \
  --root /tmp/dpf-lab2
dpf brd validate sales_performance --root /tmp/dpf-lab2

# 2. Unauthorised principal MUST fail against examples/registry/roles.yaml:
dpf brd signoff sales_performance \
  --by random-contractor@example.com \
  --role business_owner \
  --authored-by business-analyst@example.com \
  --root /tmp/dpf-lab2
dpf brd validate sales_performance --root /tmp/dpf-lab2
```

### Step 2.5 — Record a Valid G0 Sign-Off & Hand Off to Track B

Restore clean prose in `/tmp/dpf-lab2`, re-sign with valid Separation of Duties (`business-analyst@example.com` authored, `sales-operations@example.com` approved), and confirm `dpf brd validate` returns exit code `0`:

```bash
cp examples/sales_performance/specs/brd/spec.md /tmp/dpf-lab2/examples/sales_performance/specs/brd/spec.md
dpf brd signoff sales_performance \
  --by sales-operations@example.com \
  --role business_owner \
  --authored-by business-analyst@example.com \
  --note "Approved at Day 1 Workshop Midday Handshake" \
  --root /tmp/dpf-lab2
dpf brd validate sales_performance --root /tmp/dpf-lab2
rm -rf /tmp/dpf-lab2
```

### Lab 2 Checkpoint (Midday Handshake)

- Track A has formally signed off `BRD-SALES-002@1.2.0` bound to a SHA-256 digest and existing `sales` Data Domain.
- Track A understands what they will return for on Day 2 Finale: the 1-page Plain-English Playback (`semantics.md`) and parallel Finance/Merchandising G4 attestations.

---

## Lab 3 — Grounded Design, Methodology Fitness & Goldfish Playback: Gate G1 (105 min)

**Roles:** `[Track B]` Data Architects & Governance Leads  
**Goal:** Derive methodology, grain, history, and privacy controls directly from BRD signals, catch an unmasked restricted-column leak at compile time, and run a blind Zero-Context Goldfish playback check.

### Step 3.1 — Derive Design Signals Mechanically from the BRD

Compare how the same framework recommends `direct` for `customer_orders` vs. `kimball` for `sales_performance`:

```bash
dpf tdd resolve customer_orders
dpf tdd resolve sales_performance
```

Notice the rule: **a methodology is a cost paid for a benefit.** `customer_orders` has `current_only` history and no cross-team conformance requirement, so `direct` is optimal. `sales_performance` requires point-in-time historical customer segments (`R-4`) and cross-team Finance/Merchandising conformance (`R-5`, `R-6`), justifying Kimball Type 2 dimensions backed by `ADR-SALES-002-01`.

### Step 3.2 — Inspect the 1-Page Business Playback & Semantic Digest

Read `examples/sales_performance/specs/tdd/semantics.md`. Notice there is **zero SQL, zero `SCD2`, zero `surrogate_key`**. Instead, it states in plain English:

- What one row means (grain in business terms)
- What is excluded from net sales (cancelled lines stay visible, excluded from revenue)
- Honest Day-1 limitations (customer segment history starts at go-live because the source overwrites in place)

### Step 3.3 — Deliberate Failure Drill #3: Catch Governance & Privacy Drift at G1

Run four built-in mutation evals individually to watch Gate G1 catch subtle design errors before a single table is created:

```bash
dpf eval --id grain-violation
dpf eval --id history-semantics
dpf eval --id agf-restricted-leak
dpf eval --id signoff-invalidated
```

Inspect what `agf-restricted-leak` checks: when `governance.agf.enabled: true` is declared, **every `RESTRICTED` column** must be covered by a BigQuery column policy tag on semantic models and is strictly barred from external BigQuery sharing listings — even if masked internally.

### Step 3.4 — Zero-Context Goldfish Blind Playback Exercise (25 min)

Read `.agents/skills/goldfish-verify/SKILL.md`. Pair up in twos:

- **Partner 1 (The Elephant):** Holds `examples/sales_performance/specs/brd/spec.md` and `semantics.md`.
- **Partner 2 (The Goldfish):** Reads **only** `examples/sales_performance/product.yaml` and `examples/sales_performance/sql/*.sql` (never the BRD!) and reconstructs 5 bullet points describing what the product actually calculates, excludes, and masks.
- Compare the Goldfish's bullets against `semantics.md` — any discrepancy is **silent semantic drift** caught *before* asking a business executive to sign G1.

### Lab 3 Checkpoint

- `dpf check --all --gate G1` exits `0`.
- You can explain how BRD `domain` & `business_owner` parity, `authorized_view` anti-bypass checks, and `semantic_digest` locking protect G1.

---

## Lab 4 — Deterministic Multi-Plane Compilation & Golden Copies: Gates G2–G3 (90 min)

**Roles:** `[Track B]` Data Engineers & Analytics Engineers  
**Goal:** Compile one product manifest into synchronised SQL pipelines (both Dataform and dbt), Terraform security/catalog modules, governed LookML Explores/Dashboards, and requirement traceability matrices.

### Step 4.1 — Compose the Pipeline DAG (Gate G2)

```bash
dpf compose sales_performance
cat generated/sales_performance/dag.md
```

Verify every stage selected a concrete skill and engine adapter, and every business scenario (`AX-1..AX-14`) maps to an executable acceptance test (`AT-1..AT-16`).

### Step 4.2 — Compile Both Dataform AND dbt from the Same Manifest (Gate G3)

```bash
dpf generate sales_performance
dpf generate sales_performance --engine dbt
dpf check --all --gate G3
```

Inspect the four synchronised planes generated under `generated/sales_performance/`:

1. **Data Pipelines (`dataform/` and `../sales_performance--dbt/dbt/`):**
   - Inspect `generated/sales_performance/dataform/definitions/silver/dim_customer.sqlx` — locate the `pre_operations` **fail-closed PII policy-tag guard**.
   - Inspect `generated/sales_performance--dbt/dbt/macros/assert_policy_tag.sql` — locate the matching dbt runtime fail-closed guard.
2. **Infrastructure & Knowledge Catalog (`terraform/`):**
   - Inspect `generated/sales_performance/terraform/catalog.tf` (`google_dataplex_data_product`, `google_dataplex_data_product_data_asset` gated by `enable_post_build_resources`, and `google_dataplex_glossary*`).
   - Inspect `generated/sales_performance/terraform/quality.tf` (`catalog_publishing_enabled = true`) and `monitoring.tf` (`region-${var.region}.INFORMATION_SCHEMA.TABLE_STORAGE`).
3. **Governed Semantic Layer & BI (`semantic_layer/lookml/`):**
   - Inspect `generated/sales_performance/semantic_layer/lookml/views/fct_order_line.view.lkml` (`_dpf_pk` symmetric-aggregate primary key and `is_cancelled = FALSE` measure filter).
   - Inspect `generated/sales_performance/semantic_layer/lookml/dashboards/executive_sales_pulse.dashboard.lookml` (zero-baseline Stephen Few charts).
4. **End-to-End Traceability (`dpf trace`):**

```bash
dpf trace sales_performance --print
```

### Lab 4 Checkpoint

- `dpf generate --all --check --no-write` exits `0` (proving byte-identical determinism against `tests/golden/`).
- Every active BRD requirement (`R-1`..`R-13`) traces cleanly through `Decision -> Manifest Element -> Generated Artefact -> Test Case`.

---

## Lab 5 — Live Cloud 2-Phase Deployment, Fail-Closed PII & Quarantine Drills (165 min)

**Roles:** `[Track B]` Platform Engineers & Data Engineers  
**Prerequisites:** Modes 2 or 3 (Google Cloud sandbox). *(Mode 1 offline attendees inspect the generated HCL/SQL and run `dpf eval --id reject-gate-required`.)*

### Step 5.1 — Layer-0 Workspace Bootstrap (20 min)

Run either Mode 2 (existing sandbox project) or Mode 3 (fresh project):

```bash
# Mode 2 (existing project):
./bootstrap/deploy-existing-project.sh \
  --project-id <YOUR_PROJECT_ID> \
  --region us-central1 \
  --timezone UTC \
  --skip-data-cloud-tools \
  --yes

# OR Mode 3 (fresh project):
./bootstrap/deploy.sh \
  --project-id dpf-lab \
  --region us-central1 \
  --timezone UTC \
  --org-id <YOUR_ORG_ID> \
  --billing-account <YOUR_BILLING_ACCOUNT> \
  --skip-data-cloud-tools \
  --yes
```

Export your bootstrapped project ID from `registry/agent-config.json`:

```bash
export DPF_GCP_PROJECT=$(python3 -c 'import json; print(json.load(open("registry/agent-config.json"))["gcp_project_id"])')
echo "Active sandbox project: $DPF_GCP_PROJECT"
```

### Step 5.2 — Layer-1 Phase 1 `terraform apply` (Datasets, Policy Tags, Glossary & Data Product)

Generate artefacts, copy the hydrated `tfvars` template, fill in your three real Cloud Identity Google Groups, enable glossary management (`manage_glossary = true`), and keep `enable_post_build_resources = false` for Phase 1:

```bash
dpf generate sales_performance
cd examples/sales_performance/terraform
cp terraform.tfvars.hydrated terraform.tfvars
# Edit consumer_group, analyst_group, contact_reader_group in terraform.tfvars
# and set: manage_glossary = true

terraform init
terraform apply -auto-approve
terraform output
```

**Verify live outputs:** You should see ~50 resources created, including `policy_tags`, `listings`, `catalog_domain` (interpolating your real project ID & region), and `data_product` (`projects/<your-project>/locations/us-central1/dataProducts/sales-performance`).

### Step 5.3 — Load Seed Phases 1 & 2 and Push Dataform Code

Return to the repository root and seed `raw_pg_local` with Phases 1 and 2 (which introduce March orders, amended lines, cancelled orders, and June 1 customer segment / product category changes):

```bash
cd ../../..
python3 examples/sales_performance/seed/generate_seed.py --phase 1 --load --project "$DPF_GCP_PROJECT"
python3 examples/sales_performance/seed/generate_seed.py --phase 2 --load --project "$DPF_GCP_PROJECT"
```

Commit `generated/sales_performance/dataform/` into your bootstrapped Dataform repository (`dpf-workspace`, or the repository name in `terraform.tfvars`) via the Dataform Console or REST API.

### Step 5.4 — Security Drill #1: Prove the Fail-Closed PII Policy-Tag Guard Live

1. In BigQuery Dataform (`dpf-workspace`), compile `main` with `policy_tag_pii_contact` left empty (`""`) and execute `dim_customer`.
2. **Expected result:** BigQuery **blocks execution immediately** with:
   `dpf fail-closed: compilation variable policy_tag_pii_contact is empty; deploy via Terraform release config or set enforce_policy_tags: false for dev`
3. Now compile using the Terraform-managed release configuration (`releaseConfigs/sales-performance`), which injects the real `policy_tag_pii_contact` resource name, update the current release, and run a **Full Refresh** invocation as `dataform-runner@<project>.iam.gserviceaccount.com`.
4. **Expected result:** **54/54 Dataform actions succeed** — every staging table, SCD2 dimension (`dim_customer` holds two versions of `C-001`: `SMB` then `ENTERPRISE`), fact table, gold view, sharing view, and all 36 assertions pass.

### Step 5.5 — Quality Drill #2: Trigger the Quarantine Reject Gate (Optional Live Drill)

*(Run this after Lab 6 G4 evidence if you want clean G4 first, or run now and clear with Phase 4!)*

```bash
# Phase 3 injects order SO-1005 with customer_id = NULL:
python3 examples/sales_performance/seed/generate_seed.py --phase 3 --load --project "$DPF_GCP_PROJECT"
```

Run Dataform again: `stg_order_lines_rejects` captures `SO-1005` with reason `missing_customer_id`, `assert_stg_order_lines_no_rejects` fails, and **gold publication stops cleanly** while preserving last-known-good executive numbers. Then load Phase 4 (`--phase 4 --load`) and re-run with full refresh to clear quarantine.

### Lab 5 Checkpoint

- BigQuery datasets (`raw_pg_local`, `stg_sales`, `slv_sales`, `gold_sales`, `share_sales_partner`, `dpf_assertions`, `dpf_control`) are populated and verified.
- You have seen the fail-closed PII policy-tag guard block an unmasked build live.

---

## Lab 6 — Knowledge Catalog Data Domain Binding, G4 Evidence & `--publish` (60 min)

**Roles:** `[Track B]` Governance Leads & Data Engineers  
**Goal:** Attach physical BigQuery tables to the Knowledge Catalog Data Product, run live SQL acceptance tests, prove `--publish` blocks until G4 passes, bind into the `sales` Data Domain, and link all 30 columns to Business Glossary terms.

### Step 6.1 — Layer-1 Phase 2 `terraform apply` (Data Assets & Data Quality Scans)

Now that the BigQuery tables exist, flip `enable_post_build_resources = true` and apply:

```bash
cd examples/sales_performance/terraform
sed -i.bak 's/enable_post_build_resources = false/enable_post_build_resources = true/' terraform.tfvars
terraform apply -auto-approve
cd ../../..
```

Confirm 5 resources added: 3 `google_dataplex_data_product_data_asset` attachments (`sales-performance-monthly`, `sales-order-line-detail`, `sales-performance-partner-extract`) and 2 `google_dataplex_datascan` quality scans.

### Step 6.2 — Run Live BigQuery Acceptance Tests (`dpf test run --live`)

```bash
dpf test run sales_performance --live --project-id "$DPF_GCP_PROJECT"
```

Expected result: **45/47 checks pass live** (`36` SQL grain/SCD2/integrity/acceptance assertions with `0 failing row(s)` + `9` static/LookML checks), and a digest-bound evidence file is written to `evidence/sales_performance/run-*.json`.

### Step 6.3 — Verify Both Hard Governance Guards (Pre-Attestation & Missing Domain)

```bash
# Guard A: Gate G4 MUST hold until Finance (AT-5) and Merchandising (AT-8) attest:
dpf check sales_performance --gate G4

# Guard B: --publish MUST refuse to publish before Gate G4 passes:
dpf catalog register sales_performance --project-id "$DPF_GCP_PROJECT" --publish --dry-run

# Guard C: Without --create-domain, registering against a missing Data Domain MUST fail cleanly:
dpf catalog register sales_performance --project-id "$DPF_GCP_PROJECT"
```

### Step 6.4 — Create/Verify the Data Domain & Bind (Pre-Finale Prep)

In a real enterprise, the Data Domain Owner has already provisioned `sales` in Knowledge Catalog. In a fresh lab project, simulate the Domain Owner creating `sales` once via `--create-domain` (without `--publish` yet — Business Leaders will unlock `--publish` during the Day 2 Finale!):

```bash
dpf catalog register sales_performance --project-id "$DPF_GCP_PROJECT" --create-domain
dpf catalog verify sales_performance --project-id "$DPF_GCP_PROJECT"
```

**Verify live in Google Cloud Console (`BigQuery -> Knowledge Catalog`):**

- Data Domain `sales` exists with owner contact `sales-operations`
- Data Product `sales-performance` is bound into `sales` (`dataDomainBindings/dp-sales-performance`)
- All 3 BigQuery Data Assets are attached, `30/30` column glossary definition EntryLinks are active, and `dpf_status` is still `draft` awaiting Business Leader G4 attestation!

---

## Lab 7 — Day-2 Business-Calendar Monitoring & Timed Break-Fix Capstone (60 min)

**Roles:** `[Track B]` All Technical Participants (Teams of 2–3)

### Part A — Live Business-Calendar Monitoring & Traced Change Brief (15 min)

Observe your live BigQuery deployment:

```bash
dpf monitor sales_performance --project-id "$DPF_GCP_PROJECT"
```

Notice `OB-1` and `OB-2` report exact minutes since last build (via dataset-least-privilege BigQuery table metadata), while `OB-3` flags `0 rows per P1D` because the seed fixture dates are fixed in March–June 2026.

Now test the offline breach-to-change workflow:

```bash
dpf monitor sales_performance \
  --evidence tests/evals/monitor-breach/run-evidence.json \
  --open-change
ls -la changes/
```

Inspect the generated `changes/monitor-sales-performance-*.md` brief: it quotes the exact breach, links the affected BRD requirement (`R-10`) and runbook anchor, and gives the operator a verification checklist.

### Part B — Timed 45-Minute "Rescue the Broken Data Product" Capstone

Your instructor distributes a broken branch (or each team runs the 5 sabotage commands below inside `/tmp/dpf-capstone` without peeking at the solution!). Your mission: restore `dpf check sales_performance --gate G3` and `dpf lint` to **0 failures** in 45 minutes — **without weakening any gate or fabricating any sign-off**.

**Setup your team's sabotaged workspace:**

```bash
rm -rf /tmp/dpf-capstone && mkdir -p /tmp/dpf-capstone
cp -r framework registry docs examples tests /tmp/dpf-capstone/
python3 - <<'PY'
from pathlib import Path
import yaml

root = Path("/tmp/dpf-capstone")
# Sabotage 1: Grain drift between TDD and manifest (silver fct_order_line)
mp = root / "examples/sales_performance/product.yaml"
man = yaml.safe_load(mp.read_text())
for m in man["layers"]["silver"]["models"]:
    if m["name"] == "fct_order_line":
        m["grain_columns"] = ["order_id"]  # missing order_line_no!
# Sabotage 2: Unmasked RESTRICTED PII column (drop policy_tags)
man["governance"]["policy_tags"] = []
# Sabotage 3: Enable Looker PDT without an ADR
man["semantic_layer"]["looker"]["allow_pdt"] = True
mp.write_text(yaml.safe_dump(man, sort_keys=False))

# Sabotage 4: Silent WHERE clause in staging SQL dropping rows before quarantine
sqlp = root / "examples/sales_performance/sql/stg_order_lines.sql"
sqlp.write_text(sqlp.read_text().rstrip() + "\nWHERE qty > 0\n")

# Sabotage 5: Edit BRD prose after G0 approval (voids brd_digest & injects jargon)
brdp = root / "examples/sales_performance/specs/brd/spec.md"
brdp.write_text(brdp.read_text().rstrip() + "\nExpose a BigQuery surrogate key on every row.\n")
print("Capstone workspace sabotaged at /tmp/dpf-capstone — run `dpf check sales_performance --gate G3 --root /tmp/dpf-capstone` to start!")
PY
```

**Scoring Rubric (100 points):**

- `+20 pts` per sabotage cleanly diagnosed and fixed at its root cause (never by deleting a rule or editing `tests/golden/` by hand)
- **Bonus `+10 pts`:** First team to restore `dpf check sales_performance --gate G3 --root /tmp/dpf-capstone` with `0 failures` AND explain which gate (`G0`, `G1`, `G3`) caught each defect and why.

---

## Day 2 Joint Finale — Feasibility Bounce, Parallel G4 Attestations & Executive Showcase (90 min)

**Roles:** `[Joint: Track A Rejoins Track B!]`

### Finale Act 1 — Non-Linear Feasibility Bounce Walkthrough (20 min)

Track B walks Track A through the real `sales_performance` constraint: the on-premises PostgreSQL server blocks inbound CDC, so instead of silently shipping stale data, Engineering bounced the trade-off back to Business (`BRD v1.0.0 -> v1.1.0 -> v1.2.0`), Business accepted hourly outbound watermark extraction with a 15-minute lookback window, and signed the updated 1-page `semantics.md` playback.

### Finale Act 2 — Parallel G4 Domain Attestations Unlocking Live Publication (25 min)

Track A controllers (Finance and Merchandising) record their two independent G4 attestations with Separation of Duties enforced (`--authored-by data-architect@example.com`):

```bash
# Finance Controller attests AT-5 (Month-end GL net sales tie-out):
dpf test attest sales_performance AT-5 \
  --by finance-controller@example.com \
  --role finance \
  --authored-by data-architect@example.com \
  --note "Reconciled live sandbox March-June net sales against Finance GL totals"

# Merchandising Lead attests AT-8 (Historical category hierarchy alignment):
dpf test attest sales_performance AT-8 \
  --by merchandising-lead@example.com \
  --role merchandising \
  --authored-by data-architect@example.com \
  --note "Confirmed GADGETS->WIDGETS historical product category alignment"
```

Now watch Gate G4 turn **100% green (`47/47 passed`)** and unlock live Knowledge Catalog publication:

```bash
dpf check sales_performance --gate G4
dpf catalog register sales_performance --project-id "$DPF_GCP_PROJECT" --publish
dpf catalog verify sales_performance --project-id "$DPF_GCP_PROJECT"
```

### Finale Act 3 — Live Showcase & 30-60-90 Day Rollout Charter (45 min)

1. Open Google Cloud Console (`BigQuery -> Knowledge Catalog`) and inspect the published `sales-performance` Data Product inside the `sales` Data Domain (`dpf_status=published`, `3` Data Assets, `30` column glossary links, `2` Data Quality Scans).
2. Co-author a one-page **30-60-90 Day Adoption Charter** jointly across Track A and Track B:
   - **Days 1–30:** Register 2–3 existing Data Domains in `registry/domains.yaml`, populate 25 shared glossary terms, score 3 candidate use cases, and ship 1 `direct` Quick Win end-to-end.
   - **Days 31–60:** Turn on CI Golden Copy PR gates + `dpf eval`, onboard a Kimball product with PII masking & LookML semantic governance.
   - **Days 61–90:** Scale across domains, wire business-calendar Slack/PagerDuty alerts, and evaluate optional companion enterprise patterns (`ADR-019` runtime guardians / `ADR-021` Gemini Enterprise approval workflows).

---

> AI Disclaimer: Parts of this document were prepared with the assistance of Google AI (Gemini) and reviewed by our team. While every effort has been made to ensure accuracy, AI-assisted content can contain errors or omissions - please review and validate all architectural recommendations, technical details, and operational assumptions within your environment before implementation.

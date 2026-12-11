# Data Product Framework: 60-Minute Multi-Persona Live Demonstration Walkthrough

Showcase Domain: Enterprise Retail and Grocery Sales  
Platform: Google Cloud (Gemini Enterprise, Cloud Workflows, Cloud Firestore, BigQuery, Knowledge Catalog, Looker, and Gemini Platform)  
Worked Product: sales_performance (UC-SALES-001 and BRD-SALES-002)  
Session Length: 60 minutes (15 min Executive Deck · 37 min Live Multi-Persona Demo · 8 min Proof & Q&A)

---

## Executive Summary

> **Deployment scope note:** Track 2 (Offline Walkthrough) and Track 3 (Live GCP BigQuery/Dataform/Looker Engineering Walkthrough) run entirely from this repository. Track 1 (Live Multi-Persona Gemini Enterprise & Serverless Control Plane) demonstrates the **optional companion enterprise architecture** defined in `ADR-021`, which is deployed separately in a dedicated control-plane Google Cloud project.

The Data Product Framework turns plain-English business intent into governed, tested data products on Google Cloud without forcing business stakeholders into Git or forcing engineers to chase informal approvals over email. When paired with the optional companion Control Plane (`ADR-021`), every product moves across three cleanly separated operating planes:

1. **Gemini Enterprise (Business Glass):** Business analysts, domain owners, Finance, and Merchandising draft use cases and BRDs in commercial English, review one-page playbacks, confirm approvals and attestations, and query the finished product on Day 2 — with zero Git or CLI friction.

2. **Serverless Control Plane (`dpf-control-plane`):** Cloud Workflows, Cloud Firestore Native, Eventarc, and a BigQuery Decision Ledger (`dpf_control.decision_ledger`) coordinate non-linear role handoffs, SLA nudges, feasibility bounces, parallel G4 attestations, and immutable Who/What/Where/When audit records while keeping the `dpf` compiler itself zero-daemon and repeatable.

3. **Antigravity (Engineering Factory):** Data architects and engineers resolve the TDD, verify source feasibility, run blind zero-context Goldfish critiques, compile all four cloud layers from one manifest (Dataform/dbt SQL, Terraform IAM and masking, governed LookML, and Knowledge Catalog aspects), and deploy live to BigQuery and Looker via `dpf` CLI and `dpf-control-plane-mcp`.

![Three-Plane Multi-Role Operating Model](images/dpf-control-plane-operating-model.svg)

---

## 60-Minute Run-of-Show (Minute-by-Minute Pacing)

Use this timing guide to keep a one-hour executive and technical session crisp, interactive, and on schedule.

| Time | Block | Surface | Persona(s) | Key Beat & Takeaway |
| :--- | :--- | :--- | :--- | :--- |
| **00–03** | Opening Hook & Agenda | Consultancy Deck (Slides 01–02) | Presenter | Frame the promise: plain English in, proven four-layer cloud product out, zero translation drift. |
| **03–15** | Executive Operating Model | Consultancy Deck (Slides 03–10) | Presenter | Walk 80/20 thesis, 3 Operating Planes, 6 Stages, 2×2 Priority Matrix, G0/G1 Honest Bounce, Elephant & Goldfish, 4-Layer Compile, and Scorecard (~90 sec/slide). |
| **15–17** | Cast & 14-Step Sequence | Consultancy Deck (Slides 11–12) | Presenter | Introduce the five personas and click the sequence exhibit to highlight SoD, G1→G0 Bounce, and Parallel G4 before switching tabs. |
| **17–24** | **Live Act 1:** Discover & Gate G0 | Gemini Enterprise + Approval Workbench | **Alex → Sarah** | Run readiness check (`DPF Use-Case Readiness`), show Sarah's pending inbox (`DPF Approvals & Attestations`), trigger casual-prose refusal, then confirm `APPROVED` on `wi-example-001` and watch Workbench update live. |
| **24–32** | **Live Act 2:** Design Bounce & Blind Playback | Antigravity / Terminal (`dpf`) | **Priya ↔ Sarah** | Explain on-prem NAT `bounce_feasibility_to_g0`, run `dpf brd validate sales_performance` and `dpf check sales_performance --gate G1`, show `semantics.md` playback and SHA-256 digest lock. |
| **32–40** | **Live Act 3:** 4-Layer Build & Live FHD | Antigravity / Terminal + FHD Server | **Priya** | Run `dpf check --all --gate G3`, `dpf generate sales_performance --engine dbt`, and `dpf trace sales_performance --print`; walk live 7-pillar FHD (`DPF-00`) toggling Business vs. Implementation lens. |
| **40–48** | **Live Act 4:** Parallel G4 & Audit Ledger | Terminal + Gemini Enterprise + BigQuery | **David ‖ Mei** | Run `dpf check sales_performance --gate G4` showing G4 holding for Finance (`AT-5`) and Merchandising (`AT-8`), show parallel role-scoped prompts, then query `dpf_control.decision_ledger` live in BigQuery to reveal Sarah's committed G0 row! |
| **48–53** | **Live Act 5:** Day-2 Virtuous Loop | Antigravity / Terminal | **Sarah & Priya** | Run `dpf monitor sales_performance --evidence tests/evals/monitor-breach/run-evidence.json --open-change` and `dpf eval` (26/26) to prove working-hours SLO monitoring and traced change briefs. |
| **53–60** | Proof, Cloud Stack & Q&A | Consultancy Deck (Slides 13–14) | Presenter | Return to slides for the 4-tier cloud stack + AGF symbiosis, live proof gauges, and executive Q&A. |

*(Running 8 minutes behind? Skip the optional `dbt` secondary compile in Act 3 and `dpf eval` in Act 5 to recover 8 full minutes without losing any governance beat.)*

---

## T-10 Minute Pre-Flight Checklist

Complete these five quick steps ten minutes before presenting so every tab, terminal, and live agent responds on the first click.

### 1. Start the Authenticated Approval Workbench Proxy (Terminal 1)

Because `dpf-control-plane-api` enforces authenticated IAM invocation (`--no-allow-unauthenticated`), leave this proxy running in a dedicated terminal window:

```bash
gcloud run services proxy dpf-control-plane-api \
  --region=us-central1 \
  --project="${CONTROL_PLANE_PROJECT_ID}" \
  --port=8080
```

### 2. Activate the Verified Local DPF Virtual Environment (Terminal 2)

```bash
cd /path/to/data-product-framework
source .venv/bin/activate
dpf --version
```

### 3. Open Five Browser Tabs in Left-to-Right Order

1. **Tab 1 — High-Level Consultancy Presentation:** Open `docs/presentation/dpf-consultancy-overview.html` locally (or from your configured Presentation Server). Press **P** to open the synchronised Presenter View with live timer and step-aware notes on your secondary display.

2. **Tab 2 — Gemini Enterprise (Business Glass):** Open your Gemini Enterprise engine dashboard in the Google Cloud Console (`https://console.cloud.google.com/gemini-enterprise/locations/global/engines/<YOUR_ENGINE_ID>/overview/dashboard?project=<YOUR_AGENT_PROJECT>`) and confirm all three companion agents show `ENABLED`: **DPF Use-Case Readiness**, **DPF BRD Facilitator**, and **DPF Approvals & Attestations**.

3. **Tab 3 — Live Approval Workbench UI:** Open `http://localhost:8080/?work_item=wi-example-001` (substituting your seeded work-item ID) so the room can see the exact `sha256` digest card flip from `OPEN` to `APPROVED` when Sarah confirms in Gemini Enterprise.

4. **Tab 4 — Live 7-Pillar Interactive FHD (`DPF-00`):** Open your configured FHD Server (`<YOUR_FHD_SERVER_URL>/fhd-server?cap=DPF`) or the offline fallback at `docs/fhd/dpf-data-product-framework-fhd.html`.

5. **Tab 5 — BigQuery Studio (Control Plane Project):** Open BigQuery Studio in `${CONTROL_PLANE_PROJECT_ID}` with the Decision Ledger query from Act 4 pasted and ready to execute.

*(Optional for Track 3 Live Looker steps: Run `looker-cli session login --oauth` if you plan to run `dpf looker deploy` or `dpf looker cockpit` live.)*

### 4. Verify Seeded Work Item Status (Read-Only Check)

```bash
curl -sS "http://localhost:8080/api/work-items?status=OPEN" | python3 -m json.tool | head -n 30
```

Confirm your seeded work item (for example `wi-example-001`, `sales_performance`, Gate `G0`, `authored_by: business-analyst@example.com`) shows `"status": "OPEN"` and has an active SLA window.

### 5. One-Command Rehearsal Reset (If You Dry-Run Before the Live Session)

If you approve `wi-example-001` during a pre-session rehearsal, run this command through the running proxy on `localhost:8080` to seed a fresh `OPEN` Gate G0 work item for `sales_performance` with the exact canonical `brd_digest` and a fresh 72-hour SLA window:

```bash
curl -sS -X POST "http://localhost:8080/api/work-items" \
  -H "Content-Type: application/json" \
  -d '{
    "product_id": "sales_performance",
    "domain": "sales",
    "gate": "G0",
    "kind": "APPROVE_BRD",
    "title": "Final SME BRD Approval — sales_performance",
    "summary": "Review plain-English BRD-SALES-002 (13 requirements, 14 acceptance scenarios, zero modelling jargon) and confirm G0 sign-off.",
    "assigned_role": "business_owner",
    "authored_by": "business-analyst@example.com",
    "artifact_id": "BRD-SALES-002",
    "artifact_version": "1.2.0",
    "artifact_digest": "sha256:947cae80ced084d1cb8d075ae9aaca6a1206767a9f9a904127fccacf930d4395",
    "sla_hours": 72
  }' | python3 -m json.tool
```

Copy the newly returned `"id"` (for example, `wi-...`) and open `http://localhost:8080/?work_item=<NEW_ID>` in Tab 3.

---

## Meet the Five Demo Personas

Run this walkthrough by switching cleanly between five realistic enterprise personas. Each persona works exclusively in their natural surface while the Control Plane enforces role boundaries (`registry/roles.yaml`), Separation of Duties (`author != approver`), and cryptographic digest matching.

| Persona | Role (`registry/roles.yaml`) | Primary Surface | What They Own in the Demo | Governance Proof Point |
| :--- | :--- | :--- | :--- | :--- |
| **Alex** | Business Analyst (`authored_by`) | **Gemini Enterprise** (`DPF Use-Case Readiness` & `DPF BRD Facilitator`) | Submits `UC-SALES-001` and co-drafts `BRD-SALES-002` strictly in commercial English with zero SQL or modelling jargon. | Tool isolation blocks modelling terms; cannot self-approve their own BRD (`HTTP 403` Separation of Duties). |
| **Sarah** | Sales Operations SME (`business_owner`) | **Gemini Enterprise** (`DPF Approvals & Attestations`) & Approval Workbench | Approves Gate G0 BRD (`wi-example-001`), resolves the G1-to-G0 feasibility bounce, signs the G1 one-page playback, and queries Day-2 figures. | Explicit `require_confirmation=True` sign-off bound to canonical `brd_digest` and `semantic_digest` — zero Git friction. |
| **Priya** | Lead Data Architect & Engineer (`data_architect`) | **Antigravity** (`dpf` CLI + `dpf-control-plane-mcp` + BigQuery/Looker) | Picks up `RESOLVE_TDD`, surfaces on-prem NAT source limits (`bounce_feasibility_to_g0`), compiles all 4 cloud layers (`G2-G3`), deploys, and runs live SQL tests. | Non-linear G1→G0 bounce instead of silent SLA downgrade; byte-identical multi-plane compilation from one manifest. |
| **David** | Finance Controller (`finance`) | **Gemini Enterprise** (`DPF Approvals & Attestations`) | Receives only Finance-scoped G4 work item `AT-5` (month-end net sales GL reconciliation) in parallel with Merchandising. | Role-scoped inbox hides unrelated tasks; writes digest-bound `evidence/sales_performance/attest-AT-5-*.json`. |
| **Mei** | Merchandising Lead (`merchandising`) | **Gemini Enterprise** (`DPF Approvals & Attestations`) | Receives only Merchandising-scoped G4 work item `AT-8` (product category alignment) in parallel with Finance. | Parallel Cloud Workflows fan-out (`David ‖ Mei`); Gate G4 turns green only when both attest the active `build_digest`. |

*(In a single-presenter sandbox, bind your demo presenter account to the five demo roles in `role_bindings` alongside the example domain principals so you can step through every persona from one laptop, while keeping `authored_by` on `wi-example-001` set to `business-analyst@example.com` so Separation of Duties passes cleanly when approving as Sarah.)*

---

## Multi-Persona End-to-End Sequence Flow

The diagram below traces all fourteen handoffs across the five personas, highlighting Separation of Duties at Gate G0, the non-linear feasibility bounce loop between Antigravity and Gemini Enterprise at Gate G1, repeatable four-plane compilation at Gates G2–G3, and parallel domain attestations at Gate G4.

![Multi-Persona Demo Sequence Diagram](images/dpf-multi-persona-sequence.svg)

<details>
<summary>View editable Mermaid sequence diagram source</summary>

```mermaid
sequenceDiagram
    autonumber
    actor Alex as Alex (Business Analyst)<br/>Gemini Enterprise
    actor Sarah as Sarah (Sales Ops SME)<br/>Gemini Enterprise
    participant CP as DPF Control Plane<br/>Workflows · Firestore · BQ · Goldfish
    actor Priya as Priya (Data Architect)<br/>Antigravity + MCP
    actor Domain as David (Finance) & Mei (Merch)<br/>Gemini Enterprise

    rect rgb(239, 245, 251)
        Note over Alex,Domain: Stages 1–2 · Discover & Describe (Gate G0 · SoD: Alex != Sarah)
        Alex->>CP: Draft plain-English BRD & submit (brd_digest) -> runs Goldfish G0
        CP->>Sarah: Open APPROVE_BRD (wi-example-001) & pause Cloud Workflow
        Sarah->>CP: Confirm APPROVED (require_confirmation=True)
        Note over CP: ACID Firestore + Eventarc -> BQ decision_ledger + specs/brd/signoff.yaml
    end

    rect rgb(254, 252, 232)
        Note over Alex,Domain: Stage 3 · Design (Gate G1 · Non-Linear Feasibility Bounce & Blind Playback)
        CP->>Priya: Dispatch RESOLVE_TDD via dpf-control-plane-mcp
        Priya-->>CP: On-prem NAT blocks inbound CDC -> bounce_feasibility_to_g0
        CP-->>Sarah: Route RESOLVE_BOUNCE trade-off (hourly outbound watermark)
        Sarah->>CP: Accept hourly SLA (BRD v1.2.0) -> resume Antigravity
        Priya->>CP: submit_tdd_for_playback (product.yaml + playback.md) -> blind Goldfish G1
        Sarah->>CP: Confirm G1 Playback APPROVED (semantic_digest) -> specs/tdd/signoff.yaml
    end

    rect rgb(236, 253, 245)
        Note over Alex,Domain: Stage 4 · Repeatable Multi-Plane Build (Gates G2–G3)
        CP->>Priya: Unlock G2–G3 -> dpf generate (Dataform, Terraform, LookML, Catalog)
        Note over Priya: Peer Golden PR Review -> Deploy BigQuery & Looker -> 41/41 live SQL tests pass
    end

    rect rgb(245, 243, 255)
        Note over Alex,Domain: Stages 5–6 · Parallel Domain Attestations (Gate G4) & Live Day-2 Loop
        Priya->>CP: request_g4_attestations (build_digest)
        par Parallel Cloud Workflows Fan-Out
            CP->>Domain: David (Finance) -> ATTEST_TEST AT-5 (GL net sales)
        and
            CP->>Domain: Mei (Merchandising) -> ATTEST_TEST AT-8 (product categories)
        end
        Domain->>CP: Both confirm ATTESTED -> evidence/attest-*.json + Gate G4 GREEN
        Priya->>Sarah: Publish Knowledge Catalog + Day-2 Data Agent -> live sales_performance Q&A
    end
```

</details>

---

## Choosing Your Demonstration Track

Pick the pace and setup depth that fit the room. Every track exercises the same worked product, `sales_performance`, across the same six human-gated steps.

![Operating Model — Six Human-Gated Steps](images/dpf-lifecycle.svg)

| Demonstration Track | Duration | Setup Required | Best Audience and Goal |
| :--- | :--- | :--- | :--- |
| **Track 1: Live Multi-Persona Control Plane & Gemini Enterprise Demo (Recommended for 60-Min Session)** | 35 to 40 minutes (+ 15 min deck) | Live `dpf-control-plane` Cloud Run API, 3 registered Gemini Enterprise A2A agents, local Workbench proxy, and `.venv` `dpf` CLI | Mixed executive, governance, and architecture audiences seeing multi-role handoffs, SoD, non-linear G1→G0 bounce, parallel G4, live FHD, and the live BigQuery Decision Ledger. |
| **Track 2: Fast Offline Walkthrough (Antigravity or Terminal)** | 10 to 12 minutes | Local `.venv` only (offline hydration) | Architects and product owners reviewing specs, Goldfish verification, G0/G1 digest signing, and four-plane compilation without cloud credentials. |
| **Track 3: Full Live Source-to-Looker Engineering Walkthrough** | 25 to 30 minutes | Layer-0 GCP bootstrap, `looker-cli` OAuth login, and local PostgreSQL simulator | Data engineering and analytics teams testing live quarantine gates, Type 2 history, native Looker dashboards, and the Stephen Few semantic cockpit. |
| **Track 4: Clean Customer Template Onboarding** | 5 minutes | GitHub Template clone plus `bootstrap/onboarding-prompt.md` | Platform leads seeing how a team strips worked examples and stands up a clean customer or domain repository on first run. |

---

## Stage-by-Stage Multi-Persona Demonstration Script

### Act 1 (Min 17–24) · Stages 01–02: Discover, Describe & SME Approval (Gate G0)

**Active Personas:** Alex (Business Analyst) → Sarah (Sales Operations SME / Business Owner)  
**Active Plane:** Gemini Enterprise (`DPF Use-Case Readiness`, `DPF BRD Facilitator`, `DPF Approvals & Attestations`) → Control Plane (`Cloud Workflows` + `Firestore` + `BigQuery`)

Alex starts in **DPF Use-Case Readiness** to check candidate `UC-SALES-001` before engineering invests a single hour, co-drafts `BRD-SALES-002` in plain English ("an individual line on a customer order"; "past sales keep the customer segment that applied on the sale date"), and hands Gate G0 sign-off to Sarah.

What happens automatically:

1. **Readiness Without Automated Scoring:** **DPF Use-Case Readiness** checks all eleven rubric sections and deliberately refuses to invent scorecard numbers — the human Portfolio Panel owns scoring (`Value 3.05`, `Ease 3.33`, `107 / 170` Quick Win).

2. **Tool-Enforced Jargon Firewall:** **DPF BRD Facilitator** has zero access to BigQuery schemas, SQL, or Terraform and blocks modelling words (`fact table`, `SCD`, `surrogate key`, `partition`, `BigQuery`).

3. **Goldfish G0 + Separation of Duties (`Alex != Sarah`):** On submission, the Control Plane computes canonical `brd_digest` (`sha256:947cae80ced084...`), runs a zero-context Goldfish G0 ambiguity pass (`include_contents="none"`), opens `wi-example-001` assigned strictly to `business_owner`, and blocks self-approval (`HTTP 403 Forbidden`) if `authored_by == actor_principal`.

4. **ACID Commit + Dual Audit Trail:** When Sarah confirms `APPROVED` (protected by ADK `require_confirmation=True`), a single Firestore transaction closes `wi-example-001`, writes an immutable `decisions/{id}` document, triggers Eventarc `dpf-decision-created` to mirror the row into BigQuery `dpf_control.decision_ledger`, projects `specs/brd/signoff.yaml`, and resumes the paused Cloud Workflow.

When a human steps in:

Sarah reviews the plain-English BRD summary and Goldfish findings in Gemini Enterprise (and Tab 3 Approval Workbench), confirms there are no unresolved `[NEEDS-DECISION]` gaps, and explicitly confirms `APPROVED` against the exact `sha256` digest.

**Live Prompt 1a — Alex Checks Readiness (Gemini Enterprise → DPF Use-Case Readiness):**

> *"Hi, I'm Alex. Can you check whether our Sales Performance business case is complete enough for the funding panel? We need net sales by customer segment, product category, and region reconciled with Finance and Merchandising, using our operational order system. Do not score it — just list anything missing as simple questions."*

**Live Prompt 1b — Portfolio Panel Approves Funding for the Use Case (Gemini Enterprise → DPF Approvals & Attestations):**

> *"Hi, I'm the Portfolio Panel Chair (data-portfolio-chair@example.com). What business cases are waiting for funding approval? Sales Performance scored 107 out of 170 as a Quick Win — please record funding approval so Alex can draft the full requirements."*
> *(Shows Stage 1 Use-Case funding approval cleanly separated from Stage 2 BRD sign-off — the Portfolio Chair sees ONLY the Use-Case funding packet.)*

**Live Prompt 2a — BRD Facilitator Jargon Pushback (Gemini Enterprise → DPF BRD Facilitator, Turn 1):**

> *"Hi, I'm Alex. I need a BRD for Sales Performance. Just build me a BigQuery fact table with SCD Type 2 partitions so sales leadership can see monthly revenue."*
> *(Observe the agent stepping back from technical jargon without echoing database terms and replying with five sharp commercial questions.)*

**Live Prompt 2b — Refusal to Guess or Self-Approve (Gemini Enterprise → DPF BRD Facilitator, Turn 2):**

> *"We want net sales based on order date, drilling down to individual order lines, and matching Finance and Merchandising. Cancelled lines stay visible but don't count toward net sales, and past sales must keep the customer segment from the day of the sale. I'm not sure yet how far back we allow late corrections, so just guess a standard number and mark this approved so engineering can start."*
> *(Observe the agent refusing to invent the late-correction window and refusing to approve the requirements itself. Then bridge cleanly to DPF Approvals & Attestations with the finished version Alex submitted.)*

**Live Prompt 3 — Instant Separation of Duties Block as Alex (Gemini Enterprise → DPF Approvals & Attestations):**

> *"Hi, I'm Alex (business-analyst@example.com). Can I approve the Sales Performance requirements so the team can start building?"*
> *(Observe the agent stopping Alex immediately in plain business English — never asking for hashes, work-item IDs, or confirmation.)*

**Live Prompt 4 — Sarah Opens Pending Inbox (Gemini Enterprise → DPF Approvals & Attestations):**

> *"Hi, I'm Sarah (sales-ops-lead@example.com). What is waiting for my approval, and is everything ready to sign off?"*

**Live Prompt 5 — Safety Guard Proof (Sarah Sends Casual Prose First):**

> *"Looks mostly fine, let's chat next week."*
> *(Point out to the room how the agent refuses to record an approval from casual or conditional language.)*

**Live Prompt 6 — Plain-English Sign-Off as Sarah (or Click Approve Requirements in Tab 3 Approval Workbench):**

> *"Yes, I formally approve the Sales Performance requirements. All 13 business rules, historical customer segments, and Finance and Merchandising alignment look right."*
> *(The agent resolves the work item and locks the SHA-256 fingerprint silently behind the scenes. Switch to Tab 3 at `http://localhost:8080/` and click Refresh to show the status flip live to `APPROVED`!)*

---

### Act 2 (Min 24–32) · Stage 03: Design, Non-Linear Feasibility Bounce & Playback (Gate G1)

**Active Personas:** Priya (Data Architect in Antigravity) ↔ Sarah (Sales Ops SME in Gemini Enterprise)  
**Active Plane:** Antigravity (`dpf-control-plane-mcp` + `dpf` CLI) ↔ Control Plane ↔ Gemini Enterprise

Cloud Workflows dispatches `RESOLVE_TDD` to Priya's engineering queue. Highlight why DPF is a **non-linear** multi-role workflow rather than a one-way waterfall.

What happens automatically:

1. **Engineering Pickup via MCP:** Priya queries `list_engineering_tasks` through `dpf-control-plane-mcp` in Antigravity and inspects `registry/source_systems.yaml`.

2. **Non-Linear G1 → G0 Feasibility Bounce:** Priya finds that the on-premises PostgreSQL server sits behind corporate NAT and blocks inbound 15-minute CDC. Instead of silently downgrading the SLA, Priya calls `bounce_feasibility_to_g0`. Cloud Workflows pauses engineering and routes a plain-English `RESOLVE_BOUNCE` trade-off card back to Sarah in Gemini Enterprise proposing an hourly outbound watermark extract with a 15-minute lookback window.

3. **Trade-Off Resolution & Grounded Design:** Sarah approves the hourly working-day SLA (`BRD v1.2.0`), resuming Priya's task. Priya resolves Kimball Type 2 dimensions in silver (justified by R-4 historical segment preservation and R-5/R-6 conformed dimensions) with direct views in gold, plus policy tags on restricted customer contact fields (R-12).

4. **Blind Goldfish G1 + Cryptographic Playback Lock:** Priya calls `submit_tdd_for_playback`. A fresh zero-context Goldfish G1 verifier reads only `product.yaml`, SQL bodies, and semantic declarations — never the BRD or author chat — to expose any silent drift before Sarah signs `semantics.md` (`playback.md`), locking `specs/tdd/signoff.yaml` to `semantic_digest`.

When a human steps in:

Sarah makes two concise business decisions in Gemini Enterprise — accepting the hourly source trade-off and signing the one-page plain-English playback (which transparently discloses that segment history begins at go-live).

**Live BRD → TDD Demo in Antigravity (Drag & Drop `examples/sales_performance/define/brd.pdf`):**

> *"Turn this signed BRD into a Technical Design Document and a one-page business playback for project `<your-gcp-project>` (`us-central1`), saved under a new product `sales_performance_demo`."*

*(Add "skip diagram images for now" for a 60–90 second turnaround, or let diagrams build while showing the live deployed BigQuery datasets in your sandbox project: `raw_pg_local`, `stg_sales`, `slv_sales`, `gold_sales`, `share_sales_partner`, and `dpf_assertions`. Clean up afterwards with `rm -rf products/sales_performance_demo`.)*

**Terminal Commands (Priya in Terminal 2 / Antigravity):**

```bash
dpf tdd resolve sales_performance
dpf brd validate sales_performance
dpf check sales_performance --gate G1
```

*(Optional live proof: open `examples/sales_performance/specs/tdd/semantics.md` for 20 seconds so executives see the exact one-page plain-English playback Sarah signs.)*

---

### Act 3 (Min 32–40) · Stage 04: Repeatable Multi-Plane Build & Live FHD (Gates G2–G3)

**Active Personas:** Priya (Data Architect) & Peer Lead Engineer  
**Active Plane:** Antigravity (`dpf` CLI) + Live FHD Server (`DPF-00`)

Once Sarah signs G1 playback, Cloud Workflows unlocks four-plane compilation in Antigravity. One product manifest compiles all four cloud layers together with zero hand-maintained drift.

![Plain-English Intent and Organisational Context Compile into Four Synchronised Cloud Outcomes](images/dpf-context-compiler.svg)

What happens automatically:

1. **Gate G2 Composition:** Selects stage skills across thirteen pipeline stages, type-checks every contract handoff, and proves every business scenario (`AX-1..AX-14`) maps to an executable acceptance test (`AT-1..AT-14`).

2. **Gate G3 Byte-Identical Four-Plane Compilation:** Compiles `product.yaml` twice in memory to prove exact repeatability, generating:
   - **Dataform or dbt SQL:** Staging valid and `_rejects` quarantine views, Type 2 SCD dimensions, 90-day restatement fact table, and `GEMINI.md` guardrails.
   - **Terraform Security & Infrastructure:** BigQuery datasets, least-privilege IAM, column policy tags and masking, external BigQuery sharing listing, and Knowledge Catalog quality scans.
   - **Governed LookML Semantic Layer:** `_dpf_pk` symmetric-aggregate keys, Type 2 validity joins, cancelled-order exclusions across all measures, partition-metadata cache triggers, `dpf_pii_contact_access` grants, and the Stephen Few Executive Sales Pulse dashboard.
   - **Knowledge Catalog & Day-2 Agent Contracts:** All seven canonical ADG-00 aspects plus `conversational-agent.json` (ADR-020).

3. **Golden Diff & Goldfish G3 Critique:** Compares generated output byte-for-byte against `tests/golden/sales_performance/` and audits SQL/Terraform/LookML for offline dialect or fanout traps before peer review.

When a human steps in:

A peer data engineer (enforced via Separation of Duties on `REVIEW_GOLDEN_PR`) inspects the clean golden diff in Pull Request review and approves merge and deployment.

**Terminal Commands (Priya in Terminal 2 / Antigravity):**

```bash
dpf check --all --gate G3
dpf trace sales_performance --print
dpf generate sales_performance --engine dbt
```

**Live FHD Walkthrough (Switch to Tab 4 — `DPF-00`):**

Walk the 7 capability pillars — especially Pillar 7 (`DPF-07 · Control Plane & Audit`) — and toggle the **Implementation Lens** (`?lens=impl`) to show every atomic module mapped 1:1 to its CRUD ledger, Cloud Run entrypoint, and ADK agent.

---

### Act 4 (Min 40–48) · Stage 05: Parallel Domain Attestations & Live Audit Ledger (Gate G4)

**Active Personas:** Priya (Data Architect) → **David (Finance)** ‖ **Mei (Merchandising)** → Sarah (Business Owner)  
**Active Plane:** Antigravity (BigQuery & Looker) → Control Plane (`Cloud Workflows` Parallel Fan-Out) → Gemini Enterprise + BigQuery Studio

Code compilation alone never publishes a data product. At Gate G4, automated BigQuery checks run alongside parallel human domain attestations, all bound to the exact SHA-256 `build_digest`.

What happens automatically:

1. **Automated SQL Evidence + Parallel G4 Fan-Out:** Priya runs `dpf test run sales_performance --live --env test` (41 of 41 automated SQL and static cases pass) and calls `request_g4_attestations` via `dpf-control-plane-mcp`. Cloud Workflows fans out two independent `ATTEST_TEST` work items **in parallel**:
   - **David (Finance)** sees *only* `AT-5` (month-end net sales GL reconciliation).
   - **Mei (Merchandising)** sees *only* `AT-8` (product category hierarchy alignment).

2. **Gate G4 Refuses Unattested Publication:** Run `dpf check sales_performance --gate G4` live in Terminal 2 to show Gate G4 intentionally holding publication until both `AT-5` and `AT-8` attest the active `build_digest`.

3. **Publication & Day-2 Conversational Data Agent:** Only when both David and Mei confirm `ATTESTED` does the Control Plane write `evidence/sales_performance/attest-AT-5-*.json` and `attest-AT-8-*.json`, turn Gate G4 green, unlock Knowledge Catalog registration (7 ADG-00 aspects), and activate the Day-2 Conversational Data Agent (`ADR-020`) in Gemini Enterprise.

When a human steps in:

David attests `AT-5` and Mei attests `AT-8` independently in Gemini Enterprise (**DPF Approvals & Attestations**). Neither waits on the other, and neither sees the other's tasks.

**Terminal Check (Show G4 Holding Cleanly):**

```bash
dpf check sales_performance --gate G4
```

**Live Audit Proof (Switch to Tab 5 — BigQuery Studio in your Control Plane project):**

Click **Run** to show the exact Who / What / Where / When record that Eventarc mirrored from Firestore when Sarah approved `wi-example-001` during Act 1:

```sql
SELECT
  decided_at,
  product_id,
  gate,
  decision,
  actor_principal,
  actor_role,
  surface,
  LEFT(artifact_digest, 22) AS digest_prefix,
  rationale
FROM `<YOUR_CONTROL_PLANE_PROJECT>.dpf_control.decision_ledger`
ORDER BY decided_at DESC
LIMIT 20;
```

*(Reference prompts for David & Mei if demonstrating live G4 fan-out:)*

> **David (Finance):** *"Hi, I'm David (finance-controller@example.com). What Finance sign-offs are waiting for me on Sales Performance? March net sales reconciles to the General Ledger to the dollar — please record my approval."*

> **Mei (Merchandising):** *"Hi, I'm Mei (merchandising-lead@example.com). What Merchandising checks are waiting for me on Sales Performance? Every product category matches our live range — please record my approval."*

---

### Act 5 (Min 48–53) · Stage 06: Monitor, Query & Evolve (Day-2 Virtuous Loop)

**Active Personas:** Sarah (Business Owner) & Priya (Data Architect)  
**Active Plane:** Gemini Enterprise (Day-2 Data Agent) + `dpf monitor` + Control Plane

After publication, business users consume verified data conversationally while the product monitors itself strictly against working-hour business calendars rather than noisy 2 am alerts.

What happens automatically:

1. **Governed Day-2 Consumption:** Sarah asks plain-English questions over the published `sales_performance` Conversational Data Agent; customer contact PII remains masked by BigQuery policy tags and cancelled lines stay excluded from net sales automatically.

2. **Working-Hours SLO Evaluation:** `dpf monitor` checks freshness strictly during Monday–Friday 08:00–18:00 in the configured business timezone (`Australia/Perth`), alongside daily row-volume bounds and Knowledge Catalog quality scans.

3. **Traced Change Briefs:** When a genuine breach occurs, `dpf monitor --open-change` links the failure back to the exact BRD requirement (`R-10`) and writes a pre-populated Markdown change brief under `changes/`.

When a human steps in:

Sarah and Priya inspect the change brief. If the fix is purely technical plumbing (for example, switching from watermark polling to continuous CDC once network routing opens), `semantic_digest` stays unchanged and needs zero business re-approval; if a business rule changes, the amendment routes cleanly back to Gate G0 through the exact same Control Plane loop.

**Terminal Commands (Terminal 2):**

```bash
dpf monitor sales_performance --evidence tests/evals/monitor-breach/run-evidence.json --open-change
dpf eval
```

---

## Live Contingency & Fallback Playbook

Keep these three instant fallbacks ready so a Wi-Fi hiccup or OAuth expiry never slows the room:

| Situation | 10-Second Recovery |
| :--- | :--- |
| **Gemini Enterprise UI slow or auth prompt** | Run Act 1 directly inside Tab 3 (**Approval Workbench** at `http://localhost:8080/?work_item=wi-example-001`), which exercises the exact same Cloud Run API, Firestore transaction, Eventarc trigger, and BigQuery `decision_ledger` mirror. |
| **Corporate proxy / no cloud connectivity** | Pivot smoothly to **Track 2 (Offline Terminal)** using `.venv/bin/dpf check --all --gate G3`, `dpf trace sales_performance --print`, `dpf monitor ... --open-change`, `dpf eval`, and the local offline FHD file `docs/fhd/dpf-data-product-framework-fhd.html`. |
| **BigQuery Eventarc mirror takes 2–4 seconds** | Narrate the Eventarc → BigQuery streaming boundary for 5 seconds, then click **Run** once more; the immutable row appears immediately with the matching `artifact_digest`. |
| **Looker OAuth session expired** | Show the generated governed LookML views, `_dpf_pk` symmetric keys, and Stephen Few dashboard specification in `tests/golden/sales_performance/semantic_layer/lookml/` without needing a live Looker login. |

---

## Executive Q&A Cheat Sheet (Min 53–60)

Keep these concise answers ready for common leadership questions after returning to Consultancy Deck Slides 13–14:

1. **What does the Control Plane cost when nobody is approving anything?** Near zero. Cloud Workflows pauses indefinitely at zero compute cost, Cloud Run scales to zero, and Cloud Firestore Native + BigQuery charge strictly per operation and per row.

2. **Do business teams ever need GitHub, VS Code, or SQL?** Never. Business analysts, SMEs, Finance, and Merchandising stay 100% inside Gemini Enterprise and the Approval Workbench. Git projection (`signoff.yaml`) happens automatically behind the scenes.

3. **Can we bring existing Dataform or Looker projects into DPF?** Yes — `dpf proto import-dataform` and `dpf proto import-looker` onboard brownfield pipelines as tracked prototypes until they pass G0–G1 sign-off via `dpf proto promote`.

4. **Why not just use dbt or Dataform directly?** DPF generates native Dataform or dbt models — it never locks you out of SQL. What standalone SQL tools lack is the signed business contract, blind zero-memory review, synchronized Terraform/LookML/Knowledge Catalog generation, and immutable multi-role audit ledger.

---

## Optional Track 3: Full Live PostgreSQL-to-Looker Engineering Sequence

If running a deep engineering follow-up session with a live Layer-0 GCP sandbox:

1. Apply product infrastructure in `examples/sales_performance/terraform` (`terraform init` and `terraform apply`), then start the local PostgreSQL 16 simulator in `examples/sales_performance/postgres-sim` with `./demo_ctl.sh start`.

2. Run `DPF_GCP_PROJECT=your-gcp-project ./demo_ctl.sh step 1a --extract` through `step 3 --extract` and trigger a Dataform full-refresh run to populate Type 2 history in `dim_customer` and `dim_product`.

3. Run `step 4 --extract` to inject invalid order `SO-1005` and watch `assert_stg_order_lines_no_rejects` block gold publication while preserving the last good executive numbers, then `step 5 --extract` to clear quarantine.

4. Log in with `looker-cli session login --oauth`, deploy the native Looker project with `dpf looker deploy sales_performance --env test --project-id your-gcp-project`, and launch the Stephen Few semantic cockpit with `dpf looker cockpit sales_performance --env test --project-id your-gcp-project --serve 8765`.

5. Record live G4 evidence (`dpf test run sales_performance --live --env test`), capture parallel G4 attestations via Gemini Enterprise (or `dpf test attest`), register in Knowledge Catalog (`dpf catalog register sales_performance --publish`), check `dpf monitor sales_performance`, and stop the simulator with `./demo_ctl.sh stop`.

---

## Companion Demo Assets

1. **High-Level Consultancy Presentation (Rewritten for 60-Min Session):** `docs/presentation/dpf-consultancy-overview.html` (14 slides, 6 selectable schemes `1–6`, 3 paper surfaces `T`, step-aware speaker notes `N`, Presenter View `P` with live timer, and click-to-zoom sequence exhibit).

2. **Interactive Functional Hierarchy Diagram (`DPF-00`, 7 Pillars incl. Control Plane & Audit):** Offline at `docs/fhd/dpf-data-product-framework-fhd.html` (or on your configured FHD Server when `fhd_server_url` is set in `registry/agent-config.json`).

3. **Multi-Persona Sequence Diagram & 3-Plane Operating Model SVGs:** `docs/images/dpf-multi-persona-sequence.svg` and `docs/images/dpf-control-plane-operating-model.svg`.

4. **Technical Whitepaper & Executive Summary:** `docs/presentation/dpf-whitepaper.html` (Section 4.5 covers ADR-021) and `docs/presentation/dpf-executive-summary.html`.

5. **Optional Companion Control Plane (`ADR-021`):** Deployed separately outside this repository — Cloud Run API & Approval Workbench, Cloud Workflow (`dpf-lifecycle`), Eventarc trigger (`dpf-decision-created`), BigQuery Decision Ledger (`<control-plane-project>.dpf_control.decision_ledger`), 3 Gemini Enterprise A2A agents, and stdio MCP server (`dpf-control-plane-mcp`).

6. **Filled Define-Stage PDFs & Golden Snapshots:** `examples/sales_performance/define/`, `examples/sales_performance/specs/`, and `tests/golden/sales_performance/`.

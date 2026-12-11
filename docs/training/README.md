# Data Product Framework (DPF) — 2-Day Role-Split Enablement Course

**From Plain-English Business Intent to Governed, Live Data Products on Google Cloud**

This two-day hands-on enablement course teaches mixed business and technical teams how to turn plain-English commercial requirements into tested, governed, Knowledge Catalog-published data products on Google Cloud — without forcing business leaders into Git or letting engineering builds drift from business intent.

Every command, Terraform apply, fail-closed security drill, and Knowledge Catalog registration step in this course is verified against live Google Cloud APIs (`v1.0.0+`).

---

## Role-Split Attendance Model

Enterprise leaders rarely have two full days for technical labs, yet their ownership of use-case prioritisation, business domains, plain-English requirements, and acceptance sign-offs is what prevents months of rework. This course splits attendance deliberately by role so every participant spends 100% of their time on decisions they actually own:

| Track | Who Attends | Time Commitment | Sessions & Labs Owned |
| :--- | :--- | :--- | :--- |
| **Track A: Business Leaders & Domain SMEs** | VP/Director Sponsors, Data Domain Owners, Product Owners, Business Analysts, Finance & Merchandising Controllers | **Day 1 Morning** (09:00–13:00) + **Day 2 Finale** (15:30–17:00) | Joint Kickoff, **Lab 1** (Use-Case Triage & Portfolio Scoring), **Lab 2** (Domain Ownership & Plain-English BRD + Gate G0), Midday Handshake, **Day 2 Finale** (Feasibility Bounce, G1 Playback Sign-Off, Parallel G4 Attestation & Executive Showcase) |
| **Track B: Architects, Engineers & Governance Leads** | Data Architects, Analytics/Data Engineers, Platform/Terraform Engineers, Data Governance & Security Leads | **Full 2 Days** (09:00–17:30 Day 1; 09:00–17:00 Day 2) | All Joint Sessions + **Labs 1–2** (with Business Leaders) + **Labs 3–4** (Grounded TDD, Goldfish Blind Playback, Multi-Plane Compilation) + **Labs 5–7** (Live GCP 2-Phase Deploy, Fail-Closed PII & Quarantine Drills, Knowledge Catalog Domain Binding & Publish, Day-2 Monitor & Break-Fix Capstone) |

---

## Course Pack Navigation

| Resource | Purpose | Audience |
| :--- | :--- | :--- |
| **[Student Pre-Flight & Sandbox Guide](student-preflight.md)** | Laptop/Cloud Shell setup, 3 delivery modes (Offline, Existing GCP Project, Fresh Project), verified tool pins, teardown | Track B (complete 24h before Day 1) |
| **[Hands-On Lab Workbook (Labs 1–7)](labs-workbook.md)** | Step-by-step exercises, exact live-verified commands, deliberate failure experiments, self-grading checkpoints, Break-Fix Capstone | Track A (Labs 1–2 + Finale) · Track B (Labs 1–7) |
| **[Facilitator & Instructor Guide](facilitator-guide.md)** | Room setup for the role-split handshake, pacing cues, live-run pitfalls & 10-second recoveries, Lab 7 answer key, debrief prompts | Course Instructors & Workshop Leads |
| **[Day 1 Slide Deck (HTML)](slides-day1.html)** | Interactive Next-Generation slide deck with progressive builds (`→`), speaker notes (`N`), Presenter View (`P`), Dark/Light (`T`) | Track A + Track B |
| **[Day 2 Slide Deck (HTML)](slides-day2.html)** | Interactive Next-Generation slide deck covering live cloud deploy, security drills, Knowledge Catalog publishing, Capstone & Finale | Track B + Track A (Finale) |

---

## Day-by-Day Agenda

### Day 1 — From Business Intent to Deterministic Multi-Plane Build

| Time | Block | Audience | Key Outcome |
| :--- | :--- | :--- | :--- |
| **09:00–09:45** | **Module 1:** Why Data Delivery Stalls & the 6 Human-Gated Model | **Joint (Track A + B)** | Shared mental model: 80/20 spec-driven delivery, pre-existing Data Domains, and where humans vs. machines hold accountability |
| **09:45–10:45** | **Lab 1:** Portfolio Triage & Candidate Use-Case Scoring | **Track A leads** · Track B supports | Complete `1-use-case.pdf` / YAML, run `assess-use-case`, score Value vs. Ease across 11 criteria, and reach a recorded Funding Decision |
| **10:45–11:00** | Morning Break | All | — |
| **11:00–12:30** | **Lab 2:** Domain Ownership & Plain-English BRD Authoring (Gate G0) | **Track A leads** · Track B observes | Bind product to an existing Data Domain (`registry/domains.yaml`), trip the modelling-jargon firewall & Separation-of-Duties block, and record a digest-locked G0 BRD sign-off |
| **12:30–13:00** | **Midday Handshake:** Formal G0 Handoff & Day 2 Preview | **Joint (Track A + B)** | Track A hands off the signed BRD to Track B, agrees on the Day 2 G1 playback & G4 attestation checkpoints, and wraps up for Day 1 |
| **13:00–14:00** | Lunch Break | Track B | — |
| **14:00–15:45** | **Lab 3:** Grounded Design, Methodology Fitness & Goldfish Playback (Gate G1) | **Track B** | Run `dpf tdd resolve`, justify `direct` vs. Kimball with an ADR, enforce AGF restricted-column & sovereign-region gates, run Zero-Context Goldfish blind playback, and lock G1 semantic digest |
| **15:45–16:00** | Afternoon Break | Track B | — |
| **16:00–17:30** | **Lab 4:** Deterministic Multi-Plane Compilation & Golden Copy PRs (Gates G2–G3) | **Track B** | Run `dpf compose`, compile Dataform + dbt + Terraform + LookML + Knowledge Catalog from one manifest, inspect `dpf trace --print`, and review Golden Copy diffs |

---

### Day 2 — Live Cloud Deployment, Knowledge Catalog Publishing & Day-2 Operations

| Time | Block | Audience | Key Outcome |
| :--- | :--- | :--- | :--- |
| **09:00–09:30** | **Module 5:** Two-Layer Infrastructure & Fail-Closed Cloud Governance | **Track B** | Layer-0 bootstrap vs. Layer-1 per-product Terraform, keyless SA impersonation, and two-phase post-build resource gating |
| **09:30–11:00** | **Lab 5A:** Layer-0 Bootstrap & Phase 1 Infrastructure Apply | **Track B** | Provision/attach GCP sandbox, apply Phase 1 Terraform (datasets, IAM, policy tags, glossary, Knowledge Catalog Data Product), and seed `raw_pg_local` |
| **11:00–11:15** | Morning Break | Track B | — |
| **11:15–12:30** | **Lab 5B:** Live Fail-Closed PII Guard & Quarantine Reject-Gate Drills | **Track B** | Watch BigQuery block unmasked `dim_customer` when `policy_tag_pii_contact` is empty, run the governed 54-action Dataform build, and trigger Phase 3 quarantine (`SO-1005`) |
| **12:30–13:30** | Lunch Break | Track B | — |
| **13:30–14:30** | **Lab 6:** Knowledge Catalog Data Domain Binding, G4 Evidence & `--publish` | **Track B** | Apply Phase 2 Terraform (Data Assets + Data Quality Scans), run `dpf test run --live`, verify `--publish` refuses before G4, bind Data Product into `sales` Data Domain, link 30 glossary columns, and verify live |
| **14:30–15:30** | **Lab 7:** Day-2 Business-Calendar Monitoring & Timed Break-Fix Capstone | **Track B** | Run live `dpf monitor` + `--open-change`, then compete in teams to rescue a deliberately sabotaged data product across 5 real mutation failure modes |
| **15:30–17:00** | **Joint Finale:** Feasibility Bounce, Live Parallel G4 Attestation & Executive Showcase | **Joint (Track A + B)** | Business Leaders rejoin to resolve an on-prem SLA trade-off, sign G1 playback, execute parallel Finance (`AT-5`) ‖ Merchandising (`AT-8`) G4 attestations unlocking live Knowledge Catalog publication, and co-author a 30-60-90 day rollout plan |

---

## Learning Outcomes by Role

- **Business Leaders & Domain Owners (Track A):** Score candidate data investments objectively on Value vs. Ease before funding engineering; express historical, grain, quality, and privacy rules in plain commercial English; hold Domain Ownership over Data Products without touching Git or SQL; and sign tamper-evident G0, G1, and G4 checkpoints.
- **Data Architects (Track B):** Derive lean `direct` vs. Kimball designs justified by BRD signals and ADRs; surface source feasibility constraints early rather than silently degrading SLAs; and run blind zero-context Goldfish verification before business sign-off.
- **Data & Platform Engineers (Track B):** Operate keyless two-layer Terraform (`bootstrap/` + generated `catalog.tf`/`governance.tf`/`monitoring.tf`/`quality.tf`), compile byte-identical Dataform/dbt + LookML outputs, enforce fail-closed PII policy-tag guards, and automate CI Golden Copy PR gates.
- **Governance & Security Leads (Track B):** Enforce Separation of Duties (`author != approver`) across G0, G1, and G4 via `registry/roles.yaml`, bind Data Products into pre-existing Knowledge Catalog Data Domains with 100% column glossary lineage, and gate publication strictly on live digest-bound G4 evidence.

---

> AI Disclaimer: Parts of this document were prepared with the assistance of Google AI (Gemini) and reviewed by our team. While every effort has been made to ensure accuracy, AI-assisted content can contain errors or omissions - please review and validate all architectural recommendations, technical details, and operational assumptions within your environment before implementation.

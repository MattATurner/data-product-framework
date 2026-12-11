# Facilitator and Instructor Guide — 2-Day Role-Split DPF Course

Course Length: 2 Days (Track A: 5.5 hours split across Day 1 Morning and Day 2 Finale; Track B: Full 2 Days)  
Target Audience: Business Leaders, Domain Owners, Business Analysts, Data Architects, Data Engineers, and Governance Leads

---

## Executive Summary

This course succeeds when business leaders leave feeling heard rather than lectured, and technical teams leave seeing governance as a speed multiplier rather than red tape.

The defining design choice of this workshop is the role-split schedule. Business executives and Domain Owners join Day 1 Morning to own portfolio scoring, domain assignment, and plain-English requirements — then formally hand off a digest-locked Business Requirements Document at lunch and return to their day jobs. They rejoin for the final ninety minutes of Day 2 to resolve a simulated feasibility trade-off, execute live parallel acceptance sign-offs, and inspect the published product in BigQuery Knowledge Catalog.

Everything between those two bookends is pure hands-on engineering and governance practice using commands verified live against Google Cloud.

---

## Room Setup and Preparation Checklist

Before Day 1 begins, prepare four practical details so transitions between joint and technical blocks feel effortless:

1. Seating for Day 1 Morning (Joint): Mix business leaders and engineers at shared tables of four to six people. Pair one Business Owner or Analyst with at least one Data Architect at each table during Lab 1 and Lab 2 so both sides experience the jargon firewall together.

2. Pre-flight check for Track B (24 hours prior): Confirm every technical participant has cloned the repository, created their Python virtual environment, passed the offline gate check, and confirmed their Google Cloud sandbox login if running Mode 2 or Mode 3.

3. Print or preload the Define PDFs for Track A: Business attendees should never open a terminal during Lab 1. Share the fillable use-case, scorecard, prioritisation, and BRD PDFs in advance (or print physical A4 scorecards for lively table voting).

4. Keep one pre-warmed Instructor Sandbox Project ready: Run Layer-0 bootstrap and Layer-1 Phase 1 on one backup project the evening before Day 2. If conference Wi-Fi slows down or an attendee hits a temporary IAM quota, you can project the live BigQuery datasets, Dataform execution graph, and Knowledge Catalog Data Domain from your backup project without losing a single minute.

---

## Pacing and Facilitation Cues

### Day 1 Morning — Joint Business and Technical Foundation

09:00–09:45 · Module 1 (Slides 1–4 of Day 1 Deck)

Open with the core paradox: teams do not lose quarters because engineers type SQL slowly; they lose quarters to unscored intake queues, translation drift between business intent and data models, and manual reconciliation across five separate tools. Emphasise early that enterprise Data Domains usually already exist under a Domain Owner, and every data product starts by binding to its rightful domain.

09:45–10:45 · Lab 1 (Portfolio Triage and Scoring)

Keep the facilitator discipline strict: when a table tries to jump straight to database tables or streaming architectures, gently pull them back to the three business questions — what decision changes, who owns the domain, and how ready is the underlying data. Point out that the automated readiness checker deliberately refuses to assign numeric scores because funding priority is a human leadership choice.

11:00–12:30 · Lab 2 (Domain Ownership and Gate G0)

The emotional highlight of Day 1 Morning is watching Gate G0 reject a BRD the moment an engineer sneaks "fact table" or "SCD" into the requirements, and then watching Separation of Duties block a self-approval. Invite a Business Leader in the room to read the plain-English BRD summary aloud before running the valid G0 sign-off command.

12:30–13:00 · The Midday Handshake

Treat this thirty-minute close as a real executive contract handoff. Ask Track A leaders two framing questions before they depart: "Would you sign a one-page plain-English summary like this in real life?" and "Which Finance or Domain lead would own your equivalent of AT-5 and AT-8 on Day 2?" Confirm the exact 15:30 return time for Day 2 Finale.

---

### Day 1 Afternoon — Technical Design and Multi-Plane Compilation

14:00–15:45 · Lab 3 (Grounded Design and Goldfish Playback)

Contrast the direct methodology recommendation on customer_orders with the Kimball recommendation on sales_performance. Many experienced engineers default to star schemas out of habit; reinforce that a methodology is a cost paid for a clear business benefit.

During the partner Goldfish exercise, enforce genuine blind review: Partner 2 must not glance at the BRD or playback page while reading the manifest and SQL. Debrief any wording gaps they spot — this makes the Elephant-Goldfish mental model unforgettable.

16:00–17:30 · Lab 4 (Deterministic Multi-Plane Build)

Have every engineer compile both the Dataform and dbt outputs from the exact same manifest and compare them side by side. Highlight that changing one rule in the manifest updates SQL quarantine views, Terraform IAM and Knowledge Catalog resources, LookML views, and the G4 test plan simultaneously.

---

### Day 2 Morning — Live Cloud Deployment and Security Drills

09:00–11:00 · Module 5 and Lab 5A (Layer-0 Bootstrap and Phase 1 Apply)

Explain the two-stage Terraform design clearly so platform engineers understand why fresh projects never fail on IAM race conditions: Stage 1 creates the project, enables APIs, provisions the keyless deployer service account, and waits ninety seconds for IAM propagation before Stage 2 runs through keyless impersonation.

Similarly, highlight the two-phase Layer-1 pattern: Phase 1 applies datasets, policy tags, glossary terms, and the Knowledge Catalog Data Product while post-build resources stay off; Phase 2 flips post-build resources on after the first Dataform run creates the physical tables.

11:15–12:30 · Lab 5B (Fail-Closed PII Guard and Quarantine Drills)

Run the fail-closed PII policy-tag drill live on the projector first, then have teams reproduce it. Seeing BigQuery explicitly refuse to build dim_customer when the policy-tag variable is empty is one of the strongest security proof points in the entire course.

---

### Day 2 Afternoon — Knowledge Catalog, Capstone, and Joint Finale

13:30–14:30 · Lab 6 (Knowledge Catalog Binding and Live G4)

Walk attendees deliberately through the three governance guards in order:

1. Gate G4 holds publication until both automated SQL checks and human domain attestations pass for the exact build digest.

2. Registering without creating a missing domain fails cleanly when the enterprise domain does not yet exist — preventing shadow domain sprawl.

3. Once bound, open BigQuery Knowledge Catalog in the Google Cloud Console so attendees visually inspect the sales Data Domain, the bound sales-performance Data Product, its three attached BigQuery Data Assets, all thirty column-level Business Glossary links, and both Data Quality Scans.

14:30–15:30 · Lab 7 (Monitoring and Timed Break-Fix Capstone)

Keep the forty-five-minute Break-Fix Capstone lively with a visible countdown timer and a leaderboard on the whiteboard. Remind teams of the single golden rule: you may never weaken a gate, delete a check, or hand-edit golden files — fix each defect at its true source and re-run the gates.

15:30–17:00 · Day 2 Joint Finale (Track A Rejoins Track B)

Welcome Business Leaders back by giving them a two-minute recap of what Track B built and proved while they were away. Have a Track A leader play the Finance Controller and another play the Merchandising Lead as Track B executes their parallel G4 attestations live, turning Gate G4 green and flipping the Knowledge Catalog Data Product from draft to published in real time. Close with the 30-60-90 day charter so every participant leaves with a concrete first Quick Win.

---

## Lab 7 Capstone — Instructor Answer Key

Each of the five planted defects corresponds to a real production failure mode caught by DPF gates:

| Defect | Gate That Catches It | Root Cause in Sabotaged Workspace | Clean Fix |
| :--- | :--- | :--- | :--- |
| 1. Grain drift | Gate G1 | fct_order_line grain_columns dropped order_line_no, disagreeing with TDD Decision D-3 | Restore grain_columns to order_id and order_line_no in product.yaml |
| 2. Unmasked PII | Gate G1 (AGF & Governance) | governance.policy_tags was emptied, leaving RESTRICTED customer contact columns unprotected | Restore the PT-1 pii_contact policy tag entry covering dim_customer email and phone |
| 3. Unjustified Looker PDT | Gate G1 (LookML) | semantic_layer.looker.allow_pdt set to true without a backing product ADR | Reset allow_pdt to false (or author an ADR if a PDT were genuinely justified) |
| 4. Silent staging row drop | Gate G1 (Quality) | Top-level WHERE qty > 0 appended to stg_order_lines.sql silently drops bad rows before quarantine | Remove the top-level WHERE clause so invalid rows route to stg_order_lines_rejects |
| 5. Post-approval BRD edit & jargon | Gate G0 | "surrogate key" appended to BRD spec.md after sign-off — trips jargon check AND invalidates brd_digest | Remove the appended technical sentence from spec.md (restoring exact signed content digest) |

After fixing all five root causes, running the G3 gate check on the capstone folder returns zero failures.

---

## Live-Verified Workshop Pitfalls and 10-Second Recoveries

These five edge cases were discovered and verified directly during live sandbox runs — keep the fast recoveries handy during class:

1. Placeholder project ID on live tests or monitoring: The worked example manifest stores a generic placeholder project ID. Remind attendees to export DPF_GCP_PROJECT or pass the project-id flag on live test, catalog, and monitor commands so queries target their sandbox project without mutating the manifest build digest.

2. Editing any generator or manifest file invalidates G4 evidence: If a team tweaks a model or manifest after running live tests, Gate G4 immediately flags prior evidence as stale. Frame this as a teaching moment — cryptographic digest binding is doing its job! Re-run live tests and attestations for the new digest.

3. First-time Data Domain binding IAM propagation: When a Data Product authorizes a brand-new Knowledge Catalog Data Domain resource principal for the first time, Google Cloud IAM propagation can take ten to thirty seconds. The catalog registration command automatically retries up to four times; if a busy lab still sees a brief propagation warning, simply re-run the same idempotent command thirty seconds later.

4. Seeded volume alert OB-3 expects current-day rows: Live monitoring reports OB-1 and OB-2 as fresh immediately after build, while OB-3 flags zero rows in the last twenty-four hours because the static seed fixture uses fixed March–June dates. Point this out intentionally as proof that live volume monitoring detects silent upstream stalls even when the pipeline rebuilds cleanly.

5. Slow Wi-Fi or missing cloud permissions: Any team blocked on cloud access can drop seamlessly into Mode 1 (Offline) for Labs 3, 4, and 7 using the local deterministic compiler, dry-run catalog planner, and twenty-six mutation evaluations without missing any conceptual beat.

---

## Suggested Debrief Questions for the Closing 15 Minutes

1. For Business Leaders: Which single question from the BRD rubric or one-page playback would have prevented the biggest rework incident on your last data initiative?

2. For Governance Leads: Where does pre-existing Data Domain ownership plus compile-time PII enforcement save the most review cycles compared to post-deployment audits?

3. For Architects and Engineers: Which candidate product in your current backlog is the clearest Horizon 1 Quick Win to build with the direct methodology in the next two weeks?

---

> AI Disclaimer: Parts of this document were prepared with the assistance of Google AI (Gemini) and reviewed by our team. While every effort has been made to ensure accuracy, AI-assisted content can contain errors or omissions - please review and validate all architectural recommendations, technical details, and operational assumptions within your environment before implementation.

---
id: ADR-021
title: Multi-role workflow orchestration, role-scoped agents, and immutable decision ledger
status: accepted
date: 2026-11-23
scope: platform
decides: control_plane
---

# ADR-021: Multi-role workflow orchestration, role-scoped agents, and immutable decision ledger

## Context

`dpf` is designed as a fast, zero-daemon, deterministic build-time compiler (`ADR-019`). That
purity is essential for reproducible builds and offline gate enforcement (`dpf check`), but
single-player CLI execution leaves four operational gaps when multiple teams collaborate on
enterprise data products:

1. **Non-technical approvers do not use Git or a CLI.** Business SMEs, domain owners, and
   Finance/Merchandising attestors need a plain-English approval surface (Google Chat cards and
   an SSO-protected Approval Workbench) rather than Git pull requests or CLI flags.
2. **G0 lacked cryptographic digest binding.** While Gate G1 binds `specs/tdd/signoff.yaml` to
   `semantic_digest` and Gate G4 binds test evidence to `artefact_digest`, Gate G0 previously
   checked only `status: approved` in `brd.yaml`, allowing post-approval edits without
   invalidating the business signature.
3. **Self-attested CLI flags do not prove identity or separation of duties.** Passing
   `--by "Finance"` on the command line does not verify SSO identity or prevent an author from
   approving their own artefact.
4. **Real product lifecycles are non-linear and long-running.** Human approvals wait days or
   weeks, TDD feasibility findings bounce work back from G1 to G0 (`sales_performance`
   v1.0.0 to v1.1.0), and G4 requires parallel domain attestations across multiple teams while
   automated BigQuery assertions execute.

## Decision

> **Scope note (what ships in this repository vs. companion architecture):** This repository ships the self-contained local contract & enforcement layer described in Item 5 (`brd-signoff.v1`, `registry/roles.yaml`, provenance fields on `signoff.v1` and `test-evidence.v1`, and local `dpf brd signoff` / `dpf signoff` / `dpf test attest` RBAC + separation-of-duties verification). Standalone Git/CLI/CI adoption requires **no** control-plane deployment. The serverless Control Plane spine (Cloud Workflows, Firestore, BigQuery ledger, Approval Workbench) and Gemini Enterprise ADK agents in Items 1–4 are an **optional companion enterprise reference architecture** deployed separately by organisations that want non-technical approvers out of Git.

1. **Optional Three-Plane Operating Model: Gemini Enterprise (Business Glass) ↔ Companion Control Plane Spine ↔ Engineering Factory.**
   - **Gemini Enterprise** serves as the optional business front door for non-technical personas (Sponsors, Domain SMEs, Business Owners, Portfolio Panel, Finance/Merchandising attestors) across Discover, BRD authoring, G0/G1 approvals, G4 domain attestations, and Day-2 consumption via the product's published Conversational Analytics Data Agent (`ADR-020`). Business users never touch Git or a terminal.
   - **Engineering Factory (IDE / coding agent + `dpf` CLI)** owns TDD resolution through Build, Deploy, Live G4 testing, and Knowledge Catalog registration, optionally connected to the companion Control Plane via an MCP bridge (`dpf-control-plane-mcp`: `list_engineering_tasks`, `get_product_status`, `submit_tdd_for_playback`, `bounce_feasibility_to_g0`, `request_g4_attestations`, `check_decision_status`).
   - **Companion Serverless Control Plane Spine** (deployed in a dedicated Google Cloud control-plane project of your choice) owns durable state, SSO-verified RBAC, separation of duties, digest binding, workflow callbacks, and Git projection — keeping `dpf` itself zero-daemon and offline-verifiable (`ADR-019`). Gemini Enterprise is strictly the *interaction layer*, never the authoritative audit database.
2. **Serverless Operational State + Append-Only Decision Ledger (Firestore Native + BigQuery Mirror).**
   - **Cloud Firestore (Native mode, 7-day PITR)** stores four operational collections with true
     scale-to-zero economics and multi-document ACID transactions:
     - `products/{product_id}` — current lifecycle stage, active digests, Git SHA, and workflow ID.
     - `work_items/{work_item_id}` — role-targeted inbox with SLA due dates and callback tokens.
     - `decisions/{decision_id}` — **append-only immutable ledger** (strictly `create()` inside
       the same ACID transaction that closes the work item), capturing verified **Who**
       (`actor_principal`, `actor_role`, `delegated_from`, `auth_provider`), **What**
       (`gate`, `decision`, `scope_ids`, `artifact_uri`, `artifact_digest`, `git_commit_sha`,
       `goldfish_digest`), **Where** (`surface`, `environment`, `workflow_execution_id`,
       `request_id`), **When** (server UTC `decided_at`), and **Why** (`rationale`,
       `evidence_links`).
     - `role_bindings/{binding_id}` — maps `(domain, optional product_id, role)` to authorized
       principals, Google Groups, and delegates, enforcing separation of duties (`author !=
       approver` at G0, G1, and G4).
   - **BigQuery Analytical Mirror (`<control-plane-project>.dpf_control.decision_ledger`)** receives an
     append-only mirror of every Firestore decision via Eventarc (`google.cloud.firestore.document.v1.created`)
     for portfolio SLA tracking, bottleneck analysis, and CDMC audit reporting.
   - **Git Projection keeps `dpf` self-contained.** Every binding decision in the Control Plane
     is projected back into Git (`specs/brd/signoff.yaml`, `specs/tdd/signoff.yaml`, or
     `evidence/<product>/attest-*.json`) carrying `decision_id`, `auth_provider`,
     `workflow_execution_id`, and `goldfish_digest`.
3. **Deterministic Cloud Workflows Orchestration (Not LLM-Driven Routing).**
   State transitions, SLA nudges, G1-to-G0 feasibility bounce-backs, and parallel G4 human
   attestations are orchestrated deterministically by **Cloud Workflows** (`dpf-lifecycle`)
   using native `events.create_callback_endpoint` and `events.await_callback`. LLMs never own
   gate transitions.
4. **Role-Scoped, Context-Isolated ADK Agents on Gemini Platform.**
   Cognitive work is split into dedicated ADK agents with strict tool and memory boundaries:
   - **Use-Case Readiness Agent (`assess-use-case`)**: sponsor-facing; evaluates completeness
     against the 11-criterion rubric; never rewrites or scores.
   - **Plain-English BRD Facilitator (`author-brd`)**: SME-facing; has zero SQL, BigQuery, or
     schema tools so modelling vocabulary cannot leak into BRDs; computes `brd_digest` and
     routes `APPROVE_BRD` work items to the verified `business_owner`.
   - **Approval & Attestation Concierge (`dpf_approval_agent`)**: registered in Gemini
     Enterprise via ADK Agent Runtime registration with per-user OAuth propagation
     (`--authorization-id`) so `actor_principal` records the verified business user (never the
     Discovery Engine service account). Binding decisions are gated behind ADK's native
     `FunctionTool(..., require_confirmation=True)` and code-level digest/confirmation checks
     so ambiguous chat replies can never trigger accidental sign-off.
   - **Zero-Context Goldfish Verifier (`goldfish-verify`)**: runs with hard memory isolation
     (`include_contents="none"`) at G0, G1, and G3 before human approval packets are issued.
5. **Close the G0 Digest Gap in `dpf`.**
   - Add contract `brd-signoff.v1` (`specs/brd/signoff.yaml`) bound to `Product.brd_digest()`
     (SHA-256 of normalised `spec.md` plus `brd.yaml` excluding `status`).
   - Add `registry/roles.yaml` declaring governance roles, principal/group bindings, and
     separation-of-duties rules (shipped empty by `dpf init`; populated per organisation or
     synced from Firestore).
   - Add optional control-plane provenance fields (`decision_id`, `auth_provider`,
     `workflow_execution_id`, `goldfish_digest`, `authored_by`) to `brd-signoff.v1`,
     `signoff.v1`, and `test-evidence.v1`.
   - `dpf brd validate` strictly verifies `specs/brd/signoff.yaml` whenever present (and
     requires it whenever `gates.g0_require_signed_brd: true` is set in
     `registry/platform-defaults.yaml`).

## Consequences

- Business SMEs, Finance, and Merchandising can review plain-English packets and record
  SSO-verified, tamper-evident approvals without touching Git or a CLI.
- Editing a BRD after G0 approval immediately invalidates `brd_digest`, matching G1 and G4.
- `dpf check --gate G0..G4` remains 100% deterministic and offline-verifiable with zero new
  runtime dependencies inside the `dpf` Python package.
- Organisations gain a real-time, queryable, append-only Who/What/Where/When decision ledger in
  Firestore and BigQuery across their entire data product portfolio.

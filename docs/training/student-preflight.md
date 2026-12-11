# Student Pre-Flight & Sandbox Provisioning Guide

Complete this checklist **at least 24 hours before Day 1** if you are attending **Track B (Architects, Engineers & Governance Leads)**.

**Track A (Business Leaders & Domain SMEs)** need **zero local software installation** — only a web browser and a PDF viewer (for `1-use-case.pdf`, `2-scorecard.pdf`, `3-prioritisation.pdf`, and `4a-brd.pdf`), or GitHub web access if co-editing YAML directly.

---

## Choose Your Delivery Mode

Instructors select one of three delivery modes depending on attendee cloud permissions:

| Mode | Best For | Labs Covered | Cloud Credentials Needed? |
| :--- | :--- | :--- | :--- |
| **Mode 1: Offline-Only Laptop / Codespace** | Restricted enterprise laptops or quick 1-day architecture bootcamps | Labs 1, 2, 3, 4, 7 (Capstone) + simulated Lab 5/6 dry runs | **No** (100% offline Python CLI) |
| **Mode 2: Existing GCP Project (Recommended for Customer Workshops)** | Attendees with pre-provisioned sandbox projects (non-Org-Admin) | **All Labs 1–7 Live** (BigQuery, Dataform, Knowledge Catalog, Terraform) | **Yes** (`roles/editor` + `roles/iam.securityAdmin` or `roles/owner` on the sandbox project) |
| **Mode 3: Fresh GCP Project per Team (Argolis / Lab Org)** | Google Cloud CEs, Partners, or lab orgs with Org/Folder + Billing permissions | **All Labs 1–7 Live** including full Layer-0 project creation | **Yes** (Project Creator + Billing Account User) |

---

## 1. Local Toolchain Requirements (Track B)

Install the following pinned versions (tested on Linux, macOS Apple Silicon/Intel, and Google Cloud Shell):

| Tool | Minimum / Recommended Version | Check Command | Used In |
| :--- | :--- | :--- | :--- |
| **Git** | 2.35+ | `git --version` | All labs |
| **Python** | 3.10–3.13 | `python3 --version` | All labs (`dpf` CLI) |
| **Google Cloud SDK (`gcloud` + `bq`)** | Latest | `gcloud --version && bq version` | Labs 5–7 (Modes 2 & 3) |
| **Terraform** | 1.9.8 (any 1.5+) | `terraform version` | Labs 5–6 (Modes 2 & 3) |
| **Node.js / `npx`** *(optional)* | Node 20+ | `node --version` | Optional local `dataform compile` (Dataform REST API works without local `npx`) |

> Tip for **Google Cloud Shell** users: Git, Python 3, `gcloud`, `bq`, and Terraform are pre-installed. You only need to clone the repository and create `.venv`.

---

## 2. Clone & Install `dpf` (5 Minutes)

Always work in a fresh local clone so your sandbox experiments never conflict with upstream files:

```bash
git clone https://github.com/MattATurner/data-product-framework.git
cd data-product-framework

python3 -m venv .venv
source .venv/bin/activate

# Offline-only mode (Mode 1):
pip install -e '.[dev]'

# Live GCP mode (Modes 2 & 3 — adds google-cloud-bigquery):
pip install -e '.[dev,gcp]'

# Optional PDF reader support for Lab 1 (assess-use-case on filled PDFs):
pip install --require-hashes -r .github/requirements/templates.txt
```

Verify your offline installation before class starts:

```bash
dpf --version
dpf check --all --gate G3
dpf eval
```

Expected result: `dpf check --all --gate G3` passes for both worked examples (`customer_orders` and `sales_performance`), and `dpf eval` passes **26/26** behavioural evaluations.

---

## 3. Authenticate Google Cloud (Modes 2 & 3 Only)

Run both user login and Application Default Credentials (ADC) login — Terraform and the BigQuery Python SDK read ADC, while `gcloud` commands and `dpf catalog` read your active CLI session:

```bash
gcloud auth login
gcloud auth application-default login

# Confirm your active account matches ADC:
gcloud config get-value account
```

If you have multiple Google accounts on your laptop, explicitly pin your sandbox account:

```bash
gcloud config set account <your-sandbox-account@domain.com>
```

---

## 4. Google Groups Prerequisite (Modes 2 & 3 Only)

`sales_performance` enforces column-level PII masking (`R-12`) and least-privilege gold dataset access using three Cloud Identity Google Groups. Ask your workshop administrator to pre-create these three groups in your Cloud Identity domain before Day 2 (or reuse three existing test groups):

1. `dpf-sales-consumers@<your-domain>` — reads aggregated gold reporting views with masked customer contact fields
2. `dpf-analysts@<your-domain>` — reads detailed gold views with masked customer contact fields
3. `dpf-customer-contact-readers@<your-domain>` — granted fine-grained policy-tag reader access to view unmasked email and phone numbers

*(Note: For a personal single-user test where you cannot create Cloud Identity groups, you can substitute an existing Google Group you belong to for all three variables during the lab, noting the least-privilege caveat.)*

---

## 5. Sandbox Provisioning Commands (Executed During Lab 5A — Preview Only)

Do **not** run these before class unless your instructor asks you to pre-warm projects. Keep your parameters ready:

```bash
# Mode 2 — Attach to an existing sandbox GCP project (non-Org-Admin):
./bootstrap/deploy-existing-project.sh \
  --project-id <YOUR_EXISTING_PROJECT_ID> \
  --region us-central1 \
  --timezone UTC \
  --skip-data-cloud-tools \
  --yes

# Mode 3 — Create a fresh sandbox GCP project (Org/Folder Admin + Billing):
./bootstrap/deploy.sh \
  --project-id dpf-lab \
  --region us-central1 \
  --timezone UTC \
  --org-id <YOUR_12_DIGIT_ORG_ID> \
  --billing-account <YOUR_BILLING_ACCOUNT_ID> \
  --skip-data-cloud-tools \
  --yes
```

Export your resolved project ID once bootstrap finishes so `dpf test run`, `dpf catalog`, and `dpf monitor` target your sandbox automatically:

```bash
export DPF_GCP_PROJECT="<your-bootstrapped-project-id>"
```

---

## 6. Clean Post-Workshop Teardown (Cost Hygiene)

A sandbox deployment of `sales_performance` stores only a few kilobytes in BigQuery and incurs near-zero ongoing storage cost, with zero idle compute clusters. Still, tear down ephemeral lab projects after Day 2:

```bash
# Option A — Destroy Layer-1 product resources inside an existing shared project (Mode 2):
cd examples/sales_performance/terraform
terraform destroy -auto-approve

# Option B — Delete an entire ephemeral Mode 3 sandbox project cleanly:
# Note: Layer-0 sets deletion_policy = "PREVENT" on the project resource by default;
# delete via gcloud once confirmed with your lab owner:
gcloud projects delete "<your-bootstrapped-project-id>"
```

---

## Troubleshooting Pre-Flight Checks

| Symptom | Cause | Fix |
| :--- | :--- | :--- |
| `terraform: command not found` | Terraform binary not on `PATH` | Download official Terraform 1.9.8 zip into `~/.local/bin` and `export PATH="$HOME/.local/bin:$PATH"` |
| `ModuleNotFoundError: No module named 'google'` | Installed `.[dev]` instead of `.[dev,gcp]` | Run `pip install -e '.[dev,gcp]'` inside `.venv` |
| `Reauthentication required` on `gcloud` | Active account session expired | Run `gcloud auth login && gcloud auth application-default login` |
| `403 Access Denied` on `data-product-framework` during live tests | Forgot `--project-id` or `DPF_GCP_PROJECT` | Export `DPF_GCP_PROJECT=<your-project>` or pass `--project-id <your-project>` |

---

> AI Disclaimer: Parts of this document were prepared with the assistance of Google AI (Gemini) and reviewed by our team. While every effort has been made to ensure accuracy, AI-assisted content can contain errors or omissions - please review and validate all architectural recommendations, technical details, and operational assumptions within your environment before implementation.

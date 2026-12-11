# Security Policy

## Reporting a Vulnerability

If you discover a security vulnerability in Data Product Framework (such as a gate bypass, SQL injection in generated templates, policy-tag fail-open defect, or unintended credential exposure), please report it privately via GitHub Security Advisories rather than opening a public issue.

Please include:

- A clear description of the issue and affected files or CLI commands
- Minimal reproduction steps or a failing test case
- Potential security impact and any suggested remediation

## Security Design Principles

- **Fail-closed column protection:** Policy-tagged Dataform and dbt models fail closed if required `policy_tag_*` variables are omitted when `enforce_policy_tags: true`.
- **Digest-bound approvals & Separation of Duties:** G0 (`brd-signoff.v1`), G1 (`signoff.v1`), and G4 (`test-evidence.v1`) bind approvals and test runs to SHA-256 content/build digests and enforce `registry/roles.yaml` role bindings and `author != approver` checks.
- **No exported service account keys:** Layer-0 bootstrap uses keyless Service Account Impersonation (`dpf-deployer`), never JSON key files.
- **No committed secrets or live state:** `.gitignore` excludes `terraform.tfstate`, `terraform.tfvars`, `.env*`, and credential JSON files.

terraform {
  required_version = ">= 1.5"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = ">= 7.17, < 9.0"
    }
  }
}

variable "project_id" {
  type = string
}

variable "allowed_domain_customer_ids" {
  description = "Cloud Identity / Workspace customer IDs (e.g. C01234567) to allowlist at project scope."
  type        = list(string)
  default     = []
}

variable "allow_all_sandbox" {
  description = "Explicit opt-in for non-production sandboxes to relax iam.allowedPolicyMemberDomains without customer IDs."
  type        = bool
  default     = false
}

# Applied at project scope by the caller's existing Org Policy Admin privileges (never granting org-root admin to a project SA).
resource "google_org_policy_policy" "allowed_policy_member_domains" {
  count  = length(var.allowed_domain_customer_ids) > 0 || var.allow_all_sandbox ? 1 : 0
  name   = "projects/${var.project_id}/policies/iam.allowedPolicyMemberDomains"
  parent = "projects/${var.project_id}"

  spec {
    rules {
      allow_all = length(var.allowed_domain_customer_ids) == 0 && var.allow_all_sandbox ? "TRUE" : null
      dynamic "values" {
        for_each = length(var.allowed_domain_customer_ids) > 0 ? [1] : []
        content {
          allowed_values = var.allowed_domain_customer_ids
        }
      }
    }
  }
}

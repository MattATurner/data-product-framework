# Root module for the sales_performance example.
#
# Every resource is generated: run `dpf generate sales_performance` first, which writes the
# module to generated/sales_performance/terraform/. This wrapper only configures providers
# and passes inputs, so a change to the product is a change to examples/sales_performance/,
# never to Terraform written by hand.

terraform {
  required_version = ">= 1.5"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = ">= 7.17, < 9.0"
    }
    google-beta = {
      source  = "hashicorp/google-beta"
      version = ">= 7.17, < 9.0"
    }
  }
}

# billing_project + user_project_override: with user Application Default Credentials there is
# no quota project, and some APIs (BigQuery sharing) reject the call. Bill the product project.
provider "google" {
  project               = var.project_id
  region                = var.region
  billing_project       = var.project_id
  user_project_override = true
}

provider "google-beta" {
  project               = var.project_id
  region                = var.region
  billing_project       = var.project_id
  user_project_override = true
}

module "sales_performance" {
  source = "../../../generated/sales_performance/terraform"

  project_id                  = var.project_id
  region                      = var.region
  consumer_group              = var.consumer_group
  analyst_group               = var.analyst_group
  contact_reader_group        = var.contact_reader_group
  partner_subscriber          = var.partner_subscriber
  dataform_repository         = var.dataform_repository
  dataform_git_commitish      = var.dataform_git_commitish
  dataform_release_schedule   = var.dataform_release_schedule
  dataform_service_account    = var.dataform_service_account
  alert_channel               = var.alert_channel
  monitor_service_account     = var.monitor_service_account
  extractor_log_resource_type = var.extractor_log_resource_type
  product_owner_email         = var.product_owner_email
  enable_post_build_resources = var.enable_post_build_resources
  manage_glossary             = var.manage_glossary
}

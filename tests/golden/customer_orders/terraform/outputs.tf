# dpf: implements=generate-artefacts
output "datasets" {
  description = "Dataset ids by deployment key."
  value = {
    raw        = google_bigquery_dataset.raw.dataset_id
    staging    = google_bigquery_dataset.staging.dataset_id
    gold       = google_bigquery_dataset.gold.dataset_id
    assertions = google_bigquery_dataset.assertions.dataset_id
    control    = google_bigquery_dataset.control.dataset_id
  }
}

output "catalog_domain" {
  description = "Target Knowledge Catalog Data Domain resolved from BRD + registry/domains.yaml."
  value = {
    domain_id                   = "sales"
    knowledge_catalog_domain_id = "sales"
    resource_name               = "projects/${var.project_id}/locations/${var.region}/dataDomains/sales"
  }
}

output "data_product" {
  description = "Knowledge Catalog Data Product resource name (null when product_owner_email is empty)."
  value       = try(google_dataplex_data_product.product[0].name, null)
}

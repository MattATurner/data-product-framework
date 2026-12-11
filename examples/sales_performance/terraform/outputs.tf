output "datasets" {
  description = "Dataset ids by deployment key."
  value       = module.sales_performance.datasets
}

output "policy_tags" {
  description = "Policy tag resource names: pass to dbt with --vars, or read by the Dataform release configuration."
  value       = module.sales_performance.policy_tags
}

output "listings" {
  description = "BigQuery sharing listing resource names."
  value       = module.sales_performance.listings
}

output "catalog_domain" {
  description = "Target Knowledge Catalog Data Domain resolved from BRD + registry/domains.yaml."
  value       = module.sales_performance.catalog_domain
}

output "data_product" {
  description = "Knowledge Catalog Data Product resource name (null when product_owner_email is empty)."
  value       = module.sales_performance.data_product
}

module "raw_data_lake" {
  source = "../../modules/s3_data_lake"

  bucket_name           = "group-10-david-emeri-cdebite-raw-dev"
  environment           = "dev"
  transition_to_ia_days = 90
}

module "snowflake" {
  source = "../../modules/snowflake"

  environment    = "dev"
  warehouse_size = "X-SMALL"
}

output "bucket_name" {
  description = "Name of the raw data lake s3 bucket"
  value       = aws_s3_bucket.raw_lake.bucket
}

output "bucket_arn" {
  description = "ARN of the raw data lake s3 bucket"
  value       = aws_s3_bucket.raw_lake.arn
}

output "bucket_regional_domain_name" {
  description = "Domain name of the raw data lake s3 bucket"
  value       = aws_s3_bucket.raw_lake.bucket_regional_domain_name
}

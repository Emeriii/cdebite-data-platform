terraform {
  required_version = ">= 1.10.0"


  backend "s3" {
    bucket       = "group-10-david-emeri-cdebite-tfstate"
    key          = "dev/terraform.tfstate"
    region       = "eu-central-1"
    encrypt      = true
    use_lockfile = true
  }

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
    snowflake = {
      source  = "snowflakedb/snowflake"
      version = "~> 2.0"
    }

  }
}

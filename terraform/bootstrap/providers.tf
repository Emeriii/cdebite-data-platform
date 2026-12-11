terraform {
  required_version = ">= 1.10.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

provider "aws" {
  region = "eu-central-1"

  default_tags {
    tags = {
      Project     = "cdebite-data-platform"
      ManagedBy   = "terraform"
      Environment = "bootstrap"
      Owner       = "david_emeri"
    }
  }
}

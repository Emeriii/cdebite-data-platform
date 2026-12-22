provider "aws" {
  region = "eu-central-1"

  default_tags {
    tags = {
      Environment = "dev"
      Project     = "cdebite-data-platform"
      ManagedBy   = "terraform"
      Owner       = "david_emeri"
    }
  }

}
provider "snowflake" {
  authenticator = "SNOWFLAKE_JWT"
  private_key   = fileexists("${path.root}/../../../rsa_key.pem") ? file("${path.root}/../../../rsa_key.pem") : null
}

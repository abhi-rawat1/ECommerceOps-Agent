terraform {
  required_version = ">= 1.6.0"
  required_providers {
    aws       = { source = "hashicorp/aws", version = "~> 5.60" }
    snowflake = { source = "Snowflake-Labs/snowflake", version = "~> 0.96" }
  }
}

provider "aws" {
  region = var.aws_region
}

provider "snowflake" {
  account = var.snowflake_account
  user    = var.snowflake_user
}

module "s3" {
  source      = "../../modules/s3_lakehouse"
  bucket_name = var.bucket_name
  env         = var.env
  platform    = "snowflake"
}

module "iam" {
  source                 = "../../modules/iam_lakehouse_roles"
  name_prefix            = "ecommerce-sf-${var.env}"
  bucket_arn             = module.s3.bucket_arn
  kms_key_arn            = module.s3.kms_key_arn
  trusted_principal_arns = var.snowflake_aws_principal_arns
}

module "snowflake_stack" {
  source        = "../../modules/snowflake_iceberg_stack"
  database_name = var.database_name
  bucket_name   = module.s3.bucket_name
  env           = var.env
}

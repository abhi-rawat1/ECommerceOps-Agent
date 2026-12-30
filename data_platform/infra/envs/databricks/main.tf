terraform {
  required_version = ">= 1.6.0"
  required_providers {
    aws        = { source = "hashicorp/aws", version = "~> 5.60" }
    databricks = { source = "databricks/databricks", version = "~> 1.50" }
  }
}

provider "aws" {
  region = var.aws_region
}

provider "databricks" {
  host = var.databricks_host
}

module "s3" {
  source      = "../../modules/s3_lakehouse"
  bucket_name = var.bucket_name
  env         = var.env
  platform    = "databricks"
}

module "iam" {
  source                 = "../../modules/iam_lakehouse_roles"
  name_prefix            = "ecommerce-dbx-${var.env}"
  bucket_arn             = module.s3.bucket_arn
  kms_key_arn            = module.s3.kms_key_arn
  trusted_principal_arns = var.databricks_aws_principal_arns
}

module "databricks_uc" {
  source       = "../../modules/databricks_uc_iceberg_stack"
  catalog_name = var.catalog_name
  bucket_name  = module.s3.bucket_name
  iam_role_arn = module.iam.pipeline_rw_role_arn
  env          = var.env
}

terraform {
  required_version = ">= 1.6.0"
  required_providers {
    aws = { source = "hashicorp/aws", version = "~> 5.60" }
  }
}

provider "aws" {
  region = var.aws_region
}

module "s3" {
  source      = "../../modules/s3_lakehouse"
  bucket_name = var.bucket_name
  env         = var.env
  platform    = "aws"
}

module "iam" {
  source                 = "../../modules/iam_lakehouse_roles"
  name_prefix            = "ecommerce-aws-${var.env}"
  bucket_arn             = module.s3.bucket_arn
  kms_key_arn            = module.s3.kms_key_arn
  trusted_principal_arns = var.trusted_principal_arns
}

module "streaming" {
  source             = "../../modules/aws_streaming_msk_kinesis"
  name_prefix        = "ecommerce-aws-${var.env}"
  broker_mode        = var.broker_mode
  subnet_ids         = var.subnet_ids
  security_group_ids = var.security_group_ids
}

module "glue_athena" {
  source      = "../../modules/aws_glue_iceberg_stack"
  name_prefix = "ecommerce-aws-${var.env}"
  bucket_name = module.s3.bucket_name
}

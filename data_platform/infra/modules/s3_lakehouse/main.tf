resource "aws_kms_key" "lakehouse" {
  description             = "KMS key for ${var.platform} ${var.env} S3 lakehouse"
  deletion_window_in_days = 30
  enable_key_rotation     = true
  tags                    = merge(var.tags, { env = var.env, platform = var.platform })
}

resource "aws_s3_bucket" "lakehouse" {
  bucket = var.bucket_name
  tags   = merge(var.tags, { env = var.env, platform = var.platform, table_format = "iceberg_v2" })
}

resource "aws_s3_bucket_public_access_block" "lakehouse" {
  bucket                  = aws_s3_bucket.lakehouse.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_versioning" "lakehouse" {
  bucket = aws_s3_bucket.lakehouse.id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "lakehouse" {
  bucket = aws_s3_bucket.lakehouse.id
  rule {
    apply_server_side_encryption_by_default {
      kms_master_key_id = aws_kms_key.lakehouse.arn
      sse_algorithm     = "aws:kms"
    }
    bucket_key_enabled = true
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "lakehouse" {
  bucket = aws_s3_bucket.lakehouse.id

  rule {
    id     = "landing-tiering-and-abort-multipart"
    status = "Enabled"
    filter {
      prefix = "landing/"
    }
    transition {
      days          = 30
      storage_class = "INTELLIGENT_TIERING"
    }
    transition {
      days          = 90
      storage_class = "GLACIER_IR"
    }
    abort_incomplete_multipart_upload {
      days_after_initiation = 7
    }
  }

  rule {
    id     = "quarantine-retention"
    status = "Enabled"
    filter {
      prefix = "quarantine/"
    }
    expiration {
      days = 90
    }
  }
}

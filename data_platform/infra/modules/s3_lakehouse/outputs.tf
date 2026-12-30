output "bucket_name" { value = aws_s3_bucket.lakehouse.bucket }
output "bucket_arn" { value = aws_s3_bucket.lakehouse.arn }
output "kms_key_arn" { value = aws_kms_key.lakehouse.arn }
output "warehouse_uri" { value = "s3://${aws_s3_bucket.lakehouse.bucket}/warehouse" }
output "landing_uri" { value = "s3://${aws_s3_bucket.lakehouse.bucket}/landing" }

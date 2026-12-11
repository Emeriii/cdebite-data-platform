resource "aws_s3_bucket" "raw_lake" {
  bucket = var.bucket_name
}

resource "aws_s3_bucket_versioning" "raw_lake" {
  bucket = aws_s3_bucket.raw_lake.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "raw_lake" {
  bucket = aws_s3_bucket.raw_lake.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_public_access_block" "raw_lake" {
  bucket = aws_s3_bucket.raw_lake.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_lifecycle_configuration" "raw_lake" {
  bucket = aws_s3_bucket.raw_lake.id

  rule {
    id     = "raw-parquet-cost-optimization"
    status = "Enabled"

    filter {
      prefix = "raw/"
    }

    transition {
      days          = var.transition_to_ia_days
      storage_class = "STANDARD_IA"
    }

    abort_incomplete_multipart_upload {
      days_after_initiation = 7
    }
  }
}

data "aws_iam_policy_document" "enforce_https" {
  statement {
    sid     = "DenyInsecureTransport"
    effect  = "Deny"
    actions = ["s3:*"]

    principals {
      type        = "*"
      identifiers = ["*"]
    }

    resources = [
      aws_s3_bucket.raw_lake.arn,
      "${aws_s3_bucket.raw_lake.arn}/*",
    ]

    condition {
      test     = "Bool"
      variable = "aws:SecureTransport"
      values   = ["false"]
    }
  }
}

resource "aws_s3_bucket_policy" "enforce_https" {
  bucket = aws_s3_bucket.raw_lake.id
  policy = data.aws_iam_policy_document.enforce_https.json
}

# S3: raw (NAVAll.txt exactly as AMFI sent it) + curated (clean Parquet).

locals {
  buckets = {
    raw     = "${var.bucket_base_name}-raw"
    curated = "${var.bucket_base_name}-curated"
  }
  raw_bucket_arn     = aws_s3_bucket.this["raw"].arn
  curated_bucket_arn = aws_s3_bucket.this["curated"].arn
}

resource "aws_s3_bucket" "this" {
  for_each = local.buckets # one block, two buckets

  bucket        = each.value
  force_destroy = var.force_destroy_buckets
}

# Nobody on the internet can read these files.
resource "aws_s3_bucket_public_access_block" "this" {
  for_each = aws_s3_bucket.this

  bucket                  = each.value.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# Off: overwriting a file replaces it, no hidden old copies quietly costing storage.
resource "aws_s3_bucket_versioning" "this" {
  for_each = aws_s3_bucket.this

  bucket = each.value.id
  versioning_configuration {
    status = "Disabled"
  }
}

# SSE-S3 (AES256) is free. SSE-KMS would cost ~$1/month per key.
resource "aws_s3_bucket_server_side_encryption_configuration" "this" {
  for_each = aws_s3_bucket.this

  bucket = each.value.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "raw" {
  bucket = aws_s3_bucket.this["raw"].id

  rule {
    id     = "expire-raw-files"
    status = "Enabled"
    filter {}
    expiration {
      days = var.raw_retention_days
    }
    abort_incomplete_multipart_upload {
      days_after_initiation = 1
    }
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "curated" {
  bucket = aws_s3_bucket.this["curated"].id

  rule {
    id     = "expire-curated-parquet"
    status = "Enabled"
    filter {
      prefix = "nav/"
    }
    expiration {
      days = var.curated_retention_days
    }
  }

  rule {
    id     = "expire-rejected-rows"
    status = "Enabled"
    filter {
      prefix = "rejects/"
    }
    expiration {
      days = 30
    }
  }

  rule {
    id     = "expire-athena-results" # Athena writes a result file per query
    status = "Enabled"
    filter {
      prefix = "athena-results/"
    }
    expiration {
      days = 7
    }
  }

  rule {
    id     = "abort-incomplete-uploads"
    status = "Enabled"
    filter {}
    abort_incomplete_multipart_upload {
      days_after_initiation = 1
    }
  }
}

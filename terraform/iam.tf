# IAM: one execution role per Lambda, each with only what that function needs.
#
#   ingest    : write raw/*                                  + its own logs
#   transform : read raw/*, write curated/nav/* + rejects/*   + its own logs
#
# No s3:DeleteObject anywhere, no access to any other bucket, and no
# logs:CreateLogGroup (we create the log groups ourselves with 7-day retention).

data "aws_iam_policy_document" "lambda_assume" {
  statement {
    effect  = "Allow"
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

# ---- ingest ----------------------------------------------------------------

resource "aws_iam_role" "ingest" {
  name               = "finpulse-ingest-role"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume.json
}

data "aws_iam_policy_document" "ingest" {
  statement {
    sid       = "WriteRawFiles"
    actions   = ["s3:PutObject"]
    resources = ["${local.raw_bucket_arn}/*"]
  }
  statement {
    sid       = "WriteOwnLogs"
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.lambda["finpulse-ingest"].arn}:*"]
  }
}

resource "aws_iam_role_policy" "ingest" {
  name   = "finpulse-ingest-least-privilege"
  role   = aws_iam_role.ingest.id
  policy = data.aws_iam_policy_document.ingest.json
}

# ---- transform -------------------------------------------------------------

resource "aws_iam_role" "transform" {
  name               = "finpulse-transform-role"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume.json
}

data "aws_iam_policy_document" "transform" {
  statement {
    sid       = "ReadRawFiles"
    actions   = ["s3:GetObject"]
    resources = ["${local.raw_bucket_arn}/*"]
  }
  statement {
    # Lets a missing file return a clear 404 instead of a confusing 403.
    sid       = "ListRawBucket"
    actions   = ["s3:ListBucket"]
    resources = [local.raw_bucket_arn]
  }
  statement {
    sid     = "WriteCuratedFiles"
    actions = ["s3:PutObject"]
    resources = [
      "${local.curated_bucket_arn}/nav/*",
      "${local.curated_bucket_arn}/rejects/*",
    ]
  }
  statement {
    sid       = "WriteOwnLogs"
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.lambda["finpulse-transform"].arn}:*"]
  }
}

resource "aws_iam_role_policy" "transform" {
  name   = "finpulse-transform-least-privilege"
  role   = aws_iam_role.transform.id
  policy = data.aws_iam_policy_document.transform.json
}

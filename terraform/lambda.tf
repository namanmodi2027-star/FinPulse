# Lambda: the two pipeline functions. Terraform zips the Python source itself,
# and `source_code_hash` makes `terraform apply` redeploy only when code changes.

data "archive_file" "ingest" {
  type        = "zip"
  source_file = "${path.module}/../ingestion/lambda_ingest.py"
  output_path = "${path.module}/build/ingest.zip"
}

data "archive_file" "transform" {
  type        = "zip"
  output_path = "${path.module}/build/transform.zip"

  source {
    content  = file("${path.module}/../transformation/transform_lambda.py")
    filename = "transform_lambda.py"
  }
  source {
    content  = file("${path.module}/../transformation/nav_parser.py")
    filename = "nav_parser.py"
  }
  source {
    content  = file("${path.module}/../transformation/quality.py")
    filename = "quality.py"
  }
}

resource "aws_lambda_function" "ingest" {
  function_name    = "finpulse-ingest"
  description      = "Download AMFI NAVAll.txt into the raw bucket"
  role             = aws_iam_role.ingest.arn
  runtime          = var.lambda_runtime
  handler          = "lambda_ingest.lambda_handler"
  filename         = data.archive_file.ingest.output_path
  source_code_hash = data.archive_file.ingest.output_base64sha256
  memory_size      = 256
  timeout          = 180 # 4 download attempts x 30s + backoff

  environment {
    variables = {
      RAW_BUCKET = aws_s3_bucket.this["raw"].bucket
    }
  }

  depends_on = [aws_cloudwatch_log_group.lambda, aws_iam_role_policy.ingest]
}

resource "aws_lambda_function" "transform" {
  function_name    = "finpulse-transform"
  description      = "Parse + clean NAVs, run DQ checks, write Parquet to the curated bucket"
  role             = aws_iam_role.transform.arn
  runtime          = var.lambda_runtime
  handler          = "transform_lambda.lambda_handler"
  filename         = data.archive_file.transform.output_path
  source_code_hash = data.archive_file.transform.output_base64sha256
  layers           = [var.pandas_layer_arn]
  memory_size      = 1024 # pandas likes memory; more memory also = more CPU = faster
  timeout          = 120

  environment {
    variables = {
      RAW_BUCKET     = aws_s3_bucket.this["raw"].bucket
      CURATED_BUCKET = aws_s3_bucket.this["curated"].bucket
      MIN_ROWS       = "4000"
      STALE_DAYS     = "30"
    }
  }

  depends_on = [aws_cloudwatch_log_group.lambda, aws_iam_role_policy.transform]
}

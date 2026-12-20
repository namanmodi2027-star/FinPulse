output "raw_bucket" {
  value = aws_s3_bucket.this["raw"].bucket
}

output "curated_bucket" {
  value = aws_s3_bucket.this["curated"].bucket
}

output "ingest_function" {
  value = aws_lambda_function.ingest.function_name
}

output "transform_function" {
  value = aws_lambda_function.transform.function_name
}

output "athena_workgroup" {
  value = aws_athena_workgroup.finpulse.name
}

output "next_steps" {
  value = <<-EOT
    1. Confirm the SNS subscription email AWS just sent to ${var.alert_email}.
    2. Create the Athena table: run athena/01_create_table.sql in the 'finpulse' workgroup.
  EOT
}

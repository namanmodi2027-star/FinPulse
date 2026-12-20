# Athena workgroup: every FinPulse query runs here, and any query that would
# scan more than 100 MB is cancelled before it can cost real money.

resource "aws_athena_workgroup" "finpulse" {
  name          = "finpulse"
  force_destroy = true

  configuration {
    enforce_workgroup_configuration    = true # queries can't override these settings
    publish_cloudwatch_metrics_enabled = false
    bytes_scanned_cutoff_per_query     = var.athena_bytes_scanned_cutoff

    result_configuration {
      # Reuse the curated bucket (results auto-delete after 7 days) - no third bucket.
      output_location = "s3://${aws_s3_bucket.this["curated"].bucket}/athena-results/"
      encryption_configuration {
        encryption_option = "SSE_S3"
      }
    }
  }
}

# Billing alarms. The first two AWS Budgets are free.
# Note: AWS billing data updates every ~8-12h, so these are smoke alarms, not hard limits.

resource "aws_budgets_budget" "warn_1_usd" {
  name         = "finpulse-monthly-1usd"
  budget_type  = "COST"
  limit_amount = "1.0"
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 50
    threshold_type             = "PERCENTAGE"
    notification_type          = "ACTUAL"
    subscriber_email_addresses = [var.alert_email]
  }

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 100
    threshold_type             = "PERCENTAGE"
    notification_type          = "ACTUAL"
    subscriber_email_addresses = [var.alert_email]
  }
}

resource "aws_budgets_budget" "cap_5_usd" {
  name         = "finpulse-monthly-5usd"
  budget_type  = "COST"
  limit_amount = "5.0"
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 80
    threshold_type             = "PERCENTAGE"
    notification_type          = "ACTUAL"
    subscriber_email_addresses = [var.alert_email]
  }

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 100
    threshold_type             = "PERCENTAGE"
    notification_type          = "ACTUAL"
    subscriber_email_addresses = [var.alert_email]
  }
}

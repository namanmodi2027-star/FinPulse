# CloudWatch: log groups with 7-day retention + one alarm that emails you if
# either Lambda fails (including when a data quality check fails).

resource "aws_cloudwatch_log_group" "lambda" {
  for_each = toset(["finpulse-ingest", "finpulse-transform"])

  name              = "/aws/lambda/${each.key}"
  retention_in_days = var.log_retention_days
}

# SNS = the "send an email" service the alarm uses. Free tier: 1,000 emails/month.
# AWS emails you a confirmation link after apply - click it or alerts won't arrive.
resource "aws_sns_topic" "alerts" {
  name = "finpulse-alerts"
}

resource "aws_sns_topic_subscription" "email" {
  topic_arn = aws_sns_topic.alerts.arn
  protocol  = "email"
  endpoint  = var.alert_email
}

resource "aws_cloudwatch_metric_alarm" "lambda_errors" {
  alarm_name          = "finpulse-lambda-errors"
  alarm_description   = "A FinPulse Lambda failed (download error, parse error or data quality check)."
  comparison_operator = "GreaterThanOrEqualToThreshold"
  threshold           = 1
  evaluation_periods  = 1
  treat_missing_data  = "notBreaching" # no runs = fine, not an alarm

  metric_query {
    id          = "total_errors"
    expression  = "ingest + transform"
    label       = "FinPulse Lambda errors"
    return_data = true
  }

  dynamic "metric_query" {
    for_each = {
      ingest    = aws_lambda_function.ingest.function_name
      transform = aws_lambda_function.transform.function_name
    }
    content {
      id = metric_query.key
      metric {
        namespace   = "AWS/Lambda"
        metric_name = "Errors"
        period      = 300
        stat        = "Sum"
        dimensions = {
          FunctionName = metric_query.value
        }
      }
    }
  }

  alarm_actions = [aws_sns_topic.alerts.arn]
}

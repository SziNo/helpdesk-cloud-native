# ==========================================================================================
# The app's own secrets, in AWS Secrets Manager. Terraform generates them but NEVER keeps them:
# an ephemeral random value goes through a write-only argument, so it is in no plan and no state.
# The database password is not here: RDS generates and keeps that one (database.tf).
# External Secrets (phase D) copies this secret into the cluster; the pods get it as environment variables.
# ==========================================================================================

# Generated during the apply and forgotten right after it: "ephemeral" means never in the plan or the state.
# 64 letters and digits: far more than Django needs (50+ characters with enough randomness).
ephemeral "random_password" "django_secret_key" {
  length  = 64
  special = false
}

# The Django admin's password (the staff log in at /api/admin/; the user is created in phase E).
ephemeral "random_password" "django_admin" {
  length  = 32
  special = false
}

# The secret itself: only a name and settings, no value yet.
resource "aws_secretsmanager_secret" "app" {
  name        = "${var.project_name}/app"
  description = "The helpdesk app's own secrets: the Django secret key and the admin password"

  # A lab: deleted at once on destroy. The default 30-day recovery window would keep the name taken,
  # and the next build would fail ("a secret with this name is already scheduled for deletion").
  recovery_window_in_days = 0
}

# The value: one JSON with both keys. External Secrets maps each key to an environment variable (phase D).
resource "aws_secretsmanager_secret_version" "app" {
  secret_id = aws_secretsmanager_secret.app.id

  # Write-only (_wo): Terraform sends it to AWS and does not save it anywhere.
  secret_string_wo = jsonencode({
    DJANGO_SECRET_KEY         = ephemeral.random_password.django_secret_key.result
    DJANGO_SUPERUSER_PASSWORD = ephemeral.random_password.django_admin.result
  })

  # Terraform cannot compare a value it never stored, so it writes only when this number changes.
  # New values (a rotation by hand): raise app_secret_version in the tfvars and apply.
  secret_string_wo_version = var.app_secret_version
}
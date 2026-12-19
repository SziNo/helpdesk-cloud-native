# What the root found: the first check after an apply (terraform -chdir=terraform/app output).
output "vpc_id" {
  description = "The platform's VPC (read from the cluster)."
  value       = local.vpc_id
}

output "private_subnet_ids" {
  description = "The private subnets of the cluster: the database goes here."
  value       = local.private_subnet_ids
}

output "cluster_security_group_id" {
  description = "The security group of every node: the only source allowed to the database."
  value       = local.cluster_security_group_id
}

# ---------- The database: what the app's Kubernetes objects need (phases D and E) ----------
output "db_host" {
  description = "The database's DNS name (DB_HOST). Private: resolves only inside the VPC."
  value       = aws_db_instance.this.address
}

output "db_port" {
  description = "The database's port (DB_PORT)."
  value       = aws_db_instance.this.port
}

output "db_master_secret_arn" {
  description = "The Secrets Manager secret RDS keeps the password in (username, password): External Secrets reads it."
  value       = aws_db_instance.this.master_user_secret[0].secret_arn
}

# ---------- The frontend: what the deploy workflow needs (phase F) ----------
output "frontend_url" {
  description = "The app's address: CloudFront's own domain."
  value       = "https://${aws_cloudfront_distribution.frontend.domain_name}"
}

output "frontend_bucket_name" {
  description = "The bucket the deploy uploads the built frontend to."
  value       = aws_s3_bucket.frontend.bucket
}

output "cloudfront_distribution_id" {
  description = "The distribution: the deploy invalidates index.html here after an upload."
  value       = aws_cloudfront_distribution.frontend.id
}

# ---------- The app's secrets: what External Secrets and the admin need (phase D) ----------
output "app_secret_arn" {
  description = "The app's secret (DJANGO_SECRET_KEY, DJANGO_SUPERUSER_PASSWORD): External Secrets reads it."
  value       = aws_secretsmanager_secret.app.arn
}

output "app_secret_name" {
  description = "The secret's name: aws secretsmanager get-secret-value --secret-id <this> shows the admin password."
  value       = aws_secretsmanager_secret.app.name
}

# ---------- The roles: what the deploy workflow needs (phase F) ----------
output "github_frontend_role_arn" {
  description = "The role the frontend deploy job assumes (GitHub OIDC, environment production)."
  value       = aws_iam_role.github_frontend.arn
}

output "external_secrets_role_arn" {
  description = "The role External Secrets gets through Pod Identity (phase D)."
  value       = module.external_secrets_role.role_arn
}

# ---------- The backend deploy (phase F) ----------
output "github_deploy_role_arn" {
  description = "The role the backend deploy job assumes: it may only start and watch the CodeBuild build."
  value       = aws_iam_role.github_deploy.arn
}

output "deploy_project_name" {
  description = "The CodeBuild project that deploys the backend from inside the VPC."
  value       = aws_codebuild_project.deploy.name
}
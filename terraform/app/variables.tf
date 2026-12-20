# No defaults on purpose: every value comes from terraform.tfvars (like the other roots).

variable "project_name" {
  description = "Short project name (the same as in terraform/infra/)."
  type        = string

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{1,18}[a-z0-9]$", var.project_name))
    error_message = "project_name must be 3-20 chars: lowercase letters, digits and hyphens, starting with a letter."
  }
}

variable "owner" {
  description = "A short handle (not an e-mail): the Owner tag on every resource."
  type        = string

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{1,31}$", var.owner))
    error_message = "owner must be 2-32 chars: lowercase letters, digits and hyphens, starting with a letter."
  }
}

variable "region" {
  description = "AWS region (the same as in terraform/infra/)."
  type        = string

  validation {
    condition     = can(regex("^[a-z]{2}(-[a-z]+)+-[0-9]$", var.region))
    error_message = "region must look like an AWS region, e.g. eu-west-1."
  }
}

variable "cluster_name" {
  description = "Name of the EKS cluster created by terraform/infra/ (infra: terraform output -raw cluster_name)."
  type        = string
}


# ---------- The database (RDS PostgreSQL) ----------
variable "db_instance_class" {
  description = "RDS instance class, e.g. db.t4g.micro (2 vCPU burstable, 1 GiB: enough for a lab)."
  type        = string
}

variable "db_engine_version" {
  description = "PostgreSQL MAJOR version only, e.g. \"18\": RDS picks the newest minor and updates it in the maintenance window."
  type        = string

  validation {
    condition     = can(regex("^[0-9]+$", var.db_engine_version))
    error_message = "db_engine_version must be a major version only, e.g. \"18\" (the minor is updated automatically)."
  }
}

variable "db_allocated_storage_gb" {
  description = "The database's disk in GB (gp3). 20 is the minimum of RDS gp3."
  type        = number

  validation {
    condition     = var.db_allocated_storage_gb >= 20 && var.db_allocated_storage_gb <= 100
    error_message = "db_allocated_storage_gb must be 20-100 (a lab: more only costs money)."
  }
}

# ---------- The app's secrets ----------
variable "app_secret_version" {
  description = "Version of the app's secret values (secrets.tf): raise it by one to generate new values."
  type        = number

  validation {
    condition     = var.app_secret_version >= 1 && floor(var.app_secret_version) == var.app_secret_version
    error_message = "app_secret_version must be a whole number, 1 or more."
  }
}

# ---------- GitHub Actions (the deploy roles) ----------
variable "github_oidc_subject_prefix" {
  description = "The start of the `sub` claim of this repository's GitHub tokens: the same as in terraform/infra/."
  type        = string
}

variable "github_environment" {
  description = "The GitHub environment of the deploy jobs: the same as in terraform/infra/ (production)."
  type        = string
}

# ---------- The backend deploy (CodeBuild) ----------
variable "kubectl_version" {
  description = "kubectl for the deploy build, with the v (e.g. v1.35.0): within one minor version of the cluster."
  type        = string

  validation {
    condition     = can(regex("^v[0-9]+\\.[0-9]+\\.[0-9]+$", var.kubectl_version))
    error_message = "kubectl_version must look like v1.35.0."
  }
}

# ---------- External Secrets (phase D2) ----------
variable "external_secrets_chart_version" {
  description = "Version of the external-secrets Helm chart (charts.external-secrets.io), e.g. 1.2.0."
  type        = string

  validation {
    condition     = can(regex("^[0-9]+\\.[0-9]+\\.[0-9]+$", var.external_secrets_chart_version))
    error_message = "external_secrets_chart_version must be an exact version like 1.2.0 (no range, no v)."
  }
}

# ---------- The Grafana dashboard (phase G) ----------
variable "enable_grafana_dashboard" {
  description = "Load the backend's dashboard into Grafana: only with the platform's observability on."
  type        = bool
}

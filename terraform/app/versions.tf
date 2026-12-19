terraform {
  required_version = "~> 1.16"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0" # the same major version as the other roots
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.7" # 3.7+: ephemeral random_password, never written to the state (secrets.tf)
    }
    kubernetes = {
      source  = "hashicorp/kubernetes"
      version = "~> 3.0" # the same major version as terraform/platform: the namespace, RBAC, ConfigMap (cluster.tf)
    }
    helm = {
      source  = "hashicorp/helm"
      version = "~> 3.0" # the same major version as terraform/platform: External Secrets (phase D2)
    }
  }

  # Partial configuration, like infra and platform: the bucket comes from backend.hcl.
  # The same bucket, its own key: the app's state is a separate file, destroyed and rebuilt on its own.
  backend "s3" {
    key          = "app/terraform.tfstate"
    use_lockfile = true # a lock file next to the state in S3: two applies cannot run at the same time
    encrypt      = true
  }
}

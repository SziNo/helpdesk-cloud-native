provider "aws" {
  region = var.region

  # On every AWS resource of this root. Component tells the app's resources from the platform's:
  # the cost reports and teardown.sh filter by these tags.
  default_tags {
    tags = {
      Project   = var.project_name
      Owner     = var.owner
      ManagedBy = "terraform"
      Component = "app"
    }
  }
}
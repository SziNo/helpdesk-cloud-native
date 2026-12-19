# ==========================================================================================
# The app's place in the cluster (phase D1): its namespace, who may deploy into it, and the values only
# Terraform knows (the database's address, the CloudFront domain) as a ConfigMap.
# Made here, on the "platform side" of the project. The deploy (CodeBuild, phase F) only fills the namespace:
# it may not create namespaces, change who may do what, or read Secrets.
# ==========================================================================================

# ---------- The namespace ----------
resource "kubernetes_namespace_v1" "app" {
  metadata {
    name = local.app_namespace # "helpdesk" (deploy.tf)

    labels = {
      # The platform's Gateway accepts routes only from namespaces with this label (template: gateway.tf).
      "gateway-access" = "true"
      # Pod Security Standards, "restricted": a pod that runs as root, may gain privileges or keeps Linux
      # capabilities is refused at creation. The image already runs as user 10001; the manifests (phase E)
      # add the rest (seccomp, no privilege escalation, no capabilities).
      "pod-security.kubernetes.io/enforce" = "restricted"
      # The rules of the cluster's own Kubernetes version.
      "pod-security.kubernetes.io/enforce-version" = "latest"
    }
  }
}

# ---------- Who may deploy: the CodeBuild build's group (deploy.tf: the access entry) ----------
locals {
  # Everything kubectl apply (and its --prune) does with an object.
  manage = ["get", "list", "watch", "create", "update", "patch", "delete"]
  # Only look: kubectl rollout status, kubectl logs of the migration Job.
  read = ["get", "list", "watch"]
}

resource "kubernetes_role_v1" "deployer" {
  metadata {
    name      = "deployer"
    namespace = kubernetes_namespace_v1.app.metadata[0].name
  }

  # The app's own objects (phase E): manage.
  rule {
    api_groups = ["apps"]
    resources  = ["deployments"]
    verbs      = local.manage
  }

  rule {
    api_groups = [""] # "" = the core API group
    resources  = ["services", "configmaps", "serviceaccounts"]
    verbs      = local.manage
  }

  rule {
    api_groups = ["batch"]
    resources  = ["jobs"] # the database migration before each rollout
    verbs      = local.manage
  }

  rule {
    api_groups = ["policy"]
    resources  = ["poddisruptionbudgets"]
    verbs      = local.manage
  }

  rule {
    api_groups = ["autoscaling"]
    resources  = ["horizontalpodautoscalers"]
    verbs      = local.manage
  }

  # A CRD of the Gateway API: this is why the built-in "edit" role (AmazonEKSEditPolicy) is not enough.
  rule {
    api_groups = ["gateway.networking.k8s.io"]
    resources  = ["httproutes"]
    verbs      = local.manage
  }

  # What the rollout made: only look.
  rule {
    api_groups = ["apps"]
    resources  = ["replicasets"]
    verbs      = local.read
  }

  rule {
    api_groups = [""]
    resources  = ["pods", "pods/log", "events"]
    verbs      = local.read
  }

  # Not here, on purpose: secrets (External Secrets writes them, nobody else reads them), roles and
  # rolebindings (the deploy cannot give itself more rights), namespaces (a Role cannot grant them anyway).
}

resource "kubernetes_role_binding_v1" "deployer" {
  metadata {
    name      = "deployer"
    namespace = kubernetes_namespace_v1.app.metadata[0].name
  }

  role_ref {
    api_group = "rbac.authorization.k8s.io"
    kind      = "Role"
    name      = kubernetes_role_v1.deployer.metadata[0].name
  }

  # The group the access entry puts the CodeBuild role in (deploy.tf). No user, no ServiceAccount.
  subject {
    api_group = "rbac.authorization.k8s.io"
    kind      = "Group"
    name      = local.deploy_k8s_group
  }
}

# ---------- The values only Terraform knows ----------
# The app reads its settings from environment variables (settings.py). These come from AWS resources of this
# root, so Terraform writes them; the Deployment (phase E) reads the whole ConfigMap (envFrom). Not secret:
# the passwords come from Secrets Manager through External Secrets (phase D2).
resource "kubernetes_config_map_v1" "from_terraform" {
  metadata {
    name      = "from-terraform"
    namespace = kubernetes_namespace_v1.app.metadata[0].name
  }

  data = {
    # The database (database.tf). Private DNS name: resolves only inside the VPC.
    DB_HOST = aws_db_instance.this.address
    DB_PORT = tostring(aws_db_instance.this.port)
    DB_NAME = aws_db_instance.this.db_name
    # TLS to the database, required by RDS (rds.force_ssl): libpq reads PGSSLMODE (open point of phase C2).
    # "require": encrypted; checking the server's certificate (verify-full) needs the RDS CA bundle in the image.
    PGSSLMODE = "require"
    # The browser's address is CloudFront's domain, and CloudFront passes the viewer's Host on (C3b: AllViewer):
    # Django accepts only this host, and only this origin for the admin's CSRF check.
    DJANGO_ALLOWED_HOSTS        = aws_cloudfront_distribution.frontend.domain_name
    DJANGO_CSRF_TRUSTED_ORIGINS = "https://${aws_cloudfront_distribution.frontend.domain_name}"
  }
}

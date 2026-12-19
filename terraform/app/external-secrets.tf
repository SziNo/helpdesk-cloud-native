# ==========================================================================================
# External Secrets (phase D2): copies the app's two secrets from AWS Secrets Manager into Kubernetes Secrets
# in the helpdesk namespace. The pods read them as environment variables (phase E).
#
#   Secrets Manager ──(Pod Identity role, iam.tf)──► External Secrets ──► Secret db-credentials
#                                                                      └──► Secret app-secrets
#
# Two Helm releases: the operator (a public chart: its CRDs, the controller, its webhook), then our own small
# chart with the SecretStore and the two ExternalSecrets (objects of those CRDs, so after the first release).
# ==========================================================================================

# ---------- The operator's namespace ----------
resource "kubernetes_namespace_v1" "external_secrets" {
  metadata {
    name = local.external_secrets_namespace # "external-secrets": the Pod Identity association expects it (iam.tf)

    labels = {
      # baseline: no privileged pods, no host network or host paths. The chart's pods are meant to meet
      # restricted too: warn shows it at install if they do not (checked in the live phase, H).
      "pod-security.kubernetes.io/enforce" = "baseline"
      "pod-security.kubernetes.io/warn"    = "restricted"
    }
  }
}

# ---------- The operator ----------
resource "helm_release" "external_secrets" {
  name       = "external-secrets"
  repository = "https://charts.external-secrets.io"
  chart      = "external-secrets"
  version    = var.external_secrets_chart_version # pinned: an upgrade is a tfvars change, seen in the plan
  namespace  = kubernetes_namespace_v1.external_secrets.metadata[0].name

  # Wait until every pod is ready (the webhook too): the second release's objects are checked by that webhook.
  wait    = true
  timeout = 600 # seconds: a new Karpenter node may have to start first

  values = [yamlencode({
    # The CRDs (SecretStore, ExternalSecret...) come with the chart.
    installCRDs = true

    # The ServiceAccount the Pod Identity association names (iam.tf): the same name, or no AWS credentials.
    serviceAccount = {
      create = true
      name   = local.external_secrets_service_account
    }

    # On the Karpenter nodes (node-role=apps), like the platform's observability: the two system nodes are
    # full (at most 17 pods each, live test 2). Three pods: the controller, its webhook, its cert controller.
    nodeSelector   = { "node-role" = "apps" }
    webhook        = { nodeSelector = { "node-role" = "apps" } }
    certController = { nodeSelector = { "node-role" = "apps" } }
  })]

  # The association first: a pod gets its Pod Identity credentials when it starts (C5a), not later.
  depends_on = [module.external_secrets_role]
}

# ---------- Our chart: the SecretStore and the two ExternalSecrets ----------
# A local chart, not kubernetes_manifest: the CRDs exist only after the release above (the same reason as the
# platform's Karpenter nodes and Gateway). chartHash: an edited template is a change of the values (live test 2).
locals {
  app_secrets_chart_dir  = "${path.module}/charts/app-secrets"
  app_secrets_chart_hash = sha1(join("", [for f in fileset(local.app_secrets_chart_dir, "**") : filesha1("${local.app_secrets_chart_dir}/${f}")]))
}

resource "helm_release" "app_secrets" {
  name      = "app-secrets"
  chart     = local.app_secrets_chart_dir
  namespace = kubernetes_namespace_v1.app.metadata[0].name # helpdesk: the Secrets are made where the pods are

  values = [yamlencode({
    chartHash = local.app_secrets_chart_hash # unused by the templates: only to trigger an upgrade

    region        = var.region
    dbSecretArn   = aws_db_instance.this.master_user_secret[0].secret_arn # database.tf: RDS's own secret
    appSecretName = aws_secretsmanager_secret.app.name                    # secrets.tf: helpdesk/app
    # A rotated database password (RDS: every 7 days) reaches the Secret within an hour. The pods read their
    # environment only at start: phase E decides how they notice (a restart).
    refreshInterval = "1h"
  })]

  depends_on = [helm_release.external_secrets]
}

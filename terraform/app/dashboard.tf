# ==========================================================================================
# The app's Grafana dashboard (phase G): traffic, errors, latency and the migration Job, from the backend's JSON
# logs in Loki. The platform's observability collects them already (Alloy → Loki); this adds only the view.
#
# Grafana (kube-prometheus-stack) has a sidecar that watches ConfigMaps labelled grafana_dashboard=1 in its own
# namespace and loads them as dashboards: no click in the UI, nothing kept in Grafana (persistence is off).
# ==========================================================================================

resource "kubernetes_config_map_v1" "grafana_dashboard" {
  # Only with the platform's observability on (enable_observability in terraform/platform): without it there is
  # no monitoring namespace and no Grafana to show it.
  count = var.enable_grafana_dashboard ? 1 : 0

  metadata {
    name      = "${var.project_name}-backend-dashboard"
    namespace = "monitoring" # Grafana's namespace: where its sidecar looks
    labels = {
      grafana_dashboard = "1" # the sidecar's label: it loads every ConfigMap that has it
    }
  }

  data = {
    # The dashboard's JSON as it is in the repository: edited in Grafana, exported, saved here, applied again.
    "helpdesk-backend.json" = file("${path.module}/dashboards/helpdesk-backend.json")
  }
}

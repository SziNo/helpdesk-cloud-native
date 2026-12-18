# Project notes: helpdesk-cloud-native

The decisions of THIS project, with the alternatives, in the order they were made. The platform's decisions are in
[notes.md](notes.md) (from the template); this file has only what the application adds.

## Starting point

- **The application** comes from `helpdesk-project`, a rewrite of an earlier MERN app (same features, new stack),
  written for this platform from the start: `apps/backend/` and `apps/frontend/` are copied unchanged.
- **What it already brings:** a production image (multi-stage, non-root user 10001, gunicorn as PID 1), health
  checks answered before Django's host check (`/healthz`, `/readyz`), JSON logs, migrations as a separate command,
  every setting from environment variables (the `DB_*` values separately, like the RDS-managed secret has them), a
  static frontend for S3 + CloudFront with relative `/api` calls, and tests (pytest on a real PostgreSQL, Vitest).
- **Its own open points** (end of the README) are inputs here: "origin only through CloudFront" and "the real
  client IP in AWS" are solved by this repository; the auth points (httpOnly cookie, refresh tokens) stay with the
  application.

## Decisions

| Decision                | Chosen                                                                                                                                   | Rejected                                                                                                                                                                       |
| ----------------------- | ---------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Deployment model        | **push**: GitHub Actions builds, migrates and applies the manifests (`enable_gitops = false`)                                            | GitOps with Argo CD: the template supports it, the next project uses it; two projects, two models to compare (template guide ci-cd 04)                                         |
| Observability           | on (`enable_observability = true`): the app's JSON logs in Loki and Grafana                                                              | off: no place to look when something breaks after a deployment                                                                                                                 |
| Database                | **Amazon RDS for PostgreSQL 18**, single-AZ `db.t4g.micro`, private subnets, the password managed by RDS in Secrets Manager              | PostgreSQL in the cluster (StatefulSet + EBS): cheaper, but backups, upgrades and failover become our work; the app was written for RDS                                        |
| Secrets in the cluster  | **External Secrets Operator**: Secrets Manager → a Kubernetes Secret, with a Pod Identity role that may read only this project's secrets | Terraform writes the Kubernetes Secret: simpler, but the password would be in the Terraform state; the app reading Secrets Manager itself: a code change                       |
| Only through CloudFront | **a secret header** that CloudFront adds and the HTTPRoute matches (Gateway API header match); without it Envoy answers 404              | a CloudFront VPC origin with an internal NLB: stronger (nothing public), but a platform change; the CloudFront prefix list on the NLB's security group: also a platform change |
| Manifests               | **Kustomize** (built into `kubectl`); CI sets the image tag with `kustomize edit set image`                                              | a Helm chart: templates and values for one app with one environment are an extra layer with no gain                                                                            |
| Frontend hosting        | **S3 + CloudFront** with the default `*.cloudfront.net` domain (HTTPS without an own domain)                                             | an nginx container in the cluster: a pod, an image and a route for static files; an own domain: Route 53 + ACM, later if needed                                                |

## Phase A: foundations

- **The application:** `apps/backend/`, `apps/frontend/`, the local stack (`docker-compose.yml`, `gateway/`,
  `.env.example`) copied from `helpdesk-project` unchanged. The template's `apps/.gitkeep` is gone.
- **`.gitignore`:** the template's list plus the app's (`.venv/`, `.pytest_cache/`, `staticfiles/`,
  `*.tsbuildinfo`, logs, editor folders). The apps keep their own `.gitignore` files too: each folder stays
  self-contained.
- **README:** the project's own (what, architecture, decisions, roadmap) on top, the application's sections (run
  it locally, variables, endpoints, tests, versions) below; the platform's step-by-step guide is in the template's
  README, linked.

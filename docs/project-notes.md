# Project notes: helpdesk-cloud-native

Every step of THIS project from the first preparation on, with its decisions and their alternatives, in the order it
happened: what was done, why, what came out. The platform's decisions are in [notes.md](notes.md) (from the
template); this file has only what the project adds.

## Preparation

1. **The repository from the template** (2026-12-18):

   ```bash
   gh repo create SziNo/helpdesk-cloud-native --public --template SziNo/eks-platform-template \
     --description "A helpdesk app on the EKS platform template: containers, keyless CI, observability" --clone
   ```

   - A repository made from a template starts with ONE commit ("Initial commit"): the template's history is not
     copied, nor are its settings, secrets and variables.
   - **Public**, like the template: on GitHub Free the rulesets and the environment protections that
     `github-setup.sh` sets work only on public repositories, and it is a portfolio project.

2. **The repository settings:** `./scripts/github-setup.sh` (no AWS needed): secret scanning with push protection,
   Dependabot alerts, a read-only `GITHUB_TOKEN`, the ruleset `protect-main` (pull requests only, squash merge, the
   four required checks), the environment `production` (I approve every deployment, only from `main`). From here
   every change goes through a pull request.
   - The repository variables `AWS_REGION` and `PROJECT_NAME` were skipped: they are read from
     `terraform/infra/terraform.tfvars`, which does not exist yet. The script runs again after the tfvars (phase C).

3. **The source application:** `helpdesk-project`, exported with `git archive` (only the committed files: no
   `.env`, no `node_modules`, no `.venv`), after a check that no secret-like file is tracked.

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

| Decision                | Chosen                                                                                                                                                                                                       | Rejected                                                                                                                                                                       |
| ----------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Deployment model        | **push**: GitHub Actions builds, migrates and applies the manifests (`enable_gitops = false`)                                                                                                                | GitOps with Argo CD: the template supports it, the next project uses it; two projects, two models to compare (template guide ci-cd 04)                                         |
| Observability           | on (`enable_observability = true`): the app's JSON logs in Loki and Grafana                                                                                                                                  | off: no place to look when something breaks after a deployment                                                                                                                 |
| Database                | **Amazon RDS for PostgreSQL 18**, single-AZ `db.t4g.micro`, private subnets, the password managed by RDS in Secrets Manager                                                                                  | PostgreSQL in the cluster (StatefulSet + EBS): cheaper, but backups, upgrades and failover become our work; the app was written for RDS                                        |
| Secrets in the cluster  | **External Secrets Operator**: Secrets Manager → a Kubernetes Secret, with a Pod Identity role that may read only this project's secrets                                                                     | Terraform writes the Kubernetes Secret: simpler, but the password would be in the Terraform state; the app reading Secrets Manager itself: a code change                       |
| Only through CloudFront | **a secret header** that CloudFront adds and the HTTPRoute matches (Gateway API header match); without it Envoy answers 404                                                                                  | a CloudFront VPC origin with an internal NLB: stronger (nothing public), but a platform change; the CloudFront prefix list on the NLB's security group: also a platform change |
| Manifests               | **Kustomize** (built into `kubectl`); CI sets the image tag with `kustomize edit set image`                                                                                                                  | a Helm chart: templates and values for one app with one environment are an extra layer with no gain                                                                            |
| Frontend hosting        | **S3 + CloudFront** with the default `*.cloudfront.net` domain (HTTPS without an own domain): static files need no compute (no pod, no image, no scaling), and they are cached at the edge, near the visitor | an nginx container in the cluster: a pod, an image and a route for static files; an own domain: Route 53 + ACM, later if needed                                                |

## Phase A: foundations

- **The application:** `apps/backend/`, `apps/frontend/`, the local stack (`docker-compose.yml`, `gateway/`,
  `.env.example`) copied from `helpdesk-project` unchanged. The template's `apps/.gitkeep` is gone.
- **`.gitignore`:** the template's list plus the app's (`.venv/`, `.pytest_cache/`, `staticfiles/`,
  `*.tsbuildinfo`, logs, editor folders). The apps keep their own `.gitignore` files too: each folder stays
  self-contained.
- **README:** the project's own (what, architecture, decisions, roadmap) on top, the application's sections (run
  it locally, variables, endpoints, tests, versions) below; the platform's step-by-step guide is in the template's
  README, linked.
- **Pull request #1:** the four template checks green (`terraform-plan` skipped: the CI is not connected to AWS
  yet). The template's checks do not look at the application yet: that is phase A2.

## Phase A2: the application's CI

`.github/workflows/app-ci.yml`, on every pull request to `main`, two jobs, both **required** checks:

| Job            | Steps                                                                                                                  |
| -------------- | ---------------------------------------------------------------------------------------------------------------------- |
| `app-backend`  | `uv sync --frozen`, `ruff check`, `ruff format --check`, `pytest` on a PostgreSQL 18 service container, `docker build` |
| `app-frontend` | `npm ci`, type check, ESLint, Vitest, `npm run build`                                                                  |

| Decision          | Chosen                                                                                                                | Rejected                                                                                                                    |
| ----------------- | --------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------- |
| The test database | a `postgres:18.7-trixie` **service container** (the image of docker compose), a throw-away password                   | SQLite in CI: other SQL, other constraints; the tests would pass on something the app never runs on                         |
| The image in a PR | `docker build` without a push: a broken Dockerfile fails in the PR                                                    | build only on `main` (phase B): the error would show up after the merge                                                     |
| Runtimes          | `setup-uv` with the Dockerfile's uv version (it installs the Python of `.python-version`), `setup-node` from `.nvmrc` | the runner's preinstalled Node and Python: other versions than the app pins (`engine-strict=true` would even stop `npm ci`) |
| Caches            | off (`enable-cache: false`, `package-manager-cache: false`)                                                           | a shared dependency cache: faster, but a cache written by one PR could be read by another; a minute is cheap                |
| `paths:` filter   | none                                                                                                                  | run only when `apps/**` changes: a required check that never starts blocks a docs-only PR forever                           |
| Actions           | pinned to a commit SHA, version in a comment (like the template's)                                                    | tags (`@v7`): a moved tag runs other code                                                                                   |

- **The ruleset:** `scripts/github-setup.sh` now lists six required checks (the template's four + `app-backend`,
  `app-frontend`). It is run again **after** the merge: a required check that no workflow on `main` produces yet
  would block every PR, this one too.
- **Dependabot** watches the application too: `uv` (the backend's `uv.lock`), `npm` (the frontend), `docker` (the
  backend's base images), `docker-compose` (the local stack; PostgreSQL only within major 18, the major of RDS).
- **Checked before the push:** `actionlint` and `zizmor` (the same as the template's `workflow-lint` job): no findings.

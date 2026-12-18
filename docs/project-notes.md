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

## The plan: phases

**Offline first, then live in one go.** Phases B-G are code: checked by CI and local tools (`terraform validate`,
`kubectl kustomize`, `actionlint`), no AWS cost. Phase H builds everything on AWS and runs it end to end, like the
template's live tests: one session pays for the cluster once, and the problems show up together, in the order a
real deployment meets them. _Alternative:_ a live run after every phase: more sessions, the cluster paid many times,
and the parts never tested together until the end.

| Phase | What                                                                                                                                                                                                                                                                                                                                                                                  | Done when                                                                             |
| ----- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------- |
| A     | the application, the local stack, the repository settings, the app's CI                                                                                                                                                                                                                                                                                                               | 6 required checks green, 127 + 32 tests in CI                                         |
| B     | B1 the tfvars of bootstrap, infra, platform · B2 `cost-estimate.sh` · B3 `github-setup.sh` again (variables) · B4 the caller workflow `app-backend.yml` → `ecr-push.yml`                                                                                                                                                                                                              | the workflow passes `workflow-lint`; the estimate is known                            |
| C     | `terraform/app`: C1 the root (state key, providers, reads the platform's VPC, subnets, cluster) · C2 RDS · C3 the bucket + CloudFront + function + origin header · C4 the secrets (Secrets Manager, write-only: not in the state) · C5 the IAM roles (deploy, frontend upload, the ESO's Pod Identity) · C6 `apply-all.sh`, `teardown.sh`, `cost-estimate.sh`, the CI `validate` loop | `terraform validate` in CI; the teardown order written down                           |
| D     | D1 the External Secrets Operator (Helm, in `terraform/app`) · D2 the `SecretStore` and the `ExternalSecret`                                                                                                                                                                                                                                                                           | rendered and validated without a cluster                                              |
| E     | `k8s/apps/helpdesk/` with Kustomize: namespace label, ConfigMap, ServiceAccount, migration Job, Deployment (probes, requests, security context), Service, HTTPRoute (header match), PodDisruptionBudget, HPA                                                                                                                                                                          | `kubectl kustomize` + a schema check in CI (a new required check)                     |
| F     | `deploy.yml`: F1 backend (image tag = commit SHA, migration Job, rollout, wait) · F2 frontend (build, S3 upload in the right order, invalidation) · F3 the `production` approval                                                                                                                                                                                                      | `workflow-lint` green; the steps dry-run where possible                               |
| G     | a Grafana dashboard from the app's logs (LogQL: requests, status codes, latency, errors), as a ConfigMap                                                                                                                                                                                                                                                                              | the JSON loads in a local Grafana or is checked by its schema                         |
| H     | live: H1 platform + app root · H2 the image push · H3 deploy · H4 the app in the browser, the admin · H5 the bypass test, the logs, the dashboard · H6 teardown · H7 the bill                                                                                                                                                                                                         | everything works from the browser; nothing left after the teardown; the cost per hour |
| I     | the findings here, the README final, the project in the template's table                                                                                                                                                                                                                                                                                                              | merged                                                                                |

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

**Results (pull request #2):** `app-backend` 36 s (ruff clean, **127 passed** on PostgreSQL 18.7, the image built),
`app-frontend` 25 s (**10 test files, 32 tests** passed, the build). Then `./scripts/github-setup.sh` again: the
ruleset `protect-main` now requires the six checks (checked with `gh api .../rulesets/<id>`).

**Why the ruleset only after the merge:** a required check turns green only when a workflow produces it. Before the
merge `app-ci.yml` existed only on the PR's branch: any other pull request started from the old `main` (a
Dependabot one, say) would wait forever for `app-backend` and `app-frontend`. The rule: the workflow on `main`
first, then make its checks required.

## The README and the app's history

The root README is now the **project's**: what it is, the architecture, the decisions, the roadmap, how to run it
locally and on AWS, the CI/CD, the application's reference (variables, endpoints, tests, versions, open points).
The platform's step-by-step guide stays in the template's README (linked). The application's history (what changed
from the MERN version, and why) moved to [app-history.md](app-history.md).

## Dependabot's first round: four pull requests, four "not like this"

Right after `dependabot.yml` reached `main`, Dependabot opened four pull requests (#3-#6). None was merged:

| PR  | Update                                                        | CI    | Why not                                                                                                                             |
| --- | ------------------------------------------------------------- | ----- | ----------------------------------------------------------------------------------------------------------------------------------- |
| #6  | `python` 3.14.11 → 3.15.2, `uv` 0.13.15 → 0.14.0 (Dockerfile) | red   | the app requires Python 3.14 (`requires-python`, `.python-version`) and Django 5.2 supports up to 3.14; `uv` would differ from CI's |
| #5  | `typescript` 6.0.3 → 7.0.2                                    | red   | `typescript-eslint` supports `typescript <6.1` (written down in the frontend README)                                                |
| #4  | `django` 5.2.20 → 6.1.4                                       | green | green tests are not enough: 5.2 is the LTS line (supported until April 2028), 6.1 is not; moving off LTS is a decision, not a bump  |
| #3  | `nginx-unprivileged` 1.30.6 → 1.31.7 (compose)                | green | 1.31 is nginx's mainline (odd minor), 1.30 the stable line                                                                          |

- **The lesson:** Dependabot proposes the newest version; it knows nothing about LTS lines, peer dependencies,
  supported runtimes or a version pinned in two files. Two of the four would have broken the build, two would
  have changed a policy silently.
- **The fix is in `dependabot.yml`, not in closing pull requests one by one:** `ignore` rules for what is a planned
  upgrade: Django and TypeScript majors, Python minors, the nginx mainline. `uv` is ignored completely: it is
  pinned in the Dockerfile AND in `app-ci.yml`, and Dependabot would change only one of them, so both are updated
  by hand, together. Patch releases (bug and security fixes) still come every week.
- **The pull requests were closed** with a comment that points here. A closed Dependabot PR is not reopened for the
  same version.

## A guide before phase B: Helm, Kustomize and Terraform

Before the platform is set up for this project (phase B), a new guide went into the template and this repository:
[`docs/guides/infrastructure/12-helm-kustomize-terraform.md`](guides/infrastructure/12-helm-kustomize-terraform.md).

- **Why now:** phase B installs the platform with Terraform, which installs about ten Helm charts; phase E writes the
  app's manifests with Kustomize. The guide says what each tool is and where each belongs, before both are used.
- **What it settles for this project:** the platform's components (LB Controller, Karpenter, Envoy Gateway,
  observability) are Helm charts installed by Terraform `helm_release`, because their IAM roles and the cluster's
  values come from the same apply, in the right order, in both directions. The app's own manifests are Kustomize,
  applied by CI (phase F), because they change with every commit, and the image tag does not belong in the Terraform
  state.
- **Kustomize through Terraform?** Possible (community providers such as `kbst/kustomization`), but rare for the
  same life-cycle reason: an app deploy would need a plan and an apply with admin rights for every image tag.
- **A fix found while writing it:** the local chart `charts/platform-gateway` was the only local chart without
  `chartHash` (live test 2, notes "Problem 3"): an edit of its templates would have planned "no changes". It now has it,
  in `terraform/platform/gateway.tf`:

```hcl
locals {
  gateway_chart_dir  = "${path.module}/charts/platform-gateway"
  gateway_chart_hash = sha1(join("", [for f in fileset(local.gateway_chart_dir, "**") : filesha1("${local.gateway_chart_dir}/${f}")]))
}

resource "helm_release" "platform_gateway" {
  chart  = local.gateway_chart_dir
  values = [yamlencode({
    chartHash = local.gateway_chart_hash # unused by the templates: only to trigger an upgrade
    # ...
  })]
}
```

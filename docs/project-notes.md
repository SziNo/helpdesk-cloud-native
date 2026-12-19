# Project notes: helpdesk-cloud-native

Every step of THIS project from the first preparation on, with its decisions and their alternatives, in the order it
happened: what was done, why, what came out. The platform's decisions are in [notes.md](notes.md) (from the
template); this file has only what the project adds. The check questions of every step, with their answers:
[project-questions.md](project-questions.md).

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

| Phase | What                                                                                                                                                                                                                                                                                                                                                                                                                                                                           | Done when                                                                             |
| ----- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------- |
| A     | the application, the local stack, the repository settings, the app's CI                                                                                                                                                                                                                                                                                                                                                                                                        | 6 required checks green, 127 + 32 tests in CI                                         |
| B     | B1 the tfvars of bootstrap, infra, platform · B2 `cost-estimate.sh` · B3 `github-setup.sh` again (variables) · B4 the caller workflow `app-backend.yml` → `ecr-push.yml`                                                                                                                                                                                                                                                                                                       | the workflow passes `workflow-lint`; the estimate is known                            |
| C     | `terraform/app`: C1 the root (state key, providers, reads the platform's VPC, subnets, cluster) · C2 RDS · C3 the bucket + CloudFront + function (C3a), the API through a VPC origin to the internal Gateway (C3b; first planned: a secret origin header) · C4 the secrets (Secrets Manager, write-only: not in the state) · C5 the IAM roles (deploy, frontend upload, the ESO's Pod Identity) · C6 `apply-all.sh`, `teardown.sh`, `cost-estimate.sh`, the CI `validate` loop | `terraform validate` in CI; the teardown order written down                           |
| D     | D1 the External Secrets Operator (Helm, in `terraform/app`) · D2 the `SecretStore` and the `ExternalSecret`                                                                                                                                                                                                                                                                                                                                                                    | rendered and validated without a cluster                                              |
| E     | `k8s/apps/helpdesk/` with Kustomize: namespace label, ConfigMap, ServiceAccount, migration Job, Deployment (probes, requests, security context), Service, HTTPRoute (path match; the header match was dropped in C3b), PodDisruptionBudget, HPA                                                                                                                                                                                                                                | `kubectl kustomize` + a schema check in CI (a new required check)                     |
| F     | `deploy.yml`: F1 backend (image tag = commit SHA, migration Job, rollout, wait) · F2 frontend (build, S3 upload in the right order, invalidation) · F3 the `production` approval                                                                                                                                                                                                                                                                                               | `workflow-lint` green; the steps dry-run where possible                               |
| G     | a Grafana dashboard from the app's logs (LogQL: requests, status codes, latency, errors), as a ConfigMap                                                                                                                                                                                                                                                                                                                                                                       | the JSON loads in a local Grafana or is checked by its schema                         |
| H     | live: H1 platform + app root · H2 the image push · H3 deploy · H4 the app in the browser, the admin · H5 the bypass test, the logs, the dashboard · H6 teardown · H7 the bill                                                                                                                                                                                                                                                                                                  | everything works from the browser; nothing left after the teardown; the cost per hour |
| I     | the findings here, the README final, the project in the template's table                                                                                                                                                                                                                                                                                                                                                                                                       | merged                                                                                |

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
| Only through CloudFront | **a secret header** that CloudFront adds and the HTTPRoute matches (Gateway API header match); without it Envoy answers 404. **Changed in C3b:** a VPC origin to an internal NLB (see there)                 | a CloudFront VPC origin with an internal NLB: stronger (nothing public), but a platform change; the CloudFront prefix list on the NLB's security group: also a platform change |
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

### How it works

**The trigger and the rights.** Every pull request to `main`, no `paths:` filter, and no token rights unless a job
asks for them. A new push cancels the run of the old commit:

```yaml
on:
  pull_request:
    branches: [main]
permissions: {}
concurrency:
  group: app-ci-${{ github.event.pull_request.number }}
  cancel-in-progress: true
```

**A real PostgreSQL for the tests.** A `services:` container starts before the steps and lives only as long as the
job. The runner waits for its health check; the tests reach it on `localhost:5432`:

```yaml
services:
  postgres:
    image: postgres:18.7-trixie # the same image as docker compose, the major version of RDS
    env:
      POSTGRES_USER: helpdesk
      POSTGRES_PASSWORD: helpdesk # not a secret: a throw-away container nobody outside can reach
    ports:
      - 5432:5432
    options: >-
      --health-cmd "pg_isready -U helpdesk"
env:
  # config/db_guard.py accepts only localhost and a database name with "test": a typo cannot hit a real database
  TEST_DATABASE_URL: postgresql://helpdesk:helpdesk@localhost:5432/helpdesk_test
```

**The same versions as the app pins.** `setup-uv` gets the Dockerfile's uv version, and uv installs the Python of
`.python-version` by itself; `setup-node` reads `.nvmrc`. `--frozen` and `npm ci` install exactly the lock files
and fail if a lock file does not match the manifest:

```yaml
- uses: astral-sh/setup-uv@36300bab3f61b84e19f32b6bd26b7897f3c7e951 # v10.4.2
  with:
    version: "0.13.15" # the same as in apps/backend/Dockerfile: Dependabot ignores uv, both are updated by hand
    enable-cache: false
- run: uv sync --frozen
# ...
- uses: actions/setup-node@8fccf151e3ba8038c300f83b40c8fd1e94f9c5ce # v7.2.0
  with:
    node-version-file: apps/frontend/.nvmrc
    package-manager-cache: false
- run: npm ci
```

**The image in every PR, without a push.** No AWS access is needed to build it; a broken Dockerfile fails here:

```yaml
- name: docker build (production image, not pushed)
  run: docker build --platform linux/amd64 --tag helpdesk-backend:ci .
```

`--platform linux/amd64`: the cluster's nodes are x86 (`BOTTLEROCKET_x86_64`, Karpenter's `c`, `m`, `t` families).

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
- **Result (pull request #8):** the `ignore` rules merged with the six checks green. Dependabot reads
  `dependabot.yml` from `main`, so the rules work from its next weekly run.
- **Two `gh` messages that looked like errors, but were not:** `not a git repository` when the local Dependabot
  branches were deleted from outside the repository folder (`git rev-parse` in the repository showed nothing was
  wrong), and a closed PR still listed as open for a few seconds (`gh pr list` lags; `gh pr view 6` said `CLOSED`).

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

## Phase B: the platform's settings and the image pipeline

Phase B sets the template's platform up for this project, still without building anything in AWS.

### B1: the tfvars of bootstrap, infra and platform

The `terraform.tfvars` files are **git-ignored** (they hold the account's real values: IAM user, IP, account ID in
the bucket name). They are copied from the template's tested local files; only the project's values change:

| Root      | Value                        | Here                                                    | Why                                                                                                                   |
| --------- | ---------------------------- | ------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------- |
| all three | `project_name`               | `"helpdesk"`                                            | the prefix of every name and the `Project` tag: the cost reports and `teardown.sh` find the project's resources by it |
| all three | `owner`                      | `"szino"`                                               | the `Owner` tag: a short handle, never an e-mail address (the repository is public)                                   |
| infra     | `az_count`                   | `2`                                                     | the minimum of EKS and RDS (a DB subnet group needs two zones); 3 is for production                                   |
| infra     | `single_nat_gateway`         | `true`                                                  | one NAT instead of one per zone: about 0.05 USD/h less; if its zone fails, the private subnets lose the internet      |
| infra     | `ecr_repositories`           | `["backend"]`                                           | only the backend is an image; the frontend is static files in S3                                                      |
| infra     | `github_oidc_subject_prefix` | `repo:SziNo@<owner id>/helpdesk-cloud-native@<repo id>` | the CI roles trust only this repository; the immutable form (ids) survives a rename                                   |
| infra     | `state_bucket_name`          | `helpdesk-tfstate-<account id>-<region>`                | the bucket that bootstrap creates for this project: its own state, separate from the template's                       |
| platform  | `cluster_name`               | `"helpdesk-eks"`                                        | the infra output; `apply-all.sh` stops if the two differ                                                              |
| platform  | `enable_observability`       | `true`                                                  | phase G builds a dashboard from the app's logs                                                                        |
| platform  | `enable_gitops`              | `false`                                                 | this project deploys with push from GitHub Actions (Decisions); Argo CD is for the next project                       |
| platform  | `gateway.scheme`             | `"internal"` (from C3b)                                 | the NLB gets no public address: CloudFront reaches it through a VPC origin (phase C3b)                                |

- **Copied, not written from the examples:** the template's files were used in two live tests (Kubernetes version,
  chart versions, my IP, my IAM user). The examples have documentation values (`123456789012`, `203.0.113.10`).
- **The GitHub OIDC provider:** only one per AWS account. The template's environment is torn down, so this project
  creates it (`create_github_oidc_provider = true`). If the template ever runs at the same time, one of them sets `false`.
- **The OIDC subject** comes from GitHub, not from memory:
  `gh api repos/SziNo/helpdesk-cloud-native --jq '"repo:\(.owner.login)@\(.owner.id)/\(.name)@\(.id)"'`.
  `apply-all.sh` compares it with GitHub again before it builds anything.

### B2: what it costs

`./scripts/cost-estimate.sh --app-nodes 1` with these tfvars:

```text
EKS control plane                                     0.100 USD/h
system nodes: 2 x t3.medium + disks                   0.097 USD/h
Gateway: NLB + 2 public IPv4 (one per zone)           0.035 USD/h
NAT gateways: 1 (+ their public IPv4)                 0.053 USD/h
Karpenter: 1 spot node(s) for observability           0.037 USD/h
observability volumes: 20 GB gp3                      0.002 USD/h
your apps: 1 spot node(s) (--app-nodes)               0.037 USD/h
TOTAL while it runs                                   0.361 USD/h
```

Not in it yet: RDS, CloudFront, S3, Secrets Manager. Phase C adds an RDS line to the script; CloudFront, S3 and a
few secrets cost cents for a test session. The template with everything on and 3 NAT gateways: 0.472 USD/h.

### B3: the repository variables

`./scripts/github-setup.sh` again, now that `terraform/infra/terraform.tfvars` exists: it sets the repository
variables `AWS_REGION` and `PROJECT_NAME` (skipped in phase A) and leaves the rest as it was (the script is
idempotent). `CI_AWS_ENABLED` stays unset, so every AWS job is skipped until the live phase.

### B4: the backend image workflow

`.github/workflows/app-backend.yml` calls the template's reusable `ecr-push.yml` after every merge that changes
the backend:

```yaml
on:
  push:
    branches: [main] # the gha-ecr-push role trusts only ...:ref:refs/heads/main
    paths:
      - apps/backend/**
      - .github/workflows/app-backend.yml
      - .github/workflows/ecr-push.yml
permissions: {}
jobs:
  image:
    permissions:
      contents: read
      id-token: write # a called workflow gets at most the rights of its caller
    uses: ./.github/workflows/ecr-push.yml
    with:
      app: backend # apps/backend/Dockerfile -> ECR helpdesk/backend:<git sha>
    secrets:
      AWS_ROLE_ECR_PUSH_ARN: ${{ secrets.AWS_ROLE_ECR_PUSH_ARN }}
```

| Decision           | Chosen                                                        | Rejected                                                                                                                   |
| ------------------ | ------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------- |
| When               | push to `main`, only when the backend or the workflows change | every push: a docs-only merge would build the same image again                                                             |
| Secrets            | the one secret by name                                        | `secrets: inherit` (the template README's example): it passes every repository secret, the tfvars too                      |
| A `paths:` filter? | yes, here                                                     | in `app-ci.yml` it is wrong (a required check that never starts blocks the PR); this workflow is not a required check      |
| zizmor's `$/` hint | `./` kept, the finding ignored with the reason in a comment   | `$/...`: GitHub's newer self-repository form; `./` is what actionlint and the template's README use, and it means the same |

- **Off until the live phase:** `ecr-push.yml` runs only if `vars.CI_AWS_ENABLED == 'true'`. Until then the job is
  skipped (grey, not red).
- **Checked before the push:** `actionlint` clean; `zizmor` 1.33.1: no findings (one ignored on purpose, above).

## Phase C1: the app root's skeleton

`terraform/app/` is the project's own Terraform root: everything this application needs in AWS (database, bucket,
CloudFront, secrets, roles) goes here in phase C. C1 is only the frame: the providers, the state, the inputs, and
what it reads from the platform.

**How phase C is written:** by hand, file by file and block by block, each block explained first, then `terraform
fmt` and `terraform validate`. The template was put together the same way. The notes, the README and the small
script and CI changes still come ready-made.

| File                       | What                                                                                    |
| -------------------------- | --------------------------------------------------------------------------------------- |
| `versions.tf`              | Terraform and the AWS provider version, the S3 backend with its own key                 |
| `providers.tf`             | the AWS provider with the tags of every resource (`Component = "app"`)                  |
| `variables.tf`             | `project_name`, `owner`, `region`, `cluster_name`, with the same checks as the platform |
| `cluster.tf`               | the cluster looked up by name: VPC, private subnets, the nodes' security group          |
| `outputs.tf`               | the three values above: the first check after an apply                                  |
| `terraform.tfvars.example` | the four values (the real `terraform.tfvars` is git-ignored)                            |
| `backend*.example`         | copied from `terraform/platform/`: the same bucket, the local mode for plans            |

| Decision                               | Chosen                                                               | Rejected                                                                                                                                        |
| -------------------------------------- | -------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------- |
| A separate root                        | `terraform/app/`, state key `app/terraform.tfstate`                  | the resources in `terraform/platform/`: the template would change, and the app could not be destroyed and rebuilt alone                         |
| How it learns the VPC and the subnets  | `data "aws_eks_cluster"` by name (like the platform root)            | `terraform_remote_state` of infra: it needs read access to the whole infra state, and ties this root to the other root's output names           |
| Where the database may be reached from | the cluster security group: every node has it (system and Karpenter) | the VPC's CIDR: every address in the VPC, not only the nodes; security groups for pods: a per-pod group, more setup for one app                 |
| The CI check                           | `app` in the `validate` loop of `terraform-pr.yml` now               | in C6 with the scripts: until then a broken file in `terraform/app` would pass every check (`fmt -recursive` already covers it, `validate` not) |

### How it works

**The state:** the same bucket as the other roots, its own file. `backend.hcl` (the bucket) is written by
`apply-all.sh` (phase C6), so the code has no account ID:

```hcl
backend "s3" {
  key          = "app/terraform.tfstate"
  use_lockfile = true
  encrypt      = true
}
```

**What it reads from the platform:** one data source, three values. The cluster's `vpc_config` has the VPC, the
subnets the cluster was created in (infra creates it in the private ones only) and the security group EKS made:

```hcl
data "aws_eks_cluster" "this" {
  name = var.cluster_name
}

locals {
  vpc_id                    = data.aws_eks_cluster.this.vpc_config[0].vpc_id
  private_subnet_ids        = data.aws_eks_cluster.this.vpc_config[0].subnet_ids
  cluster_security_group_id = data.aws_eks_cluster.this.vpc_config[0].cluster_security_group_id
}
```

**Why the cluster security group reaches every pod:** with the VPC CNI a pod's traffic leaves through its node's
network interface, with the node's security groups. The system nodes get the cluster group from EKS; the Karpenter
nodes find it by the `karpenter.sh/discovery` tag (template, `modules/karpenter/node.tf`). So "from this group" in
the database's rule (C2) means "from any pod of the cluster", and nothing outside it.

**Offline:** `terraform init -backend=false` and `terraform validate` need no AWS access. `plan` needs the cluster,
so it runs in phase H.

## Phase C2: the database (RDS PostgreSQL)

The app's PostgreSQL in AWS: a managed RDS instance in the cluster's private subnets, reachable only from the pods.
Written by hand in `terraform/app/`, block by block.

| File                       | What was added                                                                                     |
| -------------------------- | -------------------------------------------------------------------------------------------------- |
| `variables.tf`             | `db_instance_class`, `db_engine_version` (major only, checked), `db_allocated_storage_gb` (20-100) |
| `database.tf`              | the DB subnet group, the security group and its one rule, the RDS instance                         |
| `outputs.tf`               | `db_host`, `db_port`, `db_master_secret_arn`: what phases D and E need                             |
| `terraform.tfvars.example` | `db.t4g.micro`, `"18"`, `20`                                                                       |
| `scripts/cost-estimate.sh` | a database line, if `terraform/app/terraform.tfvars` exists (ready-made)                           |

| Decision                | Chosen                                                                                         | Rejected                                                                                                                                                                                  |
| ----------------------- | ---------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| The password            | `manage_master_user_password = true`: RDS generates it and keeps it in Secrets Manager         | `random_password` + `password`: the password would be in the state in plain text; `password_wo` (write-only) + an ephemeral random: not in the state, but storing and rotating it is ours |
| Who the app connects as | the master user `helpdesk`, for now                                                            | a separate app role with fewer rights: it needs SQL run inside the VPC (a Job); an open point, after the app runs                                                                         |
| The version             | `"18"`, the major only, `auto_minor_version_upgrade = true`                                    | an exact minor (`18.x`): it must be bumped by hand, and RDS retires old minors anyway                                                                                                     |
| The size                | `db.t4g.micro` (Graviton, burstable), 20 GB gp3, one zone                                      | Multi-AZ: a standby in another zone, twice the price, for a lab that runs a few hours                                                                                                     |
| Who may connect         | port 5432 from the cluster security group only                                                 | the VPC's CIDR: every address in the VPC; a public database with an IP allow list: never for this                                                                                         |
| The rules               | `aws_vpc_security_group_ingress_rule`, a resource per rule; no egress rule                     | inline `ingress {}` blocks: the provider's older way, which cannot be mixed with separate rules                                                                                           |
| Deleting                | `skip_final_snapshot = true`, `deletion_protection = false`, `delete_automated_backups = true` | the production settings (a final snapshot, deletion protection): `teardown.sh` would stop at the database, and the snapshots would stay and cost money                                    |
| The parameter group     | the default one                                                                                | an own group: nothing to change yet (`rds.force_ssl` is already `1` by default from PostgreSQL 15)                                                                                        |

**Open points for later phases:**

- **The rotation:** RDS rotates the managed password every 7 days by default. A session runs a few hours, so it
  does not hit us now; phase D decides how a new password reaches the pods (External Secrets' refresh, a restart).
- **TLS:** `rds.force_ssl = 1` makes the database refuse plain connections. Django (libpq) uses `sslmode=prefer`
  by default: it encrypts, but does not check the server's certificate. Phase E sets `PGSSLMODE` (`require`, or
  `verify-full` with the RDS CA bundle) as an environment variable; the app's code does not change.
- **A separate app role** with only the rights it needs (above).

### How it works

**Where the database may live:** a subnet group with the cluster's private subnets. RDS wants two zones in it even
for a single-zone database (so Multi-AZ can be switched on later); `az_count = 2` (phase B) is enough for that:

```hcl
resource "aws_db_subnet_group" "this" {
  name       = "${var.project_name}-db"
  subnet_ids = local.private_subnet_ids # from cluster.tf (C1)
}
```

**Who may connect:** an empty security group, then one rule. Without an `egress` block Terraform also deletes the
"allow all out" rule AWS adds by default: the database only answers (security groups are stateful):

```hcl
resource "aws_vpc_security_group_ingress_rule" "db_from_nodes" {
  security_group_id            = aws_security_group.db.id
  referenced_security_group_id = local.cluster_security_group_id # every node, so every pod (C1)
  ip_protocol                  = "tcp"
  from_port                    = 5432
  to_port                      = 5432
}
```

**The password nobody types:** with `manage_master_user_password` RDS creates a Secrets Manager secret (named
`rds!db-...`, JSON with `username` and `password`). Terraform only gets its ARN, so the password is not in the
state:

```hcl
manage_master_user_password = true
# ...
output "db_master_secret_arn" {
  value = aws_db_instance.this.master_user_secret[0].secret_arn # External Secrets reads this (phase D)
}
```

**How the app will get the values** (phases D and E): `DB_HOST` and `DB_PORT` from the outputs into a ConfigMap,
`DB_USER` and `DB_PASSWORD` from the secret through External Secrets, `DB_NAME` is `helpdesk`. The app's
`settings.py` reads exactly these five variables, the same as in `docker compose`.

### The cost

`./scripts/cost-estimate.sh --app-nodes 1`, with `terraform/app/terraform.tfvars`:

```text
database: RDS db.t4g.micro, 20 GB gp3, its secret     0.022 USD/h
TOTAL while it runs                                   0.383 USD/h
```

The database prices are AWS list prices (eu-west-1: 0.018 USD/h for the instance, 0.127 USD per GB-month of
gp3, 0.40 USD per secret-month); the other lines are measured from a bill. Phase H checks them against the bill.

## The check questions in their own file

Every step ends with a check question. From now on they are kept, with their answers, in
[project-questions.md](project-questions.md): one section per phase, the same format as the template's
`check-questions.md`. Where a first answer was wrong or half right, a **"The trap"** line says what it missed.
The questions asked before this (phases A to C2) were collected into it at once. Every later pull request adds its
own questions there, like it adds its notes here.

## Phase C3a: the frontend (S3 + CloudFront)

The built React app is only static files: a private S3 bucket keeps them, CloudFront serves them over HTTPS from its
edge locations. Phase C3b adds the second route, `/api/*` to the backend through the NLB.

| File                       | What                                                                                                  |
| -------------------------- | ----------------------------------------------------------------------------------------------------- |
| `frontend.tf`              | the bucket and its locks, the OAC and the bucket policy, the CloudFront Function, the distribution    |
| `functions/spa-routing.js` | the function's code: a path without a file extension gets `/index.html`                               |
| `outputs.tf`               | `frontend_url`, `frontend_bucket_name`, `cloudfront_distribution_id`: what the deploy needs (phase F) |

| Decision             | Chosen                                                                                     | Rejected                                                                                                                                     |
| -------------------- | ------------------------------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------- |
| Who reads the bucket | only our distribution: OAC (signed requests) + a bucket policy with `AWS:SourceArn`        | S3 static website hosting: the bucket must be public, HTTP only; OAI: the older way, AWS recommends OAC                                      |
| The address          | CloudFront's own `https://<id>.cloudfront.net`, its default certificate                    | an own domain: Route 53 zone (0.50 USD/month) and an ACM certificate in us-east-1; nothing to show that this does not                        |
| The SPA routes       | a CloudFront Function on viewer request: no extension → `/index.html`                      | custom error responses (403/404 → `/index.html` with 200): they would also turn real errors of the API (phase C3b) into the app's page       |
| Caching              | the managed `CachingOptimized` policy                                                      | an own cache policy: nothing to tune yet. `index.html` must not be cached for long: the deploy uploads it with `Cache-Control: no-cache` (F) |
| Security headers     | the managed `SecurityHeadersPolicy` (HSTS, `X-Content-Type-Options`, `X-Frame-Options`...) | none: the browser would get no protection headers from a static bucket                                                                       |
| Edge locations       | `PriceClass_100`: Europe and North America                                                 | all of them: more expensive per request, and nobody uses the app from elsewhere                                                              |
| Encryption           | SSE-S3 (`AES256`)                                                                          | SSE-KMS: the KMS key policy would also have to let CloudFront decrypt, for no gain on public files                                           |
| Versioning           | off                                                                                        | on: the files are a build output, the source is git; CI uploads them again                                                                   |
| `force_destroy`      | `true`                                                                                     | `false`: `teardown.sh` would stop at a bucket that still has files                                                                           |

**The cost:** the CloudFront free tier is permanent (1 TB out, 10 million requests and 2 million function runs a
month), S3 is a few cents for a few MB. `cost-estimate.sh` has no line for them.

**A slow destroy:** CloudFront first disables the distribution and waits until every edge location has dropped it;
the destroy of this root takes several minutes because of it (phase C6 accounts for it in `teardown.sh`).

### How it works

**A request:** the browser asks `https://<id>.cloudfront.net/tickets/42`; the function rewrites it to
`/index.html`; the edge location answers from its cache, or asks S3 with a signed request; S3 checks the signature
and the bucket policy, and gives the file:

```text
browser ──HTTPS──► CloudFront edge ──viewer request──► spa-routing.js (/tickets/42 → /index.html)
                         │ cache miss
                         ▼ signed with SigV4 (OAC)
                   S3 bucket (private) ── bucket policy: only cloudfront.amazonaws.com, only this distribution
```

**The distribution, block by block** (every line has its comment in `frontend.tf`):

| Block / setting                     | What it does                                                                                |
| ----------------------------------- | ------------------------------------------------------------------------------------------- |
| `default_root_object`               | `/` with no path returns `index.html`                                                       |
| `price_class`, `http_version`, IPv6 | where it is served from (Europe, North America), with which protocols                       |
| `origin`                            | where the files come from: the bucket, with the OAC that signs the requests                 |
| `default_cache_behavior`            | what happens with every request: HTTPS redirect, GET/HEAD only, compression, cache, headers |
| `cache_policy_id`                   | how long the edge keeps a file, and the cache key (the path)                                |
| `response_headers_policy_id`        | security headers on every answer                                                            |
| `function_association`              | the SPA function, before the cache: `/tickets/42` → `/index.html`                           |
| `restrictions`                      | a required block: no country blocked                                                        |
| `viewer_certificate`                | CloudFront's own `*.cloudfront.net` certificate                                             |

An **origin** is a place the files or answers come from; a **behavior** is a rule for a path pattern that says which
origin to ask and how to cache. C3b adds a second pair: the NLB as an origin, and `/api/*` as a behavior.

**The function** (`functions/spa-routing.js`): React Router's paths are not files in the bucket. Without it a page
refresh on `/tickets/42` would ask S3 for a key that does not exist, and S3 answers `403 AccessDenied` (CloudFront
may not list the bucket, so S3 does not even say "not found"):

```js
function handler(event) {
  var request = event.request;
  var lastPart = request.uri.split("/").pop();

  if (lastPart.indexOf(".") === -1) {
    request.uri = "/index.html";
  }

  return request;
}
```

Tested before the commit: `/`, `/tickets/42`, `/login` → `/index.html`; `/assets/index-3f2c1ab.js`,
`/favicon.ico` unchanged.

**Only this distribution:** the condition stops the "confused deputy": without it any CloudFront distribution, of
any AWS account, that signs with OAC could read our bucket:

```hcl
principals {
  type        = "Service"
  identifiers = ["cloudfront.amazonaws.com"]
}
condition {
  test     = "StringEquals"
  variable = "AWS:SourceArn"
  values   = [aws_cloudfront_distribution.frontend.arn]
}
```

## Phase C3b: the API through a VPC origin

The second route: `/api/*` (the API, the Django admin and its static files, all under `/api/`) goes from CloudFront
to the platform's Gateway, the rest stays on S3.

### A decision changed: a VPC origin instead of the secret header

The plan (Decisions, phase A) was a **public** NLB, with a secret header that CloudFront adds and the HTTPRoute
checks. The VPC origin was rejected then as "a platform change". That was wrong: whether the Gateway's NLB is public
is a tfvars value of the template's platform root (`gateway.scheme`), no code changes. With that, the VPC origin is
better on every point that matters:

| Question                                 | Public NLB + secret header                                                                                       | Internal NLB + VPC origin (chosen)                                         |
| ---------------------------------------- | ---------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------- |
| Can anybody skip CloudFront?             | they reach the NLB; without the header Envoy answers 404                                                         | no: the NLB has no public address at all                                   |
| CloudFront → NLB                         | plain HTTP over the internet: logins and tokens readable on the way (no own domain, so no certificate for HTTPS) | inside the VPC, over AWS's own network                                     |
| A secret to keep                         | yes: in CloudFront's config, in the Terraform state, in the HTTPRoute, rotated by hand                           | none                                                                       |
| The real client IP (README, open points) | the edge addresses are public: an extra trusted range needed                                                     | CloudFront connects from private VPC addresses, already trusted by the app |
| The price                                | nothing extra                                                                                                    | nothing extra (VPC origins have no fee)                                    |
| The cost in time                         | nothing                                                                                                          | creating and deleting the VPC origin takes 10-15 minutes each              |

Two follow-ups, both written down for later phases:

- **The local platform tfvars:** `gateway.scheme = "internal"` (B1 table below; the tfvars are not in git).
- **The template's `smoke-test.sh`** curls the NLB from the laptop: an internal NLB cannot be reached from there.
  Phase C6 makes that test run from a pod inside the cluster when the scheme is `internal`.

### What was added

| File          | What                                                                                                                  |
| ------------- | --------------------------------------------------------------------------------------------------------------------- |
| `api.tf`      | the NLB looked up by the LB Controller's tags, the VPC origin, the managed `CachingDisabled` and `AllViewer` policies |
| `frontend.tf` | the distribution: a second `origin` (the NLB through the VPC origin) and an `ordered_cache_behavior` for `/api/*`     |
| `outputs.tf`  | only a newline at the end (left over from C3a)                                                                        |

| Decision                         | Chosen                                                                | Rejected                                                                                                                                                                |
| -------------------------------- | --------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| How Terraform finds the NLB      | `data "aws_lb"` by the LB Controller's tags (cluster, `LoadBalancer`) | the NLB's name in the tfvars: generated by the controller, changes with every new Gateway; a `kubernetes` provider read of the Service: one more provider for one value |
| The viewer protocol for `/api/*` | `https-only`                                                          | `redirect-to-https`: a 301 for a POST makes the browser send it again as a GET, without its body                                                                        |
| Caching the API                  | `Managed-CachingDisabled`                                             | any cache: the answers belong to one logged-in user                                                                                                                     |
| What reaches the backend         | `Managed-AllViewer`: every header (Host too), cookie, query string    | `AllViewerExceptHostHeader`: Django would see the NLB's name as the host, ALLOWED_HOSTS and CSRF would need that name                                                   |

### How it works

**A request to the API:**

```text
browser ──HTTPS──► CloudFront edge ── /api/* matches the ordered behavior (checked before the default)
                         │ no cache, the whole request passed on (Host: <id>.cloudfront.net)
                         ▼ AWS's network
                   VPC origin: CloudFront's network interfaces in our VPC
                         │ HTTP :80
                         ▼
                   internal NLB (private subnets) ──► Envoy Gateway ──► backend pods
```

**Finding the NLB:** the LB Controller made it, so its name is not ours. Every load balancer the controller makes gets
the same tags, so Terraform asks for the one with these:

```hcl
data "aws_lb" "gateway" {
  tags = {
    "elbv2.k8s.aws/cluster"    = var.cluster_name
    "service.k8s.aws/resource" = "LoadBalancer"
  }
}
```

Envoy's is the only `LoadBalancer` Service of the cluster. If a second one appears, the data source stops with
"multiple load balancers" instead of picking a random one: it fails loudly, not silently.

**The VPC origin and the behavior:**

```hcl
resource "aws_cloudfront_vpc_origin" "gateway" {
  vpc_origin_endpoint_config {
    name                   = "${var.project_name}-gateway"
    arn                    = data.aws_lb.gateway.arn
    http_port              = 80
    https_port             = 443
    origin_protocol_policy = "http-only"
    # ...
  }
}

# in the distribution:
ordered_cache_behavior {
  path_pattern             = "/api/*"
  target_origin_id         = "gateway-nlb"
  viewer_protocol_policy   = "https-only"
  cache_policy_id          = data.aws_cloudfront_cache_policy.caching_disabled.id
  origin_request_policy_id = data.aws_cloudfront_origin_request_policy.all_viewer.id
  # ...
}
```

**For phase E (the manifests):** `DJANGO_ALLOWED_HOSTS` and `DJANGO_CSRF_TRUSTED_ORIGINS` get the CloudFront
domain (the `frontend_url` output); the HTTPRoute matches the path `/api` only, no header.

**To check in phase H:** the NLB's security group (made by the LB Controller) lets in the VPC's addresses, where the
VPC origin's network interfaces are; and a request to the NLB from outside the VPC gets no answer at all.

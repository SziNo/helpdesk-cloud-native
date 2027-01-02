# Project notes: helpdesk-cloud-native

Every step of THIS project from the first preparation on, with its decisions and their alternatives, in the order it
happened: what was done, why, what came out. The platform's decisions are in the template's [notes.md](https://github.com/SziNo/eks-platform-template/blob/main/docs/notes.md)
(not copied here); this file has only what the project adds. The check questions of every step, with their answers:
[project-questions.md](project-questions.md). Every phase ends with **"The code, with its comments"**: the files it added, whole, with
the comment on every line, so the reasons and the code can be read in one place.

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

| Phase | What                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    | Done when                                                                             |
| ----- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------- |
| A     | the application, the local stack, the repository settings, the app's CI                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 | 6 required checks green, 127 + 32 tests in CI                                         |
| B     | B1 the tfvars of bootstrap, infra, platform · B2 `cost-estimate.sh` · B3 `github-setup.sh` again (variables) · B4 the caller workflow `app-backend.yml` → `ecr-push.yml`                                                                                                                                                                                                                                                                                                                                                                                                                | the workflow passes `workflow-lint`; the estimate is known                            |
| C     | `terraform/app`: C1 the root (state key, providers, reads the platform's VPC, subnets, cluster) · C2 RDS · C3 the bucket + CloudFront + function (C3a), the API through a VPC origin to the internal Gateway (C3b; first planned: a secret origin header) · C4 the secrets (Secrets Manager, write-only: not in the state) · C5 the IAM roles: C5a the frontend upload and the ESO's Pod Identity, C5b the backend deploy through CodeBuild in the VPC · C6 `apply-all.sh`, `teardown.sh`, `smoke-test.sh` (`cost-estimate.sh` and the CI `validate` loop came earlier, with C2 and C1) | `terraform validate` in CI; the teardown order written down                           |
| D     | D1 the External Secrets Operator (Helm, in `terraform/app`) · D2 the `SecretStore` and the `ExternalSecret`                                                                                                                                                                                                                                                                                                                                                                                                                                                                             | rendered and validated without a cluster                                              |
| E     | `k8s/apps/helpdesk/` with Kustomize: namespace label, ConfigMap, ServiceAccount, migration Job, Deployment (probes, requests, security context), Service, HTTPRoute (path match; the header match was dropped in C3b), PodDisruptionBudget (the HPA of the plan was not built: a fixed two pods, phase H)                                                                                                                                                                                                                                                                               | `kubectl kustomize` + a schema check in CI (a new required check)                     |
| F     | `deploy.yml`: F1 backend (image tag = commit SHA, migration Job, rollout, wait) · F2 frontend (build, S3 upload in the right order, invalidation) · F3 the `production` approval                                                                                                                                                                                                                                                                                                                                                                                                        | `workflow-lint` green; the steps dry-run where possible                               |
| G     | a Grafana dashboard from the app's logs (LogQL: requests, status codes, latency, errors), as a ConfigMap                                                                                                                                                                                                                                                                                                                                                                                                                                                                                | the JSON loads in a local Grafana or is checked by its schema                         |
| H     | live: H1 platform + app root · H2 the image push · H3 deploy · H4 the app in the browser, the admin · H5 the bypass test, the logs, the dashboard · H6 teardown · H7 the bill                                                                                                                                                                                                                                                                                                                                                                                                           | everything works from the browser; nothing left after the teardown; the cost per hour |
| I     | the findings here, the README final, the project in the template's table                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                | merged                                                                                |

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
| Deployment model        | **push**: GitHub Actions builds, migrates and applies the manifests (`enable_gitops = false`). **Refined in C5:** the apply runs in a CodeBuild build inside the VPC (see C5a)                               | GitOps with Argo CD: the template supports it, the next project uses it; two projects, two models to compare (template guide ci-cd 04)                                         |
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

### The code, with its comments

The whole workflow as it is in the repository: every step with its comment.

`.github/workflows/app-ci.yml`

```yaml
# Checks of the application on every pull request to main. No AWS access, no secrets.
#   app-backend:  ruff (lint + format), the pytest suite on a real PostgreSQL 18, the production image builds
#   app-frontend: type check, ESLint, the Vitest suite, the production build
# Both are REQUIRED checks of the ruleset (scripts/github-setup.sh, REQUIRED_CHECKS).
name: app-ci

on:
  pull_request:
    branches: [main]
    # No `paths:` filter on purpose: a required check that never starts (e.g. on a docs-only PR) would block the
    # PR forever. Both jobs take one to two minutes.

# No token rights by default; every job asks only for what it needs
permissions: {}

# A new push to the same PR cancels the old, now useless run
concurrency:
  group: app-ci-${{ github.event.pull_request.number }}
  cancel-in-progress: true

jobs:
  # ---------- Backend: the same commands as in apps/backend/README.md, "Tests" ----------
  app-backend:
    name: app-backend
    runs-on: ubuntu-24.04
    timeout-minutes: 15
    permissions:
      contents: read
    # A throw-away PostgreSQL, the same image as docker compose (the major version of RDS: 18).
    # The password is not a secret: the container lives only as long as this job, and nothing outside can reach it.
    services:
      postgres:
        image: postgres:18.7-trixie
        env:
          POSTGRES_USER: helpdesk
          POSTGRES_PASSWORD: helpdesk
        ports:
          - 5432:5432
        options: >-
          --health-cmd "pg_isready -U helpdesk"
          --health-interval 3s
          --health-timeout 3s
          --health-retries 20
    defaults:
      run:
        working-directory: apps/backend
    env:
      # The test settings accept only this kind of URL: localhost and a name with "test" (config/db_guard.py).
      # pytest-django creates the database and drops it at the end.
      TEST_DATABASE_URL: postgresql://helpdesk:helpdesk@localhost:5432/helpdesk_test
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          persist-credentials: false

      # uv: the same version as in the Dockerfile; it installs the Python of .python-version by itself
      - uses: astral-sh/setup-uv@36300bab3f61b84e19f32b6bd26b7897f3c7e951 # v10.4.2
        with:
          version: "0.13.15"
          enable-cache: false # no shared cache between pull requests: every run starts clean

      - name: Dependencies (exactly the lock file)
        run: uv sync --frozen

      - name: ruff check
        run: uv run ruff check .

      - name: ruff format --check
        run: uv run ruff format --check .

      - name: pytest (real PostgreSQL)
        run: uv run pytest

      # The image the cluster will run: a broken Dockerfile fails here, not in the deployment
      - name: docker build (production image, not pushed)
        run: docker build --platform linux/amd64 --tag helpdesk-backend:ci .

  # ---------- Frontend: the same commands as in apps/frontend/README.md, "Tests" ----------
  app-frontend:
    name: app-frontend
    runs-on: ubuntu-24.04
    timeout-minutes: 15
    permissions:
      contents: read
    defaults:
      run:
        working-directory: apps/frontend
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          persist-credentials: false

      # The Node version of .nvmrc (.npmrc has engine-strict=true: another major would stop npm ci)
      - uses: actions/setup-node@8fccf151e3ba8038c300f83b40c8fd1e94f9c5ce # v7.2.0
        with:
          node-version-file: apps/frontend/.nvmrc
          package-manager-cache: false # no shared cache between pull requests

      - name: npm ci (exactly the lock file)
        run: npm ci

      - name: Type check
        run: npm run typecheck

      - name: ESLint
        run: npm run lint

      - name: Vitest
        run: npm test

      # The files that will go to S3
      - name: Production build
        run: npm run build
```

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

### The code, with its comments

The whole configuration, with the `ignore` rules and their reasons.

`.github/dependabot.yml`

```yaml
# Dependabot: opens pull requests when a dependency has a newer version.
# Docs: https://docs.github.com/en/code-security/dependabot/working-with-dependabot/dependabot-options-reference
#
# NOT covered here: Helm chart versions (LB controller, Karpenter, Envoy Gateway). They are in the
# git-ignored terraform.tfvars, so check them by hand: helm search repo / helm show chart.
version: 2

updates:
  # GitHub Actions: the workflows pin every action to a full commit SHA with the version in a comment,
  # e.g. actions/checkout@<sha> # v5.0.0. Dependabot updates the SHA and the comment together.
  - package-ecosystem: github-actions
    directory: / # means .github/workflows/
    schedule:
      interval: weekly
      day: monday
      time: "06:00"
      timezone: Europe/Budapest
    cooldown:
      default-days: 7 # wait a week after a release (a hijacked release is usually pulled by then)
    groups:
      github-actions: # all action updates in ONE pull request
        patterns: ["*"]
    commit-message:
      prefix: ci

  # Terraform providers: updates the .terraform.lock.hcl of each ROOT.
  # Modules are not listed: they only set a minimum (>= 6.0), the roots pin the version.
  - package-ecosystem: terraform
    directories:
      - /terraform/bootstrap
      - /terraform/infra
      - /terraform/platform
      - /terraform/account
    schedule:
      interval: weekly
      day: monday
      time: "06:00"
      timezone: Europe/Budapest
    cooldown:
      default-days: 7
    groups:
      terraform-providers: # aws, helm, kubernetes in ONE pull request
        patterns: ["*"]
    commit-message:
      prefix: terraform

  # ---------- The application ----------
  # Python packages of the backend: uv.lock (uv's own lock format)
  - package-ecosystem: uv
    directory: /apps/backend
    schedule:
      interval: weekly
      day: monday
      time: "06:00"
      timezone: Europe/Budapest
    cooldown:
      default-days: 7
    ignore:
      # Django stays on the LTS line (5.2, supported until April 2028): a new major is a planned upgrade (the next
      # LTS), not a weekly bump. Bug and security fixes of 5.2.x still come.
      - dependency-name: django
        update-types: ["version-update:semver-major"]
    groups:
      backend-python: # Django, DRF, gunicorn, the dev tools: ONE pull request
        patterns: ["*"]
    commit-message:
      prefix: backend

  # npm packages of the frontend: package-lock.json
  - package-ecosystem: npm
    directory: /apps/frontend
    schedule:
      interval: weekly
      day: monday
      time: "06:00"
      timezone: Europe/Budapest
    cooldown:
      default-days: 7
    ignore:
      # typescript-eslint supports typescript <6.1 (its peer dependency): TypeScript 7 waits for it (frontend README)
      - dependency-name: typescript
        update-types: ["version-update:semver-major"]
    groups:
      frontend-npm:
        patterns: ["*"]
    commit-message:
      prefix: frontend

  # Base images: the backend Dockerfile (python, uv) and the local stack (postgres, nginx).
  # postgres: only the minor and patch version; the major must stay the one of RDS (18).
  - package-ecosystem: docker
    directory: /apps/backend
    schedule:
      interval: weekly
      day: monday
      time: "06:00"
      timezone: Europe/Budapest
    cooldown:
      default-days: 7
    ignore:
      # Python: only patch releases. A new minor (3.14 -> 3.15) also changes requires-python, .python-version and
      # needs Django's support: a planned upgrade.
      - dependency-name: python
        update-types: ["version-update:semver-minor", "version-update:semver-major"]
      # uv is pinned in TWO places: this Dockerfile and app-ci.yml (setup-uv). Dependabot would bump only one:
      # update both by hand, together.
      - dependency-name: "*astral-sh/uv" # with or without the ghcr.io registry in the name
    groups:
      backend-images:
        patterns: ["*"]
    commit-message:
      prefix: backend
  - package-ecosystem: docker-compose
    directory: /
    schedule:
      interval: weekly
      day: monday
      time: "06:00"
      timezone: Europe/Budapest
    cooldown:
      default-days: 7
    ignore:
      - dependency-name: postgres
        update-types: ["version-update:semver-major"] # the major follows RDS, changed by hand together with it
      # nginx: the stable line (even minor, 1.30); an odd minor (1.31) is the mainline
      - dependency-name: nginxinc/nginx-unprivileged
        update-types: ["version-update:semver-minor", "version-update:semver-major"]
    groups:
      local-stack:
        patterns: ["*"]
    commit-message:
      prefix: local
```

## A guide before phase B: Helm, Kustomize and Terraform

Before the platform is set up for this project (phase B), a new guide went into the template and this repository:
[`docs/guides/infrastructure/12-helm-kustomize-terraform.md`](https://github.com/SziNo/eks-platform-template/blob/main/docs/guides/infrastructure/12-helm-kustomize-terraform.md)
(in the template; this repository carried a copy until phase H).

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
- **The GitHub OIDC provider:** only one per AWS account. The plan was `create_github_oidc_provider = true`, since
  the template's environment was torn down. **Corrected in phase H:** the provider was still in the account (the
  template's teardown leaves it; an IAM OIDC provider costs nothing), so the tfvars have `false`. Always check first:
  `aws iam list-open-id-connect-providers` (the README's step 3 says the same).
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

### The code, with its comments

The caller workflow of B4, whole.

`.github/workflows/app-backend.yml`

```yaml
# The backend's image: after every merge that changes apps/backend/, build it and push it to ECR as
# helpdesk/backend:<git sha>, with the template's reusable workflow (ecr-push.yml).
# Only from main: the gha-ecr-push role trusts only sub = repo:<owner>/<repo>:ref:refs/heads/main.
# Skipped (not failed) while vars.CI_AWS_ENABLED is not 'true', i.e. while nothing runs in AWS.
# The frontend has no image: it is built and uploaded to S3 by the deploy workflow (phase F).
name: app-backend-image

on:
  push:
    branches: [main]
    paths:
      - apps/backend/**
      - .github/workflows/app-backend.yml
      - .github/workflows/ecr-push.yml

permissions: {}

jobs:
  image:
    permissions:
      contents: read
      id-token: write # passed on to ecr-push.yml: the OIDC token for AWS
    # zizmor (self-repository, low) suggests GitHub's newer `$/` form; `./` is the form actionlint and the
    # template's README know, and it means the same: this repository, at the same commit.
    uses: ./.github/workflows/ecr-push.yml # zizmor: ignore[self-repository]
    with:
      app: backend # the folder under apps/ and the ECR repository helpdesk/backend
    secrets:
      # Only the one secret it needs (not `secrets: inherit`, which would pass every repository secret).
      # A repository secret, like the others of the template (terraform-pr.yml explains why).
      AWS_ROLE_ECR_PUSH_ARN: ${{ secrets.AWS_ROLE_ECR_PUSH_ARN }} # zizmor: ignore[secrets-outside-env]
```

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

### The code, with its comments

Every file of C1 as it was written (the database and the frontend parts of these files are in C2 and C3).

`terraform/app/versions.tf`

```hcl
terraform {
  required_version = "~> 1.16"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0" # the same major version as the other roots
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
```

`terraform/app/providers.tf`

```hcl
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
```

`terraform/app/variables.tf (C1 part)`

```hcl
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
```

`terraform/app/cluster.tf`

```hcl
# ==========================================================================================
# What this root reads from the platform: looked up in AWS by the cluster's NAME, not from the
# infra root's state (terraform_remote_state). The state would give every infra output, and
# reading it needs access to the whole state file; a data source needs only eks:DescribeCluster.
# The cluster must exist: until then this root can be validated, not planned (like terraform/platform/).
# ==========================================================================================
data "aws_eks_cluster" "this" {
  name = var.cluster_name
}

locals {
  vpc_id = data.aws_eks_cluster.this.vpc_config[0].vpc_id

  # The cluster was created in the PRIVATE subnets only (infra: modules/eks, subnet_ids):
  # the database goes there too, out of reach from the internet.
  private_subnet_ids = data.aws_eks_cluster.this.vpc_config[0].subnet_ids

  # Every node has this security group: the system nodes (EKS adds it) and the Karpenter nodes
  # (found by the karpenter.sh/discovery tag). Pods use their node's security group, so the
  # database will allow port 5432 from this group only (phase C2).
  cluster_security_group_id = data.aws_eks_cluster.this.vpc_config[0].cluster_security_group_id
}
```

`terraform/app/outputs.tf (C1 part)`

```hcl
# What the root found: the first check after an apply (terraform -chdir=terraform/app output).
output "vpc_id" {
  description = "The platform's VPC (read from the cluster)."
  value       = local.vpc_id
}

output "private_subnet_ids" {
  description = "The private subnets of the cluster: the database goes here."
  value       = local.private_subnet_ids
}

output "cluster_security_group_id" {
  description = "The security group of every node: the only source allowed to the database."
  value       = local.cluster_security_group_id
}
```

`terraform/app/terraform.tfvars.example (C1 part)`

```hcl
# Copy to terraform.tfvars (git-ignored) and set your own values:
#   cp terraform.tfvars.example terraform.tfvars
# project_name, owner and region: the same as in terraform/infra/ and terraform/platform/
project_name = "my-project"
owner        = "my-name"
region       = "eu-west-1"
# terraform/infra/: terraform output -raw cluster_name (the same as in terraform/platform/)
cluster_name = "my-project-eks"
```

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

### The code, with its comments

What C2 added, whole.

`terraform/app/variables.tf (C2 part)`

```hcl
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
```

`terraform/app/database.tf`

```hcl
# ==========================================================================================
# The database: RDS PostgreSQL in the private subnets, reachable only from the cluster's pods.
# ==========================================================================================

# The subnets RDS may put the database in: the cluster's private subnets. RDS wants at least two
# zones even for a single-zone database, so that Multi-AZ can be switched on later.
resource "aws_db_subnet_group" "this" {
  name       = "${var.project_name}-db"
  subnet_ids = local.private_subnet_ids
}

# The database's firewall. No rules inside this block: each rule is a resource of its own below
# (the AWS provider's recommended way). Without an egress block Terraform also removes the
# default "allow all out" rule: a database only answers, it never opens a connection
# (security groups are stateful: the answer to an allowed connection is always let out).
resource "aws_security_group" "db" {
  name        = "${var.project_name}-db"
  description = "PostgreSQL, reachable only from the EKS nodes"
  vpc_id      = local.vpc_id
}

# In: port 5432, only from the nodes' security group, so only from the pods (cluster.tf).
resource "aws_vpc_security_group_ingress_rule" "db_from_nodes" {
  security_group_id            = aws_security_group.db.id
  description                  = "PostgreSQL from the EKS nodes (pods)"
  referenced_security_group_id = local.cluster_security_group_id
  ip_protocol                  = "tcp"
  from_port                    = 5432
  to_port                      = 5432
}

resource "aws_db_instance" "this" {
  identifier = "${var.project_name}-db"

  engine                     = "postgres"
  engine_version             = var.db_engine_version # the major only: RDS picks the minor
  auto_minor_version_upgrade = true                  # and keeps it up to date (the maintenance window)
  instance_class             = var.db_instance_class

  allocated_storage = var.db_allocated_storage_gb
  storage_type      = "gp3"
  storage_encrypted = true # with the AWS-managed key (aws/rds): free, nothing to manage

  db_name  = "helpdesk" # the database the app uses (DB_NAME); only letters and digits are allowed
  username = "helpdesk" # the master user (DB_USER)
  # The password: RDS generates it and keeps it in Secrets Manager. It is never in the code,
  # in the tfvars or in the Terraform state. The app gets it through External Secrets (phase D).
  manage_master_user_password = true

  db_subnet_group_name   = aws_db_subnet_group.this.name
  vpc_security_group_ids = [aws_security_group.db.id]
  publicly_accessible    = false # no public IP: reachable only inside the VPC
  multi_az               = false # one zone (a lab). Production: true, a standby in another zone at twice the price

  backup_retention_period = 1 # automated backups for 1 day: free up to the size of the database

  # A lab, destroyed after every session: no final snapshot and no deletion protection.
  # Production: skip_final_snapshot = false, deletion_protection = true.
  skip_final_snapshot      = true
  deletion_protection      = false
  delete_automated_backups = true

  apply_immediately = true # changes now, not in the next maintenance window
}
```

`terraform/app/outputs.tf (C2 part)`

```hcl
# ---------- The database: what the app's Kubernetes objects need (phases D and E) ----------
output "db_host" {
  description = "The database's DNS name (DB_HOST). Private: resolves only inside the VPC."
  value       = aws_db_instance.this.address
}

output "db_port" {
  description = "The database's port (DB_PORT)."
  value       = aws_db_instance.this.port
}

output "db_master_secret_arn" {
  description = "The Secrets Manager secret RDS keeps the password in (username, password): External Secrets reads it."
  value       = aws_db_instance.this.master_user_secret[0].secret_arn
}
```

`terraform/app/terraform.tfvars.example (C2 part)`

```hcl
# ---------- The database (RDS PostgreSQL) ----------
db_instance_class       = "db.t4g.micro"
db_engine_version       = "18" # the major only: the same as postgres:18 in docker-compose and CI
db_allocated_storage_gb = 20
```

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

### The code, with its comments

The bucket, its access and the function. The distribution, with the C3b additions, is in C3b's code section.

`terraform/app/frontend.tf (the bucket, OAC, policy, function)`

```hcl
# ==========================================================================================
# The frontend: the built React app (static files) in a private S3 bucket, served by CloudFront.
# Nobody reaches the bucket directly: only this CloudFront distribution may read it (OAC).
# The address is CloudFront's own: https://<id>.cloudfront.net (no domain of our own, no certificate to manage).
# ==========================================================================================

data "aws_caller_identity" "current" {}

# ---------- The bucket ----------
# Bucket names are global across all AWS accounts: the account ID and the region make it unique
# (the same pattern as the state bucket).
resource "aws_s3_bucket" "frontend" {
  bucket = "${var.project_name}-frontend-${data.aws_caller_identity.current.account_id}-${var.region}"

  # A lab: the files are only a build output (CI uploads them again), so destroy may empty the bucket.
  force_destroy = true
}

# All four switches on: no public ACL, no public bucket policy, whatever is written later.
resource "aws_s3_bucket_public_access_block" "frontend" {
  bucket = aws_s3_bucket.frontend.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# ACLs off: only the bucket policy decides who may read (the default for new buckets, written out).
resource "aws_s3_bucket_ownership_controls" "frontend" {
  bucket = aws_s3_bucket.frontend.id

  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

# Encrypted with S3's own key (SSE-S3): free, and CloudFront can read it through OAC without a KMS key policy.
resource "aws_s3_bucket_server_side_encryption_configuration" "frontend" {
  bucket = aws_s3_bucket.frontend.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

# ---------- Who may read it: only our distribution ----------
# Origin Access Control: CloudFront signs every request to S3 (SigV4), S3 checks the signature.
resource "aws_cloudfront_origin_access_control" "frontend" {
  name                              = "${var.project_name}-frontend"
  description                       = "CloudFront reads the frontend bucket"
  origin_access_control_origin_type = "s3"
  signing_behavior                  = "always"
  signing_protocol                  = "sigv4"
}

data "aws_iam_policy_document" "frontend_bucket" {
  statement {
    sid       = "CloudFrontReadsTheFiles"
    actions   = ["s3:GetObject"]
    resources = ["${aws_s3_bucket.frontend.arn}/*"]

    principals {
      type        = "Service"
      identifiers = ["cloudfront.amazonaws.com"]
    }

    # Not any CloudFront distribution of any account: only this one.
    condition {
      test     = "StringEquals"
      variable = "AWS:SourceArn"
      values   = [aws_cloudfront_distribution.frontend.arn]
    }
  }
}

resource "aws_s3_bucket_policy" "frontend" {
  bucket = aws_s3_bucket.frontend.id
  policy = data.aws_iam_policy_document.frontend_bucket.json

  # The public access block first: with it, a policy that made the bucket public would be refused.
  depends_on = [aws_s3_bucket_public_access_block.frontend]
}

# ---------- The SPA routes ----------
resource "aws_cloudfront_function" "spa_routing" {
  name    = "${var.project_name}-spa-routing"
  runtime = "cloudfront-js-2.0"
  comment = "React routes without a file (/tickets/42) get index.html"
  publish = true
  code    = file("${path.module}/functions/spa-routing.js")
}
```

`terraform/app/functions/spa-routing.js`

```js
// CloudFront Function, viewer request: the React app's routes (/tickets/42) are not files in the bucket.
// A path whose last part has no dot gets the app's index.html; the browser keeps its URL and React Router
// shows the page. Paths with a dot (/assets/index-3f2c1ab.js, /favicon.ico) are files: left as they are.
// Runtime cloudfront-js-2.0: plain JavaScript, no imports, a few milliseconds at most.
function handler(event) {
  var request = event.request;
  var lastPart = request.uri.split("/").pop();

  if (lastPart.indexOf(".") === -1) {
    request.uri = "/index.html";
  }

  return request;
}
```

`terraform/app/outputs.tf (C3 part)`

```hcl
# ---------- The frontend: what the deploy workflow needs (phase F) ----------
output "frontend_url" {
  description = "The app's address: CloudFront's own domain."
  value       = "https://${aws_cloudfront_distribution.frontend.domain_name}"
}

output "frontend_bucket_name" {
  description = "The bucket the deploy uploads the built frontend to."
  value       = aws_s3_bucket.frontend.bucket
}

output "cloudfront_distribution_id" {
  description = "The distribution: the deploy invalidates index.html here after an upload."
  value       = aws_cloudfront_distribution.frontend.id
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

### The code, with its comments

The new file and the whole distribution: both origins, both behaviors.

`terraform/app/api.tf`

```hcl
# ==========================================================================================
# The API: CloudFront sends /api/* to the platform's Gateway (Envoy) through a VPC origin.
# The Gateway's NLB is INTERNAL (platform tfvars: gateway.scheme = "internal"): it has no public
# address at all. CloudFront reaches it from inside the VPC, over AWS's own network, so nobody
# can skip CloudFront, and no secret has to be shared between CloudFront and the Gateway.
# ==========================================================================================

# The NLB is made by the AWS Load Balancer Controller for Envoy's Service, not by Terraform, so it is
# looked up by the tags the controller puts on every load balancer it makes. Envoy's is the only
# LoadBalancer Service in the cluster; if a second one ever appears, this lookup stops with an error
# ("multiple load balancers") instead of picking one of them.
data "aws_lb" "gateway" {
  tags = {
    "elbv2.k8s.aws/cluster"    = var.cluster_name
    "service.k8s.aws/resource" = "LoadBalancer"
  }
}

# The VPC origin: CloudFront puts its own network interfaces into the VPC and talks to the internal
# NLB through them. Creating and deleting it takes 10-15 minutes each (CloudFront deploys it everywhere).
resource "aws_cloudfront_vpc_origin" "gateway" {
  vpc_origin_endpoint_config {
    # Our own label, shown in the CloudFront console.
    name = "${var.project_name}-gateway"
    # Which load balancer: the internal NLB found above.
    arn = data.aws_lb.gateway.arn
    # The Gateway listens on HTTP 80 only (the template's listener). The traffic stays inside AWS.
    http_port              = 80
    https_port             = 443
    origin_protocol_policy = "http-only"

    # Required even with http-only: the TLS versions CloudFront would use towards the origin over HTTPS.
    origin_ssl_protocols {
      items    = ["TLSv1.2"]
      quantity = 1
    }
  }
}

# AWS's managed policies for an API: nothing cached, and every part of the request passed on.
data "aws_cloudfront_cache_policy" "caching_disabled" {
  name = "Managed-CachingDisabled"
}

# Every header (Host and Authorization too), every cookie, every query string goes to the backend.
# Host stays the viewer's (<id>.cloudfront.net): Django checks it against ALLOWED_HOSTS (phase E).
data "aws_cloudfront_origin_request_policy" "all_viewer" {
  name = "Managed-AllViewer"
}
```

`terraform/app/frontend.tf (the managed policies and the distribution)`

```hcl
# ---------- The distribution ----------
# AWS's managed policies, looked up by name: caching for static files, and the usual security headers.
data "aws_cloudfront_cache_policy" "caching_optimized" {
  name = "Managed-CachingOptimized"
}

data "aws_cloudfront_response_headers_policy" "security_headers" {
  name = "Managed-SecurityHeadersPolicy"
}

resource "aws_cloudfront_distribution" "frontend" {
  enabled = true
  # The name shown in the console's list of distributions.
  comment = "${var.project_name}: frontend (S3) and API (Gateway)"
  # What https://<id>.cloudfront.net/ (no path) returns.
  default_root_object = "index.html"
  # Edge locations in Europe and North America only: the cheapest price class.
  price_class = "PriceClass_100"
  # HTTP/2 and HTTP/3 (QUIC) to the browsers: fewer round trips. And answers on IPv6 too, at no extra cost.
  http_version    = "http2and3"
  is_ipv6_enabled = true

  # ---------- Where the files come from: an "origin" (C3b adds a second one, the NLB) ----------
  origin {
    # Our own label: the behaviors below refer to the origin by it.
    origin_id = "frontend-s3"
    # The bucket's address in its region.
    domain_name = aws_s3_bucket.frontend.bucket_regional_domain_name
    # Sign every request to the bucket (the OAC above): this is what the bucket policy lets in.
    origin_access_control_id = aws_cloudfront_origin_access_control.frontend.id
  }

  # The second origin: the platform's Gateway through the VPC origin (api.tf).
  origin {
    # Our own label: the /api/* behavior below refers to the origin by it.
    origin_id = "gateway-nlb"
    # The NLB's DNS name. It is private, but CloudFront resolves it inside the VPC.
    domain_name = data.aws_lb.gateway.dns_name

    vpc_origin_config {
      vpc_origin_id = aws_cloudfront_vpc_origin.gateway.id
    }
  }

  # ---------- What to do with a request: a "behavior" (this one: every path; C3b adds /api/*) ----------
  default_cache_behavior {
    # Send the request to the origin above.
    target_origin_id = "frontend-s3"
    # http:// gets a 301 redirect to https://.
    viewer_protocol_policy = "redirect-to-https"
    # Read only: static files take no POST or DELETE. Both methods are cached at the edge.
    allowed_methods = ["GET", "HEAD"]
    cached_methods  = ["GET", "HEAD"]
    # gzip / brotli for the browsers that accept it: smaller JS and CSS.
    compress = true

    # How long an edge location keeps a file, and what the cache key is (AWS-managed: the path only).
    cache_policy_id = data.aws_cloudfront_cache_policy.caching_optimized.id
    # Headers added to every answer: HSTS, X-Content-Type-Options, X-Frame-Options, Referrer-Policy...
    response_headers_policy_id = data.aws_cloudfront_response_headers_policy.security_headers.id

    # Runs before the cache is even checked: /tickets/42 becomes /index.html (functions/spa-routing.js).
    function_association {
      event_type   = "viewer-request"
      function_arn = aws_cloudfront_function.spa_routing.arn
    }
  }

  # ---------- /api/*: to the backend (Django: the API, the admin, the admin's static files) ----------
  # An ordered behavior is checked before the default one: /api/* goes here, everything else to S3.
  ordered_cache_behavior {
    path_pattern     = "/api/*"
    target_origin_id = "gateway-nlb"
    # https-only, not redirect-to-https: a 301 for a POST would make the browser send it again as a GET.
    viewer_protocol_policy = "https-only"
    # Every method: the API writes (POST, PATCH, DELETE). Only GET and HEAD could be cached at all.
    allowed_methods = ["GET", "HEAD", "OPTIONS", "PUT", "POST", "PATCH", "DELETE"]
    cached_methods  = ["GET", "HEAD"]
    compress        = true

    # Nothing cached: the answers belong to the logged-in user (api.tf).
    cache_policy_id = data.aws_cloudfront_cache_policy.caching_disabled.id
    # The whole request passed on: Host, Authorization, cookies, query strings (api.tf).
    origin_request_policy_id = data.aws_cloudfront_origin_request_policy.all_viewer.id
    # The same security headers as the frontend's answers.
    response_headers_policy_id = data.aws_cloudfront_response_headers_policy.security_headers.id
  }

  # A required block: no country is blocked.
  restrictions {
    geo_restriction {
      restriction_type = "none"
    }
  }

  # CloudFront's own certificate for *.cloudfront.net: no domain, no ACM certificate.
  viewer_certificate {
    cloudfront_default_certificate = true
  }
}
```

## Phase C4: the app's secrets (write-only)

The app needs one secret of its own besides the database password: `DJANGO_SECRET_KEY` (it signs the JWT tokens and
the admin session). The Django admin's password goes next to it. Both are generated by Terraform and kept in AWS
Secrets Manager, but **Terraform never stores them**: not in the plan, not in the state.

| File                       | What                                                                                            |
| -------------------------- | ----------------------------------------------------------------------------------------------- |
| `versions.tf`              | the `random` provider (`~> 3.7`: ephemeral resources)                                           |
| `secrets.tf`               | two ephemeral random passwords, the secret `helpdesk/app`, its value through `secret_string_wo` |
| `variables.tf`             | `app_secret_version`: raise it to generate new values                                           |
| `outputs.tf`               | `app_secret_arn` (External Secrets, phase D), `app_secret_name` (to read the admin password)    |
| `terraform.tfvars.example` | `app_secret_version = 1`                                                                        |
| `scripts/cost-estimate.sh` | 2 secrets instead of 1 (ready-made): 0.384 USD/h in all                                         |

| Decision                  | Chosen                                                                        | Rejected                                                                                                                                                                 |
| ------------------------- | ----------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Who generates the values  | Terraform, with `ephemeral "random_password"`: never in the plan or the state | `resource "random_password"`: its `result` is in the state in plain text; generating them by hand: a manual step in every build, and the value passes through a terminal |
| How the value reaches AWS | `secret_string_wo` (write-only) + `secret_string_wo_version`                  | `secret_string`: Terraform keeps the value in the state, to compare it on every plan                                                                                     |
| One secret or two         | one secret, a JSON with two keys                                              | two secrets: twice the price for values one app reads together; External Secrets maps JSON keys to variables anyway                                                      |
| Deleting                  | `recovery_window_in_days = 0`: deleted at once                                | the default 30-day recovery window: the name stays taken, and the next build fails with "already scheduled for deletion"                                                 |
| Rotation                  | by hand: `app_secret_version` + 1 and an apply                                | automatic rotation: a Lambda for a value only this app uses, in a lab that is rebuilt every session (every build makes new values anyway)                                |

### How it works

**Ephemeral → write-only:** an ephemeral value lives only while Terraform runs. It may go into a write-only argument
(`_wo`), which Terraform sends to AWS and forgets. Nothing else can hold it: a normal argument or an output with an
ephemeral value is an error, so it cannot leak into the state by mistake.

```text
ephemeral random_password ──► jsonencode({...}) ──► secret_string_wo ──► Secrets Manager
     (during the apply only)                          (sent, never saved)      (the only copy)
```

**Why the version number:** Terraform has no stored value to compare, so it cannot tell if the secret "changed". It
writes the value when `secret_string_wo_version` changes: on the first apply (no version yet) and whenever the tfvars
raise it. Every other apply leaves the secret alone, even though the ephemeral resource makes a new random value each
time (that new value is simply not used).

**After a build** (phase H), the admin password is read from AWS, never from Terraform:

```bash
aws secretsmanager get-secret-value --secret-id helpdesk/app \
  --query SecretString --output text | jq -r .DJANGO_SUPERUSER_PASSWORD
```

**Every build makes new values:** the secret is destroyed with the rest and created again with fresh random values.
Old JWT tokens and admin sessions stop working: right for a lab.

### The code, with its comments

`terraform/app/secrets.tf`

```hcl
# ==========================================================================================
# The app's own secrets, in AWS Secrets Manager. Terraform generates them but NEVER keeps them:
# an ephemeral random value goes through a write-only argument, so it is in no plan and no state.
# The database password is not here: RDS generates and keeps that one (database.tf).
# External Secrets (phase D) copies this secret into the cluster; the pods get it as environment variables.
# ==========================================================================================

# Generated during the apply and forgotten right after it: "ephemeral" means never in the plan or the state.
# 64 letters and digits: far more than Django needs (50+ characters with enough randomness).
ephemeral "random_password" "django_secret_key" {
  length  = 64
  special = false
}

# The Django admin's password (the staff log in at /api/admin/; the user is created in phase E).
ephemeral "random_password" "django_admin" {
  length  = 32
  special = false
}

# The secret itself: only a name and settings, no value yet.
resource "aws_secretsmanager_secret" "app" {
  name        = "${var.project_name}/app"
  description = "The helpdesk app's own secrets: the Django secret key and the admin password"

  # A lab: deleted at once on destroy. The default 30-day recovery window would keep the name taken,
  # and the next build would fail ("a secret with this name is already scheduled for deletion").
  recovery_window_in_days = 0
}

# The value: one JSON with both keys. External Secrets maps each key to an environment variable (phase D).
resource "aws_secretsmanager_secret_version" "app" {
  secret_id = aws_secretsmanager_secret.app.id

  # Write-only (_wo): Terraform sends it to AWS and does not save it anywhere.
  secret_string_wo = jsonencode({
    DJANGO_SECRET_KEY         = ephemeral.random_password.django_secret_key.result
    DJANGO_SUPERUSER_PASSWORD = ephemeral.random_password.django_admin.result
  })

  # Terraform cannot compare a value it never stored, so it writes only when this number changes.
  # New values (a rotation by hand): raise app_secret_version in the tfvars and apply.
  secret_string_wo_version = var.app_secret_version
}
```

`terraform/app/versions.tf` (whole: the `random` provider is new)

```hcl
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
  }

  # Partial configuration, like infra and platform: the bucket comes from backend.hcl.
  # The same bucket, its own key: the app's state is a separate file, destroyed and rebuilt on its own.
  backend "s3" {
    key          = "app/terraform.tfstate"
    use_lockfile = true # a lock file next to the state in S3: two applies cannot run at the same time
    encrypt      = true
  }
}
```

`terraform/app/variables.tf` (C4 part)

```hcl
# ---------- The app's secrets ----------
variable "app_secret_version" {
  description = "Version of the app's secret values (secrets.tf): raise it by one to generate new values."
  type        = number

  validation {
    condition     = var.app_secret_version >= 1 && floor(var.app_secret_version) == var.app_secret_version
    error_message = "app_secret_version must be a whole number, 1 or more."
  }
}
```

`terraform/app/outputs.tf` (C4 part)

```hcl
# ---------- The app's secrets: what External Secrets and the admin need (phase D) ----------
output "app_secret_arn" {
  description = "The app's secret (DJANGO_SECRET_KEY, DJANGO_SUPERUSER_PASSWORD): External Secrets reads it."
  value       = aws_secretsmanager_secret.app.arn
}

output "app_secret_name" {
  description = "The secret's name: aws secretsmanager get-secret-value --secret-id <this> shows the admin password."
  value       = aws_secretsmanager_secret.app.name
}
```

`terraform/app/terraform.tfvars.example` (C4 part)

```hcl
# ---------- The app's secrets ----------
# Raise by one to generate new values (secrets.tf); 1 for the first build
app_secret_version = 1
```

## Phase C5a: the roles (frontend upload, External Secrets)

### A problem found first: GitHub Actions cannot reach the cluster

The plan was a push deployment: a GitHub Actions job runs `kubectl apply`. But the template locks the EKS API to
my own IP address (`public_access_cidrs`), and a GitHub-hosted runner gets a random address every time: the job
would time out (`dial tcp ...: i/o timeout`). The template's own CI/CD guide (`ci-cd/04-push-vs-gitops.md`) says the
same, and the template's platform root is applied from the laptop for this reason.

| Option                                | Why (not)                                                                                                                                                                                             |
| ------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **CodeBuild inside the VPC** (chosen) | GitHub Actions (OIDC, after my approval) starts a build; the build runs in the private subnets and reaches the API through the **private** endpoint (it is on). The API stays closed; cents per build |
| Deploy from the laptop                | simple, but then "CI/CD" ends at the image: the deployment is a manual step                                                                                                                           |
| Open the endpoint (`0.0.0.0/0`)       | every request still needs IAM, but the Kubernetes API is on the internet: every future API server bug is reachable                                                                                    |
| The runner's IP per job               | an endpoint update takes minutes, twice per deploy; a failed job leaves the IP in; the role would need `eks:UpdateClusterConfig`                                                                      |
| A self-hosted runner in the VPC       | a public repository: a pull request from a fork could run its own workflow on it                                                                                                                      |
| GitOps (Argo CD)                      | works without any of this, but it is the next project's subject (the full comparison: "CodeBuild or GitOps", near the end)                                                                            |

So C5 has two parts: **C5a** (here) the roles that need no cluster access; **C5b** the CodeBuild project, its role
and its access to the `helpdesk` namespace. The frontend needs no cluster at all: its job uploads to S3 from GitHub
Actions directly.

### What was added

| File                       | What                                                                                                      |
| -------------------------- | --------------------------------------------------------------------------------------------------------- |
| `iam.tf`                   | the GitHub OIDC provider looked up; the deploy trust policy; the frontend role; the External Secrets role |
| `variables.tf`             | `github_oidc_subject_prefix`, `github_environment`: the same values as in `terraform/infra`               |
| `outputs.tf`               | `github_frontend_role_arn`, `external_secrets_role_arn`                                                   |
| `terraform.tfvars.example` | the two GitHub values                                                                                     |

| Decision                         | Chosen                                                                                                       | Rejected                                                                                          |
| -------------------------------- | ------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------- |
| The deploy roles' trust          | `sub` = `<repo>:environment:production`: only main, only after my approval                                   | `:ref:refs/heads/main`: no approval; any job on main could deploy                                 |
| The GitHub OIDC provider         | looked up (`data`): infra created it                                                                         | created here too: one per account, the second create fails                                        |
| Frontend rights                  | `ListBucket` on the bucket; `PutObject`, `DeleteObject` on its objects; the invalidation on one distribution | `s3:*` or `AmazonS3FullAccess`: every bucket of the account                                       |
| External Secrets                 | one Pod Identity role for the controller: `GetSecretValue` on exactly two secret ARNs                        | `secretsmanager:*` on `*`: every secret of the account, the template's too                        |
| The External Secrets role's code | the template's shared `pod-identity-role` module                                                             | the trust, role, policy and association written again: four resources the template already tested |
| Inline or managed policy         | inline (`aws_iam_role_policy`) for the frontend role, like the template's `ecr-push`                         | a managed policy: a separate object for a policy only one role uses                               |

### How it works

**The deploy trust:** a GitHub token is accepted only if both claims match. With a GitHub environment the `sub`
ends in `:environment:<name>`, not in the branch; the environment itself allows only `main` and needs a reviewer:

```hcl
condition {
  test     = "StringEquals"
  variable = "token.actions.githubusercontent.com:sub"
  values   = ["${var.github_oidc_subject_prefix}:environment:${var.github_environment}"]
}
```

**Bucket actions and object actions:** `s3:ListBucket` is an action on the **bucket** (its ARN alone); `PutObject`
and `DeleteObject` act on **objects** (`<bucket ARN>/*`). The same ARN for both would silently allow only one half:

```hcl
statement {
  actions   = ["s3:ListBucket"]
  resources = [aws_s3_bucket.frontend.arn]
}
statement {
  actions   = ["s3:PutObject", "s3:DeleteObject"]
  resources = ["${aws_s3_bucket.frontend.arn}/*"]
}
```

**External Secrets:** the association is only a mapping (cluster + namespace + ServiceAccount → role); it can exist
before the ServiceAccount does. Phase D must install External Secrets with exactly these names, otherwise its pods
get no credentials at all:

```hcl
association = {
  cluster_name    = var.cluster_name
  namespace       = local.external_secrets_namespace       # "external-secrets"
  service_account = local.external_secrets_service_account # "external-secrets"
}
```

### The code, with its comments

`terraform/app/iam.tf`

```hcl
# ==========================================================================================
# Who may do what for the app: the IAM roles of phase C5a.
#   - GitHub Actions, frontend: upload the built files to the bucket and refresh CloudFront's cache.
#   - External Secrets (Pod Identity): read the app's two secrets, nothing else.
# Phase C5b adds the backend deploy (a CodeBuild project inside the VPC, started from GitHub Actions).
# ==========================================================================================

# ---------- GitHub Actions: who may assume the deploy roles ----------
# The GitHub OIDC provider: one per AWS account, created by terraform/infra. Here it is only looked up.
data "aws_iam_openid_connect_provider" "github" {
  url = "https://token.actions.githubusercontent.com"
}

# The trust policy of every deploy role: a GitHub token, for THIS repository, from a job that runs in the
# production environment. That environment only allows main and needs my approval (github-setup.sh).
data "aws_iam_policy_document" "github_deploy_trust" {
  statement {
    # An outside identity (GitHub) with a token, not an AWS user or service.
    actions = ["sts:AssumeRoleWithWebIdentity"]

    principals {
      type        = "Federated"
      identifiers = [data.aws_iam_openid_connect_provider.github.arn]
    }

    # The token is meant for AWS STS.
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }

    # Which repository and which situation. With a GitHub environment, `sub` ends in :environment:<name>.
    # Without this condition, ANY repository on GitHub could assume the role.
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:sub"
      values   = ["${var.github_oidc_subject_prefix}:environment:${var.github_environment}"]
    }
  }
}

# ---------- GitHub Actions: the frontend upload ----------
resource "aws_iam_role" "github_frontend" {
  name               = "${var.project_name}-gha-frontend"
  assume_role_policy = data.aws_iam_policy_document.github_deploy_trust.json
}

data "aws_iam_policy_document" "github_frontend" {
  # aws s3 sync lists the bucket to see what is already there (and what to delete with --delete).
  statement {
    sid       = "ListTheBucket"
    actions   = ["s3:ListBucket"]
    resources = [aws_s3_bucket.frontend.arn] # the bucket itself: listing is a bucket action
  }

  # Upload and delete files: only in this bucket.
  statement {
    sid       = "WriteTheFiles"
    actions   = ["s3:PutObject", "s3:DeleteObject"]
    resources = ["${aws_s3_bucket.frontend.arn}/*"] # the objects in it: /* after the bucket's ARN
  }

  # After an upload: tell CloudFront to drop its cached index.html (and wait until it did).
  statement {
    sid       = "RefreshTheCache"
    actions   = ["cloudfront:CreateInvalidation", "cloudfront:GetInvalidation"]
    resources = [aws_cloudfront_distribution.frontend.arn]
  }
}

# An inline policy: it belongs to this one role and is deleted with it (like the template's ecr-push).
resource "aws_iam_role_policy" "github_frontend" {
  name   = "frontend-deploy"
  role   = aws_iam_role.github_frontend.id
  policy = data.aws_iam_policy_document.github_frontend.json
}

# ---------- External Secrets: read the app's secrets (Pod Identity) ----------
locals {
  # Where External Secrets will run: phase D installs it with exactly these names.
  # The association below gives the role to this ServiceAccount in this namespace.
  external_secrets_namespace       = "external-secrets"
  external_secrets_service_account = "external-secrets"
}

data "aws_iam_policy_document" "external_secrets" {
  # Read two secrets: the app's own (C4) and the database password RDS keeps (C2). Nothing else.
  statement {
    sid     = "ReadTheAppSecrets"
    actions = ["secretsmanager:GetSecretValue", "secretsmanager:DescribeSecret"]
    resources = [
      aws_secretsmanager_secret.app.arn,
      aws_db_instance.this.master_user_secret[0].secret_arn,
    ]
  }
}

# The template's shared module (terraform/modules/pod-identity-role): the generic Pod Identity trust,
# the role, the policy and the association, the same way the platform's controllers get theirs.
module "external_secrets_role" {
  source = "../modules/pod-identity-role"

  name = "${var.project_name}-external-secrets"

  permissions = {
    policies = {
      read-secrets = data.aws_iam_policy_document.external_secrets.json
    }
  }

  association = {
    cluster_name    = var.cluster_name
    namespace       = local.external_secrets_namespace
    service_account = local.external_secrets_service_account
  }
}
```

`terraform/app/variables.tf` (C5a part)

```hcl
# ---------- GitHub Actions (the deploy roles) ----------
variable "github_oidc_subject_prefix" {
  description = "The start of the `sub` claim of this repository's GitHub tokens: the same as in terraform/infra/."
  type        = string
}

variable "github_environment" {
  description = "The GitHub environment of the deploy jobs: the same as in terraform/infra/ (production)."
  type        = string
}
```

`terraform/app/outputs.tf` (C5a part)

```hcl
# ---------- The roles: what the deploy workflow needs (phase F) ----------
output "github_frontend_role_arn" {
  description = "The role the frontend deploy job assumes (GitHub OIDC, environment production)."
  value       = aws_iam_role.github_frontend.arn
}

output "external_secrets_role_arn" {
  description = "The role External Secrets gets through Pod Identity (phase D)."
  value       = module.external_secrets_role.role_arn
}
```

`terraform/app/terraform.tfvars.example` (C5a part)

```hcl
# ---------- GitHub Actions (the deploy roles) ----------
# The same two values as in terraform/infra/terraform.tfvars
github_oidc_subject_prefix = "repo:my-org@123456/my-repo@987654321"
github_environment         = "production"
```

## Phase C5b: the backend deploy through CodeBuild in the VPC

The answer to C5a's problem: GitHub Actions only **starts** a build; the build runs in the private subnets and talks
to the EKS API through the cluster's **private** endpoint. The API stays closed to the internet.

```text
GitHub Actions (OIDC, environment production: approved, main only)
   │ codebuild:StartBuild (COMMIT_SHA), then follows the build and its log
   ▼
CodeBuild "helpdesk-deploy" (private subnets, its own security group: out on 443 only)
   │ its own role: eks:DescribeCluster → kubeconfig
   ▼ 443, allowed by one rule on the cluster security group
EKS private endpoint ── the access entry: the build's role is in the Kubernetes group "helpdesk-deployers"
                         (what the group may do: a Role in the helpdesk namespace, phase D)
```

### What was added

| File                       | What                                                                                                                                                 |
| -------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------- |
| `deploy.tf`                | the build's security group and the door into the API, its log group, its role, its access entry, the project, the GitHub role that may only start it |
| `codebuild/deploy.yml`     | the buildspec: kubectl (pinned, checksum checked), the input check, the kubeconfig, a connection check (F adds the deploy)                           |
| `variables.tf`             | `kubectl_version`                                                                                                                                    |
| `outputs.tf`               | `github_deploy_role_arn`, `deploy_project_name`                                                                                                      |
| `terraform.tfvars.example` | `kubectl_version = "v1.37.0"`                                                                                                                        |

| Decision                          | Chosen                                                                                      | Rejected                                                                                                                                            |
| --------------------------------- | ------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------- |
| Where the steps are written       | `codebuild/deploy.yml` in this repository, read by Terraform (`NO_SOURCE` + `buildspec`)    | a buildspec in the source the build checks out: the commit being deployed would decide what the deploy does                                         |
| The build's rights in the cluster | an access entry with a **Kubernetes group**, the rights in a Role in `helpdesk` (phase D)   | `AmazonEKSEditPolicy` for the namespace: no rights on `HTTPRoute` and `ExternalSecret` (CRDs); `AmazonEKSAdminPolicy`: far more than a deploy needs |
| The network                       | own security group, out on 443 only; one ingress rule on the cluster security group         | the cluster security group on the build: the build would be a "node" for every rule that trusts that group (the database too)                       |
| Logs                              | a log group made by Terraform, 7 days                                                       | made by CodeBuild on the first build: no retention (kept forever) and not destroyed with the root                                                   |
| kubectl                           | downloaded at a pinned version, SHA-256 checked                                             | whatever the image has: an unknown version, it changes when AWS updates the image                                                                   |
| The GitHub role                   | `StartBuild`, `BatchGetBuilds`, reading the log: nothing in the cluster, nothing in the VPC | the GitHub role with cluster access: needs the runner to reach the API, the C5a problem                                                             |
| Machine size                      | `BUILD_GENERAL1_SMALL`, billed per minute only while a build runs                           | a bigger machine: kubectl does not need it; a CodeBuild Lambda machine: cheaper, but it cannot run in a VPC                                         |
| One deploy at a time              | `concurrent_build_limit = 1`, `build_timeout = 20`                                          | parallel builds: two rollouts of the same Deployment would overlap                                                                                  |

**A known limit:** whoever may assume the GitHub deploy role could start the build with an overridden buildspec (an
API parameter that IAM cannot forbid). (**Later:** it can; see "What the GitHub role may not change any more", near the
end.) That role is assumable only by an approved job on `main`, the same trust as
the template's admin apply role, so it adds no new door.

**The cost:** a build is a few minutes on the smallest machine, a few cents each. No running cost: nothing runs
between builds (the log group's few KB are free).

### How it works

**Who may assume the build's role:** only CodeBuild, and only for this project. The project's ARN is built from its
name, because the role must exist before the project (the project needs the role):

```hcl
condition {
  test     = "StringEquals"
  variable = "aws:SourceArn"
  values   = [local.deploy_project_arn] # arn:aws:codebuild:<region>:<account>:project/helpdesk-deploy
}
```

**The door into the API:** the private endpoint's network interfaces have the cluster security group, which lets in
only itself (the nodes). One rule adds the builds, on 443:

```hcl
resource "aws_vpc_security_group_ingress_rule" "cluster_api_from_deploy" {
  security_group_id            = local.cluster_security_group_id
  referenced_security_group_id = aws_security_group.deploy.id
  ip_protocol                  = "tcp"
  from_port                    = 443
  to_port                      = 443
}
```

**In the cluster:** the access entry puts the build's role into a Kubernetes group, with no AWS access policy. Until
phase D writes a Role for that group, the build may enter the cluster but do nothing: `kubectl auth can-i --list` in
the buildspec shows exactly that in the live phase.

**The only input:** `COMMIT_SHA`, checked first. Everything else (the cluster, the namespace, the kubectl version)
comes from Terraform, not from the caller:

```yaml
- '[[ "${COMMIT_SHA:-}" =~ ^[0-9a-f]{40}$ ]] || { echo "COMMIT_SHA must be a full commit SHA"; exit 1; }'
```

### The code, with its comments

`terraform/app/deploy.tf`

```hcl
# ==========================================================================================
# The backend deploy: a CodeBuild project that runs INSIDE the VPC (phase C5b).
# The EKS API accepts only my IP from the internet, so a GitHub-hosted runner cannot reach it.
# GitHub Actions (OIDC, after my approval) only STARTS this build; the build runs in the private
# subnets and talks to the API through the cluster's PRIVATE endpoint. The API stays closed.
#
#   GitHub Actions ──StartBuild──► CodeBuild (private subnets) ──443──► EKS private endpoint
# ==========================================================================================

locals {
  deploy_name = "${var.project_name}-deploy"
  account_id  = data.aws_caller_identity.current.account_id # frontend.tf looks it up

  # The namespace the build deploys to, and the Kubernetes group of the build's role there
  # (what the group may do: a Role in that namespace, phase D).
  app_namespace    = "helpdesk"
  deploy_k8s_group = "helpdesk-deployers"

  # The project's ARN, built from its name: the role's trust needs it before the project exists.
  deploy_project_arn = "arn:aws:codebuild:${var.region}:${local.account_id}:project/${local.deploy_name}"
}

# ---------- The network: the build's firewall, and a door into the API ----------
resource "aws_security_group" "deploy" {
  name        = local.deploy_name
  description = "CodeBuild deploy builds: out on 443 only"
  vpc_id      = local.vpc_id
}

# Out: HTTPS only. The EKS API (private endpoint), GitHub (the manifests, phase F), dl.k8s.io (kubectl),
# the AWS APIs (STS, EKS).
# DNS needs no rule: the VPC's own resolver is not filtered by security groups.
resource "aws_vpc_security_group_egress_rule" "deploy_https" {
  security_group_id = aws_security_group.deploy.id
  description       = "HTTPS out: EKS API, GitHub, dl.k8s.io, AWS APIs"
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "tcp"
  from_port         = 443
  to_port           = 443
}

# In to the cluster: the private endpoint's network interfaces have the cluster security group, which lets in
# only itself (the nodes). This rule adds the builds, on 443 only. Destroyed with this root.
resource "aws_vpc_security_group_ingress_rule" "cluster_api_from_deploy" {
  security_group_id            = local.cluster_security_group_id
  description                  = "EKS API from the ${local.deploy_name} CodeBuild builds"
  referenced_security_group_id = aws_security_group.deploy.id
  ip_protocol                  = "tcp"
  from_port                    = 443
  to_port                      = 443
}

# ---------- The build's logs ----------
# Created here (not by CodeBuild on the first build) so that it has a retention and is destroyed with the root.
resource "aws_cloudwatch_log_group" "deploy" {
  name              = "/aws/codebuild/${local.deploy_name}"
  retention_in_days = 7
}

# ---------- The build's own role: what the build may do in AWS ----------
data "aws_iam_policy_document" "codebuild_trust" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["codebuild.amazonaws.com"]
    }

    # Only for THIS project: the ARN is built from its name, so there is no cycle (role ↔ project).
    condition {
      test     = "StringEquals"
      variable = "aws:SourceArn"
      values   = [local.deploy_project_arn]
    }
  }
}

resource "aws_iam_role" "codebuild_deploy" {
  name               = "${local.deploy_name}-codebuild"
  assume_role_policy = data.aws_iam_policy_document.codebuild_trust.json
}

data "aws_iam_policy_document" "codebuild_deploy" {
  # Write its own log streams, in its own log group.
  statement {
    sid       = "WriteTheLogs"
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.deploy.arn}:*"]
  }

  # A build in a VPC: CodeBuild creates a network interface for every build. The describe calls cannot be
  # limited to a resource (AWS's documented policy for VPC builds).
  statement {
    sid = "NetworkInterfacesInTheVpc"
    actions = [
      "ec2:CreateNetworkInterface",
      "ec2:DeleteNetworkInterface",
      "ec2:DescribeNetworkInterfaces",
      "ec2:DescribeDhcpOptions",
      "ec2:DescribeSubnets",
      "ec2:DescribeSecurityGroups",
      "ec2:DescribeVpcs",
    ]
    resources = ["*"]
  }

  # ...and attach it, but only in our private subnets and only for CodeBuild.
  statement {
    sid       = "AttachOnlyInOurSubnets"
    actions   = ["ec2:CreateNetworkInterfacePermission"]
    resources = ["arn:aws:ec2:${var.region}:${local.account_id}:network-interface/*"]

    condition {
      test     = "ArnEquals"
      variable = "ec2:Subnet"
      values   = [for id in local.private_subnet_ids : "arn:aws:ec2:${var.region}:${local.account_id}:subnet/${id}"]
    }

    condition {
      test     = "StringEquals"
      variable = "ec2:AuthorizedService"
      values   = ["codebuild.amazonaws.com"]
    }
  }

  # aws eks update-kubeconfig reads the cluster's endpoint and certificate.
  statement {
    sid       = "FindTheCluster"
    actions   = ["eks:DescribeCluster"]
    resources = [data.aws_eks_cluster.this.arn]
  }
}

resource "aws_iam_role_policy" "codebuild_deploy" {
  name   = "deploy-build"
  role   = aws_iam_role.codebuild_deploy.id
  policy = data.aws_iam_policy_document.codebuild_deploy.json
}

# ---------- The build's rights IN the cluster ----------
# An access entry with a Kubernetes group and no AWS access policy: what the group may do is a Role in the
# helpdesk namespace (phase D, RBAC). AmazonEKSEditPolicy would not cover the HTTPRoute and the ExternalSecret.
resource "aws_eks_access_entry" "codebuild_deploy" {
  cluster_name      = var.cluster_name
  principal_arn     = aws_iam_role.codebuild_deploy.arn
  type              = "STANDARD"
  kubernetes_groups = [local.deploy_k8s_group]
}

# ---------- The project ----------
resource "aws_codebuild_project" "deploy" {
  name         = local.deploy_name
  description  = "The backend deploy, inside the VPC (started by GitHub Actions)"
  service_role = aws_iam_role.codebuild_deploy.arn
  # Minutes: a hanging rollout must not run (and cost) for hours.
  build_timeout = 20
  # One deploy at a time: two rollouts must not overlap.
  concurrent_build_limit = 1

  # The steps are in this repository (codebuild/deploy.yml), read by Terraform: not taken from the commit
  # being deployed. The manifests are fetched by commit SHA in phase F.
  source {
    type      = "NO_SOURCE"
    buildspec = file("${path.module}/codebuild/deploy.yml")
  }

  artifacts {
    type = "NO_ARTIFACTS"
  }

  environment {
    # The smallest machine (3 GB, 2 vCPU): kubectl needs little. Billed per minute, only while a build runs.
    compute_type = "BUILD_GENERAL1_SMALL"
    image        = "aws/codebuild/amazonlinux-x86_64-standard:5.0" # AWS's image: the AWS CLI is in it
    type         = "LINUX_CONTAINER"

    environment_variable {
      name  = "CLUSTER_NAME"
      value = var.cluster_name
    }

    environment_variable {
      name  = "APP_NAMESPACE"
      value = local.app_namespace
    }

    environment_variable {
      name  = "KUBECTL_VERSION"
      value = var.kubectl_version
    }
  }

  # Inside the VPC: the private subnets (out through the NAT), with the security group above.
  vpc_config {
    vpc_id             = local.vpc_id
    subnets            = local.private_subnet_ids
    security_group_ids = [aws_security_group.deploy.id]
  }

  logs_config {
    cloudwatch_logs {
      group_name = aws_cloudwatch_log_group.deploy.name
    }
  }

  # The role's policy must exist before the first build, or the build cannot even create its network interface.
  depends_on = [aws_iam_role_policy.codebuild_deploy]
}

# ---------- GitHub Actions: may START the build, nothing else ----------
resource "aws_iam_role" "github_deploy" {
  name               = "${var.project_name}-gha-deploy"
  assume_role_policy = data.aws_iam_policy_document.github_deploy_trust.json # iam.tf: approved jobs from main
}

data "aws_iam_policy_document" "github_deploy" {
  # Start the build and follow it (status, phases).
  statement {
    sid       = "StartAndWatchTheBuild"
    actions   = ["codebuild:StartBuild", "codebuild:BatchGetBuilds"]
    resources = [aws_codebuild_project.deploy.arn]
  }

  # Read the build's log, to show it in the GitHub job.
  statement {
    sid       = "ReadTheBuildLog"
    actions   = ["logs:GetLogEvents", "logs:FilterLogEvents"]
    resources = ["${aws_cloudwatch_log_group.deploy.arn}:*"]
  }
}

resource "aws_iam_role_policy" "github_deploy" {
  name   = "start-deploy"
  role   = aws_iam_role.github_deploy.id
  policy = data.aws_iam_policy_document.github_deploy.json
}
```

`terraform/app/codebuild/deploy.yml`

```yaml
# The backend deploy, run by CodeBuild INSIDE the VPC: it reaches the EKS API through the private endpoint.
# Phase C5b: only the connection check (can this build reach the cluster, and what may it do there?).
# Phase F adds the real steps: the migration Job, kubectl apply -k, the rollout.
#
# Input (an environment override from the GitHub workflow): COMMIT_SHA, the commit to deploy.
# Set by Terraform (deploy.tf): CLUSTER_NAME, APP_NAMESPACE, KUBECTL_VERSION. Set by CodeBuild: AWS_REGION.
version: 0.2

env:
  shell: bash

phases:
  install:
    commands:
      # kubectl at the version the tfvars pin (within one minor version of the cluster), checked against its
      # published SHA-256: a changed or broken download stops the build.
      - curl -fsSLo /usr/local/bin/kubectl "https://dl.k8s.io/release/${KUBECTL_VERSION}/bin/linux/amd64/kubectl"
      - curl -fsSLo /tmp/kubectl.sha256 "https://dl.k8s.io/release/${KUBECTL_VERSION}/bin/linux/amd64/kubectl.sha256"
      - echo "$(cat /tmp/kubectl.sha256)  /usr/local/bin/kubectl" | sha256sum --check
      - chmod +x /usr/local/bin/kubectl

  pre_build:
    commands:
      # The only input from outside: exactly 40 hex characters, or the build stops here.
      - '[[ "${COMMIT_SHA:-}" =~ ^[0-9a-f]{40}$ ]] || { echo "COMMIT_SHA must be a full commit SHA"; exit 1; }'
      # kubeconfig for the build's own role (the access entry of deploy.tf)
      - aws eks update-kubeconfig --name "$CLUSTER_NAME" --region "$AWS_REGION"

  build:
    commands:
      # The connection check: the API answers through the private endpoint, and the role's rights are listed.
      - kubectl version
      - kubectl auth can-i --list --namespace "$APP_NAMESPACE"
```

`terraform/app/variables.tf` (C5b part)

```hcl
# ---------- The backend deploy (CodeBuild) ----------
variable "kubectl_version" {
  description = "kubectl for the deploy build, with the v (e.g. v1.35.0): within one minor version of the cluster."
  type        = string

  validation {
    condition     = can(regex("^v[0-9]+\\.[0-9]+\\.[0-9]+$", var.kubectl_version))
    error_message = "kubectl_version must look like v1.35.0."
  }
}
```

`terraform/app/outputs.tf` (C5b part)

```hcl
# ---------- The backend deploy (phase F) ----------
output "github_deploy_role_arn" {
  description = "The role the backend deploy job assumes: it may only start and watch the CodeBuild build."
  value       = aws_iam_role.github_deploy.arn
}

output "deploy_project_name" {
  description = "The CodeBuild project that deploys the backend from inside the VPC."
  value       = aws_codebuild_project.deploy.name
}
```

`terraform/app/terraform.tfvars.example` (C5b part)

```hcl
# ---------- The backend deploy (CodeBuild) ----------
# The cluster's minor version (infra: kubernetes_version), its newest patch:
#   curl -fsSL https://dl.k8s.io/release/stable-1.37.txt
kubectl_version = "v1.37.0"
```

## Phase C6: the lifecycle scripts learn the app root

Until now `terraform/app` existed only as code: nothing built it, nothing destroyed it. C6 teaches the template's
scripts about it. It is the step where the order of everything matters most, so this section explains the reasoning
first, then every change with its code.

### The principle: data dependencies decide the order

Terraform orders resources **inside** a root by their references. **Between** roots there is no such graph: the
scripts are the graph. The rule for writing them:

- **Build:** a root comes after every root whose resources it **reads**. The app root reads the cluster
  (`data "aws_eks_cluster"`), the Gateway's NLB (`data "aws_lb"`), the GitHub OIDC provider and, through the cluster,
  the VPC and the subnets. So: bootstrap → infra → platform → **app**.
- **Destroy:** the exact reverse, for two reasons. (1) A data source is read during the destroy's plan too: if what
  it reads is gone, the destroy cannot even start. (2) What the root built **on** the others blocks their deletion:
  RDS and the VPC origin's network interfaces sit in the VPC, so the VPC cannot be deleted while they exist. So:
  **app** → platform → infra → bootstrap.

| What the app root uses     | Made by                      | If the app root's destroy came later                                                |
| -------------------------- | ---------------------------- | ----------------------------------------------------------------------------------- |
| the cluster (`data`)       | infra                        | `aws_eks_cluster` not found: the destroy cannot plan                                |
| the Gateway's NLB (`data`) | the LB controller (platform) | `aws_lb` not found: the destroy cannot plan; the VPC origin points at nothing       |
| the private subnets        | infra                        | RDS and the CodeBuild/VPC origin network interfaces block the subnet and VPC delete |
| the cluster security group | EKS (infra)                  | our ingress rule on it would be deleted with the group: harmless, but out of order  |
| access entry, Pod Identity | (in the cluster, infra)      | deleted with the cluster: harmless, but the app root's state would still list them  |

### The decisions

| Decision                                     | Chosen                                                                                                                                                             | Rejected, and why                                                                                                                                                                      |
| -------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Where the app root is built                  | in `apply-all.sh`, as step 5, after the platform                                                                                                                   | a separate `app-apply.sh`: two scripts to run in the right order by hand, and the teardown would still need to know about it                                                           |
| When the scripts include it                  | only if `terraform/app/terraform.tfvars` exists (`with_app`, decided once at the start)                                                                            | always: the scripts would stop being usable for the platform alone (the template's case); a command-line flag: easy to forget in the teardown, and then RDS blocks the VPC             |
| When its settings are checked                | at the start, before anything is built                                                                                                                             | at step 5: a wrong value would be found after ~30 minutes of infra and platform                                                                                                        |
| What is checked                              | the same `project_name`, `owner`, `region` as the others; the same GitHub subject as infra; the Gateway `internal`; `kubectl_version` matching the cluster's minor | nothing: each mismatch fails late and unclearly (a refused token in phase F, a VPC origin error, a kubectl that does not fit)                                                          |
| The app root's state                         | the same bucket, its own key, `backend.hcl` written by the script like for infra and platform                                                                      | a hand-written `backend.hcl`: the bucket name has the account ID in it, and a typo sends the state elsewhere                                                                           |
| Where its destroy goes                       | step **1b**: right after CI is switched off, before anything in the cluster is touched                                                                             | after the namespaces (step 2): no gain; after the Gateway (step 4): the NLB the VPC origin uses would be gone; after the platform: the data source fails                               |
| Step numbering                               | `1b`, the old numbers kept                                                                                                                                         | renumbering 2-10: the template's notes and guides refer to "step 2", "step 6"; the same numbers in both repositories are easier to compare                                             |
| The state bucket lookup                      | moved before step 1b (it was in step 5)                                                                                                                            | a second lookup: the same check twice                                                                                                                                                  |
| The cluster is gone, the app state is not    | stop with an error that points here                                                                                                                                | `terraform destroy -refresh=false`: data sources are read anyway; deleting the state file: RDS and CloudFront would stay and cost money, unseen by any script                          |
| The final report                             | RDS instances and CloudFront distributions by their names                                                                                                          | only the tagging API: it lists deleted resources for up to an hour, and CloudFront is a global service (its tags are not in the region's list)                                         |
| The smoke test's traffic check               | from a short-lived pod when the Gateway is internal                                                                                                                | skipping the test for internal Gateways: the most important check of the platform would be gone; a port-forward: it skips the NLB, the part being tested                               |
| How the scripts know the Gateway is internal | `gateway_scheme`: the annotation on Envoy's Service, read with kubectl                                                                                             | the DNS name (`internal-...`): not every load balancer type names it so; the platform tfvars: the smoke test needs only kubectl, and the cluster has the setting the NLB was made with |

### What it costs in time

| Run            | Before (platform only) | Now (with the app root)                                                             |
| -------------- | ---------------------- | ----------------------------------------------------------------------------------- |
| `apply-all.sh` | ~35-40 minutes         | ~60-70: RDS ~10, the CloudFront distribution and its VPC origin 10-15, in parallel  |
| `teardown.sh`  | ~20-25 minutes         | ~45-55: the VPC origin and the distribution are disabled everywhere before deletion |

### When the app root cannot be destroyed

The only way to get there: the cluster was deleted while the app root still had resources (an interrupted teardown
run by hand in another order, or infra destroyed directly). `teardown.sh` stops at step 1b with an error. The way
out, in this order:

1. Build the platform again (`./scripts/apply-all.sh`, answer `no` at the app root's plan): the data sources find a
   cluster and an NLB again (new ones, but the destroy only needs them to exist).
2. Run `./scripts/teardown.sh` again: step 1b destroys the app root normally.

Not deleting the app's state file by hand: RDS, CloudFront and the secrets would stay, cost money, and no script would
know about them any more.

### The changes, one by one

**`apply-all.sh`, the switch:** decided once, at the top; every later step asks `$with_app`:

```bash
APP="$TF_DIR/app"
# The project's own root takes part only when it is configured. Decided once, here: every later step asks $with_app.
with_app=false
[ -f "$APP/terraform.tfvars" ] && with_app=true
```

**`apply-all.sh`, the early checks:** before the confirmation, so a wrong value costs nothing. The `kubectl_version`
check is a warning only: Kubernetes supports kubectl one minor version away from the cluster, so a mismatch may
still work:

```bash
if [ "$with_app" = true ]; then
  [ "$(tfvar "$APP/terraform.tfvars" github_oidc_subject_prefix)" = "$oidc_prefix" ] \
    || fail "github_oidc_subject_prefix differs in terraform/app and terraform/infra: ..."
  grep -Eq '^[[:space:]]*scheme[[:space:]]*=[[:space:]]*"internal"' "$PLATFORM/terraform.tfvars" \
    || fail "the app needs the platform's Gateway internal: ..."
  k8s_minor=$(tfvar "$INFRA/terraform.tfvars" kubernetes_version)
  kubectl_version=$(tfvar "$APP/terraform.tfvars" kubectl_version)
  [[ "$kubectl_version" == "v$k8s_minor."* ]] || warn "kubectl_version ... is not a $k8s_minor patch: ..."
fi
```

**`apply-all.sh`, step 5:** after the platform, and after the Gateway is `Programmed` (that is when the NLB exists,
which `data "aws_lb"` looks for). `tf_apply` is the same plan → show → confirm → apply as for every other root:

```bash
if [ "$with_app" = true ]; then
  app_cluster=$(tfvar "$APP/terraform.tfvars" cluster_name)
  [ "$app_cluster" = "$cluster" ] || fail "cluster_name in terraform/app/terraform.tfvars ... differs ..."
  tf_apply app
fi
```

**`teardown.sh`, step 1b:** the bucket lookup moved up (every destroy needs it); the state is checked before anything
is destroyed; the error for the one bad case:

```bash
app_has_state=false
if [ -f "$TF_DIR/app/backend.hcl" ] && [ "$bucket_exists" = true ]; then
  tf app init -input=false -reconfigure -backend-config=backend.hcl > /dev/null
  [ -n "$(tf app state list 2> /dev/null)" ] && app_has_state=true
fi
if [ "$app_has_state" = true ]; then
  [ "$cluster_exists" = true ] || fail "terraform/app still has resources, but the cluster is gone: ..."
  tf app destroy -input=false -auto-approve
fi
```

**`lib/common.sh`, `gateway_scheme`:** Envoy Gateway labels the Service it makes with the Gateway's name; the
platform's EnvoyProxy puts the scheme annotation on it. The dots in the annotation's name are escaped in JSONPath:

```bash
gateway_scheme() {
  kubectl -n envoy-gateway-system get services -l "gateway.envoyproxy.io/owning-gateway-name=$1" \
    -o jsonpath='{.items[0].metadata.annotations.service\.beta\.kubernetes\.io/aws-load-balancer-scheme}'
}
```

**`smoke-test.sh`, test 1 from a pod:** the request goes the same way as the real traffic (NLB → Envoy → pod), only
from inside the VPC. busybox's `wget -S` prints the response headers; `awk` takes the status code from the
`HTTP/1.1 200 OK` line, so the result is the same three digits as `curl -w '%{http_code}'`:

```bash
kubectl -n "$NS" run "probe-$RANDOM" --image="$IMAGE_TOOLS" --restart=Never --rm -i --quiet \
  -- wget -S -q -O /dev/null --header "Host: $HOST" "http://$address/" 2>&1 \
  | awk '/HTTP\// { code = $2 } END { print code }' || true
```

**Checked before the commit:** `bash -n` and `shellcheck -x` on all four files: clean. The tfvars checks were tried on
scratch copies of the tfvars. The scripts' real test is the live phase (H).

**The template's guides** ([`docs/guides/scripts/`](https://github.com/SziNo/eks-platform-template/blob/main/docs/guides/scripts/01-bash-and-common.md), in the template) describe the template's version of these scripts, without the app
root. They stay as they are: this section is the reference for what this project changed.

### The code, with its comments: the whole diff

The complete changes, as `diff -u` (lines with `-` were removed, lines with `+` added, the rest is context).

`scripts/apply-all.sh`

```diff
--- before
+++ after
@@ -1,10 +1,12 @@
 #!/usr/bin/env bash
 # ==========================================================================================
-# Build the whole environment: bootstrap -> infra -> (GitHub CI) -> platform.
+# Build the whole environment: bootstrap -> infra -> (GitHub CI) -> platform -> app.
+# app (terraform/app: the project's own AWS parts) only if terraform/app/terraform.tfvars exists: without it the
+# script builds the platform alone, like the template's.
 # Every root: plan to a file, you see it, you approve it, exactly that plan is applied (no auto-approve).
 # Safe to run again: Terraform does not create what already exists, so after a failure just start it again.
 # Needs: terraform, aws (logged in), kubectl, helm, jq, curl, git; gh only for the CI step.
-# Before: terraform.tfvars in all three roots (from the *.example files), scripts/github-setup.sh once.
+# Before: terraform.tfvars in the roots (from the *.example files), scripts/github-setup.sh once.
 #
 # Usage:  ./scripts/apply-all.sh
 # Then:   ./scripts/smoke-test.sh     and at the end     ./scripts/teardown.sh
@@ -14,6 +16,10 @@
 BOOTSTRAP="$TF_DIR/bootstrap"
 INFRA="$TF_DIR/infra"
 PLATFORM="$TF_DIR/platform"
+APP="$TF_DIR/app"
+# The project's own root takes part only when it is configured. Decided once, here: every later step asks $with_app.
+with_app=false
+[ -f "$APP/terraform.tfvars" ] && with_app=true

 # ---------- 0. Preconditions: everything that would otherwise fail in the middle of a 20-minute apply ----------
 log "Checks"
@@ -28,13 +34,20 @@
 project=$(tfvar "$BOOTSTRAP/terraform.tfvars" project_name)
 owner=$(tfvar "$BOOTSTRAP/terraform.tfvars" owner)
 region=$(tfvar "$BOOTSTRAP/terraform.tfvars" region)
-for dir in "$INFRA" "$PLATFORM"; do
+roots_to_compare=("$INFRA" "$PLATFORM")
+[ "$with_app" = true ] && roots_to_compare+=("$APP")
+for dir in "${roots_to_compare[@]}"; do
   for name in project_name owner region; do
     [ "$(tfvar "$dir/terraform.tfvars" "$name")" = "$(tfvar "$BOOTSTRAP/terraform.tfvars" "$name")" ] \
       || fail "$name differs in $dir/terraform.tfvars and terraform/bootstrap/terraform.tfvars"
   done
 done
 info "project: $project, owner: $owner, region: $region"
+if [ "$with_app" = true ]; then
+  info "the project's own root (terraform/app) is configured: it is built after the platform"
+else
+  info "no terraform/app/terraform.tfvars: the platform only"
+fi

 # Without an access entry for you, kubectl gets 401 after the apply (md 7). SSO session ARNs look
 # different from the role ARN in the tfvars, so only a warning.
@@ -67,6 +80,21 @@
   info "gh is not available: github_oidc_subject_prefix is not compared with GitHub"
 fi

+# The app root's settings that must agree with the other roots. Checked now, not after a 20-minute infra apply.
+if [ "$with_app" = true ]; then
+  # The deploy roles trust the same GitHub subject as the CI roles of infra
+  [ "$(tfvar "$APP/terraform.tfvars" github_oidc_subject_prefix)" = "$oidc_prefix" ] \
+    || fail "github_oidc_subject_prefix differs in terraform/app and terraform/infra: the deploy roles would refuse GitHub's tokens"
+  # CloudFront reaches the API through a VPC origin: that needs an INTERNAL load balancer (notes: phase C3b)
+  grep -Eq '^[[:space:]]*scheme[[:space:]]*=[[:space:]]*"internal"' "$PLATFORM/terraform.tfvars" \
+    || fail "the app needs the platform's Gateway internal: set gateway.scheme = \"internal\" in terraform/platform/terraform.tfvars"
+  # kubectl in the deploy build: within one minor version of the cluster (Kubernetes' version skew policy)
+  k8s_minor=$(tfvar "$INFRA/terraform.tfvars" kubernetes_version)
+  kubectl_version=$(tfvar "$APP/terraform.tfvars" kubectl_version)
+  [[ "$kubectl_version" == "v$k8s_minor."* ]] \
+    || warn "kubectl_version $kubectl_version (terraform/app) is not a $k8s_minor patch: the deploy build may not fit the cluster"
+fi
+
 # Elastic IPs: one per NAT gateway, and the quota (5 per region by default) is shared by the whole AWS account.
 # Ours (tag Project) do not count: on a re-run they already exist.
 nat_count=$(tfvar_raw "$INFRA/terraform.tfvars" az_count)
@@ -115,8 +143,10 @@
 bucket=$(tf bootstrap output -raw state_bucket_name)

 # ---------- Switch infra and platform to the remote state ----------
-log "Remote state for infra and platform (bucket from the bootstrap output)"
-for root in infra platform; do
+remote_roots=(infra platform)
+[ "$with_app" = true ] && remote_roots+=(app)
+log "Remote state for ${remote_roots[*]} (bucket from the bootstrap output)"
+for root in "${remote_roots[@]}"; do
   dir="$TF_DIR/$root"
   if [ -f "$dir/backend_override.tf" ]; then
     # Local mode is for plans only. If something was APPLIED in it, deleting the override would lose
@@ -169,14 +199,31 @@
 kubectl -n gateway wait "gateway/$gateway" --for=condition=Programmed --timeout=10m
 address=$(kubectl -n gateway get gateway "$gateway" -o jsonpath='{.status.addresses[0].value}')

-# ---------- 5. Summary ----------
+# ---------- 5. app: the project's own AWS parts (only with terraform/app/terraform.tfvars) ----------
+# After the platform, because it READS what the platform made: the cluster (data "aws_eks_cluster") and the
+# Gateway's NLB (data "aws_lb", by the LB controller's tags). The NLB exists once the Gateway is Programmed.
+if [ "$with_app" = true ]; then
+  app_cluster=$(tfvar "$APP/terraform.tfvars" cluster_name)
+  [ "$app_cluster" = "$cluster" ] \
+    || fail "cluster_name in terraform/app/terraform.tfvars ($app_cluster) differs from the infra output ($cluster)"
+  info "the app root takes 20-30 minutes: RDS ~10, the CloudFront distribution and its VPC origin 10-15"
+  tf_apply app
+  info "elapsed: $(elapsed)"
+fi
+
+# ---------- 6. Summary ----------
 log "Done in $(elapsed)"
 kubectl get nodes -o wide
 echo
 echo "Pods that are not Running / Completed (should be empty):"
 kubectl get pods -A --field-selector=status.phase!=Running,status.phase!=Succeeded
 echo
-info "Gateway '$gateway': http://$address  (DNS of a new NLB can take a few minutes)"
+if [ "$(gateway_scheme "$gateway")" = "internal" ]; then
+  # An internal NLB has private addresses only: it answers only inside the VPC (the smoke test calls it from a pod)
+  info "Gateway '$gateway': http://$address  (internal: reachable only inside the VPC)"
+else
+  info "Gateway '$gateway': http://$address  (DNS of a new NLB can take a few minutes)"
+fi
 # The optional stacks have no public endpoint: how to reach them (the commands are Terraform outputs)
 if [ "$(tfvar_raw "$PLATFORM/terraform.tfvars" enable_observability)" = "true" ]; then
   info "Grafana: $(tf platform output -raw grafana_port_forward)   (user admin, password: terraform -chdir=terraform/platform output -raw grafana_admin_password)"
@@ -184,4 +231,8 @@
 if [ "$(tfvar_raw "$PLATFORM/terraform.tfvars" enable_gitops)" = "true" ]; then
   info "Argo CD: $(tf platform output -raw argocd_port_forward)   (user admin, password: $(tf platform output -raw argocd_admin_password_command))"
 fi
+if [ "$with_app" = true ]; then
+  info "The app: $(tf app output -raw frontend_url)   (empty until the first deploy, phase F)"
+  info "Django admin password: aws secretsmanager get-secret-value --secret-id $(tf app output -raw app_secret_name) --query SecretString --output text | jq -r .DJANGO_SUPERUSER_PASSWORD"
+fi
 info "Next: ./scripts/smoke-test.sh, and at the end ./scripts/teardown.sh"
```

`scripts/teardown.sh`

```diff
--- before
+++ after
@@ -4,6 +4,9 @@
 # The order matters: what a controller created must be deleted while that controller still runs.
 #
 #   1. GitHub CI off (CI_AWS_ENABLED=false, secrets deleted)
+#  1b. terraform destroy app           -> (if the project's root has a state) the project's AWS parts FIRST, while
+#                                          what they read still exists: the cluster, the Gateway's NLB (the VPC
+#                                          origin), the VPC (RDS). The reverse of the build order. ~20-30 minutes
 #   2. Argo CD applications deleted     -> (if GitOps is on) Argo CD deletes what it deployed, and cannot recreate it
 #      project namespaces deleted       -> PVCs (EBS CSI deletes the volumes), LoadBalancer Services
 #                                          and routes (the LB controller deletes the load balancers)
@@ -16,9 +19,11 @@
 #   7. terraform destroy infra
 #   8. bootstrap: prevent_destroy switched off by a temporary override file, then destroy (bucket emptied)
 #   9. local: kubeconfig entry removed, backend_override.tf copied back (local mode again, backend.hcl stays)
+#      (infra, platform, and app if it has one)
 #  10. report: what still costs money (instances, volumes, NAT gateways, Elastic IPs, load balancers)
 #
-# ONE confirmation at the start (type the project name), then it runs on its own (~20-25 minutes).
+# ONE confirmation at the start (type the project name), then it runs on its own (~20-25 minutes; with the
+# app root ~45-55: CloudFront with a VPC origin and RDS are slow to delete).
 # Safe to run again after a failure: every step skips what is already gone.
 #
 # Usage:  ./scripts/teardown.sh
@@ -75,6 +80,34 @@
 cluster_exists=false
 aws eks describe-cluster --name "$cluster" --region "$region" > /dev/null 2>&1 && cluster_exists=true

+# The state bucket: every destroy below needs it (the app root's state too). Looked up once, here.
+bucket_exists=false
+if [ -f "$TF_DIR/infra/backend.hcl" ]; then
+  bucket=$(tfvar "$TF_DIR/infra/backend.hcl" bucket)
+  aws s3api head-bucket --bucket "$bucket" > /dev/null 2>&1 && bucket_exists=true
+fi
+
+# ---------- 1b. app: the project's own AWS parts, before anything they read is deleted ----------
+# The app root READS the cluster, the Gateway's NLB and the VPC (data sources), and builds on them: RDS in the
+# private subnets, a CloudFront VPC origin on the NLB, an ingress rule on the cluster security group, an access
+# entry and a Pod Identity association in the cluster. So it goes first:
+#   - its data sources must still find the cluster and the NLB, or its destroy cannot even plan;
+#   - RDS and the CloudFront VPC origin's network interfaces would block the VPC delete (step 7);
+#   - a VPC origin pointing at a deleted NLB is a CloudFront error we never want to debug.
+app_has_state=false
+if [ -f "$TF_DIR/app/backend.hcl" ] && [ "$bucket_exists" = true ]; then
+  tf app init -input=false -reconfigure -backend-config=backend.hcl > /dev/null
+  [ -n "$(tf app state list 2> /dev/null)" ] && app_has_state=true
+fi
+if [ "$app_has_state" = true ]; then
+  [ "$cluster_exists" = true ] \
+    || fail "terraform/app still has resources, but the cluster is gone: its data sources cannot plan a destroy. Notes: phase C6, \"When the app root cannot be destroyed\""
+  log "1b. terraform destroy: app (RDS, CloudFront and its VPC origin, secrets, roles: ~20-30 minutes)"
+  tf app destroy -input=false -auto-approve
+else
+  log "1b. app: no state (or no app root), skipped"
+fi
+
 if [ "$cluster_exists" = true ]; then
   aws eks update-kubeconfig --name "$cluster" --region "$region" --alias "$cluster" > /dev/null

@@ -148,12 +181,6 @@
 done

 # ---------- 5. platform ----------
-bucket_exists=false
-if [ -f "$TF_DIR/infra/backend.hcl" ]; then
-  bucket=$(tfvar "$TF_DIR/infra/backend.hcl" bucket)
-  aws s3api head-bucket --bucket "$bucket" > /dev/null 2>&1 && bucket_exists=true
-fi
-
 if [ "$cluster_exists" = true ] && [ "$bucket_exists" = true ]; then
   log "5. terraform destroy: platform"
   tf platform init -input=false -reconfigure -backend-config=backend.hcl > /dev/null
@@ -237,10 +264,11 @@
 kubectl config delete-cluster "$cluster_arn" > /dev/null 2>&1 || true
 kubectl config delete-user "$cluster_arn" > /dev/null 2>&1 || true
 info "kubeconfig entries of $cluster removed"
-for root in infra platform; do
+for root in infra platform app; do
+  [ -f "$TF_DIR/$root/backend_override.tf.example" ] || continue # app: only in a project repository
   cp "$TF_DIR/$root/backend_override.tf.example" "$TF_DIR/$root/backend_override.tf"
 done
-info "backend_override.tf copied back in infra and platform: local mode (plans only)."
+info "backend_override.tf copied back (infra, platform, app if it exists): local mode (plans only)."
 info "backend.hcl stays: the bucket name is deterministic, the next apply-all.sh creates the same bucket."
 info "Before a local plan: terraform init -reconfigure (in terraform/infra or terraform/platform)."

@@ -267,6 +295,11 @@
   --query 'Addresses[].AllocationId' --output text)"
 report "load balancers" "$(lbc_load_balancers)"
 report "EKS cluster" "$(aws eks list-clusters --region "$region" --query "clusters[?@=='$cluster']" --output text)"
+# The app root's slow and expensive parts, by their names (terraform/app: <project>-db, "<project>: ..." comment)
+report "RDS instances" "$(aws rds describe-db-instances --region "$region" \
+  --query "DBInstances[?starts_with(DBInstanceIdentifier, '$project-')].DBInstanceIdentifier" --output text)"
+report "CloudFront distributions" "$(aws cloudfront list-distributions \
+  --query "DistributionList.Items[?starts_with(Comment, '$project:')].Id" --output text)"
 [ "$leftovers" = 0 ] && info "nothing that costs money"

 # The cost guardian's own resources (Component=cost-guardian) are left out: they stay on purpose
```

`scripts/smoke-test.sh`

```diff
--- before
+++ after
@@ -3,7 +3,8 @@
 # Does the platform work? A test without any project, after ./scripts/apply-all.sh.
 # Everything is created in temporary namespaces and deleted at the end (also after a failure).
 #
-#   1. traffic:   HTTPRoute -> public Gateway -> Envoy -> NLB (LB controller) -> pod       (md 13.5)
+#   1. traffic:   HTTPRoute -> Gateway -> Envoy -> NLB (LB controller) -> pod              (md 13.5)
+#                 a public NLB is called from here; an INTERNAL one (no public address) from a pod in the cluster
 #   2. isolation: a namespace WITHOUT gateway-access=true cannot attach a route            (md 13.6)
 #   3. storage:   PVC -> gp3 StorageClass -> EBS CSI driver (its Pod Identity role) -> pod (md 9.6)
 #   4. Karpenter: a pod that may only run on a Karpenter node -> a new EC2 node           (md 13.4)
@@ -63,7 +64,23 @@
 kubectl create namespace "$NS_DENIED"

 # ---------- 1. Traffic through the Gateway ----------
-log "1. Traffic: http://$address with Host: $HOST"
+# An internal NLB has only private addresses: this laptop cannot reach it. Then the request is sent from a
+# short-lived pod inside the VPC instead (lib/common.sh: gateway_scheme reads the setting from the cluster).
+scheme=$(gateway_scheme "$gateway")
+gateway_http_code() {
+  if [ "$scheme" = "internal" ]; then
+    # busybox wget: -S prints the response headers (to stderr), the status line is "HTTP/1.1 200 OK"
+    kubectl -n "$NS" run "probe-$RANDOM" --image="$IMAGE_TOOLS" --restart=Never --rm -i --quiet \
+      -- wget -S -q -O /dev/null --header "Host: $HOST" "http://$address/" 2>&1 \
+      | awk '/HTTP\// { code = $2 } END { print code }' || true
+  else
+    curl -s -o /dev/null -w '%{http_code}' -H "Host: $HOST" "http://$address/" || true
+  fi
+}
+
+where="from here"
+[ "$scheme" = "internal" ] && where="from a pod (internal NLB)"
+log "1. Traffic: http://$address with Host: $HOST, $where"
 kubectl apply -n "$NS" -f - << EOF2
 apiVersion: apps/v1
 kind: Deployment
@@ -100,7 +117,7 @@

 code=""
 for _ in $(seq 1 30); do # up to 5 minutes: route config, NLB targets, DNS
-  code=$(curl -s -o /dev/null -w '%{http_code}' -H "Host: $HOST" "http://$address/" || true)
+  code=$(gateway_http_code)
   [ "$code" = "200" ] && break
   sleep 10
 done
```

`scripts/lib/common.sh`

```diff
--- before
+++ after
@@ -105,4 +105,13 @@
     warn "the CI copy of terraform/infra/terraform.tfvars is OUTDATED: CI plans with the old values."
     warn "Update it when you are ready: ./scripts/github-ci-secrets.sh"
   fi
-}
\ No newline at end of file
+}
+
+# ---------- The Gateway's load balancer ----------
+# gateway_scheme <gateway>: "internet-facing" or "internal", read from the annotation on the LoadBalancer Service
+# that Envoy Gateway made for this Gateway (the platform's EnvoyProxy sets it from gateway.scheme in the tfvars).
+# Asked from the cluster, not guessed from the DNS name: the cluster has the setting the NLB was made with.
+gateway_scheme() {
+  kubectl -n envoy-gateway-system get services -l "gateway.envoyproxy.io/owning-gateway-name=$1" \
+    -o jsonpath='{.items[0].metadata.annotations.service\.beta\.kubernetes\.io/aws-load-balancer-scheme}'
+}
```

## Phase D1: the app's place in the cluster (namespace, deploy rights, values from Terraform)

Phase D gives the app root its first objects **inside** the cluster. It is split in two: **D1** (here) the
namespace, the rights of the deploy build and a ConfigMap; **D2** External Secrets, which copies the two secrets into
the namespace.

### Why these are made by Terraform, not by the deploy

The deploy (the CodeBuild build of C5b, filled in phase F) runs after every merge with the rights of the group
`helpdesk-deployers`. Whatever it can create, a bad commit can change. So everything that decides **what the
deploy may do** is made here, by a reviewed Terraform apply from my machine:

| Object                                 | Made by               | Why there                                                                                          |
| -------------------------------------- | --------------------- | -------------------------------------------------------------------------------------------------- |
| the namespace and its labels           | Terraform (D1)        | the labels are rules: `gateway-access` lets routes in, `pod-security` refuses unsafe pods          |
| the Role and the RoleBinding           | Terraform (D1)        | the deploy must not be able to give itself more rights                                             |
| the ConfigMap `from-terraform`         | Terraform (D1)        | its values exist only in this root's AWS resources (the database's address, the CloudFront domain) |
| the Secrets                            | External Secrets (D2) | nobody types or reads them: copied from Secrets Manager                                            |
| Deployment, Service, HTTPRoute, Job... | the deploy (E, F)     | they change with every release                                                                     |

### What was added

| File           | What                                                                                                      |
| -------------- | --------------------------------------------------------------------------------------------------------- |
| `versions.tf`  | the `kubernetes` and `helm` providers (`~> 3.0`, like the platform root)                                  |
| `providers.tf` | how Terraform logs in to the cluster: the same `aws eks get-token` login as the platform root             |
| `namespace.tf` | the `helpdesk` namespace with its labels; the `deployer` Role and its binding to the group; the ConfigMap |

| Decision                | Chosen                                                                                                              | Rejected, and why                                                                                                                                                         |
| ----------------------- | ------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Who makes the namespace | Terraform                                                                                                           | the deploy (`kubectl create namespace`): it would need the right to create namespaces, a cluster-wide right, and it could leave the labels off or change them             |
| Pod security            | `restricted` enforced on the namespace                                                                              | `baseline`: it still lets a pod run as root; no label: anything the cluster allows. The image already runs as user 10001, so the cost is a few lines in the manifests (E) |
| The deploy's rights     | a Role listing exactly the app's object types, `kubectl apply`'s verbs on them, read-only on what the rollout makes | the built-in `edit` ClusterRole: no `HTTPRoute` (a CRD), but every Secret of the namespace readable; `admin`: it may also change RoleBindings                             |
| Secrets                 | no right at all for the deploy                                                                                      | read access "to check them": a deploy that can read secrets can leak them in its log                                                                                      |
| Values from AWS         | a ConfigMap written by Terraform, read whole by the Deployment (`envFrom`)                                          | in the Kustomize files: the database's address changes with every build of the lab; GitHub variables + a sync script: a second copy that goes stale                       |
| TLS to the database     | `PGSSLMODE=require` (encrypted)                                                                                     | `verify-full` (also checks the certificate): needs the RDS CA bundle in the image, an open point for later; nothing: RDS would refuse the connection (`rds.force_ssl`)    |
| `DJANGO_ALLOWED_HOSTS`  | only the CloudFront domain                                                                                          | `*`: Django would answer for any Host header (host header attacks in password reset links, cache poisoning)                                                               |
| The provider login      | the same as the platform root: `aws eks get-token`, no stored token                                                 | a kubeconfig file: a second login to keep in sync, and Terraform would depend on what my kubeconfig points at                                                             |

**A known limit:** the Role lets the deploy change ConfigMaps, so it could overwrite `from-terraform` too (RBAC
cannot say "every ConfigMap except this one" without listing the others by name). The next `terraform apply` puts
the values back, and the plan shows the difference: a drift that is visible, not a hidden right.

**The kubelet's probes and `ALLOWED_HOSTS`:** a probe sends the pod's IP as the Host, which is not the CloudFront
domain. That is fine: the app's `HealthCheckMiddleware` is the first middleware and answers `/healthz` and `/readyz`
before Django's host check.

### How it works

**The labels are the rules.** The platform's Gateway lets routes in only from namespaces with `gateway-access=true`
(the template's isolation, smoke test 2). The Pod Security admission refuses any pod that does not meet
`restricted`, at creation, with a message that names the missing field:

```hcl
labels = {
  "gateway-access"                             = "true"
  "pod-security.kubernetes.io/enforce"         = "restricted"
  "pod-security.kubernetes.io/enforce-version" = "latest"
}
```

**From AWS role to Kubernetes rights:** three links, made in three places:

```text
CodeBuild role (deploy.tf) ──access entry──► group "helpdesk-deployers" ──RoleBinding──► Role "deployer" (namespace.tf)
```

```hcl
subject {
  api_group = "rbac.authorization.k8s.io"
  kind      = "Group"
  name      = local.deploy_k8s_group # "helpdesk-deployers", the access entry's group
}
```

**The ConfigMap:** the keys are the environment variables `settings.py` reads; the Deployment (E) takes them all
with `envFrom`. The database password is not here: it comes as a Secret (D2).

```hcl
data = {
  DB_HOST                     = aws_db_instance.this.address
  DB_PORT                     = tostring(aws_db_instance.this.port)
  DB_NAME                     = aws_db_instance.this.db_name
  PGSSLMODE                   = "require"
  DJANGO_ALLOWED_HOSTS        = aws_cloudfront_distribution.frontend.domain_name
  DJANGO_CSRF_TRUSTED_ORIGINS = "https://${aws_cloudfront_distribution.frontend.domain_name}"
}
```

**Plan needs the cluster:** the `kubernetes` provider talks to the cluster during the plan, like the platform root.
Offline only `validate` works, as before.

### The code, with its comments

`terraform/app/namespace.tf`

```hcl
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
```

`terraform/app/providers.tf` (whole: the cluster login is new)

```hcl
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

# ==========================================================================================
# How Terraform logs in to the cluster: exactly like terraform/platform/providers.tf.
# Every request gets a fresh token from `aws eks get-token`, made from the CURRENT AWS identity (me, locally).
# No stored token or kubeconfig file. The cluster comes from cluster.tf (data "aws_eks_cluster").
# ==========================================================================================
locals {
  cluster_auth = {
    host = data.aws_eks_cluster.this.endpoint
    # Trust the API server's TLS certificate: the cluster's own CA, not the operating system's list.
    cluster_ca_certificate = base64decode(data.aws_eks_cluster.this.certificate_authority[0].data)
    exec = {
      api_version = "client.authentication.k8s.io/v1beta1"
      command     = "aws"
      args        = ["eks", "get-token", "--cluster-name", var.cluster_name, "--region", var.region]
    }
  }
}

provider "kubernetes" {
  host                   = local.cluster_auth.host
  cluster_ca_certificate = local.cluster_auth.cluster_ca_certificate

  exec {
    api_version = local.cluster_auth.exec.api_version
    command     = local.cluster_auth.exec.command
    args        = local.cluster_auth.exec.args
  }
}

# helm provider 3.x: `kubernetes` is an attribute (an object), not a block
provider "helm" {
  kubernetes = local.cluster_auth
}
```

`terraform/app/versions.tf` (whole: `kubernetes` and `helm` are new)

```hcl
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
```

## Phase D2: External Secrets (the secrets reach the namespace)

The two secrets live in AWS Secrets Manager: the database login (kept and rotated by RDS, C2) and the app's own
(`helpdesk/app`, C4). The pods need them as environment variables. External Secrets Operator (ESO) is the bridge:
it reads Secrets Manager with its Pod Identity role (C5a) and writes ordinary Kubernetes Secrets in `helpdesk`.

```text
Secrets Manager                      External Secrets (namespace external-secrets)          helpdesk namespace
  rds!db-...   {username, password} ──► SecretStore "aws-secrets-manager" ──► ExternalSecret ──► Secret db-credentials
  helpdesk/app {DJANGO_SECRET_KEY,   ──►   (the controller's Pod Identity  ──► ExternalSecret ──► Secret app-secrets
                DJANGO_SUPERUSER_...}       role: read two ARNs only)
```

### What was added

| File                                             | What                                                                              |
| ------------------------------------------------ | --------------------------------------------------------------------------------- |
| `external-secrets.tf`                            | the operator's namespace, the operator (public chart), our chart's release        |
| `charts/app-secrets/` (Chart, values, templates) | the SecretStore and the two ExternalSecrets; test values for the CI's `helm lint` |
| `variables.tf`                                   | `external_secrets_chart_version`: an exact version                                |
| `terraform.tfvars.example`                       | the version, with the command that finds the newest                               |

| Decision                              | Chosen                                                                      | Rejected, and why                                                                                                                                                                                            |
| ------------------------------------- | --------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| How the secrets reach the pods        | External Secrets: Secrets Manager → Kubernetes Secret, refreshed every hour | the Secrets Store CSI driver: mounts files, the app reads environment variables; the deploy reading Secrets Manager and running `kubectl create secret`: the deploy would hold the passwords (D1 forbids it) |
| Where ESO is installed                | the app root                                                                | the template's platform root: a template change for one project; it can move there when a second project needs it                                                                                            |
| SecretStore or ClusterSecretStore     | a namespaced `SecretStore` in `helpdesk`                                    | a `ClusterSecretStore`: any namespace could read the two secrets through it                                                                                                                                  |
| The SecretStore's login               | none written: the controller's own Pod Identity credentials                 | a stored access key in a Kubernetes Secret: a long-lived key, the thing Pod Identity exists to avoid                                                                                                         |
| SecretStore and ExternalSecrets as    | a small local chart (`charts/app-secrets`), with `chartHash`                | `kubernetes_manifest`: it checks the CRDs at plan time, before the operator has installed them (the template's Karpenter and Gateway reason); the Kustomize files: the RDS secret's ARN is known only here   |
| The database secret's keys            | listed one by one (`username` → `DB_USER`, `password` → `DB_PASSWORD`)      | `dataFrom.extract`: RDS's JSON has other keys too (`engine`, `host` in some versions) and its names are not the ones `settings.py` reads                                                                     |
| The app secret's keys                 | `dataFrom.extract`: every key of `helpdesk/app`                             | listing them: a new key in `secrets.tf` would need a chart change too                                                                                                                                        |
| `refreshInterval`                     | `1h`                                                                        | very short (a minute): a Secrets Manager API call per minute per secret, for values that change every 7 days at most                                                                                         |
| Where ESO's pods run                  | the Karpenter nodes (`node-role=apps`)                                      | the system nodes: full (at most 17 pods each; "Too many pods" in live test 2)                                                                                                                                |
| The operator namespace's pod security | `enforce: baseline`, `warn: restricted`                                     | `enforce: restricted` without having seen the chart's pods pass: a failed install in the live phase; nothing: a privileged pod would be allowed                                                              |
| The chart version                     | an exact version in the tfvars, checked by a regex                          | a range or none: a new chart version would arrive unseen, with every `terraform apply`                                                                                                                       |

**Open points for later phases:**

- **The pods and a rotated password:** ESO updates the Secret within an hour of a rotation, but a pod reads its
  environment only at start. Phase E decides how the backend notices (a restart; a lab session is shorter than the
  7-day rotation, so it does not hit us now).
- **`enforce: restricted` for the operator:** if the live phase shows no warning at install, the namespace moves up
  to `restricted`.

### How it works

**Two releases, in order.** The operator brings the CRDs and a webhook that checks every SecretStore and
ExternalSecret. Our chart can install only after both exist and run, so the first release waits for its pods
(`wait = true`) and the second depends on it:

```hcl
resource "helm_release" "external_secrets" {
  # ...
  wait       = true
  depends_on = [module.external_secrets_role] # the Pod Identity association before the pods start
}

resource "helm_release" "app_secrets" {
  # ...
  depends_on = [helm_release.external_secrets]
}
```

**The names that must match** (three places, three phases):

| Name                                    | Set in                    | Used by                                            |
| --------------------------------------- | ------------------------- | -------------------------------------------------- |
| namespace `external-secrets`            | `iam.tf` locals (C5a)     | the association, the namespace here                |
| ServiceAccount `external-secrets`       | `iam.tf` locals (C5a)     | the association, the chart's `serviceAccount.name` |
| Secrets `db-credentials`, `app-secrets` | `charts/app-secrets` (D2) | the Deployment's `envFrom` (phase E)               |

**A database key, mapped:** the remote secret is JSON; `property` picks one key of it, `secretKey` names it in the
Kubernetes Secret, the same name the app reads:

```yaml
data:
  - secretKey: DB_USER
    remoteRef:
      key: arn:aws:secretsmanager:...:secret:rds!db-...
      property: username
```

**Checked before the commit:** `terraform validate`; the chart's YAML parsed with the templates replaced by test
values. The CI's `helm-charts` job runs `helm lint` and `helm template` on it with `ci/test-values.yaml`.

**Checked against the chart version we install (3.0.0, the newest on 2026-12-19),** because a new major version can
rename values or drop an API version:

```bash
# Do our values still exist? installCRDs, serviceAccount.create/name, nodeSelector, webhook/certController.nodeSelector
helm show values external-secrets/external-secrets --version 3.0.0 \
  | grep -nE '^(installCRDs|serviceAccount|nodeSelector|webhook|certController):|^  (create|name|nodeSelector):'
# Which API versions does the SecretStore CRD serve? The CRDs are templates here (installCRDs), so
# `helm show crds` prints nothing: render the chart and look in the CRD's own section.
helm template x external-secrets/external-secrets --version 3.0.0 > /tmp/eso-3.0.0.yaml
sed -n '/name: secretstores.external-secrets.io/,/^---/p' /tmp/eso-3.0.0.yaml \
  | grep -E 'name: v[0-9][a-z0-9]*$|served:|storage:'
```

Result: every value is there; the SecretStore CRD serves **only `v1`** (`served: true`, `storage: true`): the old
`v1beta1` is gone, so manifests still written for `v1beta1` would be refused. Our chart uses `v1`.

### The code, with its comments

`terraform/app/external-secrets.tf`

```hcl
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
```

`terraform/app/charts/app-secrets/Chart.yaml`

```yaml
apiVersion: v2
name: app-secrets
description: The app's SecretStore and ExternalSecrets (Terraform installs it after the External Secrets CRDs)
type: application
version: 0.1.0
```

`terraform/app/charts/app-secrets/values.yaml`

```yaml
# Every value comes from Terraform (terraform/app/external-secrets.tf). Empty here on purpose: the templates use
# `required`, so a missing value fails the install with a clear message instead of an ExternalSecret that never syncs.
region: ""
# The database password's secret: made and rotated by RDS (database.tf), its name is rds!db-<id>, so the ARN
dbSecretArn: ""
# The app's own secret (secrets.tf): helpdesk/app
appSecretName: ""
# How often External Secrets reads Secrets Manager again (a rotated value reaches the Kubernetes Secret)
refreshInterval: ""
```

`terraform/app/charts/app-secrets/ci/test-values.yaml`

```yaml
# Test values for CI only (helm lint / helm template in .github/workflows/terraform-pr.yml).
# The real values come from Terraform (terraform/app/external-secrets.tf); values.yaml stays empty on purpose.
region: eu-west-1
dbSecretArn: arn:aws:secretsmanager:eu-west-1:123456789012:secret:rds!db-0a1b2c3d-AbCdEf
appSecretName: my-project/app
refreshInterval: 1h
```

`terraform/app/charts/app-secrets/templates/secretstore.yaml`

```yaml
# WHERE the secrets come from: AWS Secrets Manager in our region.
# No `auth` block: External Secrets uses its own controller's credentials, the Pod Identity role of
# terraform/app/iam.tf, which may read exactly two secrets. A namespaced SecretStore: only ExternalSecrets in
# THIS namespace can use it.
apiVersion: external-secrets.io/v1
kind: SecretStore
metadata:
  name: aws-secrets-manager
spec:
  provider:
    aws:
      service: SecretsManager
      region: {{ required "region is required" .Values.region | quote }}
```

`terraform/app/charts/app-secrets/templates/externalsecret-db.yaml`

```yaml
# The database login: two keys of the secret RDS keeps (JSON: username, password) become two keys of the
# Kubernetes Secret "db-credentials", named like the environment variables settings.py reads.
apiVersion: external-secrets.io/v1
kind: ExternalSecret
metadata:
  name: db-credentials
spec:
  refreshInterval: {{ required "refreshInterval is required" .Values.refreshInterval | quote }}
  secretStoreRef:
    name: aws-secrets-manager
    kind: SecretStore
  target:
    name: db-credentials
    # Owner: the Secret belongs to this ExternalSecret and is deleted with it
    creationPolicy: Owner
  data:
    - secretKey: DB_USER
      remoteRef:
        key: {{ required "dbSecretArn is required" .Values.dbSecretArn | quote }}
        property: username
    - secretKey: DB_PASSWORD
      remoteRef:
        key: {{ .Values.dbSecretArn | quote }}
        property: password
```

`terraform/app/charts/app-secrets/templates/externalsecret-app.yaml`

```yaml
# The app's own secrets: every key of the JSON in helpdesk/app (DJANGO_SECRET_KEY, DJANGO_SUPERUSER_PASSWORD)
# becomes a key of the Kubernetes Secret "app-secrets". dataFrom.extract: the keys are not listed here, so a
# new key in secrets.tf needs no change in this chart.
apiVersion: external-secrets.io/v1
kind: ExternalSecret
metadata:
  name: app-secrets
spec:
  refreshInterval: {{ required "refreshInterval is required" .Values.refreshInterval | quote }}
  secretStoreRef:
    name: aws-secrets-manager
    kind: SecretStore
  target:
    name: app-secrets
    creationPolicy: Owner
  dataFrom:
    - extract:
        key: {{ required "appSecretName is required" .Values.appSecretName | quote }}
```

`terraform/app/variables.tf` (D2 part)

```hcl
# ---------- External Secrets (phase D2) ----------
variable "external_secrets_chart_version" {
  description = "Version of the external-secrets Helm chart (charts.external-secrets.io), e.g. 1.2.0."
  type        = string

  validation {
    condition     = can(regex("^[0-9]+\\.[0-9]+\\.[0-9]+$", var.external_secrets_chart_version))
    error_message = "external_secrets_chart_version must be an exact version like 1.2.0 (no range, no v)."
  }
}
```

`terraform/app/terraform.tfvars.example` (D2 part)

```hcl
# ---------- External Secrets (phase D2) ----------
# The newest version (it must serve the external-secrets.io/v1 API: chart 0.17 or newer; 3.0.0 serves only v1):
#   helm repo add external-secrets https://charts.external-secrets.io && helm search repo external-secrets/external-secrets
external_secrets_chart_version = "3.0.0"
```

## Phase E1: the backend's manifests (Kustomize)

The objects the deploy build (C5b, filled in F) applies with every release: the backend's Deployment and what it
needs around it. Plain YAML, held together by a `kustomization.yaml`; no templates (guide 12: our own app →
Kustomize). Phase E is split: **E1** (here) the running backend; **E2** the database migration Job; **E3** a CI
check (kubeconform) for these files.

```text
k8s/apps/helpdesk/
├── kustomization.yaml   the list, the namespace, the common label
├── serviceaccount.yaml  the backend's identity: no API token mounted
├── deployment.yaml      2 pods, restricted pod security, probes, resources
├── service.yaml         backend:80 -> the pods' :8080
├── httproute.yaml       /api on the platform's Gateway -> backend:80
└── pdb.yaml             a node drain takes at most one pod at a time
```

**What the pods get, and from where** (all made before the deploy, by Terraform):

| Environment variable                                                                                | From                                    | Phase |
| --------------------------------------------------------------------------------------------------- | --------------------------------------- | ----- |
| `DB_HOST`, `DB_PORT`, `DB_NAME`, `PGSSLMODE`, `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS` | ConfigMap `from-terraform` (`envFrom`)  | D1    |
| `DB_USER`, `DB_PASSWORD`                                                                            | Secret `db-credentials` (`envFrom`)     | D2    |
| `DJANGO_SECRET_KEY`                                                                                 | Secret `app-secrets`, this one key only | D2    |
| `WEB_CONCURRENCY`                                                                                   | the Deployment itself                   | E1    |

### The decisions

| Decision                    | Chosen                                                                                 | Rejected, and why                                                                                                                                      |
| --------------------------- | -------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Where the files are         | `k8s/apps/helpdesk/`, `namespace: helpdesk` (the folder's name)                        | a folder of its own outside `k8s/apps`: the template's GitOps rules (one folder = one namespace) would not fit if the project ever switched to Argo CD |
| The image in git            | only a name (`image: backend`); the deploy sets registry and tag                       | the full ECR address: the registry's name has the account ID in it, and this repository is public                                                      |
| Replicas                    | 2, `maxUnavailable: 0`, `maxSurge: 1`                                                  | 1: every rollout and every node replacement is an outage; an HPA: a lab with one user, the next step after the live test                               |
| `app-secrets` in the server | only `DJANGO_SECRET_KEY` (`secretKeyRef`)                                              | `envFrom` the whole Secret: the admin's password would be in every server process's environment, for no use                                            |
| Probes                      | readiness `/readyz` (checks the database), liveness `/healthz` (does not)              | the database in the liveness probe: a short database outage would restart every pod at once, making the outage longer                                  |
| CPU and memory              | requests 250m / 256Mi, a memory limit of 512Mi, no CPU limit                           | a CPU limit: throttles a pod even when the node is idle; no memory limit: a leak can take the whole node                                               |
| Pod security                | every `restricted` field set; `readOnlyRootFilesystem`, `/tmp` as a small `emptyDir`   | the minimum to pass `restricted`: a writable root filesystem lets an attacker change the code at runtime                                               |
| The API token               | `automountServiceAccountToken: false` on the ServiceAccount and the pod                | the default (mounted): a broken pod would hand its Kubernetes token to whoever broke it                                                                |
| A clean stop                | `preStop: sleep 5` (the native action) + gunicorn's 20 s graceful timeout < 30 s grace | no preStop: Envoy may still send a request to a pod that is already closing (a 502); `sleep` in a shell: the slim image needs no shell for it          |
| Spreading                   | `topologySpreadConstraints` over zones, `ScheduleAnyway`                               | `DoNotSchedule`: if one zone has no room, the second pod would stay Pending                                                                            |
| The route                   | `PathPrefix: /api`, no `hostnames`                                                     | the CloudFront domain as hostname: it changes with every build; the Gateway is internal anyway (C3b)                                                   |
| PodDisruptionBudget         | `minAvailable: 1`                                                                      | none: Karpenter's consolidation could drain both pods' nodes at once                                                                                   |

### How it works

**Restricted pod security, field by field.** The namespace refuses a pod that misses any of these (D1); each is marked
`(restricted)` in `deployment.yaml`:

```yaml
securityContext: # the pod
  runAsNonRoot: true
  seccompProfile:
    type: RuntimeDefault
containers:
  - securityContext: # the container
      allowPrivilegeEscalation: false
      capabilities:
        drop: ["ALL"]
```

**Ready and alive are different questions.** Not ready (the database is down): Envoy stops sending traffic to the
pod, nothing restarts. Not alive (the process hangs): the kubelet restarts the container. The app answers both before
Django's host check (`HealthCheckMiddleware`), so the kubelet's IP as Host is fine (D1).

**A stop without lost requests:**

```text
pod deleted ─► removed from the endpoints (Envoy learns it within seconds)
            └► preStop: sleep 5 s ─► SIGTERM ─► gunicorn finishes running requests (≤ 20 s) ─► exit
                                                                       SIGKILL at 30 s only if it did not
```

**Checked before the commit:** `kubeconform -strict` against the Kubernetes 1.33 schemas (the Deployment, the
Service, the ServiceAccount, the PDB) and the Gateway API's schema from the CRDs catalog (the HTTPRoute): all valid.
Phase E3 runs the same check in CI on the Kustomize output.

### The code, with its comments

`k8s/apps/helpdesk/kustomization.yaml`

```yaml
# The backend's objects in the helpdesk namespace. The deploy build applies them (CodeBuild, phase F):
#   kustomize edit set image backend=<ECR registry>/helpdesk/backend:<commit SHA>   (the image: not in git,
#   the registry's address has the account ID in it)
#   kubectl apply -k k8s/apps/helpdesk
# NOT here, on purpose (Terraform made them, phases D1 and D2): the namespace and its labels, the deploy's Role,
# the ConfigMap from-terraform, the Secrets db-credentials and app-secrets.
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization

# The folder's name: the same rule as the template's GitOps folders (k8s/apps/README.md), so this folder would
# also work if the project ever switched to Argo CD.
namespace: helpdesk

# On every object, for kubectl get -l and for the deploy's --prune (only objects with this label are pruned).
# Not on the selectors: a Deployment's selector cannot be changed later.
labels:
  - pairs:
      app.kubernetes.io/part-of: helpdesk
    includeSelectors: false

resources:
  - serviceaccount.yaml
  - deployment.yaml
  - service.yaml
  - httproute.yaml
  - pdb.yaml
```

`k8s/apps/helpdesk/serviceaccount.yaml`

```yaml
# The backend's own identity in the cluster. It needs no Kubernetes API access and no AWS role (the database
# password arrives as a Secret, D2), so no token is mounted into its pods: nothing to steal from a broken pod.
apiVersion: v1
kind: ServiceAccount
metadata:
  name: backend
automountServiceAccountToken: false
```

`k8s/apps/helpdesk/deployment.yaml`

```yaml
# The Django backend (gunicorn on :8080). Every field that the namespace's "restricted" pod security asks for is
# marked (restricted): without it the pod is refused at creation (D1).
apiVersion: apps/v1
kind: Deployment
metadata:
  name: backend
  labels:
    app.kubernetes.io/name: backend
spec:
  # Two pods: one can be replaced (a rollout, a node going away) while the other answers.
  replicas: 2
  revisionHistoryLimit: 5
  selector:
    matchLabels:
      app.kubernetes.io/name: backend
  strategy:
    type: RollingUpdate
    rollingUpdate:
      # A new pod first, then an old one goes: never fewer than two ready pods during a rollout.
      maxUnavailable: 0
      maxSurge: 1
  template:
    metadata:
      labels:
        app.kubernetes.io/name: backend
    spec:
      serviceAccountName: backend
      automountServiceAccountToken: false
      # The Karpenter nodes: the two system nodes are full (the platform's rule, live test 2).
      nodeSelector:
        node-role: apps
      # Spread the two pods over the zones when possible (a zone failure keeps one), but still schedule them if
      # only one zone has room.
      topologySpreadConstraints:
        - maxSkew: 1
          topologyKey: topology.kubernetes.io/zone
          whenUnsatisfiable: ScheduleAnyway
          labelSelector:
            matchLabels:
              app.kubernetes.io/name: backend
      # gunicorn's graceful_timeout is 20 s (gunicorn.conf.py): it must finish before the SIGKILL at 30 s.
      terminationGracePeriodSeconds: 30
      securityContext:
        runAsNonRoot: true # (restricted) the image's user is 10001; a root image would be refused
        runAsUser: 10001
        runAsGroup: 10001
        seccompProfile:
          type: RuntimeDefault # (restricted) the container runtime's default system call filter
      containers:
        - name: backend
          # A name only: the deploy sets the real image (kustomize edit set image, see kustomization.yaml).
          image: backend
          ports:
            - name: http
              containerPort: 8080
          # Every key of these three objects becomes an environment variable (the names settings.py reads).
          envFrom:
            - configMapRef:
                name: from-terraform # DB_HOST, DB_PORT, DB_NAME, PGSSLMODE, DJANGO_ALLOWED_HOSTS, ... (D1)
            - secretRef:
                name: db-credentials # DB_USER, DB_PASSWORD (D2, from the secret RDS keeps)
          env:
            # One key of app-secrets only: DJANGO_SUPERUSER_PASSWORD is for the migration Job, not for the server.
            - name: DJANGO_SECRET_KEY
              valueFrom:
                secretKeyRef:
                  name: app-secrets
                  key: DJANGO_SECRET_KEY
            # gunicorn's worker count (gunicorn.conf.py): matches the CPU request below.
            - name: WEB_CONCURRENCY
              value: "2"
          resources:
            # What the scheduler reserves on a node.
            requests:
              cpu: 250m
              memory: 256Mi
            # A memory limit (a leak ends in a restart, not a full node), no CPU limit (it would only throttle a
            # pod that the node could serve; the request already guarantees its share).
            limits:
              memory: 512Mi
          # Ready = can serve: /readyz checks the database. Not ready -> no traffic from Envoy, no restart.
          readinessProbe:
            httpGet:
              path: /readyz
              port: http
            periodSeconds: 10
            failureThreshold: 3
          # Alive = the process answers: /healthz does not touch the database, so a database outage does not
          # restart every pod at once.
          livenessProbe:
            httpGet:
              path: /healthz
              port: http
            periodSeconds: 20
            failureThreshold: 3
          lifecycle:
            # A few seconds for Envoy to remove the pod from its endpoints before gunicorn stops accepting.
            # The native sleep action: no shell or sleep binary needed in the image.
            preStop:
              sleep:
                seconds: 5
          securityContext:
            allowPrivilegeEscalation: false # (restricted)
            capabilities:
              drop: ["ALL"] # (restricted) no Linux capabilities at all
            readOnlyRootFilesystem: true # the code cannot be changed at runtime; writable: /tmp and /dev/shm only
          volumeMounts:
            - name: tmp
              mountPath: /tmp # Django's temporary files (large uploads); gunicorn uses /dev/shm
      volumes:
        - name: tmp
          emptyDir:
            sizeLimit: 64Mi
```

`k8s/apps/helpdesk/service.yaml`

```yaml
# A stable name and port for the backend pods: the HTTPRoute sends to it. ClusterIP: reachable only inside the
# cluster; the way in from outside is CloudFront -> the NLB -> Envoy -> this Service.
apiVersion: v1
kind: Service
metadata:
  name: backend
spec:
  type: ClusterIP
  selector:
    app.kubernetes.io/name: backend
  ports:
    - name: http
      port: 80
      targetPort: http # the container port's name (8080): the number can change in one place
```

`k8s/apps/helpdesk/httproute.yaml`

```yaml
# /api on the platform's Gateway -> the backend. CloudFront sends /api/* here (C3b); everything else goes to S3.
# The Gateway accepts this route only because the namespace has gateway-access=true (D1).
apiVersion: gateway.networking.k8s.io/v1
kind: HTTPRoute
metadata:
  name: backend
spec:
  parentRefs:
    - name: public # the Gateway (platform tfvars: gateway.name)
      namespace: gateway
      sectionName: http # its listener (port 80)
  # No hostnames: the Host is CloudFront's domain, which changes with every build. The Gateway is internal
  # (C3b): only CloudFront's VPC origin reaches it.
  rules:
    - matches:
        - path:
            type: PathPrefix
            value: /api # /api, /api/... (the API, the admin, the admin's static files); not /apifoo
      backendRefs:
        - name: backend
          port: 80
```

`k8s/apps/helpdesk/pdb.yaml`

```yaml
# A voluntary disruption (Karpenter replacing a node, a node drain) may take only one pod at a time: at least one
# backend pod stays. A spot interruption is not voluntary: the two pods in two zones (deployment.yaml) cover that.
apiVersion: policy/v1
kind: PodDisruptionBudget
metadata:
  name: backend
spec:
  minAvailable: 1
  selector:
    matchLabels:
      app.kubernetes.io/name: backend
```

## Where is the backend? (a question asked during phase E)

`terraform/app` has a file for the frontend (`frontend.tf`) and one for the database (`database.tf`), but none
called "backend". That is on purpose: the frontend and the database are **AWS resources** (an S3 bucket, a
CloudFront distribution, an RDS instance), so Terraform makes them. The running backend is **Kubernetes objects**
(pods described by a Deployment), so the deploy makes them. Everything **around** the backend is Terraform, spread
over the phases:

| The backend needs...                | Where it is                                                                          | Made by                    | Phase     |
| ----------------------------------- | ------------------------------------------------------------------------------------ | -------------------------- | --------- |
| a place for its image               | ECR repository `helpdesk/backend` (infra tfvars: `ecr_repositories = ["backend"]`)   | Terraform (infra)          | B         |
| machines to run on                  | EKS, the Karpenter nodes (`node-role=apps`)                                          | Terraform (platform)       | B         |
| a way in from the browser           | CloudFront `/api/*` → VPC origin → internal NLB → Envoy (`api.tf`, `frontend.tf`)    | Terraform (app)            | C3b       |
| a database                          | RDS (`database.tf`), and a security group that lets in only the nodes                | Terraform (app)            | C2        |
| its secrets                         | Secrets Manager (`secrets.tf`, RDS's own) → External Secrets (`external-secrets.tf`) | Terraform (app)            | C4, D2    |
| its settings                        | the ConfigMap `from-terraform` (`namespace.tf`)                                      | Terraform (app)            | D1        |
| a namespace and the deploy's rights | `namespace.tf`                                                                       | Terraform (app)            | D1        |
| something that deploys it           | the CodeBuild project in the VPC (`deploy.tf`), started by GitHub Actions            | Terraform (app)            | C5b       |
| its image                           | `apps/backend/Dockerfile`, built and pushed by `app-backend.yml` → `ecr-push.yml`    | GitHub Actions             | B4        |
| **the running backend itself**      | **`k8s/apps/helpdesk/`: Deployment, Service, HTTPRoute, PDB, ServiceAccount**        | **the deploy (CodeBuild)** | **E1, F** |

**Why the running backend is not Terraform** (guide 12, "Kustomize and Terraform?"): the two change at different
speeds. The infrastructure changes a few times a month; the backend gets a new image with every merge.

| With the Deployment in Terraform                                                            | With the split (chosen)                                                             |
| ------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------- |
| every release is a `terraform apply`, with the rights to change RDS, IAM and CloudFront too | a release needs only the deploy's Role: the objects of one namespace (D1)           |
| the image tag lives in the Terraform state: every commit is an "infrastructure change"      | the state changes only when the infrastructure does; the tag is in the deploy's log |
| the plan of a one-line app change also refreshes ~50 AWS resources (minutes)                | a release is a `kubectl apply` of six files (seconds)                               |
| a failed release and a failed infrastructure change look the same                           | each has its own tool, its own log, its own rights                                  |
| one tool for everything                                                                     | two tools to learn and keep apart: the price of the split                           |

The same split is the industry's usual one: infrastructure as code for the platform and the cloud resources, a
deployment tool (CI push, or GitOps pull) for the applications.

## What CodeBuild is, and why it runs in the VPC (a question asked during phase E)

**CodeBuild is an AWS service that runs commands in a fresh container, on demand,** and is billed by the minute.
It is AWS's own CI runner, like a GitHub Actions runner: not like Terraform. (AWS's own counterpart of Terraform is
CloudFormation or the CDK.) CodeBuild belongs to AWS's "Code" family (CodePipeline, CodeDeploy...); this project uses
only CodeBuild, as a runner that can be placed **inside our VPC**.

| Tool           | What it is                                          | In this project                                                     |
| -------------- | --------------------------------------------------- | ------------------------------------------------------------------- |
| Terraform      | describes resources; creates, changes, deletes them | all of AWS, plus the cluster's platform side                        |
| GitHub Actions | runs CI jobs on GitHub's machines (the internet)    | tests, image build and push, the frontend upload, starts the deploy |
| CodeBuild      | runs CI jobs on AWS's machines (here: in our VPC)   | only the `kubectl apply` of the backend                             |

**Why in the VPC:** not because of the backend itself, but because of **who may talk to the cluster's API**. The
EKS API accepts only my IP from the internet (`public_access_cidrs`); the cluster's **private** endpoint is reachable
only from inside the VPC. A deploy has to talk to the API (`kubectl apply`), so it must run where the private endpoint
is. The other steps do not talk to the cluster, so they stay on GitHub:

| Step                          | Talks to                         | Runs on                  |
| ----------------------------- | -------------------------------- | ------------------------ |
| tests, lint, image build      | nothing in AWS                   | GitHub Actions           |
| image push                    | ECR (a public AWS API)           | GitHub Actions (OIDC)    |
| frontend upload, invalidation | S3, CloudFront (public AWS APIs) | GitHub Actions (OIDC)    |
| **backend deploy**            | **the EKS API (private)**        | **CodeBuild in the VPC** |

The alternatives (open the API to the internet, a self-hosted runner, deploying from the laptop) are compared in
"Phase C5a: A problem found first".

## Phase E2: the database migration Job (and the admin user)

Before the new backend pods start, the database must have the new code's tables: `python manage.py migrate`. On
AWS nobody runs it by hand, so a Kubernetes **Job** does, with the new image, before every rollout. The same Job
creates the Django admin user on the first deploy of a fresh database.

```text
deploy (phase F):  delete the old Job ─► apply k8s/jobs/migrate ─► wait until "complete" ─► apply k8s/apps/helpdesk
                                          migrate && ensure_superuser        │ failed or 5 min:
                                                                             └─► stop: the old pods keep serving
```

### What was added

| File                                                            | What                                                                                                                      |
| --------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------- |
| `k8s/jobs/migrate/kustomization.yaml`                           | the namespace, the labels (`component: migration`), the Job                                                               |
| `k8s/jobs/migrate/job.yaml`                                     | the Job: the new image, `migrate` then `ensure_superuser`, restricted                                                     |
| `apps/backend/accounts/management/commands/ensure_superuser.py` | a Django command: create the admin user if it is missing, else nothing                                                    |
| `apps/backend/tests/test_ensure_superuser.py`                   | 5 tests: creates, normalizes the e-mail, keeps a changed password, fails on a missing variable, never prints the password |
| `apps/backend/README.md`                                        | the command in the Admin section and the structure                                                                        |

### The decisions

| Decision                     | Chosen                                                                                      | Rejected, and why                                                                                                                                                          |
| ---------------------------- | ------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Who runs the migration       | a Job, before the rollout, waited for by the deploy                                         | at the start of every backend pod (an entrypoint script): two pods migrate at the same time; a Helm hook: this is Kustomize, there are no hooks                            |
| Where the Job is             | its own folder, `k8s/jobs/migrate/`                                                         | in `k8s/apps/helpdesk/`: it would be applied together with the new pods (no "before"), and the app's `--prune` would delete it                                             |
| A Job cannot be changed      | the deploy deletes the old Job, then applies the new one                                    | a new name per release (`migrate-<sha>`): finished Jobs pile up; `ttlSecondsAfterFinished`: the Job (and its logs) could be gone before anyone reads them                  |
| Retries and time             | `backoffLimit: 1`, `activeDeadlineSeconds: 300`, `restartPolicy: Never`                     | the defaults (6 retries, no deadline): a broken migration retries for minutes and a locked one blocks the deploy for ever                                                  |
| The admin user               | `ensure_superuser`, a small command of the app, with tests                                  | `createsuperuser --noinput \|\| true`: it fails from the second deploy on, and `\|\| true` would also hide every real error; a SQL insert: skips Django's password hashing |
| An existing admin            | left unchanged, the password too                                                            | the password reset to the secret's value every deploy: a password changed in the admin site would silently come back                                                       |
| The admin's password         | only in the Job (`DJANGO_SUPERUSER_PASSWORD` from `app-secrets`)                            | in the server pods too: E1 keeps it out of them                                                                                                                            |
| The admin's e-mail           | `admin@example.com` in the Job (not secret)                                                 | a real address: the repository is public                                                                                                                                   |
| The prune                    | the label `app.kubernetes.io/component: migration`, excluded from the app's prune (phase F) | no label of its own: the app's `--prune -l app.kubernetes.io/part-of=helpdesk` would delete the finished Job                                                               |
| A migration and the old pods | written down as a rule: "expand and contract"                                               | ignoring it: a migration that drops a column breaks the old pods during the rollout                                                                                        |

**Expand and contract:** while the rollout runs, the old pods use the new schema for a minute. So a release only
**adds** (a new column, a new table); removing what the old code used comes in a **later** release, when no old pod
is left. The app's current migrations only add, so nothing changes now: it is a rule for the next migrations.

**Logging in to the admin** after a deploy: `https://<CloudFront domain>/api/admin/`, e-mail `admin@example.com`, and
the password from Secrets Manager (the command is printed by `apply-all.sh`, phase C6).

### How it works

**One command, two steps, stop at the first error:** `sh -c` runs them in order; `&&` starts the second only if the
first succeeded, and the Job fails with the first failing step's exit code:

```yaml
command:
  - sh
  - -c
  - python manage.py migrate --noinput && python manage.py ensure_superuser
```

**Idempotent:** running it twice is the same as running it once. That is what makes it safe before every rollout:

```python
email = normalize_email(os.environ["DJANGO_SUPERUSER_EMAIL"])
if User.objects.filter(email=email).exists():
    self.stdout.write(f"Admin user {email} already exists: unchanged")
    return
User.objects.create_superuser(email=email, name=..., password=...)
```

**Checked before the commit:** `ruff check` and `ruff format --check` on the command and the tests; `kubeconform
-strict` on the Job. The tests: locally against a throw-away PostgreSQL (the `docker run ... -p 5433:5432` + `TEST_DATABASE_URL` of `apps/backend/README.md`, "Tests"): 5 passed; in CI (`app-backend`) with the other 127.

### The code, with its comments

`k8s/jobs/migrate/kustomization.yaml`

```yaml
# The database migration, run by the deploy build BEFORE the backend's rollout (phase F):
#   kubectl -n helpdesk delete job migrate --ignore-not-found       (a Job cannot be changed, only replaced)
#   kustomize edit set image backend=<ECR registry>/helpdesk/backend:<commit SHA>   (the same image as the rollout)
#   kubectl apply -k k8s/jobs/migrate
#   kubectl -n helpdesk wait --for=condition=complete job/migrate --timeout=5m
# Not in k8s/apps/helpdesk: that folder is applied with --prune, which would delete a finished Job, and the
# Job must have finished BEFORE the new pods start.
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization

namespace: helpdesk

# part-of: the same app; component: migration, so the app's --prune (phase F) can leave it alone
# (-l 'app.kubernetes.io/part-of=helpdesk,app.kubernetes.io/component!=migration').
labels:
  - pairs:
      app.kubernetes.io/part-of: helpdesk
      app.kubernetes.io/component: migration
    includeSelectors: false

resources:
  - job.yaml
```

`k8s/jobs/migrate/job.yaml`

```yaml
# The database migration and the admin user, before every rollout. With the new image: the new code's migrations.
# The old pods keep running against the migrated schema until the rollout replaces them, so a migration must not
# break the old code (add first, remove in a later release: "expand and contract").
apiVersion: batch/v1
kind: Job
metadata:
  name: migrate
spec:
  # One retry: a database that was not reachable yet. Twice failed = the deploy stops, the old pods keep serving.
  backoffLimit: 1
  # A hanging migration (a lock in the database) is stopped after 5 minutes instead of blocking the deploy.
  activeDeadlineSeconds: 300
  template:
    metadata:
      labels:
        app.kubernetes.io/name: migrate
    spec:
      # A failed pod stays (for its logs), the Job makes a new one: never restart inside the same pod.
      restartPolicy: Never
      serviceAccountName: backend # the backend's identity (k8s/apps/helpdesk): no API token either
      automountServiceAccountToken: false
      nodeSelector:
        node-role: apps
      securityContext:
        runAsNonRoot: true # (restricted)
        runAsUser: 10001
        runAsGroup: 10001
        seccompProfile:
          type: RuntimeDefault # (restricted)
      containers:
        - name: migrate
          image: backend # the deploy sets the real image, the same as the rollout's
          # Both steps, in this order; the second only if the first succeeded. ensure_superuser does nothing
          # when the admin already exists (apps/backend/accounts/management/commands/ensure_superuser.py).
          command:
            - sh
            - -c
            - python manage.py migrate --noinput && python manage.py ensure_superuser
          envFrom:
            - configMapRef:
                name: from-terraform # DB_HOST, DB_PORT, DB_NAME, PGSSLMODE, ... (D1)
            - secretRef:
                name: db-credentials # DB_USER, DB_PASSWORD (D2)
          env:
            # settings.py needs a secret key to load, even for manage.py
            - name: DJANGO_SECRET_KEY
              valueFrom:
                secretKeyRef:
                  name: app-secrets
                  key: DJANGO_SECRET_KEY
            # The admin user (not secret): log in at https://<CloudFront domain>/api/admin/ with this e-mail
            - name: DJANGO_SUPERUSER_EMAIL
              value: admin@example.com
            - name: DJANGO_SUPERUSER_NAME
              value: Admin
            # The password: only here, not in the server's pods (k8s/apps/helpdesk/deployment.yaml)
            - name: DJANGO_SUPERUSER_PASSWORD
              valueFrom:
                secretKeyRef:
                  name: app-secrets
                  key: DJANGO_SUPERUSER_PASSWORD
          resources:
            requests:
              cpu: 100m
              memory: 256Mi
            limits:
              memory: 512Mi
          securityContext:
            allowPrivilegeEscalation: false # (restricted)
            capabilities:
              drop: ["ALL"] # (restricted)
            readOnlyRootFilesystem: true
          volumeMounts:
            - name: tmp
              mountPath: /tmp
      volumes:
        - name: tmp
          emptyDir:
            sizeLimit: 64Mi
```

`apps/backend/accounts/management/commands/ensure_superuser.py`

```python
"""Create the admin user if it does not exist yet: safe to run before every rollout.

Django's own `createsuperuser --noinput` fails when the user exists, so a deploy that runs it every
time would either fail from the second release on, or hide the error with `|| true` (and every other
error with it). This command does nothing when the user is already there: a password changed in the
admin site is never overwritten.

Reads the same environment variables as `createsuperuser --noinput`:
DJANGO_SUPERUSER_EMAIL, DJANGO_SUPERUSER_NAME, DJANGO_SUPERUSER_PASSWORD (all required).
"""

import os

from django.core.management.base import BaseCommand, CommandError

from accounts.models import User, normalize_email

REQUIRED = ("DJANGO_SUPERUSER_EMAIL", "DJANGO_SUPERUSER_NAME", "DJANGO_SUPERUSER_PASSWORD")


class Command(BaseCommand):
    help = "Create the admin user from DJANGO_SUPERUSER_* variables, unless it exists."

    def handle(self, *args, **options):
        missing = [name for name in REQUIRED if not os.environ.get(name)]
        if missing:
            raise CommandError(f"Missing environment variables: {', '.join(missing)}")

        email = normalize_email(os.environ["DJANGO_SUPERUSER_EMAIL"])
        if User.objects.filter(email=email).exists():
            self.stdout.write(f"Admin user {email} already exists: unchanged")
            return

        User.objects.create_superuser(
            email=email,
            name=os.environ["DJANGO_SUPERUSER_NAME"],
            password=os.environ["DJANGO_SUPERUSER_PASSWORD"],
        )
        # The e-mail only: the password is never printed (it would end up in the deploy's log)
        self.stdout.write(self.style.SUCCESS(f"Admin user {email} created"))
```

`apps/backend/tests/test_ensure_superuser.py`

```python
"""ensure_superuser: the admin user for the migration Job (k8s/jobs/migrate)."""

from io import StringIO

import pytest
from django.core.management import CommandError, call_command

from accounts.models import User

pytestmark = pytest.mark.django_db

ENV = {
    "DJANGO_SUPERUSER_EMAIL": "Admin@Example.com",
    "DJANGO_SUPERUSER_NAME": "Admin",
    "DJANGO_SUPERUSER_PASSWORD": "Correct-Horse-42",
}


def run():
    out = StringIO()
    call_command("ensure_superuser", stdout=out)
    return out.getvalue()


def test_creates_a_superuser_with_a_normalized_email(monkeypatch):
    for name, value in ENV.items():
        monkeypatch.setenv(name, value)
    output = run()
    user = User.objects.get(email="admin@example.com")
    assert user.is_superuser and user.is_staff
    assert user.check_password("Correct-Horse-42")
    assert "created" in output
    # The password never reaches the log
    assert "Correct-Horse-42" not in output


def test_second_run_changes_nothing(monkeypatch):
    for name, value in ENV.items():
        monkeypatch.setenv(name, value)
    run()
    user = User.objects.get(email="admin@example.com")
    user.set_password("Changed-In-The-Admin-7")
    user.save()

    monkeypatch.setenv("DJANGO_SUPERUSER_PASSWORD", "A-New-Secret-Value-9")
    output = run()

    assert User.objects.filter(email="admin@example.com").count() == 1
    # A password changed in the admin site is kept
    assert User.objects.get(email="admin@example.com").check_password("Changed-In-The-Admin-7")
    assert "unchanged" in output


@pytest.mark.parametrize("missing", list(ENV))
def test_missing_variable_fails(monkeypatch, missing):
    for name, value in ENV.items():
        if name != missing:
            monkeypatch.setenv(name, value)
    monkeypatch.delenv(missing, raising=False)
    with pytest.raises(CommandError, match=missing):
        run()
    assert not User.objects.exists()
```

## Phase E3: a CI check for the manifests (kubeconform)

The manifests of E1 and E2 are applied only by the deploy (phase F), inside the VPC: a typo in them would be found
there, after the image is built and the migration has run. E3 moves that check to every pull request: a new job,
`k8s-manifests`, renders both Kustomize folders the way the deploy will, and checks every object against the schema
of its kind.

### What was added

| File                           | What                                                                                              |
| ------------------------------ | ------------------------------------------------------------------------------------------------- |
| `.github/workflows/app-ci.yml` | the job `k8s-manifests`: kubeconform (pinned, SHA-256 checked), `kubectl kustomize`, both folders |
| `scripts/github-setup.sh`      | `k8s-manifests` in `REQUIRED_CHECKS` (7 checks); the script is run again **after** the merge      |
| `README.md`                    | the CI table, "All seven checks"                                                                  |

### The decisions

| Decision               | Chosen                                                                           | Rejected, and why                                                                                                                                       |
| ---------------------- | -------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------- |
| The tool               | kubeconform `-strict`: the official API schemas, an unknown field is an error    | `kubectl apply --dry-run=client`: needs a cluster connection for the schemas; `--dry-run=server`: needs the cluster itself, which CI cannot reach (C5a) |
| What is checked        | the **rendered** output of `kubectl kustomize`, the same command the deploy uses | the files one by one: the namespace and the labels come from `kustomization.yaml`; a broken `kustomization.yaml` would not be caught                    |
| The Kubernetes version | `1.37.0`, the cluster's (infra tfvars)                                           | the tool's default (an older version): a field the cluster has, or removed, would be judged by the wrong rules                                          |
| CRDs (`HTTPRoute`)     | the datreeio CRDs catalog, **at a pinned commit**                                | `-ignore-missing-schemas`: the HTTPRoute would not be checked at all; the catalog's `main`: an upstream change could change the result unseen           |
| Installing kubeconform | a pinned release, its SHA-256 checked before it runs                             | `go install ...@latest` or an unpinned action: whatever the newest version does, it runs in our CI                                                      |
| kubectl                | the one on GitHub's `ubuntu-24.04` image (only `kustomize`, no cluster)          | a pinned kubectl download: one more version to keep up for a renderer; the version is printed in the log                                                |
| A required check       | yes: the ruleset requires it (7 checks)                                          | optional: a red check that can be merged anyway is a check nobody looks at                                                                              |
| `paths:` filter        | none (like the other `app-ci` jobs)                                              | only on `k8s/**`: a required check that never starts blocks the pull request (question 3.1)                                                             |

**What it does not check:** the pod security rules (`restricted`). Those are enforced by the cluster's admission when
the deploy creates the pods; a missing field shows in the deploy's log in phase H. And whether the referenced objects
exist (`from-terraform`, `db-credentials`): only a running cluster knows that.

**The order of the merge, again** (question 1.2): the workflow on `main` first, then `./scripts/github-setup.sh`,
which makes `k8s-manifests` required. **Result (pull request #25):** after the merge the script updated the ruleset,
and `gh api repos/SziNo/helpdesk-cloud-native/rulesets/29887227 --jq '.rules[] | select(.type=="required_status_checks") | .parameters.required_status_checks[].context'`
listed the seven checks, `k8s-manifests` among them. In the other order every open pull request would wait for a check that no
workflow on its branch produces.

### How it works

```text
k8s/apps/helpdesk ─┐                              ┌─ Kubernetes 1.37 schemas (Deployment, Service, PDB, Job, ...)
                   ├─► kubectl kustomize ─► kubeconform -strict
k8s/jobs/migrate ──┘                              └─ CRDs catalog at a pinned commit (HTTPRoute)
```

**Pinned twice:** the kubeconform binary by version **and** checksum (a release file that was replaced would fail
`sha256sum --check`), the CRD schemas by commit SHA.

### The code, with its comments

`.github/workflows/app-ci.yml` (the new job)

```yaml
  # ---------- The Kubernetes manifests: what the deploy will apply (phase F) ----------
  # Rendered like the deploy renders them (kubectl kustomize), then every object checked against the schema of its
  # kind: a misspelled field, a wrong type, a missing required field fail here, not in the deploy.
  k8s-manifests:
    name: k8s-manifests
    runs-on: ubuntu-24.04
    timeout-minutes: 10
    permissions:
      contents: read
    env:
      # kubeconform: a single binary, downloaded at a pinned version and checked against its SHA-256 (not tracked
      # by Dependabot: updated by hand, both values together).
      KUBECONFORM_VERSION: v0.7.0
      KUBECONFORM_SHA256: c31518ddd122663b3f3aa874cfe8178cb0988de944f29c74a0b9260920d115d3
      # The schemas of the cluster's Kubernetes version (infra tfvars: kubernetes_version)
      KUBERNETES_VERSION: 1.37.0
      # The schemas of the CRDs (HTTPRoute) from the datreeio CRDs catalog, at a pinned commit: a schema that
      # changes upstream cannot change this check's result unseen.
      CRDS_CATALOG_REF: CRDS_CATALOG_COMMIT_SHA
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          persist-credentials: false

      - name: install kubeconform (pinned, checksum checked)
        run: |
          curl -fsSLo "$RUNNER_TEMP/kubeconform.tgz" \
            "https://github.com/yannh/kubeconform/releases/download/${KUBECONFORM_VERSION}/kubeconform-linux-amd64.tar.gz"
          echo "${KUBECONFORM_SHA256}  $RUNNER_TEMP/kubeconform.tgz" | sha256sum --check
          tar -xzf "$RUNNER_TEMP/kubeconform.tgz" -C "$RUNNER_TEMP" kubeconform
          "$RUNNER_TEMP/kubeconform" -v

      # kubectl is on GitHub's ubuntu image; `kubectl kustomize` renders without a cluster.
      - name: render and validate
        run: |
          kubectl version --client
          for dir in k8s/apps/helpdesk k8s/jobs/migrate; do
            echo "::group::$dir"
            kubectl kustomize "$dir" | "$RUNNER_TEMP/kubeconform" -strict -summary -output pretty \
              -kubernetes-version "$KUBERNETES_VERSION" \
              -schema-location default \
              -schema-location "https://raw.githubusercontent.com/datreeio/CRDs-catalog/${CRDS_CATALOG_REF}/{{.Group}}/{{.ResourceKind}}_{{.ResourceAPIVersion}}.json"
            echo "::endgroup::"
          done
```

`scripts/github-setup.sh` (the change)

```diff
--- before
+++ after
@@ -19,7 +19,7 @@
 ENVIRONMENT="production"   # the gha-apply role trusts sub = repo:<owner>/<repo>:environment:production
 ACTIONS_APP_ID=15368       # the GitHub Actions app: required checks must come from it (not from any status API call)
 # Job names: terraform-pr.yml (the platform) and app-ci.yml (the application)
-REQUIRED_CHECKS=(terraform-checks helm-charts workflow-lint terraform-plan app-backend app-frontend)
+REQUIRED_CHECKS=(terraform-checks helm-charts workflow-lint terraform-plan app-backend app-frontend k8s-manifests)

 # ---------- Preconditions ----------
 require_tools gh jq git
```

## Phase F: the deployment (GitHub Actions → CodeBuild in the VPC, and the frontend)

Everything built so far comes together here. After a merge that changes the app or its manifests:

```text
merge to main (apps/** or k8s/**), or "Run workflow" by hand
  │
  ├─ job image (no approval) ─ ecr-push.yml: helpdesk/backend:<commit SHA> to ECR (skipped if already there)
  │
  └─ job deploy ── waits for MY APPROVAL (environment production: a reviewer, only main)
        │
        ├─ backend: role gha-deploy ─► codebuild:StartBuild(COMMIT_SHA) ─► CodeBuild in the private subnets:
        │             git fetch COMMIT_SHA ─► overlays with the image ─► migration Job (wait) ─► kubectl apply --prune
        │             ─► rollout status ─► the build's log shown in the GitHub job; any failure stops everything
        │
        └─ frontend (only after the backend succeeded): npm ci + build ─► role gha-frontend ─► S3 (two cache
                      rules) ─► CloudFront invalidation
```

### What was added or changed

| File                                 | What                                                                                                           |
| ------------------------------------ | -------------------------------------------------------------------------------------------------------------- |
| `.github/workflows/deploy.yml`       | new: the image job (the template's `ecr-push.yml`), the deploy job (backend, then frontend), one approval      |
| `.github/workflows/app-backend.yml`  | deleted: the image is now the first job of `deploy.yml` (two workflows would build the same image)             |
| `terraform/app/codebuild/deploy.yml` | the real steps: fetch, overlays, migration, apply with prune, rollout (C5b had only a connection check)        |
| `terraform/app/deploy.tf`            | two environment variables of the build: `GITHUB_REPOSITORY`, `ECR_REPOSITORY` (both computed, no new variable) |
| `scripts/github-ci-secrets.sh`       | copies the app root's outputs to the `production` environment; `--disable` deletes them                        |
| `scripts/apply-all.sh`               | after the app root's apply, offers to run `github-ci-secrets.sh` again                                         |
| `README.md`                          | the CI/CD table; E and F ticked in the roadmap                                                                 |

### The decisions

| Decision                        | Chosen                                                                                                     | Rejected, and why                                                                                                                                                     |
| ------------------------------- | ---------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Approvals                       | **one** job for backend and frontend: one approval per release                                             | two jobs with `environment: production`: GitHub asks for an approval per job, two clicks for one release                                                              |
| The order                       | backend first, frontend only if the backend succeeded                                                      | frontend first or in parallel: for a minute the new UI could call an API that is not there yet                                                                        |
| The image                       | the first job of the deploy, `app-backend.yml` deleted                                                     | both: two workflows building the same image on the same merge; a deploy that does not wait for its own image                                                          |
| The build's input               | `COMMIT_SHA` only, checked by a regex; everything else from Terraform (`deploy.tf`)                        | the image URI from GitHub: the account ID would travel through GitHub, and a caller could point the deploy at any image                                               |
| Where the manifests come from   | `git fetch` of exactly `COMMIT_SHA` from the public repository, inside the build                           | a CodeBuild GitHub source: needs a GitHub connection (a token) for a public repository; an artifact uploaded by GitHub: an S3 bucket and rights for it, for 10 files  |
| Setting the image               | two overlays written in the build (`images:` of Kustomize), never committed                                | `kustomize edit set image`: one more binary to download and pin; `sed` on the rendered YAML: breaks silently when the YAML changes                                    |
| Waiting for the migration       | a loop on the Job's `Complete` / `Failed` conditions, then its log; a failure stops before the rollout     | `kubectl wait --for=condition=complete`: it waits for "complete" only, so a failed Job is noticed only at the timeout                                                 |
| `--prune`                       | with the labels **and** an explicit `--prune-allowlist` of the app's kinds                                 | the default list: it includes Secrets, which the deploy's Role may not list (D1), so every prune would fail; no prune: a manifest deleted from git would stay running |
| A failed rollout                | stop, print the pods and the last events; the old pods keep serving (`maxUnavailable: 0`)                  | an automatic `kubectl rollout undo`: hides the failure; a human decides after reading the log                                                                         |
| Frontend caching                | `assets/` (hashed names): a year, immutable; everything else (`index.html`): `no-cache`; invalidation `/*` | one rule for all: either the old `index.html` stays cached, or the hashed files are downloaded again on every visit                                                   |
| Old frontend files              | `assets/` without `--delete`                                                                               | `--delete` everywhere: a browser that still has the old `index.html` would get a 403 for the old JS file                                                              |
| Where the values live in GitHub | **environment** secrets/variables of `production`, set by `github-ci-secrets.sh` from the outputs          | repository secrets: any workflow could read them; typed by hand: the values change with every build of the lab                                                        |
| Concurrency                     | one deploy at a time, `cancel-in-progress: false`                                                          | cancelling: a deploy stopped halfway (after the migration, before the rollout) is worse than waiting                                                                  |
| A deploy without a change       | `workflow_dispatch` (Actions tab): deploys the current `main` again                                        | an empty commit: history noise for an operational action                                                                                                              |

**Not in this phase (open points):** an automatic smoke check after the deploy (curl the CloudFront URL); restarting
the pods when RDS rotates the password (D2); `kubectl apply --prune` is deprecated in favour of ApplySets, still alpha
in kubectl: revisited when they are stable.

### How it works

**From GitHub to the cluster without opening the API:** the GitHub job's role may only start and watch the build
(C5b); the build's role may only reach the cluster; the cluster lets the build's group touch only the app's kinds in
`helpdesk` (D1). Three narrow rights in a row instead of one wide one.

**The overlay** (written in the build for `app` and `migrate`, never in git): the base folder plus the image of
this commit. Kustomize puts the image into every container named `backend`:

```yaml
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
resources:
  - ../../k8s/apps/helpdesk
images:
  - name: backend
    newName: <account>.dkr.ecr.<region>.amazonaws.com/helpdesk/backend # ECR_REPOSITORY, from Terraform
    newTag: <COMMIT_SHA>
```

**The prune, narrowed twice:** by the labels (only the app's objects, not the migration Job, not Terraform's
ConfigMap and Secrets, which carry no `part-of` label) and by the kinds:

```bash
kubectl apply -k src/.deploy/app --prune \
  -l 'app.kubernetes.io/part-of=helpdesk,app.kubernetes.io/component!=migration' \
  --prune-allowlist=core/v1/Service --prune-allowlist=core/v1/ServiceAccount \
  --prune-allowlist=apps/v1/Deployment --prune-allowlist=policy/v1/PodDisruptionBudget \
  --prune-allowlist=gateway.networking.k8s.io/v1/HTTPRoute
```

**The frontend's two cache rules:**

| Files                             | `Cache-Control`                       | Why                                                                                       |
| --------------------------------- | ------------------------------------- | ----------------------------------------------------------------------------------------- |
| `assets/index-3f2c1ab.js` and co. | `public, max-age=31536000, immutable` | the name changes with the content: a cached copy can never be stale                       |
| `index.html`, `favicon.ico`, ...  | `no-cache`                            | the browser checks for a new version every time; `index.html` points to the new `assets/` |

**Checked before the commit:** `actionlint` and `zizmor` on the workflows (no findings; the two known ignores of B4);
`shellcheck` on the scripts; the buildspec's shell steps run with a fake `kubectl` (the overlay is written as above,
the wait loop stops at `Complete`); `terraform validate`. The real test is the live phase (H).

### Where the values are (a question asked during phase F)

"Environment" means two different things here: the **environment variables** of the CodeBuild project (like
`export ECR_REPOSITORY=...` before the build starts), and a GitHub **environment**: a deploy target (`production`)
with its reviewer, its branch rule, its secrets and variables. Neither puts a real value into the repository:

| What                                                              | In the repository (public)       | Where the real value is                                                              |
| ----------------------------------------------------------------- | -------------------------------- | ------------------------------------------------------------------------------------ |
| `ECR_REPOSITORY`, `GITHUB_REPOSITORY`                             | the expression in `deploy.tf`    | the CodeBuild project's settings (AWS) and the Terraform state (S3), after the apply |
| `CLUSTER_NAME`, `APP_NAMESPACE`, `KUBECTL_VERSION`                | a reference (`var.…`, `local.…`) | the CodeBuild project (AWS); from the local, git-ignored tfvars                      |
| `AWS_ROLE_DEPLOY_ARN`, `AWS_ROLE_FRONTEND_ARN`, `FRONTEND_BUCKET` | only the name, in `deploy.yml`   | GitHub: secrets of the `production` environment (encrypted, `***` in the logs)       |
| `DEPLOY_PROJECT_NAME`, `CLOUDFRONT_DISTRIBUTION_ID`               | only the name                    | GitHub: variables of the `production` environment                                    |
| `COMMIT_SHA`                                                      | nowhere                          | given by GitHub on every run (`github.sha`): public anyway                           |
| the overlay with the full image address                           | nowhere                          | only in the build's temporary folder, never committed                                |

The same pattern as everywhere in the project: the repository has the **logic** (where a value comes from), the
**values** stay where they belong.

### The code, with its comments

`.github/workflows/deploy.yml`

```yaml
# The deployment: after every merge that changes the app or its manifests, or by hand (Actions tab).
#   1. image:  the backend image of this commit to ECR (the template's ecr-push.yml; skipped if already there)
#   2. deploy: one job, ONE approval (environment production):
#        backend:  start the CodeBuild build inside the VPC (migration Job, kubectl apply, rollout) and follow it
#        frontend: build the React app, upload it to the private bucket, refresh CloudFront's cache
# Off (skipped, grey) while vars.CI_AWS_ENABLED is not 'true': nothing runs in AWS.
# Replaces app-backend.yml (phase B4): the image is now the first step of the deploy.
name: deploy

on:
  push:
    branches: [main]
    paths:
      - apps/**
      - k8s/**
      - .github/workflows/deploy.yml
      - .github/workflows/ecr-push.yml
  # By hand: deploys the current main again (e.g. after a new build of the lab, when nothing changed in git)
  workflow_dispatch:

permissions: {}

# One deploy at a time, in order: a newer merge waits for the running deploy instead of cancelling it halfway.
concurrency:
  group: deploy
  cancel-in-progress: false

jobs:
  # ---------- 1. The image of this commit ----------
  image:
    permissions:
      contents: read
      id-token: write # passed on to ecr-push.yml: the OIDC token for AWS
    # zizmor (self-repository, low) suggests GitHub's newer `$/` form; `./` means the same (B4).
    uses: ./.github/workflows/ecr-push.yml # zizmor: ignore[self-repository]
    with:
      app: backend
    secrets:
      # A repository secret: ecr-push runs without an environment (its role trusts ...:ref:refs/heads/main).
      AWS_ROLE_ECR_PUSH_ARN: ${{ secrets.AWS_ROLE_ECR_PUSH_ARN }} # zizmor: ignore[secrets-outside-env]

  # ---------- 2. Backend and frontend, after one approval ----------
  deploy:
    needs: image
    if: vars.CI_AWS_ENABLED == 'true'
    runs-on: ubuntu-24.04
    timeout-minutes: 40
    # The approval gate (a required reviewer, only main) AND the OIDC subject the two deploy roles trust
    # (...:environment:production, terraform/app/iam.tf). Its secrets are readable only by this job.
    environment: production
    permissions:
      contents: read # the checkout (the frontend's source)
      id-token: write # the OIDC token for AWS
    steps:
      # ----- backend: start the build in the VPC, follow it, show its log -----
      - uses: aws-actions/configure-aws-credentials@dc15517bef6b1d2dbba9c6871a971c61ecfbc08e # v6.3.2
        with:
          role-to-assume: ${{ secrets.AWS_ROLE_DEPLOY_ARN }} # may only start and watch the build (deploy.tf)
          aws-region: ${{ vars.AWS_REGION }}
          role-session-name: gha-deploy-${{ github.run_id }}
          mask-aws-account-id: true

      - name: backend - the deploy build inside the VPC
        env:
          PROJECT: ${{ vars.DEPLOY_PROJECT_NAME }} # helpdesk-deploy (environment variable of production)
          SHA: ${{ github.sha }} # the build's only input
        run: |
          build_id=$(aws codebuild start-build --project-name "$PROJECT" \
            --environment-variables-override "name=COMMIT_SHA,value=$SHA,type=PLAINTEXT" \
            --query build.id --output text)
          echo "CodeBuild build: $build_id"

          # Every 15 s until the build is no longer running (the project's timeout is 20 minutes)
          while true; do
            status=$(aws codebuild batch-get-builds --ids "$build_id" --query 'builds[0].buildStatus' --output text)
            [ "$status" != "IN_PROGRESS" ] && break
            sleep 15
          done

          # The build's log, here in the job (the role may read only this log group)
          group=$(aws codebuild batch-get-builds --ids "$build_id" --query 'builds[0].logs.groupName' --output text)
          stream=$(aws codebuild batch-get-builds --ids "$build_id" --query 'builds[0].logs.streamName' --output text)
          echo "::group::the build's log"
          aws logs get-log-events --log-group-name "$group" --log-stream-name "$stream" --start-from-head \
            --output json | jq -r '.events[].message'
          echo "::endgroup::"

          echo "### Backend: $status" >> "$GITHUB_STEP_SUMMARY"
          [ "$status" = "SUCCEEDED" ] || { echo "::error::the deploy build ended with $status"; exit 1; }

      # ----- frontend: build, upload, refresh the cache -----
      # Only after the backend is out: the new UI always meets the new API.
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          persist-credentials: false

      - uses: actions/setup-node@8fccf151e3ba8038c300f83b40c8fd1e94f9c5ce # v7.2.0
        with:
          node-version-file: apps/frontend/.nvmrc
          package-manager-cache: false

      - name: frontend - build
        working-directory: apps/frontend
        run: |
          npm ci
          npm run build

      - uses: aws-actions/configure-aws-credentials@dc15517bef6b1d2dbba9c6871a971c61ecfbc08e # v6.3.2
        with:
          role-to-assume: ${{ secrets.AWS_ROLE_FRONTEND_ARN }} # this bucket and this distribution only (iam.tf)
          aws-region: ${{ vars.AWS_REGION }}
          role-session-name: gha-frontend-${{ github.run_id }}
          mask-aws-account-id: true

      - name: frontend - upload and refresh CloudFront
        working-directory: apps/frontend
        env:
          BUCKET: ${{ secrets.FRONTEND_BUCKET }} # a secret: its name has the account ID in it
          DISTRIBUTION: ${{ vars.CLOUDFRONT_DISTRIBUTION_ID }}
        run: |
          # The hashed files (assets/index-3f2c1ab.js): a new content is a new name, so they may be cached for a year.
          # No --delete here: a browser that still has the old index.html can still load the old files.
          aws s3 sync dist/assets "s3://$BUCKET/assets" --cache-control "public, max-age=31536000, immutable"
          # Everything else (index.html, favicon...): asked again every time (no-cache = check before using).
          # --delete removes what left the build, except the assets (excluded, so untouched).
          aws s3 sync dist "s3://$BUCKET" --exclude "assets/*" --delete --cache-control "no-cache"
          # Drop what the edge locations have cached of the old version. One path pattern: one of the free 1000/month.
          aws cloudfront create-invalidation --distribution-id "$DISTRIBUTION" --paths "/*" \
            --query Invalidation.Id --output text
          echo "### Frontend: uploaded, cache refreshed" >> "$GITHUB_STEP_SUMMARY"
```

`terraform/app/codebuild/deploy.yml` (whole: the real steps)

```yaml
# The backend deploy, run by CodeBuild INSIDE the VPC: it reaches the EKS API through the private endpoint.
# Started by .github/workflows/deploy.yml after the image of the commit is in ECR. The steps (phase F):
#   1. the manifests of exactly COMMIT_SHA, from GitHub
#   2. two small overlays that set the image (ECR_REPOSITORY:COMMIT_SHA)
#   3. the migration Job: the old one out, the new one in, wait for its result
#   4. the app: apply, prune what left git, wait for the rollout
# Any failing command stops the build: a failed migration never reaches step 4, and maxUnavailable: 0 keeps the
# old pods serving if the rollout fails.
#
# Input (an environment override from the GitHub workflow): COMMIT_SHA, the commit to deploy. Nothing else.
# Set by Terraform (deploy.tf): CLUSTER_NAME, APP_NAMESPACE, KUBECTL_VERSION, GITHUB_REPOSITORY, ECR_REPOSITORY.
# Set by CodeBuild: AWS_REGION.
version: 0.2

env:
  shell: bash

phases:
  install:
    commands:
      # kubectl at the version the tfvars pin (within one minor version of the cluster), checked against its
      # published SHA-256: a changed or broken download stops the build.
      - curl -fsSLo /usr/local/bin/kubectl "https://dl.k8s.io/release/${KUBECTL_VERSION}/bin/linux/amd64/kubectl"
      - curl -fsSLo /tmp/kubectl.sha256 "https://dl.k8s.io/release/${KUBECTL_VERSION}/bin/linux/amd64/kubectl.sha256"
      - echo "$(cat /tmp/kubectl.sha256)  /usr/local/bin/kubectl" | sha256sum --check
      - chmod +x /usr/local/bin/kubectl

  pre_build:
    commands:
      # The only input from outside: exactly 40 hex characters, or the build stops here.
      - '[[ "${COMMIT_SHA:-}" =~ ^[0-9a-f]{40}$ ]] || { echo "COMMIT_SHA must be a full commit SHA"; exit 1; }'
      # kubeconfig for the build's own role (the access entry of deploy.tf, the Role of namespace.tf)
      - aws eks update-kubeconfig --name "$CLUSTER_NAME" --region "$AWS_REGION"
      # 1. The manifests of exactly this commit. A public repository: no credentials. A shallow fetch of one commit.
      - git init --quiet src
      - git -C src fetch --quiet --depth 1 "https://github.com/${GITHUB_REPOSITORY}.git" "$COMMIT_SHA"
      - git -C src checkout --quiet FETCH_HEAD
      # 2. Two overlays, written here and never committed: the base folders + the image of this commit.
      #    (kubectl kustomize can render but not edit; an overlay needs no extra tool.)
      - |
        for target in app:k8s/apps/helpdesk migrate:k8s/jobs/migrate; do
          name=${target%%:*}
          base=${target#*:}
          mkdir -p "src/.deploy/$name"
          cat > "src/.deploy/$name/kustomization.yaml" <<EOF
        apiVersion: kustomize.config.k8s.io/v1beta1
        kind: Kustomization
        resources:
          - ../../$base
        images:
          - name: backend
            newName: $ECR_REPOSITORY
            newTag: $COMMIT_SHA
        EOF
        done

  build:
    commands:
      # 3. The migration Job. A Job cannot be changed, only replaced: the old one out first.
      - kubectl -n "$APP_NAMESPACE" delete job migrate --ignore-not-found --wait=true
      - kubectl apply -k src/.deploy/migrate
      # Wait for Complete or Failed (backoffLimit 1, activeDeadlineSeconds 300: at most ~5 minutes), every 5 s.
      - |
        condition() { # condition Complete|Failed -> "True" when the Job has that condition
          kubectl -n "$APP_NAMESPACE" get job migrate \
            -o jsonpath="{.status.conditions[?(@.type==\"$1\")].status}"
        }
        result=""
        for _ in $(seq 1 70); do
          if [ "$(condition Complete)" = "True" ]; then result=complete; break; fi
          if [ "$(condition Failed)" = "True" ]; then result=failed; break; fi
          sleep 5
        done
        kubectl -n "$APP_NAMESPACE" logs job/migrate --all-containers || true
        if [ "$result" != "complete" ]; then
          echo "The migration did not complete (${result:-timeout}): no rollout, the old pods keep serving."
          exit 1
        fi
      # 4. The app. --prune deletes what left git, but only: objects with these labels (not the migration Job,
      #    not Terraform's ConfigMap and Secrets, which have none), of the kinds listed (the deploy's Role may list
      #    exactly these; the default list has Secrets, which it may not read).
      - >-
        kubectl apply -k src/.deploy/app --prune
        -l 'app.kubernetes.io/part-of=helpdesk,app.kubernetes.io/component!=migration'
        --prune-allowlist=core/v1/Service
        --prune-allowlist=core/v1/ServiceAccount
        --prune-allowlist=apps/v1/Deployment
        --prune-allowlist=policy/v1/PodDisruptionBudget
        --prune-allowlist=gateway.networking.k8s.io/v1/HTTPRoute
      # The rollout: a new pod first, an old one goes only when the new one is ready (maxUnavailable: 0).
      # On a failure: the pods and the latest events in the log, then stop (the old pods keep serving).
      - |
        if ! kubectl -n "$APP_NAMESPACE" rollout status deployment/backend --timeout=5m; then
          kubectl -n "$APP_NAMESPACE" get pods -o wide
          kubectl -n "$APP_NAMESPACE" get events --sort-by=.lastTimestamp | tail -20
          exit 1
        fi
      - echo "Deployed ${COMMIT_SHA}"
```

`terraform/app/deploy.tf` (the change)

```diff
--- before
+++ after
@@ -18,6 +18,13 @@

   # The project's ARN, built from its name: the role's trust needs it before the project exists.
   deploy_project_arn = "arn:aws:codebuild:${var.region}:${local.account_id}:project/${local.deploy_name}"
+
+  # The repository the build fetches the manifests from (public: no credentials), read from the OIDC subject
+  # "repo:<owner>@<owner id>/<name>@<repo id>": regex() returns the two captured parts, join() makes <owner>/<name>.
+  github_repository = join("/", regex("^repo:([^@/]+)@[0-9]+/([^@/]+)@[0-9]+$", var.github_oidc_subject_prefix))
+
+  # The backend's image repository (terraform/infra makes <project>/<app>); the tag is the commit SHA (ecr-push.yml).
+  ecr_repository = "${local.account_id}.dkr.ecr.${var.region}.amazonaws.com/${var.project_name}/backend"
 }

 # ---------- The network: the build's firewall, and a door into the API ----------
@@ -189,6 +196,19 @@
       name  = "KUBECTL_VERSION"
       value = var.kubectl_version
     }
+
+    # Where the manifests come from (phase F): git fetch of exactly COMMIT_SHA from this public repository.
+    environment_variable {
+      name  = "GITHUB_REPOSITORY"
+      value = local.github_repository
+    }
+
+    # Where the image is (phase F): <registry>/<project>/backend, tagged with COMMIT_SHA by ecr-push.yml.
+    # Set here, not by the caller: the account ID never travels through GitHub.
+    environment_variable {
+      name  = "ECR_REPOSITORY"
+      value = local.ecr_repository
+    }
   }

   # Inside the VPC: the private subnets (out through the NAT), with the security group above.
```

`scripts/github-ci-secrets.sh` (the change)

```diff
--- before
+++ after
@@ -14,12 +14,18 @@
 #   Environment secrets of `production` (only the approved apply job can read them):
 #     AWS_ROLE_APPLY_ARN, STATE_BUCKET, INFRA_TFVARS
 #   Repository variables: INFRA_TFVARS_SHA256 (the hash of the uploaded tfvars), CI_AWS_ENABLED
+#   The app's deploy (only once terraform/app is applied: run this script again after it; apply-all.sh offers it):
+#     environment secrets of `production`: AWS_ROLE_DEPLOY_ARN, AWS_ROLE_FRONTEND_ARN, FRONTEND_BUCKET
+#     environment variables of `production`: DEPLOY_PROJECT_NAME, CLOUDFRONT_DISTRIBUTION_ID
 # ==========================================================================================
 source "$(dirname "${BASH_SOURCE[0]}")/lib/common.sh"

 ENVIRONMENT="production"
 REPO_SECRETS=(AWS_ROLE_PLAN_ARN AWS_ROLE_ECR_PUSH_ARN STATE_BUCKET INFRA_TFVARS)
 ENV_SECRETS=(AWS_ROLE_APPLY_ARN STATE_BUCKET INFRA_TFVARS)
+# The app's deploy (.github/workflows/deploy.yml): environment-level, so only the approved deploy job reads them
+APP_ENV_SECRETS=(AWS_ROLE_DEPLOY_ARN AWS_ROLE_FRONTEND_ARN FRONTEND_BUCKET)
+APP_ENV_VARIABLES=(DEPLOY_PROJECT_NAME CLOUDFRONT_DISTRIBUTION_ID)

 require_tools gh jq git terraform
 require_gh
@@ -47,6 +53,13 @@
     fi
   done
   gh variable delete INFRA_TFVARS_SHA256 --repo "$REPO" 2> /dev/null && info "deleted INFRA_TFVARS_SHA256" || true
+  for secret in "${APP_ENV_SECRETS[@]}"; do
+    gh secret delete "$secret" --env "$ENVIRONMENT" --repo "$REPO" 2> /dev/null && info "deleted $secret ($ENVIRONMENT)" || true
+  done
+  for variable in "${APP_ENV_VARIABLES[@]}"; do
+    gh variable delete "$variable" --env "$ENVIRONMENT" --repo "$REPO" 2> /dev/null \
+      && info "deleted $variable ($ENVIRONMENT)" || true
+  done
   exit 0
 fi
 [ $# -eq 0 ] || fail "unknown argument: $1 (only --disable is allowed)"
@@ -78,6 +91,22 @@
 gh secret set STATE_BUCKET       --env "$ENVIRONMENT" --repo "$REPO" --body "$bucket"
 gh secret set INFRA_TFVARS       --env "$ENVIRONMENT" --repo "$REPO" < "$tfvars"

+# ---------- The app's deploy: only if terraform/app has been applied (its outputs exist) ----------
+# The values change with every build of the lab (new ARNs, a new bucket, a new distribution), so they are copied
+# again every time, like the infra ones.
+if app_outputs=$(tf app output -json 2> /dev/null) && [ -n "$(jq -r '.github_deploy_role_arn.value // empty' <<< "$app_outputs")" ]; then
+  app_output() { jq -r --arg name "$1" '.[$name].value' <<< "$app_outputs"; }
+  log "The app's deploy (terraform/app outputs): secrets and variables of '$ENVIRONMENT'"
+  gh secret set AWS_ROLE_DEPLOY_ARN   --env "$ENVIRONMENT" --repo "$REPO" --body "$(app_output github_deploy_role_arn)"
+  gh secret set AWS_ROLE_FRONTEND_ARN --env "$ENVIRONMENT" --repo "$REPO" --body "$(app_output github_frontend_role_arn)"
+  gh secret set FRONTEND_BUCKET       --env "$ENVIRONMENT" --repo "$REPO" --body "$(app_output frontend_bucket_name)"
+  gh variable set DEPLOY_PROJECT_NAME --env "$ENVIRONMENT" --repo "$REPO" --body "$(app_output deploy_project_name)"
+  gh variable set CLOUDFRONT_DISTRIBUTION_ID --env "$ENVIRONMENT" --repo "$REPO" \
+    --body "$(app_output cloudfront_distribution_id)"
+else
+  info "terraform/app has no outputs (not applied yet): the deploy gets its values when this script runs after it"
+fi
+
 # The hash of the uploaded file: scripts compare it with the local file (check_ci_tfvars_copy in common.sh)
 gh variable set INFRA_TFVARS_SHA256 --repo "$REPO" --body "$(tfvars_hash)"

@@ -89,4 +118,5 @@
 log "Result"
 echo "Repository secrets:";          gh secret list --repo "$REPO"
 echo "Environment secrets ($ENVIRONMENT):"; gh secret list --env "$ENVIRONMENT" --repo "$REPO"
+echo "Environment variables ($ENVIRONMENT):"; gh variable list --env "$ENVIRONMENT" --repo "$REPO"
 echo "Variables:";                   gh variable list --repo "$REPO"
\ No newline at end of file
```

`scripts/apply-all.sh` (the change)

```diff
--- before
+++ after
@@ -209,6 +209,14 @@
   info "the app root takes 20-30 minutes: RDS ~10, the CloudFront distribution and its VPC origin 10-15"
   tf_apply app
   info "elapsed: $(elapsed)"
+
+  # The deploy workflow needs this root's outputs (its roles, the bucket, the distribution, the CodeBuild project):
+  # github-ci-secrets.sh copies them to the production environment. Step 3 ran before this root existed.
+  if command -v gh > /dev/null && confirm "Connect the app's deploy to GitHub now (scripts/github-ci-secrets.sh again)?"; then
+    "$SCRIPT_DIR/github-ci-secrets.sh"
+  else
+    info "later: ./scripts/github-ci-secrets.sh (once terraform/app is applied it also sets the deploy's values)"
+  fi
 fi

 # ---------- 6. Summary ----------
```

## Phase G: the Grafana dashboard (from the backend's logs)

The platform's observability already collects every pod's logs (Alloy → Loki, the template's phase 8), and the
backend writes one JSON object per line, with a request log line for every answer (`core/middleware.py`):

```json
{"time": "...", "level": "info", "logger": "helpdesk.request", "message": "request",
 "method": "GET", "path": "/api/tickets", "status": 200, "durationMs": 12.4, "ip": "203.0.113.10"}
```

So traffic, errors and latency can be computed **from the logs**, with LogQL, without adding a metrics endpoint to
the app. Phase G adds only the view: one dashboard, loaded by Grafana from a ConfigMap.

### What was added

| File                                             | What                                                                              |
| ------------------------------------------------ | --------------------------------------------------------------------------------- |
| `terraform/app/dashboards/helpdesk-backend.json` | the dashboard: 4 numbers, 2 graphs, a table, 3 log panels                         |
| `terraform/app/dashboard.tf`                     | a ConfigMap in `monitoring` with the label `grafana_dashboard: "1"`               |
| `variables.tf`, `terraform.tfvars.example`       | `enable_grafana_dashboard` (true only with the platform's observability)          |
| `scripts/apply-all.sh`                           | an early check: the dashboard needs `enable_observability = true` in the platform |

### The panels

Each panel is one LogQL query (the graphs have one query per line):

**Requests / s** (stat): Every request the backend answered (the request log of core/middleware.py), per second.

```text
sum(rate({namespace="helpdesk", app="backend"} | json | logger="helpdesk.request" [1m]))
```

**5xx errors** (stat): The share of answers with a 5xx status in the last 5 minutes: the server's own failures.

```text
(sum(rate({namespace="helpdesk", app="backend"} | json | logger="helpdesk.request" | status >= 500 [5m])) or vector(0)) / sum(rate({namespace="helpdesk", app="backend"} | json | logger="helpdesk.request" [5m])) * 100
```

**Latency p95** (stat): 95% of the requests were answered faster than this (durationMs of the request log), last 5 minutes.

```text
quantile_over_time(0.95, {namespace="helpdesk", app="backend"} | json | logger="helpdesk.request" | unwrap durationMs [5m]) by (app)
```

**Error log lines** (stat): Lines logged at level error in the last 5 minutes (unhandled errors, with a stack trace).

```text
sum(count_over_time({namespace="helpdesk", app="backend"} | json | level="error" [5m])) or vector(0)
```

**Requests by status class** (timeseries): 4xx: the client's mistake (a wrong password, a missing ticket). 5xx: ours.

```text
sum(rate({namespace="helpdesk", app="backend"} | json | logger="helpdesk.request" | status < 400 [1m]))
sum(rate({namespace="helpdesk", app="backend"} | json | logger="helpdesk.request" | status >= 400 | status < 500 [1m]))
sum(rate({namespace="helpdesk", app="backend"} | json | logger="helpdesk.request" | status >= 500 [1m]))
```

**Latency (p50, p95, p99)** (timeseries): From the durationMs field of every request log line.

```text
quantile_over_time(0.50, {namespace="helpdesk", app="backend"} | json | logger="helpdesk.request" | unwrap durationMs [5m]) by (app)
quantile_over_time(0.95, {namespace="helpdesk", app="backend"} | json | logger="helpdesk.request" | unwrap durationMs [5m]) by (app)
quantile_over_time(0.99, {namespace="helpdesk", app="backend"} | json | logger="helpdesk.request" | unwrap durationMs [5m]) by (app)
```

**Busiest paths (selected time range)** (table): Request count per method and path. Paths with an ID count separately: a log query, not a metric, so that is fine here.

```text
topk(15, sum by (method, path) (count_over_time({namespace="helpdesk", app="backend"} | json | logger="helpdesk.request" [$__range])))
```

**Errors and warnings** (logs): The backend's error and warning lines, newest first. Open a line for its fields (path, stack).

```text
{namespace="helpdesk", app="backend"} | json | level=~"error|warning"
```

**Migration Job** (logs): The output of the migration Job of the last deploys (migrate, ensure_superuser).

```text
{namespace="helpdesk", app="migrate"}
```

**All backend logs** (logs): Every line of the backend pods.

```text
{namespace="helpdesk", app="backend"}
```

### The decisions

| Decision                            | Chosen                                                                                                       | Rejected, and why                                                                                                                                   |
| ----------------------------------- | ------------------------------------------------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------- |
| Where the numbers come from         | the request log lines in Loki (LogQL: `rate`, `quantile_over_time ... unwrap durationMs`)                    | a Prometheus metrics endpoint in Django (`django-prometheus`): a new dependency, a ServiceMonitor, an app change; the logs already have every field |
| How the dashboard gets into Grafana | a ConfigMap with `grafana_dashboard: "1"`, loaded by Grafana's sidecar                                       | clicking it together in the UI: lost at every rebuild (persistence is off, the template's decision); the Grafana API: one more login and provider   |
| Where the ConfigMap lives           | `monitoring`, Grafana's namespace                                                                            | `helpdesk`: whether the sidecar searches every namespace depends on the chart's settings; its own namespace always works                            |
| Who makes it                        | Terraform (`dashboard.tf`), the JSON from a file in the repository                                           | the deploy: the dashboard is not part of the app's release, and the deploy's Role has no rights in `monitoring` (D1)                                |
| The data source in the JSON         | a dashboard variable `datasource` of type Loki, the panels use `${datasource}`                               | the data source's uid: the platform's Loki data source has no fixed uid, Grafana generates one at every build                                       |
| The labels in the queries           | `namespace`, `app` (the Alloy pipeline's labels); the JSON fields (`status`, `path`) parsed at query time (` | json`)                                                                                                                                              | Loki labels for `status` or `path`: every value a new stream, the index grows with every ticket ID |
| The switch                          | `enable_grafana_dashboard`, checked by `apply-all.sh` against the platform's `enable_observability`          | none: with observability off the apply would fail on a missing `monitoring` namespace, after 20 minutes                                             |

**What a log-based number is not:** a request the backend never answered (a pod that crashed mid-request, a timeout
at Envoy) has no log line, so it is missing from these panels. Envoy's own metrics would show those; a step for later.

### How it works

```text
backend pod ── stdout (JSON lines) ──► Alloy (every node) ──► Loki (labels: namespace, pod, container, app)
                                                                 ▲
Grafana ── sidecar loads the ConfigMap (grafana_dashboard=1) ────┘ every panel: a LogQL query over the time range
```

**A query, piece by piece** (the 5xx share):

```text
{namespace="helpdesk", app="backend"}   pick the streams by their labels (the only indexed part)
| json                                   parse each line's JSON: status, path, durationMs become fields
| logger="helpdesk.request"              only the request log lines
| status >= 500                          a number comparison on a parsed field
rate(... [5m])                           lines per second, over 5 minutes
sum(5xx) / sum(all) * 100                the share in percent
```

**Changing the dashboard:** edit it in Grafana, "Export → Export as JSON", save it over
`terraform/app/dashboards/helpdesk-backend.json`, apply. The ConfigMap changes, the sidecar reloads it within a
minute.

**Checked before the commit:** the JSON parses (10 panels) and passes Prettier; `terraform validate`. The queries run
for the first time in the live phase (H), against real logs.

### The code, with its comments

`terraform/app/dashboard.tf`

```hcl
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
```

`terraform/app/variables.tf` (G part)

```hcl
# ---------- The Grafana dashboard (phase G) ----------
variable "enable_grafana_dashboard" {
  description = "Load the backend's dashboard into Grafana: only with the platform's observability on."
  type        = bool
}
```

`terraform/app/terraform.tfvars.example` (G part)

```hcl
# ---------- The Grafana dashboard (phase G) ----------
# The same as enable_observability in terraform/platform/terraform.tfvars: no Grafana, no dashboard
enable_grafana_dashboard = true
```

`scripts/apply-all.sh` (the change)

```diff
--- before
+++ after
@@ -93,6 +93,11 @@
   kubectl_version=$(tfvar "$APP/terraform.tfvars" kubectl_version)
   [[ "$kubectl_version" == "v$k8s_minor."* ]] \
     || warn "kubectl_version $kubectl_version (terraform/app) is not a $k8s_minor patch: the deploy build may not fit the cluster"
+  # The dashboard goes into Grafana's namespace: it exists only with the platform's observability (phase G)
+  if [ "$(tfvar_raw "$APP/terraform.tfvars" enable_grafana_dashboard)" = "true" ]; then
+    [ "$(tfvar_raw "$PLATFORM/terraform.tfvars" enable_observability)" = "true" ] \
+      || fail "enable_grafana_dashboard = true (terraform/app) needs enable_observability = true (terraform/platform)"
+  fi
 fi

 # Elastic IPs: one per NAT gateway, and the quota (5 per region by default) is shared by the whole AWS account.
```

The dashboard's JSON is not repeated here (over 400 lines of panel settings): it is in
`terraform/app/dashboards/helpdesk-backend.json`, and its queries are in the panels table above.

## The README: "Run it on AWS, step by step" (before phase H)

The root README's AWS section was a short list of four commands. Before the live test it became a full walkthrough,
the same shape as the template's "Step by step" (steps 0-9), but for this project:

| Step | What it covers                                                                                                                                                      |
| ---- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 0    | accounts, tools (with the check command), **every file a reader creates** (four tfvars, two `.env`, `backend.hcl`), the cost                                        |
| 1-2  | logging in; a fork, and the command that prints the fork's OIDC subject (the roles trust only that repository)                                                      |
| 3    | the values that differ per person, and the project's own settings (the internal Gateway, 2 zones, the app root's versions)                                          |
| 4-5  | `github-setup.sh` (seven checks), `apply-all.sh` with the time of each phase                                                                                        |
| 6    | the first deploy: `gh workflow run`, the approval through the API (or the browser)                                                                                  |
| 7    | **how to check that it works**: the browser, the API with curl, the admin, what is running, that the NLB is closed from outside, the deploy's rights, the dashboard |
| 8-9  | the teardown; the cost guardian                                                                                                                                     |

**Why now, before the live test:** the live test (H) goes through these steps one by one, so the walkthrough is its
script. Every step that turns out wrong is corrected in the README in the same pull request as its fix. The section
says so at its top.

**What is not repeated from the template:** the long explanations of the AWS account, quotas, SSO and the cost
guardian's options: the section links to the template's README for those.

## Phase H: the live test

The whole project on AWS for the first time, step by step along the README's "Run it on AWS". Every failure gets a
fix in its own small pull request, with the README corrected where a step was wrong. What went well is recorded too:
it is the proof that the design holds.

### What worked the first time

- **bootstrap, infra, platform:** applied without an error (infra 46 resources in about 16 minutes).
- **The Gateway is internal**, as planned in C3b. Checked from the cluster, not from the NLB's name: the name of an
  internal NLB does **not** start with `internal-` here (`k8s-envoygat-...elb.eu-west-1.amazonaws.com`), which proves
  C6's choice to read the scheme from the Service's annotation.

  ```bash
  kubectl -n envoy-gateway-system get svc -l gateway.envoyproxy.io/owning-gateway-name=public \
    -o jsonpath='{.items[0].metadata.annotations.service\.beta\.kubernetes\.io/aws-load-balancer-scheme}'; echo
  # internal
  ```

  Run it **after** the platform apply: while the apply is still installing Envoy Gateway, the Service does not exist
  yet and the command prints `array index out of bounds` (an empty list, not a wrong label).

- **The app root:** 39 resources, no error. `data "aws_lb"` found exactly one NLB by its tags (zero or two would
  have stopped the plan). The slow parts: the CloudFront **VPC origin 10 min 19 s**, the RDS instance 8 min, the
  distribution 3 min, so about 14 minutes in all; the long run of `Still creating...` lines is normal.
- **The Role's core API group:** the plan shows `api_groups = [null]` where the code has `[""]` (the core group:
  pods, services, configmaps). Only the provider's display: the Role in the cluster has `[""]`.

  ```bash
  kubectl -n helpdesk get role deployer -o jsonpath='{.rules[1].apiGroups}'; echo
  # [""]
  ```

- **External Secrets:** the SecretStore `Valid`, both ExternalSecrets `SecretSynced` within a minute. The store's
  `CAPABILITIES ReadWrite` column is what the AWS provider **can** do (read, and write back with a PushSecret); what
  it **may** do is the IAM policy's choice, and that allows only reading.

### Fix 1: the migration Job's ServiceAccount (the first deploy into an empty namespace)

**What happened:** the first deploy stopped in CodeBuild, after 5 minutes of waiting, with
`The migration did not complete (failed)`. The Job had not started a single pod. Its events said why:

```text
Warning  FailedCreate      job-controller  Error creating: pods "migrate-" is forbidden: error looking up service
                                           account helpdesk/backend: serviceaccount "backend" not found
Warning  DeadlineExceeded  job-controller  Job was active longer than specified deadline
```

**Why:** the Job used the backend's ServiceAccount, `backend`. That ServiceAccount is in `k8s/apps/helpdesk`, which
the deploy applies **after** the migration (phase F: the Job must finish before the new pods start). On every later
deploy it would already exist, so a test against a cluster where the app had run once would never show this; only a
deploy into an **empty** namespace does. Without a pod there were no logs either: the build's
`kubectl logs job/migrate` waited for a pod and printed `timed out waiting for the condition`.

**How to find such an error:** a Job without pods tells the reason only in its events:

```bash
kubectl -n helpdesk describe job migrate | tail -20      # the Events at the end
kubectl -n helpdesk get events --sort-by=.lastTimestamp | tail -20
```

**The fix:** the Job gets its **own** ServiceAccount, `migrate`, in its own folder. `kubectl apply -k
k8s/jobs/migrate` now creates the ServiceAccount and the Job together, so the order of the folders no longer matters.

| Option                                                            | Chosen? | Why                                                                                                                                        |
| ----------------------------------------------------------------- | ------- | ------------------------------------------------------------------------------------------------------------------------------------------ |
| **the Job's own ServiceAccount in `k8s/jobs/migrate`**            | **yes** | the folder holds everything the Job needs: no hidden order between the folders; one identity per workload (least privilege, clear audit)   |
| apply the backend's ServiceAccount first, in the buildspec        | no      | a hidden rule in a script ("this one file first"), easy to break by the next change; the Job and the server would still share one identity |
| the ServiceAccount in Terraform, next to the namespace            | no      | it belongs to the app's manifests; Terraform would own an object the deploy uses, and the split of phase E (who makes what) would blur     |
| `serviceAccountName` left out (the namespace's `default` account) | no      | it works, but `default` is shared by everything that names nothing; the restricted, token-less identity would depend on nobody touching it |

**What else this needs:** nothing. The deploy's Role (D1) may already create ServiceAccounts; the new one has the
labels of the folder (`part-of: helpdesk`, `component: migration`), so the app's `--prune` leaves it alone, like the
Job. The old `backend` ServiceAccount stays the server's.

**The lesson:** a deploy must work into an **empty** namespace, not only into one where it ran before. Every
object a step uses must be made by that step or an earlier one; a test on a used cluster hides a wrong order.

#### The code, with its comments

`k8s/jobs/migrate/serviceaccount.yaml` (new)

```yaml
# The migration Job's own identity in the cluster. In this folder, so it is applied together with the Job, BEFORE
# the app (k8s/apps/helpdesk): the first deploy into an empty namespace failed when the Job used the backend's
# ServiceAccount, which did not exist yet (phase H). Like the backend's: no Kubernetes API access, no AWS role, no
# token mounted.
apiVersion: v1
kind: ServiceAccount
metadata:
  name: migrate
automountServiceAccountToken: false
```

`k8s/jobs/migrate/job.yaml` (the changed lines)

```yaml
      # Its own identity (serviceaccount.yaml, this folder): not the backend's, which the app applies only AFTER
      # this Job, so on the first deploy it did not exist yet (phase H).
      serviceAccountName: migrate
      automountServiceAccountToken: false
```

`k8s/jobs/migrate/kustomization.yaml` (the changed lines)

```yaml
# Everything the Job needs that Terraform does not make: its ServiceAccount (phase H). The Secrets and the ConfigMap
# it reads come from Terraform (D1, D2), so they exist before any deploy.
resources:
  - serviceaccount.yaml
  - job.yaml
```

### Fix 2: the backend's two pods on two nodes (a spot interruption)

**What happened:** a few minutes after the successful deploy, AWS took back the spot node the backend ran on
(`SpotInterrupted`, a real interruption, not a test). Karpenter did its part: it read the 2-minute warning from its
interruption queue, started two new nodes and drained the old one. But **both backend pods were on that node**:

```text
Warning  SpotInterrupted            nodeclaim/default-rrxrn   Spot interruption warning was triggered
Warning  TerminatingOnInterruption  node/ip-10-0-16-78...     Interruption triggered termination for the Node
Warning  Unhealthy  pod/backend-...-pxwj7   Readiness probe failed: ... connect: connection refused   (the new pod, starting)
Normal   Evicted    pod/backend-...-5fdjl   Evicted pod: Forceful Termination                          (the last old pod)
```

The PodDisruptionBudget (`minAvailable: 1`) let Karpenter evict only the first pod. The second had to wait until the
replacement was ready, but the 2 minutes ran out first, and a **forced termination does not wait for the PDB**: for a
few seconds no backend pod answered.

**Why on one node:** the Deployment spread its pods only over the **zones**, and only as a preference
(`ScheduleAnyway`). At the deploy there was one apps node, so both pods went to it. Nothing said "not the same node".

**The fix:** a second spread rule, by node, as a rule (`DoNotSchedule`). If the apps nodes have no room for the
second pod elsewhere, the pod waits and Karpenter starts a node for it. The zone rule stays a preference.

| Option                                                      | Chosen? | Why                                                                                                                          |
| ----------------------------------------------------------- | ------- | ---------------------------------------------------------------------------------------------------------------------------- |
| **spread by `kubernetes.io/hostname`, `DoNotSchedule`**     | **yes** | one interruption takes at most one pod; the PDB then has room to work; Karpenter understands the rule and starts a node      |
| the same with `ScheduleAnyway`                              | no      | a preference: with one node the scheduler stacks them again, exactly what happened                                           |
| pod anti-affinity (`requiredDuringScheduling...`, hostname) | no      | the same effect for two pods, but it does not scale: with 3 pods on 2 nodes the third can never schedule; a spread allows it |
| on-demand nodes for the backend                             | no      | no interruptions, but 3-4 times the price; the spread makes spot safe enough for two stateless pods                          |
| more replicas, no rule                                      | no      | more pods can still all land on one node                                                                                     |

**`matchLabelKeys: [pod-template-hash]`:** each rule counts only the pods of the same version. During a rollout
(`maxSurge: 1`) the new pods spread among themselves, and the old ones, which are going away, do not block them. This
is what the Kubernetes documentation advises for Deployments.

**The price:** always at least two apps nodes, so one small spot node more (~0.04 USD/hour). The README's cost line
and `cost-estimate.sh --app-nodes 2` say so.

**Checked before the merge:** the NodePool's limit has room (16 CPU allowed, 4 used), so the rule cannot leave a pod
`Pending` for lack of capacity:

```bash
kubectl get nodepool default -o jsonpath='{"limits: "}{.spec.limits}{"\nused:   "}{.status.resources}{"\n"}'
```

**An event that looked alarming but was not:** `Unconsolidatable ... all available instance types exceed limits for
nodepool` came while the old and the new nodes ran side by side during the interruption: Karpenter's consolidation
simulation saw no cheaper way to repack Prometheus and Loki at that moment. It is a "not now", not an error.

**The lesson:** a PDB protects against **voluntary** disruptions (a drain, a consolidation) only as long as there is
time. A spot interruption gives 2 minutes; after that nothing waits. High availability needs the replicas on
different nodes first, and the PDB second.

#### The code, with its comments

`k8s/apps/helpdesk/deployment.yaml` (the changed lines)

```yaml
      topologySpreadConstraints:
        # Never two pods on the same node (phase H): a spot interruption takes one node, so at most one pod. If the
        # apps nodes have no room for the second pod, Karpenter starts a new node rather than stacking them.
        # Both pods on one node lost the backend for a few seconds in the live test: Karpenter evicted the first pod
        # by the PDB, but the 2-minute spot warning ran out before the new pod was ready, and the second one was
        # terminated by force (a forced termination does not wait for the PDB).
        - maxSkew: 1
          topologyKey: kubernetes.io/hostname
          whenUnsatisfiable: DoNotSchedule
          labelSelector:
            matchLabels:
              app.kubernetes.io/name: backend
          # Count only the pods of the same version: during a rollout the new pods spread among themselves, the
          # old ones being replaced do not block them (the Kubernetes docs' advice for Deployments).
          matchLabelKeys:
            - pod-template-hash
        # Spread over the zones when possible (a zone failure keeps one), but still schedule if only one zone has
        # room: a preference, not a rule.
        - maxSkew: 1
          topologyKey: topology.kubernetes.io/zone
          whenUnsatisfiable: ScheduleAnyway
          labelSelector:
            matchLabels:
              app.kubernetes.io/name: backend
          matchLabelKeys:
            - pod-template-hash
```

### Steps 6-7 of the README: what the live test confirmed

- **A merge deploys by itself:** the H1 merge changed `k8s/`, so `deploy.yml` started on the push, and GitHub
  e-mailed the approval link. A second run by hand would have deployed twice. The README's step 6 says so now.
- **The second deploy took 1 min 36 s** (the first, failed one waited 5 minutes for the Job's deadline).
- **Step 7 passed:** the smoke test (10 of 10, the internal Gateway tested from a pod); the browser (register, a
  ticket, a note, F5 on the ticket's address stays: the CloudFront function); the API with curl (`401` without a
  token, a ticket created, the list shows only the user's own); the NLB unreachable from outside; the deploy's group
  may create Deployments but not read Secrets.
- **The README's times** were too high: `apply-all.sh` ran in about 36 minutes (infra ~16, app ~14), not 60-70.

### Step 8: the teardown, and checking that nothing is left

**The teardown ran in 20 min 31 s**, the app root included (the README said 45-55): the app root 39 resources (the
CloudFront VPC origin alone about 10 minutes), then the platform, the infra 46, the state bucket 6.

**The VPC origin while it is deleted:** its status is `Deploying` (the change spreading to CloudFront's edge
locations), not `Deleting`. It looked stuck at 6 minutes; it was not.

**Two warnings at the end, both false:**

1. `WARNING: CloudFront distributions still there: None`. The AWS CLI prints `None` as text when a query finds
   nothing (`DistributionList.Items` is absent when there are no distributions at all), and the report took the word
   for a result. Fixed in `teardown.sh` (below).
2. `the tagging API still lists 38 resource(s)`: instances, volumes, ENIs, the NAT gateway. The tagging API forgets
   deleted resources only after a while; the script says so itself. Not taken on trust: every service was asked
   directly, and every answer was empty (no instance, volume, ENI, NAT, Elastic IP, load balancer, RDS instance or
   snapshot, CloudFront distribution, VPC origin or secret). The README's step 8 has the commands now.

**The cost guardian** confirmed it: `clusters: 0, billed_resources: 0, nothing to report`. Its weekly AI summary ran
too (5 services summarized by Claude Haiku 4.5 through Bedrock's `eu.` inference profile): the template's open item
"the Bedrock summary" works now. Then the guardian was destroyed as well (19 resources): **on a learning account
nothing stays behind**, not even the guardian. The README's step 9 says so now: on before step 5, off after step 8.

### Fix 3: four small script fixes

| Script                     | What was wrong                                                                                                       | The fix                                                                             |
| -------------------------- | -------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------- |
| `scripts/lib/common.sh`    | `source scripts/lib/common.sh` in a terminal turned strict mode on in that shell; the next failing command closed it | it refuses an interactive shell (`$-` has `i`) with a message and the subshell form |
| `scripts/teardown.sh`      | `None` (the CLI's text for "nothing found") reported as a leftover                                                   | `None` counts as empty; the times in the header and step 1b are the measured ones   |
| `scripts/cost-estimate.sh` | 2 public IPv4 counted for the Gateway's NLB, but an internal NLB has none (0.010 USD/h too much)                     | reads `gateway.scheme` from the platform's tfvars, like `apply-all.sh`              |
| `scripts/apply-all.sh`     | the summary said "empty until the first deploy, phase F": a reader does not know the phases                          | "empty until the first deploy: gh workflow run deploy.yml, README step 6"           |

**Why `common.sh` refuses, and not only a warning in the README:** a rule in a document is read once and forgotten;
a check in the file stops the mistake every time. `return 1`, not `exit 1`: `exit` in a sourced file would close the
very terminal the check protects. In a script `$-` has no `i`, so the scripts are not affected.

**Checked:** `bash -n` and `shellcheck -x` on the four files: clean. The guard in an interactive `bash -i`: the
message, return code 1, the shell stays. The estimate with both schemes: `Gateway: NLB + 3 public IPv4` (0.040) for
`internet-facing`, `Gateway: internal NLB (no public IPv4)` (0.025) for `internal`.

#### The code, with its comments

`scripts/lib/common.sh` (the new lines, before the strict mode)

```bash
# Scripts only, never your terminal: sourced there, strict mode would stay on in the shell, and the first failing
# command would close the whole terminal (it happened in the helpdesk's live test). For one helper by hand, use a
# subshell: bash -c 'source scripts/lib/common.sh && gateway_scheme public'
if [[ $- == *i* ]]; then
  printf 'scripts/lib/common.sh is for scripts, not an interactive shell. Use a subshell, e.g.\n' >&2
  printf "  bash -c 'source scripts/lib/common.sh && gateway_scheme public'\n" >&2
  return 1
fi
```

`scripts/teardown.sh` (the report function)

```bash
report() { # report <what> <ids>
  # Empty, or "None": the AWS CLI's text output for a query that found nothing (a list that is absent, e.g. no
  # CloudFront distributions at all). Both mean "nothing left" (the live test warned about "None").
  if [ -z "$2" ] || [ "$2" = "None" ]; then return 0; fi
  warn "$1 still there: $2"
  leftovers=1
}
```

`scripts/cost-estimate.sh` (the changed lines)

```bash
# gateway.scheme: an internal NLB gets no public IPv4 (the same check as apply-all.sh's)
gateway_internal=false
grep -Eq '^[[:space:]]*scheme[[:space:]]*=[[:space:]]*"internal"' "$PLATFORM_VARS" && gateway_internal=true
...
  if (internal == "true") line("Gateway: internal NLB (no public IPv4)", nlb)
  else line(sprintf("Gateway: NLB + %d public IPv4 (one per zone)", zones), nlb + zones * ip)
```

### The platform's learning material: only in the template

Until phase H this repository carried a copy of the template's `docs/` (the learning path, 22 guides, `notes.md`,
`eks-jogosultsagok.md`). It went away in the last pull request of the phase:

- **Why:** the project does not need it, and the platform's material will keep changing (new guides, rewrites). Two
  copies would need two updates, and one of them would fall behind.
- **Checked first:** `diff -rq` between the two `docs/` folders, after `git pull` in the template: every copied file
  byte for byte the same. Nothing of mine was lost.
- **What stays:** `project-notes.md`, `project-questions.md`, `app-history.md`, and `docs/README.md`, rewritten as
  an index of these three with links to the template's material on GitHub. The seven links that pointed into the
  copies (the README, these notes, the questions) point to the template now.
- **"md 9.3" in the code's comments** (from the template, unchanged) refer to `eks-jogosultsagok.md`'s chapters:
  `docs/README.md` says where to find them.

### Noticed, not changed (possible improvements)

- **The migration Job's lines have level `unk` in Grafana:** `manage.py` prints plain text, not JSON, so Loki finds
  no level. Cosmetic: the lines are readable, the panel shows them.
- **The admin's static files reach the backend every time:** `/api/*` is not cached by CloudFront (`CachingDisabled`,
  the API's answers are per user), and `/api/static/*` falls under it. A separate cache behavior for `/api/static/*`
  could cache them for a year: Django's file names have a hash in them, so a new version gets a new name. Only the
  admin uses them; not worth a change now.
- **No HPA:** the plan of phase E had one; the backend runs a fixed two pods. The next project builds one, with a load
  test (the HPA adds pods, Karpenter adds a node).
- **The real client IP** arrives in the request log (`ip`): CloudFront and Envoy pass `X-Forwarded-For` correctly,
  and the backend trusts only the private ranges.

### Phase H in numbers

| What                                                                            | Result                                                                         |
| ------------------------------------------------------------------------------- | ------------------------------------------------------------------------------ |
| `apply-all.sh`, all five roots                                                  | ~36 minutes (infra ~16, app ~14: the VPC origin 10)                            |
| deploy (push → image → approval → CodeBuild → frontend)                         | 1 min 36 s - 1 min 56 s after the approval                                     |
| smoke test                                                                      | 10 of 10                                                                       |
| README step 7 (browser, API, admin, closed NLB, the deploy's rights, dashboard) | everything as written                                                          |
| problems found                                                                  | 2 (the migration Job's ServiceAccount, both pods on one spot node), fixed live |
| `teardown.sh`                                                                   | 20 min 31 s; afterwards every service empty                                    |
| small fixes after the run                                                       | 4 scripts, the README's times, costs and teardown checks                       |

## After the project: lessons from the next one

The next project on the template, [feedback-insights-cloud-native](https://github.com/SziNo/feedback-insights-cloud-native),
found two things that are true here too. Both came back to the template in its own pull request; this one brings
what applies to this repository. Nothing here needed a new live run.

### What was done, and why

| What                                                     | Why                                                                                                                        | Rejected                                                                                                                      |
| -------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------- |
| `defaults.run.shell: bash` on the `k8s-manifests` job    | GitHub's default shell has no pipefail: a failing `kubectl kustomize` gave kubeconform an empty input, and the step passed | pipefail on every workflow: some steps pipe a `grep` that may find nothing (exit 1) on a normal run; those need a check first |
| the backend's spread comment corrected                   | "never two pods on the same node" is not what `maxSkew: 1` does: it keeps the counts even, over the nodes that exist       | leaving it: a wrong comment teaches the wrong thing, and the next reader would trust it                                       |
| `minDomains: 2` written down as an open point, not added | it closes the single-node gap, but its whole point (Karpenter starting a second node) can only be seen live                | adding it untested to a project already closed after its live test                                                            |
| an MIT `LICENSE`                                         | a public portfolio repository without a license is "all rights reserved" by default                                        | no license                                                                                                                    |

**How it was found:** in the next project's load test the HPA ran 6 pods on 2 nodes, 3 + 3. That is correct for
`maxSkew: 1`, and it contradicted the comment copied from here. Thinking it through from the scheduler's side showed
the other edge: with a single apps node the skew is 0 with both pods on it.

### The code, with its comments

`.github/workflows/app-ci.yml` (the `k8s-manifests` job)

```yaml
  k8s-manifests:
    name: k8s-manifests
    runs-on: ubuntu-24.04
    timeout-minutes: 10
    permissions:
      contents: read
    # `shell: bash` runs every step with -o pipefail: in `kubectl kustomize ... | kubeconform` a failing kustomize
    # then fails the step. GitHub's default shell (bash -e, no pipefail) takes the LAST command's result: kubeconform
    # got an empty input and passed (found in the next project, feedback-insights-cloud-native, with a file missing
    # from git).
    defaults:
      run:
        shell: bash
```

`k8s/apps/helpdesk/deployment.yaml` (the comment of the spread by node)

```yaml
        # Spread evenly over the nodes (phase H): with maxSkew 1 the two pods go to two nodes when two apps nodes
        # exist, so a spot interruption takes at most one. If the other nodes have no room, the second pod waits and
        # Karpenter starts a node rather than stacking them. The limit (found after the project): the scheduler counts
        # only nodes that exist, so with a SINGLE apps node both pods may still land on it. `minDomains: 2` would close
        # that; not added without a live run (README, "Open points"). In the live test there were always 2+ apps nodes.
        - maxSkew: 1
          topologyKey: kubernetes.io/hostname
          whenUnsatisfiable: DoNotSchedule
```

**Results:** the CI is green with the stricter shell; the README's roadmap line, its open points and the license
section are updated; questions 21.1 and 21.2.

## Frozen (2026-12-31)

The project is finished as it was tested live. The template kept improving after it (with Dishpatch, the AIOps
platform's project: outside outages, an internal Gateway's smoke test, `ui.sh urls`, the deploy bot's guide, and
more); those changes are not merged here, because a merge is only honest with a new live test after it. The README's
"Frozen" note says so and how to bring it up to date. Nothing else changed.

## Brought up to the template (2027-01-02)

The platform's files came from the template as it was at `c78e75a`. Since then the template learned from the later
projects (16 commits); this step brings those changes here, **without a live test**. The state that was tested live
(2026-12-20) is the commit `2b836d5`; the README names both versions until the next live test.

### How, and why not `git merge`

The repository was made with GitHub's "Use this template": its first commit has the template's files, but not its
history. The two repositories share no commit, so `git merge upstream/main` refuses ("unrelated histories"; the
"Frozen" note of 2026-12-31 was wrong about that). The first commit is identical to the template's `c78e75a`, so a
three-way merge with that commit as the common ancestor works, and that is what was done here.

The next update takes only what is new in the template since `844c1a9`, as a patch:

```bash
git remote add upstream https://github.com/SziNo/eks-platform-template.git   # once
git remote set-url --push upstream DISABLED                                  # never push to the template
git fetch upstream && git switch -c template-update
git diff 844c1a9 upstream/main -- . ':!docs' ':!README.md' | git apply -3    # -3: a conflict gets the usual markers
git rev-parse --short upstream/main                                          # write it here: the next starting point
```

`docs/` and `README.md` are left out: the template's learning material stays in the template. Read the result of
`teardown.sh` by eye every time: see the next section.

### A conflict git did not see: two app destroys in `teardown.sh`

The template's teardown learned about an app root from this project, but put it in another place: **after** the
project namespaces are deleted (its step 2b), because in a GitOps project the namespace belongs to Argo CD. Here the
app goes **first** (step 1b): its namespace is Terraform's own (`terraform/app/namespace.tf`). The two blocks stand in
different places of the file, so git merged both without a conflict: the app would have been destroyed in 1b, then
looked for again in 2b, and the last report would have asked everything twice. The file was made again from the
template's, with only 1b in it: the order that was tested live. Checked by running the script with fake `aws`,
`terraform` and `kubectl` commands that only write down what they were asked: app, namespaces, platform, infra,
bootstrap, each destroyed once; and with no cluster but an app state left, it stops before anything else.

**The lesson:** "no conflict" means that the two sides changed different lines, not that the result makes sense.

### What changed

| Part                    | Change                                                                                                                                                                                      |
| ----------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `apply-all.sh`          | a failed apply caused by an outside server can be tried again; every ExternalSecret reads its secret again after the app root                                                               |
| the platform root       | Karpenter and observability wait for the LB controller (its webhook refused Services before it was ready)                                                                                   |
| `pod-identity-role`     | waits 20 seconds after a new association, so the first pod already gets its AWS credentials (here: External Secrets)                                                                        |
| Karpenter               | `excluded_instance_sizes` can be set (optional; the default is what it was)                                                                                                                 |
| Grafana                 | dashboards are read from every namespace; this project's stays in `monitoring`, made by Terraform                                                                                           |
| `smoke-test.sh`         | the template's own way of calling an internal Gateway from a pod, with a timeout (this project's was the first version)                                                                     |
| `teardown.sh`           | removes the network interfaces the VPC CNI leaves and EKS's own security group, which blocked the VPC's delete                                                                              |
| `leftovers.sh`, `ui.sh` | new: what is left in AWS, asked service by service; Grafana and the addresses                                                                                                               |
| the CI                  | `external-charts` renders every outside chart with our values (not a required check); the template's `helm-charts` checks `k8s/` too, `k8s-manifests` stays because the ruleset requires it |
| `deployment.yaml`       | `minDomains: 2`: the two backend pods on two nodes, even when only one apps node exists                                                                                                     |
| `deploy.yml`            | `configure-aws-credentials` 6.3.3, the same version as in the template's workflows                                                                                                          |
| the frontend            | `minimatch` 11.0.31 (a moderate Dependabot alert; a development dependency)                                                                                                                 |
| Argo CD's files         | updated with the rest, but not used: `enable_gitops = false`                                                                                                                                |

Kept as this project's own in the shared scripts: the app root's checks before the build (the same OIDC subject, an
internal Gateway, `kubectl`'s version, the dashboard's switch), its outputs in the summary, its prices in
`cost-estimate.sh`, the deploy's secrets and variables in `github-ci-secrets.sh`, its required checks in
`github-setup.sh`, and the teardown's order.

### Going back to the tested version

The tested version is the commit `2b836d5`. Nothing is lost: it stays in `main`'s history.

- **Only to build it:** `git switch -c tested 2b836d5`, then the README's walkthrough from that branch. The deploy
  still takes `main` (only `main` may use the `production` environment): the one difference there is `minDomains: 2`.
- **To take the update back on `main`:** the update is one squashed commit, and the limits on the GitHub deploy role
  came right after it in a second one ("deploy: the GitHub role may start the build only as it is"). Revert the later
  one first, in one pull request:

```bash
git switch main && git pull --ff-only && git switch -c back-to-tested
git log --oneline -5                  # find the update: "Platform brought up to eks-platform-template 844c1a9"
git revert <the later hash> <the update's hash>
```

### What the next live test must show

1. `apply-all.sh` from an empty account, with no step by hand between the roots.
2. `smoke-test.sh` passes with the internal Gateway ("called from a pod").
3. The first deploy starts (the GitHub role's five Deny statements must not match a normal start): the migration Job, then two backend pods on **two** nodes (`kubectl -n helpdesk get pods -o wide`).
4. The second pod of a cluster with one apps node waits, and Karpenter starts a node for it (`minDomains`).
5. The app itself: the README's step 7, the dashboard included.
6. `teardown.sh` runs to the end with no delete by hand, the app once and first (1b), and `leftovers.sh` says none
   everywhere (the account's GitHub OIDC provider may stay).

After it: the README's table of two versions becomes one line, with the new date and hash.

## CodeBuild or GitOps: the full comparison (2027-01-02)

Phase C5a chose CodeBuild with one line about GitOps ("the next project's subject"). That says when GitOps came, not
why this project does not use it. Now that three projects run with Argo CD, the comparison can be made from experience.

### The same problem, two directions

The EKS API accepts only my IP address, and GitHub's machines have a new address for every job.

```text
  push (here):    GitHub Actions ──"start a build"──► CodeBuild, inside the VPC ──kubectl apply──► the cluster
  pull (GitOps):  GitHub Actions ──a commit──► git ◄──reads every few minutes── Argo CD, inside the cluster
```

In both, what touches the cluster is already **inside** the network, and the API stays closed. The difference is who
starts it: somebody from outside (push), or a program inside that keeps looking (pull).

### Side by side

| Question                            | CodeBuild in the VPC (this project)                                                             | Argo CD (the three later projects)                                                |
| ----------------------------------- | ----------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------- |
| Who has rights on the cluster       | the build's role: one namespace, no Secrets; only while a build runs                            | nobody outside; Argo CD's own ServiceAccount, limited by an AppProject            |
| What GitHub may do in AWS           | start this build, read its log                                                                  | push an image (or nothing, with GHCR)                                             |
| What runs there now                 | what the last successful deploy put there                                                       | what is in git, compared all the time                                             |
| A change by hand (`kubectl edit`)   | stays until the next deploy                                                                     | put back at once (`selfHeal`)                                                     |
| A rollback                          | deploy an older commit again                                                                    | `git revert` of the bot's commit (3 minutes 22 seconds in Timeledger's live test) |
| The order (migration, then the app) | the build's script, top to bottom, easy to read                                                 | sync waves and hooks: annotations, one more thing to learn                        |
| Backend and frontend together       | one job, one approval, in order                                                                 | two separate paths: Argo CD for the backend, a workflow for the frontend          |
| The approval                        | GitHub's `production` environment, before the deploy                                            | the pull request that changes the tag                                             |
| What it costs                       | a few cents per build, nothing in between                                                       | Argo CD's pods run all the time, on the apps nodes                                |
| What must be built for it           | the project, two roles, a security group, an access entry, a Role (`deploy.tf`, `namespace.tf`) | Argo CD itself (the template has it) and the deploy bot, a GitHub App             |
| Many apps or clusters               | one project and one role each                                                                   | one more folder in git                                                            |

### Why this project stays with CodeBuild

1. **It shows the other model.** Three projects already use GitOps. A fourth would show nothing new, and push is
   common at work.
2. **It is done safely.** The usual push deploy gives a GitHub runner rights on a cluster that is open to the
   internet. Here neither is true.
3. **It was tested live.** Replacing a deploy that works with one that was never run here needs a better reason than
   "the others do it so".

**What would change the answer:** a second application, a second cluster, people who change the cluster by hand, or a
team that already runs Argo CD. For a new project GitOps would be my first choice.

### The alternatives that were not in C5a's table

| Option                                                                      | Why (not)                                                                                                                                                                                     |
| --------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Open the endpoint only to GitHub's address ranges                           | GitHub publishes them, but they are thousands, they change, and every GitHub user's jobs run there: it looks like a filter and is nearly open. The endpoint's own list takes only a few dozen |
| A runner that lives for one job, in the cluster (Actions Runner Controller) | no runner left behind between jobs, but in a public repository the main risk stays: a stranger's pull request must never reach it. Worth a look in a private repository                       |
| GitHub's own runners with a private network                                 | **not checked:** GitHub offers this on paid organization plans, as far as I know into an Azure network, not an AWS one. Look it up before repeating it                                        |

### What the GitHub role may not change any more

C5b wrote down a limit: whoever holds the GitHub deploy role can start the build with **other steps** than the ones in
`codebuild/deploy.yml`, because `StartBuild` accepts a replacement buildspec, "an API parameter that IAM cannot
forbid". The second half is not true any more: CodeBuild has IAM condition keys for the fields of the call. AWS
publishes them in a file anyone can read, without signing in:

```bash
curl -fsS https://servicereference.us-east-1.amazonaws.com/v1/codebuild/codebuild.json |
  jq -r '.Actions[] | select(.Name == "StartBuild") | .ActionConditionKeys[]'
```

`github_deploy` (`terraform/app/deploy.tf`) now denies every replacement that would matter:

| Denied                        | The key                                           | Why                                                                                                                                             |
| ----------------------------- | ------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------- |
| other steps                   | `codebuild:source.buildspec` is true              | the caller's own commands inside the VPC                                                                                                        |
| any variable but `COMMIT_SHA` | `codebuild:environment.environmentVariables.name` | another `GITHUB_REPOSITORY` deploys a stranger's manifests; `BASH_ENV` runs a file before every step: as bad as other steps, and easy to forget |
| another image                 | `codebuild:environment.image` is in the call      | an image can hold anything                                                                                                                      |
| another role                  | `codebuild:serviceRole` is in the call            | more rights than the build's own role                                                                                                           |
| another source                | `codebuild:source.location` is in the call        | the build takes no source (`NO_SOURCE`)                                                                                                         |

| Decision                         | Chosen                                                                                               | Rejected                                                                                             |
| -------------------------------- | ---------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------- |
| Deny or a condition on the Allow | Deny statements: a key that is missing from the call matches nothing, so a normal start goes through | a list of conditions on the Allow: shorter, but it depends on how CodeBuild sends a field nobody set |
| One statement or five            | five: conditions in one statement must all be true together                                          | one: it would deny only a call that replaces everything at once                                      |

**What is left:** an approved job on `main` can still deploy any commit of this repository; that is its job.

**Not tested live.** The names and the types of the keys come from AWS's file; how CodeBuild fills them for this exact
call can only be seen on AWS. If the first deploy fails with `AccessDenied ... with an explicit deny` on
`codebuild:StartBuild`, one of these five is the reason: the message does not always say which, so take them out one
by one.

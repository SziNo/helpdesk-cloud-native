# Helpdesk, cloud native

A helpdesk / support ticket app (customers open tickets for their Apple products and follow them; staff answer in
the Django admin), running on **Amazon EKS** the way a real service runs: a managed database, a CDN in front, secrets
that never touch git, keyless CI/CD, logs and metrics. The cluster underneath comes from
[eks-platform-template](https://github.com/SziNo/eks-platform-template); this repository adds the application and
everything around it.

> **Status:** phase A is done (the application and its CI). The AWS parts are built next, phase by phase, then run
> live together. See the [roadmap](#roadmap).

| Part          | Stack                                                                                                      |
| ------------- | ---------------------------------------------------------------------------------------------------------- |
| Backend       | Python 3.14, Django 5.2 LTS, Django REST Framework, simplejwt, gunicorn ([README](apps/backend/README.md)) |
| Frontend      | React 19, TypeScript (strict), Vite, Redux Toolkit ([README](apps/frontend/README.md))                     |
| Database      | Amazon RDS for PostgreSQL 18 (a `postgres` container locally)                                              |
| Delivery      | CloudFront (one HTTPS domain), S3 for the frontend, Envoy Gateway for the API                              |
| Secrets       | AWS Secrets Manager, synced into the cluster by the External Secrets Operator                              |
| CI/CD         | GitHub Actions with OIDC (no AWS keys): tests, image to ECR, migrations, rollout, frontend upload          |
| Observability | Prometheus, Grafana, Loki, Alloy (from the platform): the app's JSON logs                                  |

## Architecture

```text
  browser ── HTTPS ──► CloudFront (one domain, HTTPS)
                         │
                         ├── /api/* ──► VPC origin ──► internal NLB ──► Envoy Gateway (the platform's)
                         │              (CloudFront inside the VPC;            │
                         │              the NLB has no public address)         ▼
                         │                                    backend pods ──► RDS PostgreSQL 18
                         │                                    (gunicorn :8080)  (private subnets)
                         │
                         └── default ─► S3 bucket: index.html + assets/
                                        (private, Origin Access Control; a CloudFront Function
                                        sends app routes like /tickets to index.html)

  Secrets:     AWS Secrets Manager → External Secrets Operator (Pod Identity, read-only) → a Kubernetes Secret
  Migrations:  a Kubernetes Job before every rollout, never at pod start
  Deployment:  GitHub Actions (push) starts a CodeBuild build inside the VPC, which applies the manifests:
               the EKS API stays closed to the internet; no long-lived keys (OIDC), access to ONE namespace
  Logs:        JSON to stdout → Alloy → Loki → Grafana
```

The frontend calls relative `/api/...` paths: one domain, no CORS, no API URL in the build.

## Decisions

Every step with its reasons and the rejected alternatives: [docs/project-notes.md](docs/project-notes.md).

| Question                | Chosen                                                 | Instead of                                        |
| ----------------------- | ------------------------------------------------------ | ------------------------------------------------- |
| Deployment              | push: GitHub Actions → CodeBuild in the VPC (phase C5) | GitOps (Argo CD): the next project shows that one |
| Database                | Amazon RDS for PostgreSQL 18                           | PostgreSQL in the cluster (a StatefulSet)         |
| Secrets in the cluster  | External Secrets Operator, from AWS Secrets Manager    | a Kubernetes Secret written by Terraform          |
| Only through CloudFront | a CloudFront VPC origin to an internal NLB (phase C3b) | a public NLB + a secret header from CloudFront    |
| Manifests               | Kustomize (built into `kubectl`)                       | a Helm chart                                      |
| Frontend                | S3 + CloudFront                                        | an nginx pod in the cluster                       |

## Roadmap

Built **offline first** (phases B-G: code, checked by CI and local tools, no AWS cost), then run **live** in one go
(phase H), like the template was. Details and results of every step: [docs/project-notes.md](docs/project-notes.md).

- [x] **A. Foundations:** the application, the local stack, the repository settings, the app's CI (127 + 32 tests,
      the image build), Dependabot
- [x] **B. Configuration and the image pipeline:** the tfvars of the platform roots (`helpdesk`, 2 zones, 1 NAT,
      observability on, GitOps off), the cost estimate, the repository variables, the caller workflow that pushes
      the backend image to ECR
- [x] **C. The project's AWS parts** (`terraform/app`): RDS, the frontend bucket, CloudFront with its function and
      the VPC origin to the internal Gateway, the secrets (never in the Terraform state), the deploy roles; the lifecycle scripts
      and the CI learn the new root
- [ ] **D. Secrets in the cluster:** the External Secrets Operator with a Pod Identity role that may read only this
      project's secrets
- [x] **E. Manifests** (Kustomize): namespace, ConfigMap, ExternalSecret, migration Job, Deployment, Service,
      HTTPRoute, PodDisruptionBudget, HPA; checked in CI without a cluster
- [x] **F. Deployment** from GitHub Actions: migrate, roll out, upload the frontend, invalidate the cache
- [x] **G. Observability for the app:** a Grafana dashboard from its logs (requests, errors, latency)
- [ ] **H. Live test:** build, push, deploy, use it in the browser, try to bypass CloudFront, read the logs, tear
      down, read the bill
- [ ] **I. Wrap-up:** the findings into the notes, this README final, the project listed in the template

## Repository structure

```text
apps/
├── backend/           Django API + its Dockerfile (the image for EKS)
└── frontend/          React app, built to static files (for S3)
docker-compose.yml     the whole app locally: postgres + migrate + backend + gateway
gateway/nginx.conf     the local stand-in for CloudFront (compose only)
terraform/             bootstrap, infra, platform, account: from the template; app: the project's AWS parts (C)
k8s/apps/helpdesk/     the Kubernetes manifests (E)
scripts/               build, check, destroy, cost: from the template, extended for the app root (C)
.github/workflows/     app-ci (the app's checks), terraform-pr / terraform-apply / ecr-push (the template's),
                       the deployment (F)
docs/                  project-notes.md (this project, step by step), project-questions.md (its check
                       questions with answers), app-history.md (MERN → Django),
                       and the template's learning material (README.md: the learning path)
```

## Run it locally

### 1. Everything in containers (like AWS)

Needs Docker and Node (for the frontend build).

```bash
cp .env.example .env               # fill in POSTGRES_PASSWORD and DJANGO_SECRET_KEY
npm --prefix apps/frontend ci
npm --prefix apps/frontend run build    # the gateway serves apps/frontend/dist
docker compose up --build          # http://localhost:8000
```

- `postgres` (pinned `postgres:18.7-trixie`) starts first; `migrate` runs the migrations once and
  exits; `backend` (gunicorn) starts only after `migrate` **completed successfully**; `gateway`
  starts when the backend's `/readyz` answers.
- Only the gateway is reachable from your machine (`localhost:8000`); postgres and the backend are
  only inside the compose network.
- A staff user for the admin (http://localhost:8000/api/admin/):
  `docker compose exec backend python manage.py createsuperuser`
- The health checks are not routed through the gateway (like through CloudFront). Call them in the
  container: `docker compose exec backend python -c "import urllib.request as u; print(u.urlopen('http://localhost:8080/readyz').read())"`
- After the start (and after the checks above), the backend log must contain no `error` (or
  `critical`) line. The command prints the offending lines and exits non-zero if there is one:
  `! docker compose logs --no-color --no-log-prefix backend | grep -E '"level": "(error|critical)"'`
- After a frontend change: `npm --prefix apps/frontend run build`, then reload the page (the gateway
  serves the folder directly).
- Stop: `docker compose down` (data stays) or `docker compose down -v` (deletes the database volume).

### 2. Development mode (app without containers)

```bash
# PostgreSQL only
docker run -d --name helpdesk-db -p 5432:5432 \
  -e POSTGRES_DB=helpdesk -e POSTGRES_USER=helpdesk -e POSTGRES_PASSWORD=helpdesk \
  postgres:18.7-trixie

# Backend: http://localhost:8080
cd apps/backend
cp .env.example .env               # DJANGO_SECRET_KEY, DB_PASSWORD=helpdesk
uv sync
uv run --env-file .env manage.py migrate
uv run --env-file .env manage.py runserver 8080

# Frontend: http://localhost:3000 (Vite forwards /api to :8080)
cd apps/frontend
npm ci
npm run dev
```

## Run it on AWS

Filled in phase by phase. The platform part is the template's, step by step in its
[README](https://github.com/SziNo/eks-platform-template#step-by-step-on-your-aws-account):

The settings are in a git-ignored `terraform.tfvars` per root (copy the `.example`): `helpdesk`, 2 zones, 1 NAT
gateway, observability on, GitOps off, one ECR repository (`backend`), the Gateway internal; and one more root,
`terraform/app` (the database, the bucket, CloudFront, the secrets, the roles, the deploy build). Every value and why:
[project-notes, "Phase B"](docs/project-notes.md#phase-b-the-platforms-settings-and-the-image-pipeline).

```bash
./scripts/cost-estimate.sh --app-nodes 1   # what it costs per hour: 0.384 USD/h with the database and the secrets (phase C4)
./scripts/apply-all.sh                     # bootstrap -> infra -> platform -> app (~60-70 minutes)
./scripts/smoke-test.sh                    # the platform works (the internal Gateway is tested from a pod)
./scripts/teardown.sh                      # the app first, then everything else (~45-55 minutes)
```

## CI/CD

| Workflow              | When                                                       | What                                                                                                                                                                                                  |
| --------------------- | ---------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `app-ci.yml`          | every pull request                                         | `app-backend`: ruff, pytest on PostgreSQL 18, the image build; `app-frontend`: type check, ESLint, Vitest, build; `k8s-manifests`: the Kustomize folders against the Kubernetes schemas (kubeconform) |
| `terraform-pr.yml`    | every pull request                                         | the template's: Terraform format and validation, the Helm charts, workflow lint, the plan                                                                                                             |
| `terraform-apply.yml` | by hand, with approval                                     | the template's: applies the infra root                                                                                                                                                                |
| `deploy.yml`          | merge to `main` that changes `apps/` or `k8s/`, or by hand | the image (`ecr-push.yml`), then ONE approval: the backend through CodeBuild in the VPC (migration, rollout), the frontend to S3 + CloudFront (skipped until the live phase)                          |
| `ecr-push.yml`        | called, or by hand                                         | the template's: builds and pushes an image with OIDC                                                                                                                                                  |

All seven checks are required by the ruleset `protect-main` (`scripts/github-setup.sh`). Dependabot watches the
actions, the Terraform providers, the backend (`uv`), the frontend (`npm`) and the images, and opens pull
requests every week. Patch releases (bug and security fixes) come automatically; some upgrades are planned by hand
instead, so `dependabot.yml` ignores them: Django majors (5.2 is the LTS line), TypeScript majors (`typescript-eslint`
supports `<6.1`), Python minors (Django 5.2 supports up to 3.14), the nginx mainline (1.30 is the stable line), and
`uv` (pinned in the Dockerfile and in `app-ci.yml`: both are updated together). Why:
[project-notes, "Dependabot's first round"](docs/project-notes.md).

## The application

### Environment variables

| Where          | Variables                                                                                                                                                                                                                                                                                                                        |
| -------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| backend        | required: `DJANGO_SECRET_KEY`, `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DJANGO_ALLOWED_HOSTS`; optional: `DJANGO_CSRF_TRUSTED_ORIGINS`, `DJANGO_DEBUG`, `PORT`, `TRUSTED_PROXY_CIDRS`, `WEB_CONCURRENCY`, `GUNICORN_THREADS`. Details: [apps/backend/README.md](apps/backend/README.md#environment-variables) |
| backend tests  | `TEST_DATABASE_URL` (a local test database only, see the backend README)                                                                                                                                                                                                                                                         |
| frontend       | none at runtime or build time; `VITE_DEV_API_TARGET` only for the dev server                                                                                                                                                                                                                                                     |
| docker compose | `POSTGRES_PASSWORD`, `DJANGO_SECRET_KEY` in the root `.env` (from `.env.example`)                                                                                                                                                                                                                                                |

No secret is in any committed file. Every `.env` is git-ignored (root and both apps); only the
`.env.example` files with empty values are committed.

### Endpoints

| Method           | Path                                           | Auth    |
| ---------------- | ---------------------------------------------- | ------- |
| POST             | `/api/users` (register), `/api/users/login`    | -       |
| GET              | `/api/users/me`                                | Bearer  |
| GET, POST        | `/api/tickets`                                 | Bearer  |
| GET, PUT, DELETE | `/api/tickets/<id>`                            | Bearer  |
| GET, POST        | `/api/tickets/<id>/notes`                      | Bearer  |
|                  | `/api/admin/` (Django admin, staff)            | session |
| GET              | `/healthz`, `/readyz` (probes, not under /api) | -       |

Bodies, answers, status codes and error messages: [apps/backend/README.md](apps/backend/README.md#endpoints).

### Tests

| Part     | Tools                                                 | Tests | Command                                                                                       |
| -------- | ----------------------------------------------------- | ----- | --------------------------------------------------------------------------------------------- |
| backend  | pytest, pytest-django, DRF APIClient, real PostgreSQL | 132   | `TEST_DATABASE_URL=postgresql://helpdesk:helpdesk@localhost:5433/helpdesk_test uv run pytest` |
| frontend | Vitest, jsdom, React Testing Library                  | 32    | `npm test`                                                                                    |

Both run once and return a non-zero exit code on failure, so CI can use them as they are. Both are
independent of test order and time zone. Lint: `uv run ruff check . && uv run ruff format --check .`
(backend), `npm run typecheck && npm run lint` (frontend). The backend tests refuse to run unless
`TEST_DATABASE_URL` is clearly a local test database (see the backend README).

### Versions

| What                            | Version                                     |
| ------------------------------- | ------------------------------------------- |
| Python                          | 3.14.11 (`python:3.14.11-slim-trixie`)      |
| Django / DRF / simplejwt        | 5.2.20 LTS / 3.18.3 / 5.5.1                 |
| psycopg / gunicorn / whitenoise | 3.3.10 / 27.0.1 / 6.12.0                    |
| pytest / pytest-django / ruff   | 9.2.0 / 4.14.0 / 0.17.7                     |
| uv                              | 0.13.15                                     |
| Node.js                         | 26.15.0 LTS                                 |
| TypeScript / Vite / React       | 6.0.3 / 8.4.2 / 19.3.1                      |
| PostgreSQL                      | `postgres:18.7-trixie`                      |
| Gateway (compose only)          | `nginxinc/nginx-unprivileged:1.30.6-alpine` |

The full lists are in the two app READMEs. Every version is pinned exactly: `uv.lock`,
`package-lock.json` and exact image tags. Upgrades Dependabot does not propose (see CI/CD): Django to the next LTS,
TypeScript and Python to a new minor, `uv` (in both files).

**PostgreSQL and RDS:** the default PostgreSQL version of Amazon RDS was 18.3 when this was written
(`aws rds describe-db-engine-versions --default-only --engine postgres`), and RDS offers 18.1-18.7.
Locally the newest 18.x that RDS also offers is used (18.7); the RDS instance should use
`engine_version = "18.7"`. **The major version of the compose / test image must always match the
RDS engine.**

The application's history (MERN → Django, what changed and why): [docs/app-history.md](docs/app-history.md).

## Open points

- **httpOnly cookie instead of `localStorage`.** The token in `localStorage` can be read by any
  script on the page (XSS). An httpOnly, `Secure`, `SameSite` cookie set by the backend would hide
  it from JavaScript; it needs CSRF protection for the API and a change in the frontend's auth
  service.
- **Refresh tokens.** One access token for 30 days means a stolen token works for 30 days and
  cannot be revoked. Short access tokens (minutes) with a refresh token (simplejwt supports it,
  with a blacklist for logout) would fix this.
- **Expired token in the frontend.** After 30 days every call answers `Not authorized` in a toast,
  but the user is not logged out. The frontend could log out on any 401 (an axios interceptor).
- **The real client IP in AWS.** CloudFront's edge addresses are public, so with the default
  `TRUSTED_PROXY_CIDRS` (private ranges) the request log shows the CloudFront edge IP, not the
  visitor. With the VPC origin (phase C3b) CloudFront connects from private addresses inside the VPC,
  which the default `TRUSTED_PROXY_CIDRS` already trusts, and the NLB can be reached only through
  CloudFront: to be checked in the live phase (H).
- **Staff in the app.** Staff answer in the Django admin; there is no staff view in the React app.

## The platform underneath

[eks-platform-template](https://github.com/SziNo/eks-platform-template): VPC, EKS with access entries and Pod
Identity, Karpenter (spot), the AWS Load Balancer Controller, Envoy Gateway, gp3 storage, metrics-server,
Prometheus, Grafana, Loki, Alloy, keyless CI, a cost guardian, and the scripts of the whole life cycle. Its learning
path is copied here: [docs/README.md](docs/README.md).

## How it was built

Step by step, together with Claude (Anthropic's AI assistant) in a chat, deliberately **not** with Claude Code: no
agent wrote the repository for me. Every piece was planned and discussed first; then I put it in place, ran it and
checked it, one part at a time. The goal is to understand every line, not only to have it.

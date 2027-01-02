# Helpdesk, cloud native

A helpdesk / support ticket app (customers open tickets for their Apple products and follow them; staff answer in
the Django admin), running on **Amazon EKS** the way a real service runs: a managed database, a CDN in front, secrets
that never touch git, keyless CI/CD, logs and metrics. The cluster underneath comes from
[eks-platform-template](https://github.com/SziNo/eks-platform-template); this repository adds the application and
everything around it.

> **Status:** built and tested live (phase H, 2026-12-20): the whole walkthrough below ran on AWS, from an empty
> account to the app in the browser and back to an empty account. The two problems the live test found are fixed
> (the notes, "Phase H"). See the [roadmap](#roadmap) and [Run it on AWS, step by step](#run-it-on-aws-step-by-step).

> **Two versions, until the next live test (2027-01-02):**
>
> | Version                                                                                                   | State                                  | What it is                                                                                                                                     |
> | --------------------------------------------------------------------------------------------------------- | -------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------- |
> | [`2b836d5`](https://github.com/SziNo/helpdesk-cloud-native/tree/2b836d55e460e4cc56b8d0e8cf818a8b3b9fa344) | **tested live (2026-12-20), it works** | built, used and torn down on AWS with the walkthrough below (after it only documents, comments, the CI's shell and small script fixes changed) |
> | `main`                                                                                                    | **updated, not yet tested live**       | the same application on the platform of [eks-platform-template](https://github.com/SziNo/eks-platform-template) `844c1a9`                      |
>
> `main` adds: a retry on outside outages, the order of the platform's charts, a teardown that removes what EKS leaves
> behind, `leftovers.sh`, `ui.sh`, and the two backend pods always on two nodes. It was checked offline and by the CI
> only. To build the tested version instead: `git switch -c tested 2b836d5` before step 3. To take the update back on
> `main`: [docs/project-notes.md](docs/project-notes.md), "Brought up to the template", which also says what the next
> live test must show.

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

| Question                | Chosen                                                 | Instead of                                                      |
| ----------------------- | ------------------------------------------------------ | --------------------------------------------------------------- |
| Deployment              | push: GitHub Actions → CodeBuild in the VPC (phase C5) | GitOps (Argo CD): [why not here](#why-codebuild-and-not-gitops) |
| Database                | Amazon RDS for PostgreSQL 18                           | PostgreSQL in the cluster (a StatefulSet)                       |
| Secrets in the cluster  | External Secrets Operator, from AWS Secrets Manager    | a Kubernetes Secret written by Terraform                        |
| Only through CloudFront | a CloudFront VPC origin to an internal NLB (phase C3b) | a public NLB + a secret header from CloudFront                  |
| Manifests               | Kustomize (built into `kubectl`)                       | a Helm chart                                                    |
| Frontend                | S3 + CloudFront                                        | an nginx pod in the cluster                                     |

### Why CodeBuild, and not GitOps?

**The problem.** The cluster's API (what `kubectl` talks to) is not open to the internet: it accepts only my own IP
address. A GitHub Actions job runs on one of GitHub's machines, with a different address every time, so it cannot
reach the cluster.

**The solution here.** GitHub Actions does not deploy; it only asks AWS to start a **CodeBuild** build. That build is
a small machine that AWS starts for a few minutes **inside our own network** (the VPC). From there it reaches the
cluster through its private address, runs the migration and `kubectl apply`, and disappears. The API stays closed, no
key is stored anywhere, and the build has rights in one namespace only.

**What GitOps would do.** With Argo CD nobody comes in from outside at all: a program inside the cluster watches the
git repository and applies what changed. It solves the same problem from the other side, and adds two things a push
deploy does not have: a change made by hand in the cluster is put back, and a rollback is a `git revert`.

**So why not GitOps here?** Not because it is worse. For a new project it would usually be my first choice, and the
three later projects use it ([Feedback Insights](https://github.com/SziNo/feedback-insights-cloud-native),
[Timeledger](https://github.com/SziNo/timeledger-cloud-native),
[Dishpatch](https://github.com/SziNo/dishpatch-cloud-native)). This project shows the **other** model on purpose, done
safely: many companies deploy by push, and the two can only be compared by building both.

| Alternative                            | Why not here                                                                                                                                      |
| -------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------- |
| GitOps with Argo CD                    | the better default for a new project; the later projects show it. Its price: Argo CD's pods run all the time, and every deploy is a commit in git |
| Open the cluster's API to the internet | simple, and every call would still need AWS credentials, but any future bug of the API server could be reached by anyone                          |
| Open it only to GitHub's addresses     | thousands of addresses, shared by everybody's GitHub jobs: a filter that lets in every GitHub user                                                |
| A GitHub runner of our own in the VPC  | dangerous in a public repository: a stranger's pull request could run its code on it, inside our network                                          |
| Deploy from my laptop                  | then the pipeline ends at the image, and the deploy is a manual step                                                                              |

**When to choose which:** push with CodeBuild when one pipeline should do everything in order (image, migration,
rollout, frontend) behind one approval, and the team does not want to run Argo CD. GitOps when there are several apps
or clusters, when git must be the only truth, or when nobody outside may have any right on the cluster. More detail:
[docs/project-notes.md](docs/project-notes.md), "CodeBuild or GitOps".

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
- [x] **D. Secrets in the cluster:** the External Secrets Operator with a Pod Identity role that may read only this
      project's secrets
- [x] **E. Manifests** (Kustomize): the migration Job, the Deployment (two pods, spread over the nodes), the Service,
      the HTTPRoute, the PodDisruptionBudget; checked in CI without a cluster (no HPA: the backend runs a fixed two)
- [x] **F. Deployment** from GitHub Actions: migrate, roll out, upload the frontend, invalidate the cache
- [x] **G. Observability for the app:** a Grafana dashboard from its logs (requests, errors, latency)
- [x] **H. Live test:** build, push, deploy, use it in the browser, try to bypass CloudFront, read the logs, tear
      down; two fixes (the migration Job's ServiceAccount, the backend's pods on two nodes)
- [x] **I. Wrap-up:** the findings into the notes, this README final, the platform's learning material left to the
      template (one place to keep it up to date); the project is listed in the template's README with its next update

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
                       questions with answers), app-history.md (MERN → Django); the platform's
                       learning material is in the template (docs/README.md links it)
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

## Run it on AWS, step by step

> Run end to end in the live test (phase H) and corrected where it was wrong: the times, the costs and the commands
> are the measured ones. The platform part is the template's; its README has the longer version of steps 0-4 and 9:
> [eks-platform-template, "Step by step"](https://github.com/SziNo/eks-platform-template#step-by-step-on-your-aws-account).

### 0. What you need

**Accounts**

| What             | Why                                                                                                        |
| ---------------- | ---------------------------------------------------------------------------------------------------------- |
| an AWS account   | an identity with `AdministratorAccess` (an IAM user with MFA, or IAM Identity Center): never the root user |
| a GitHub account | your own copy of this repository: the CI and the deploy trust only YOUR repository (OIDC)                  |

**Tools** (Linux, macOS or WSL)

| Tool                | Version                                        | Check                      | For                                                                       |
| ------------------- | ---------------------------------------------- | -------------------------- | ------------------------------------------------------------------------- |
| Terraform           | 1.16.x                                         | `terraform version`        | every root                                                                |
| AWS CLI             | v2                                             | `aws --version`            | the scripts, the Terraform login to EKS                                   |
| kubectl             | within one minor version of the cluster (1.37) | `kubectl version --client` | checks, the smoke test                                                    |
| Helm                | 3.x                                            | `helm version`             | the charts (Terraform uses its own copy; the CLI for looking up versions) |
| GitHub CLI          | 2.x                                            | `gh --version`             | the repository settings, the CI secrets                                   |
| jq, curl, git       | any recent                                     | `jq --version`             | the scripts                                                               |
| Docker, Node 26, uv | see "Versions"                                 | `docker --version`         | only to run the app locally and its tests                                 |

**The files you create** (all git-ignored, from the `.example` next to them):

| File                                   | For                                 | From                                                      |
| -------------------------------------- | ----------------------------------- | --------------------------------------------------------- |
| `terraform/bootstrap/terraform.tfvars` | the state bucket                    | `terraform.tfvars.example`                                |
| `terraform/infra/terraform.tfvars`     | VPC, EKS, ECR, the CI roles         | `terraform.tfvars.example`                                |
| `terraform/platform/terraform.tfvars`  | controllers, Gateway, observability | `terraform.tfvars.example`                                |
| `terraform/app/terraform.tfvars`       | the app's AWS parts                 | `terraform.tfvars.example`                                |
| `.env`                                 | only `docker compose` locally       | `.env.example` (`POSTGRES_PASSWORD`, `DJANGO_SECRET_KEY`) |
| `apps/backend/.env`                    | only the development mode           | `apps/backend/.env.example`                               |
| `terraform/*/backend.hcl`              | the remote state                    | nothing: `apply-all.sh` writes it                         |

On AWS no `.env` is used: the settings come from Terraform (a ConfigMap) and the secrets from Secrets Manager.

**Cost** while it runs (eu-west-1, `./scripts/cost-estimate.sh --app-nodes 2` prints it line by line from your tfvars):
**~0.41 USD/hour**, ~10 USD for a day forgotten (two spot apps nodes: the backend's two pods never share one). Always finish with step 8.

### 1. Log in

```bash
aws configure                        # or: aws configure sso && aws sso login --profile <p> && export AWS_PROFILE=<p>
aws sts get-caller-identity          # your ARN: cluster_admin_principal_arns (step 3)
gh auth login && gh auth status
```

### 2. Your own copy of the repository

```bash
gh repo fork SziNo/helpdesk-cloud-native --clone --default-branch-only
cd helpdesk-cloud-native
gh api repos/<you>/helpdesk-cloud-native --jq '"repo:\(.owner.login)@\(.owner.id)/\(.name)@\(.id)"'   # step 3
```

The last line prints the OIDC subject of YOUR copy: the CI and deploy roles trust only that. A fork starts with
GitHub Actions switched off: Actions tab → "I understand my workflows, go ahead and enable them".

### 3. Fill in your values

```bash
for root in bootstrap infra platform app; do
  cp terraform/$root/terraform.tfvars.example terraform/$root/terraform.tfvars
done
```

Every value is explained in the `.example` files. What this project needs (why: [project-notes, "Phase B"](docs/project-notes.md#phase-b-the-platforms-settings-and-the-image-pipeline)):

| Value                                                                         | Where                | Set it to                                                                                                                        |
| ----------------------------------------------------------------------------- | -------------------- | -------------------------------------------------------------------------------------------------------------------------------- |
| `project_name`, `owner`, `region`                                             | all four             | the same everywhere; `owner` a short handle, never an e-mail                                                                     |
| `public_access_cidrs`                                                         | infra                | your IP: `curl -s https://checkip.amazonaws.com` + `/32`                                                                         |
| `cluster_admin_principal_arns`                                                | infra                | `aws sts get-caller-identity --query Arn --output text`                                                                          |
| `github_oidc_subject_prefix`                                                  | infra **and** app    | the line printed in step 2                                                                                                       |
| `create_github_oidc_provider`                                                 | infra                | `false` if `aws iam list-open-id-connect-providers` lists GitHub's, else `true`                                                  |
| `state_bucket_name`                                                           | infra                | `<project_name>-tfstate-<account id>-<region>`                                                                                   |
| `az_count = 2`, `single_nat_gateway = true`, `ecr_repositories = ["backend"]` | infra                | the project's setting (2 zones: the minimum of RDS)                                                                              |
| `cluster_name`                                                                | platform **and** app | `<project_name>-eks`                                                                                                             |
| `enable_observability = true`, `enable_gitops = false`                        | platform             | the project's setting                                                                                                            |
| `gateway = { name = "public", scheme = "internal" }`                          | platform             | **internal**: CloudFront reaches it through a VPC origin, nothing else can                                                       |
| `kubectl_version`                                                             | app                  | the cluster's minor, newest patch: `curl -fsSL https://dl.k8s.io/release/stable-1.37.txt`                                        |
| `external_secrets_chart_version`                                              | app                  | `helm search repo external-secrets/external-secrets` (after `helm repo add external-secrets https://charts.external-secrets.io`) |
| `enable_grafana_dashboard`                                                    | app                  | the same as `enable_observability`                                                                                               |

`apply-all.sh` checks most of these against each other before it builds anything.

### 4. Repository settings (once)

```bash
./scripts/github-setup.sh
```

Protections, the ruleset with the **seven** required checks, the `production` environment (you as reviewer, only
`main`), the variables `AWS_REGION` and `PROJECT_NAME`. Idempotent: safe to run again.

### 5. Build the environment

```bash
./scripts/cost-estimate.sh --app-nodes 2   # two apps nodes: the backend pods never share one (phase H)
./scripts/apply-all.sh                     # ~40 minutes (36 in the live test); read every plan, Enter alone means NO
```

| Phase     | What                                                                                                                                                       | Time      |
| --------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------- | --------- |
| checks    | tools, the four tfvars against each other, your IP, the Gateway internal, the cost                                                                         | seconds   |
| bootstrap | the state bucket                                                                                                                                           | ~1 min    |
| infra     | VPC, EKS, the system nodes, ECR, the CI roles; `y` connects GitHub Actions                                                                                 | ~16 min   |
| platform  | LB controller, Karpenter, the internal Gateway, observability                                                                                              | ~8-10 min |
| app       | RDS, S3 + CloudFront + its VPC origin, secrets, roles, the deploy build, External Secrets, the namespace, the dashboard; `y` connects the deploy to GitHub | ~14 min   |
| summary   | nodes, pods, the app's address, the command for the admin password                                                                                         |           |

### 6. The first deploy

```bash
gh workflow run deploy.yml --ref main      # the image, then the deploy waits for your approval
sleep 20
run_id=$(gh run list --workflow deploy.yml --limit 1 --json databaseId --jq '.[0].databaseId')
env_id=$(gh api repos/<you>/helpdesk-cloud-native/environments/production --jq .id)
gh api -X POST "repos/<you>/helpdesk-cloud-native/actions/runs/$run_id/pending_deployments" \
  -F "environment_ids[]=$env_id" -f state=approved -f comment="first deploy"
gh run watch "$run_id"                     # the image, the CodeBuild log, the frontend upload
```

(Approving in the browser works too: the run's page → Review deployments; GitHub also e-mails the required reviewer
a link to it.) From now on every merge that changes `apps/` or `k8s/` deploys the same way: it starts by itself, so
do not start a second run by hand after such a merge.

### 7. Check that it works

**The platform:**

```bash
./scripts/smoke-test.sh                    # the internal Gateway is tested from a pod inside the VPC
./scripts/ui.sh urls                       # every address: the app, Grafana
```

**The app in a browser:**

```bash
terraform -chdir=terraform/app output -raw frontend_url     # https://<id>.cloudfront.net
```

Open it, register, create a ticket, add a note. Reload the page on a ticket's address: it must stay (the SPA routing).

**The API from the command line:**

```bash
URL=$(terraform -chdir=terraform/app output -raw frontend_url)
curl -s -o /dev/null -w '%{http_code}\n' "$URL/api/users/me"     # 401: the API answers, it wants a token
TOKEN=$(curl -s -X POST "$URL/api/users" -H 'Content-Type: application/json' \
  -d '{"name":"Test","email":"test@example.com","password":"Correct-Horse-42"}' | jq -r .token)
curl -s -X POST "$URL/api/tickets" -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"product":"iPad","description":"A test ticket"}' | jq .
curl -s "$URL/api/tickets" -H "Authorization: Bearer $TOKEN" | jq length     # 1
```

**The admin** at `$URL/api/admin/`: e-mail `admin@example.com`, the password from Secrets Manager:

```bash
aws secretsmanager get-secret-value --secret-id "$(terraform -chdir=terraform/app output -raw app_secret_name)" \
  --query SecretString --output text | jq -r .DJANGO_SUPERUSER_PASSWORD
```

**What is running, and what is closed:**

```bash
kubectl -n helpdesk get pods,jobs,externalsecrets      # backend 2/2 Running, migrate Complete, SecretSynced
# The NLB is internal: no answer from your machine
NLB=$(kubectl -n envoy-gateway-system get svc -l gateway.envoyproxy.io/owning-gateway-name=public \
  -o jsonpath='{.items[0].status.loadBalancer.ingress[0].hostname}')
curl -s --max-time 5 "http://$NLB/api/users/me" || echo "not reachable from here: as it should be"
# The deploy's rights: its group may apply the app, but may not read secrets
kubectl auth can-i create deployments -n helpdesk --as=check --as-group=helpdesk-deployers   # yes
kubectl auth can-i get secrets        -n helpdesk --as=check --as-group=helpdesk-deployers   # no
```

**The dashboard** (`./scripts/ui.sh grafana` does both lines):

```bash
terraform -chdir=terraform/platform output -raw grafana_admin_password    # user: admin
kubectl -n monitoring port-forward svc/kube-prometheus-stack-grafana 3000:80
# http://localhost:3000 → Dashboards → "Helpdesk backend" (after a few requests to the app)
```

### 8. Destroy everything

```bash
./scripts/teardown.sh                      # type the project name once; ~20-25 minutes (21 in the live test)
```

The app root first (CloudFront, its VPC origin, RDS, the secrets, the roles), then the platform, the infrastructure
and the state bucket. At the end it lists what could still cost money (it must be empty), the RDS instances and the
CloudFront distributions included.

- **The VPC origin is slow to delete:** ~10 minutes of `Still destroying...`. Its status meanwhile is `Deploying`
  (the deletion spreading to CloudFront's edge locations), not stuck:
  `aws cloudfront list-vpc-origins --query "VpcOriginList.Items[].{id:Id,status:Status}" --output table`.
- **"The tagging API still lists N resources"** right after a teardown is normal: it forgets deleted resources only
  after a while. The real check asks every service about its own resources:

  ```bash
  ./scripts/leftovers.sh                   # none everywhere; the account's GitHub OIDC provider may stay
  ```

### 9. Cost guardian (on while you build, off at the end)

A budget, a daily anomaly check and an hourly "something is still running" mail, independent of the environment:
`terraform/account/`, the same as the template's step 9. Turn it on **before step 5**, and off **after step 8**
once its test says the account is clean: on a learning account nothing stays behind, not even the guardian (it costs
only cents, but zero is the rule).

```bash
cp terraform/account/terraform.tfvars.example terraform/account/terraform.tfvars
./scripts/cost-guardian.sh apply && ./scripts/cost-guardian.sh test    # before step 5
./scripts/cost-guardian.sh test      # after step 8: "nothing to report", clusters 0, billed_resources 0
./scripts/cost-guardian.sh destroy   # then off
```

The test also runs the weekly AI summary once: a Bedrock model (Claude Haiku 4.5, through the `eu.` inference
profile) summarizes the region's costs in the mail. It worked in the live test; the model must be enabled for the
account (Bedrock → Model access) first.

### Optional: your own domain

The app is at `https://<id>.cloudfront.net`. For an address like `https://helpdesk.example.com`, five pieces on AWS.
Not built into this project (it costs money and needs a real domain to test), so here is the plan:

1. **The domain and its hosted zone, by hand, outside Terraform:** Route 53 → Registered domains (a `.com` is about
   15 USD a year), which also creates a hosted zone (0.50 USD a month). A domain bought elsewhere: create the hosted
   zone and set its four name servers at the registrar. Made by hand because both must outlive every teardown; the
   hosted zone is the one thing that keeps costing while nothing runs.
2. **A certificate (ACM, free) in `us-east-1`:** CloudFront accepts certificates only from that region, so the app
   root needs a second AWS provider, validated through a DNS record in the hosted zone:

   ```hcl
   provider "aws" {
     alias  = "us_east_1"
     region = "us-east-1" # CloudFront's certificates live here, whatever region the rest is in
   }

   resource "aws_acm_certificate" "site" {
     count             = var.domain_name == null ? 0 : 1 # no domain: nothing changes
     provider          = aws.us_east_1
     domain_name       = var.domain_name
     validation_method = "DNS"
   }
   # + aws_route53_record for its validation record, + aws_acm_certificate_validation (waits until it is issued)
   ```

3. **CloudFront:** `aliases = [var.domain_name]`, and a `viewer_certificate` with the certificate's ARN,
   `ssl_support_method = "sni-only"`, `minimum_protocol_version = "TLSv1.2_2021"`.
4. **Route 53:** an `A` and an `AAAA` alias record of the domain, pointing to the distribution.
5. **Django, the one most easily forgotten:** `DJANGO_ALLOWED_HOSTS` and `DJANGO_CSRF_TRUSTED_ORIGINS` in the
   ConfigMap of `terraform/app/namespace.tf` allow only the CloudFront address now. Add the domain to both,
   otherwise every request gets `400 Bad Request` and the admin's login a CSRF error.

With a `domain_name` variable that defaults to `null`, everything stays as it is until a domain is given; with one,
the certificate, the records and the CloudFront settings are created and destroyed with the app root, and only the
domain and its hosted zone stay.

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
- **Two pods, two nodes: to be seen live.** `minDomains: 2` makes the second backend pod wait for a second apps node,
  which Karpenter starts (the template's example). Added with the template update, not run on AWS yet.

## The platform underneath

[eks-platform-template](https://github.com/SziNo/eks-platform-template): VPC, EKS with access entries and Pod
Identity, Karpenter (spot), the AWS Load Balancer Controller, Envoy Gateway, gp3 storage, metrics-server,
Prometheus, Grafana, Loki, Alloy, keyless CI, a cost guardian, and the scripts of the whole life cycle. Its learning
material (the learning path, the guides, the notes and the check questions) stays there, in one place:
[the template's docs/README.md](https://github.com/SziNo/eks-platform-template/blob/main/docs/README.md).

## How it was built

Step by step, together with Claude (Anthropic's AI assistant) in a chat, deliberately **not** with Claude Code: no
agent wrote the repository for me. Every piece was planned and discussed first; then I put it in place, ran it and
checked it, one part at a time. The goal is to understand every line, not only to have it.

## License

[MIT](LICENSE)

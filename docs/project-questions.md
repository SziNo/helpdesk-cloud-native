# Check questions: helpdesk-cloud-native

The questions asked while THIS project was being built, phase by phase, with their answers. Try to answer before you
open the answer. Where the first guess was wrong or half right, **"The trap"** says what it missed: those are the
most useful to read again.

The platform's questions (the cluster, Karpenter, the Gateway, Argo CD...) are in the template's
[guides/questions/check-questions.md](https://github.com/SziNo/eks-platform-template/blob/main/docs/guides/questions/check-questions.md). The reasons behind every answer are in
[project-notes.md](project-notes.md).

## Contents

1. [Phase A: the application and its CI](#1-phase-a-the-application-and-its-ci)
2. [Helm, Kustomize and Terraform](#2-helm-kustomize-and-terraform)
3. [Phase B: the platform's settings and the image pipeline](#3-phase-b-the-platforms-settings-and-the-image-pipeline)
4. [Phase C1: the app root's skeleton](#4-phase-c1-the-app-roots-skeleton)
5. [Phase C2: the database](#5-phase-c2-the-database)
6. [Phase C3a: the frontend (S3 + CloudFront)](#6-phase-c3a-the-frontend-s3--cloudfront)
7. [Phase C3b: the API through a VPC origin](#7-phase-c3b-the-api-through-a-vpc-origin)
8. [Phase C4: the app's secrets (write-only)](#8-phase-c4-the-apps-secrets-write-only)
9. [Phase C5a: the roles (frontend upload, External Secrets)](#9-phase-c5a-the-roles-frontend-upload-external-secrets)
10. [Phase C5b: the backend deploy through CodeBuild](#10-phase-c5b-the-backend-deploy-through-codebuild)
11. [Phase C6: the lifecycle scripts learn the app root](#11-phase-c6-the-lifecycle-scripts-learn-the-app-root)
12. [Phase D1: the app's place in the cluster](#12-phase-d1-the-apps-place-in-the-cluster)
13. [Phase D2: External Secrets](#13-phase-d2-external-secrets)
14. [Phase E1: the backend's manifests](#14-phase-e1-the-backends-manifests)
15. [Questions asked while building](#15-questions-asked-while-building-not-check-questions)
16. [Phase E2: the migration Job](#16-phase-e2-the-migration-job)
17. [Phase E3: a CI check for the manifests](#17-phase-e3-a-ci-check-for-the-manifests)
18. [Phase F: the deployment](#18-phase-f-the-deployment)
19. [Phase G: the Grafana dashboard](#19-phase-g-the-grafana-dashboard)
20. [Phase H: the live test](#20-phase-h-the-live-test)
21. [After the project: lessons from the next one](#21-after-the-project-lessons-from-the-next-one)
22. [Brought up to the template; CodeBuild or GitOps](#22-brought-up-to-the-template-codebuild-or-gitops)

---

## 1. Phase A: the application and its CI

Notes: "Phase A: foundations", "Phase A2: the application's CI"

**1.1** The backend gets an image and pods. Why does the frontend get neither?

<details><summary>Answer</summary>

The built frontend is only static files (HTML, JS, CSS): nothing has to run on a server to serve them. S3 keeps them
and CloudFront serves them from its edge locations, with HTTPS and caching, for cents. Pods for it would mean an
nginx image, nodes, scaling and monitoring for something a bucket does better and cheaper.

</details>

**1.2** `app-ci.yml` got its two checks (`app-backend`, `app-frontend`) into the ruleset only **after** its pull request
was merged. Why not in the same step?

<details><summary>Answer</summary>

A required check turns green only when a workflow on the branch produces it. Before the merge `app-ci.yml` existed only
on the PR's branch: every other pull request, started from the old `main` (a Dependabot one, say), would wait forever
for two checks that nothing runs. The rule: the workflow on `main` first, then make its checks required.

</details>

## 2. Helm, Kustomize and Terraform

Guide (in the template): [guides/infrastructure/12-helm-kustomize-terraform.md](https://github.com/SziNo/eks-platform-template/blob/main/docs/guides/infrastructure/12-helm-kustomize-terraform.md)
(it has seven more questions)

**2.1** You change a template of `terraform/platform/charts/platform-gateway`. Why does `terraform plan` show the
change now, and what did it show before the `chartHash` fix?

<details><summary>Answer</summary>

`chartHash` is the SHA-1 of every file of the chart, put into the release's values. An edited template changes the
hash, so the values change and the plan shows an upgrade. Before the fix the helm provider noticed a change of a
**local** chart only through a new `version` in its `Chart.yaml`: the plan said "No changes", and the edit never reached
the cluster, without any error.

</details>

## 3. Phase B: the platform's settings and the image pipeline

Notes: "Phase B: the platform's settings and the image pipeline"

**3.1** `app-backend.yml` has a `paths:` filter, `app-ci.yml` deliberately has none. Why is each right?

<details><summary>Answer</summary>

`app-ci.yml` gives **required** checks. With a `paths:` filter a docs-only pull request would never start it, and the
ruleset would wait forever for checks that never come. `app-backend.yml` is not a required check, it runs after the
merge: the filter only saves building the same image again after a merge that did not touch the backend.

</details>

## 4. Phase C1: the app root's skeleton

Notes: "Phase C1: the app root's skeleton"

**4.1** Why can `terraform/app` be `validate`d now, but not `plan`ned?

<details><summary>Answer</summary>

`data "aws_eks_cluster"` asks AWS during the plan: "give me the cluster called `helpdesk-eks`". The cluster does not
exist yet, so the plan stops with an error. `validate` only checks the code (syntax, types, references) and never calls
AWS. The plan runs in phase H, when the cluster is up. The template's `terraform/platform` works the same way.

</details>

**4.2** Why does the app root read the VPC, the subnets and the security group from the cluster
(`data "aws_eks_cluster"`), and not from the infra root's state (`terraform_remote_state`)?

<details><summary>Answer</summary>

Asking AWS needs one read right (`eks:DescribeCluster`). Reading the infra state needs access to the whole state file,
which holds every infra output and possibly sensitive values, and it ties this root to the names of the infra
outputs: rename one and the app root breaks. Like asking for a phone number in a phone book instead of borrowing
another team's whole notebook.

</details>

**4.3** The database will allow port 5432 from the cluster security group. Why not from the VPC's CIDR?

<details><summary>Answer</summary>

The CIDR is every address in the VPC: the NAT gateway, the load balancer, anything launched there later. The cluster
security group is on every node and nothing else: the system nodes get it from EKS, the Karpenter nodes find it by
the `karpenter.sh/discovery` tag. With the VPC CNI a pod's traffic leaves through its node, with the node's security
groups, so "from this group" means "from the pods of this cluster".

</details>

## 5. Phase C2: the database

Notes: "Phase C2: the database (RDS PostgreSQL)"

**5.1** Why is the database password not in the Terraform state, and what would happen with `random_password`?

<details><summary>Answer</summary>

`manage_master_user_password = true`: RDS generates the password and keeps it in a Secrets Manager secret. Terraform
never sees it, it only gets the secret's ARN (`master_user_secret[0].secret_arn`). `random_password` stores its result
in the state in plain text: the state in S3 is encrypted, but anyone who can read the bucket, or runs
`terraform show`, can read the password.

**The trap:** "because of `manage_master_user_password`" is right, but the point is **who generates and keeps** the
password: RDS, not Terraform.

</details>

**5.2** Why does the database's security group need no egress (outbound) rule?

<details><summary>Answer</summary>

The security group only controls traffic the database **starts**, and PostgreSQL never starts a connection: it only
answers. Security groups are stateful: the answer to an allowed incoming connection is always let out. The default
"allow all out" rule would only be a risk: a compromised database could send data anywhere.

**The trap:** "outbound is needed for patching". That is true for an EC2 node that downloads its updates. RDS is a
managed service: AWS patches it through its own management network, not through our security group. Rule of thumb:
an egress rule only for something that really has to open a connection.

</details>

**5.3** What would be wrong with `skip_final_snapshot = false` in a lab that is destroyed after every session?

<details><summary>Answer</summary>

The destroy would fail at once: `skip_final_snapshot = false` requires a `final_snapshot_identifier`. Even with one:
the teardown would wait minutes for the snapshot; the snapshot would stay after the teardown and cost money; and the
next destroy would try to make a snapshot with the same name, which already exists, and fail again. In production
`false` is right: the final snapshot is the last safety net before a database is gone.

**The trap:** "it would run into an error" was a guess, and right. The cost and the leftover snapshot are the other
half.

</details>

## 6. Phase C3a: the frontend (S3 + CloudFront)

Notes: "Phase C3a: the frontend (S3 + CloudFront)"

**6.1** Somebody finds the bucket's name and opens `https://<bucket>.s3.eu-west-1.amazonaws.com/index.html`. What
happens, and what stops them?

<details><summary>Answer</summary>

`403 AccessDenied`. The bucket policy allows `s3:GetObject` to one principal only: the CloudFront service, and only
when the request comes from our distribution (`AWS:SourceArn`). A browser's request is unsigned, so it is nobody's.
The public access block makes sure no later policy or ACL can open the bucket to everyone.

</details>

**6.2** The user is on `/tickets/42` and presses refresh. What would they see without the CloudFront Function, and
why not a 404?

<details><summary>Answer</summary>

An S3 error page in XML, `AccessDenied`. There is no `tickets/42` key in the bucket: the page exists only in the
React app. S3 answers 403 instead of 404 because the policy does not allow `s3:ListBucket`: without it S3 does not
tell whether a key exists. The function rewrites every path without a file extension to `/index.html`, the browser
keeps its URL, and React Router shows the ticket.

</details>

**6.3** Why does the bucket policy need the `AWS:SourceArn` condition? The principal is already
`cloudfront.amazonaws.com`.

<details><summary>Answer</summary>

`cloudfront.amazonaws.com` is every CloudFront distribution of every AWS account. Without the condition anybody could
create a distribution with our bucket as its origin and OAC, and read the files through it (the "confused deputy"
problem). The condition narrows it to one distribution: ours.

</details>

## 7. Phase C3b: the API through a VPC origin

Notes: "Phase C3b: the API through a VPC origin"

**7.1** The first plan was a public NLB with a secret header from CloudFront. Why is an internal NLB with a VPC origin
better?

<details><summary>Answer</summary>

Nobody can skip CloudFront: the NLB has no public address. The traffic from CloudFront to the NLB stays on AWS's
network; with a public NLB it would be plain HTTP over the internet (no own domain, so no certificate), logins and
tokens included. And there is no secret to keep, store and rotate in three places.

</details>

**7.2** The default behavior has `redirect-to-https`, the `/api/*` behavior `https-only`. Why the difference?

<details><summary>Answer</summary>

A redirect (301) is harmless for a page: the browser loads it again over HTTPS. For an API call it is not: after a
301 the browser sends a POST again as a GET, without its body. `https-only` answers a plain-HTTP API call with an error
at once, instead of turning it into a different request.

</details>

**7.3** Why is the NLB found with `data "aws_lb"` and tags, and what happens when a second `LoadBalancer` Service
appears in the cluster?

<details><summary>Answer</summary>

The NLB is made by the AWS Load Balancer Controller, not by Terraform, so Terraform does not know its name; the
controller puts the same tags on everything it makes (the cluster's name, `LoadBalancer`). With a second
`LoadBalancer` Service two NLBs match: the data source stops the plan with an error instead of picking one. Failing
loudly is the point.

</details>

**7.4** Why does the API behavior pass the viewer's `Host` header on (`AllViewer`), when the S3 origin must not get
it?

<details><summary>Answer</summary>

Django checks `Host` against `ALLOWED_HOSTS`, and the CSRF check compares origins: with the viewer's host
(`<id>.cloudfront.net`) both see the address the browser really used. Without it Django would see the NLB's internal
name. S3 is different: it finds the bucket by the `Host` header, so it must get its own name (CloudFront sets it).

</details>

## 8. Phase C4: the app's secrets (write-only)

Notes: "Phase C4: the app's secrets (write-only)"

**8.1** After the apply, where is the Django secret key: in the plan, in the state, in Secrets Manager?

<details><summary>Answer</summary>

Only in Secrets Manager. The value comes from an `ephemeral` resource (it exists only while Terraform runs) and goes
through a write-only argument (`secret_string_wo`): Terraform sends it to AWS and keeps it nowhere. The plan shows it
as hidden, the state does not have it at all.

</details>

**8.2** What is `secret_string_wo_version` for? What happens if you apply again without changing it?

<details><summary>Answer</summary>

Terraform cannot compare a value it never stored, so it writes the secret only when this number changes. Applying
again without a change does nothing to the secret, even though a new random value is generated (and thrown away).
To rotate by hand: raise `app_secret_version` and apply.

</details>

**8.3** Why `recovery_window_in_days = 0`?

<details><summary>Answer</summary>

By default a deleted secret waits 30 days before it is really gone, and its name stays taken. The lab is destroyed
after every session: the next build would fail with "a secret with this name is already scheduled for deletion". In
production the recovery window is a safety net and stays on.

</details>

**8.4** Why is the database password not in this secret?

<details><summary>Answer</summary>

RDS generates, keeps and rotates it (`manage_master_user_password`, phase C2) in its own secret. Copying it here would
make a second copy that goes stale at the first rotation. External Secrets reads both secrets.

</details>

## 9. Phase C5a: the roles (frontend upload, External Secrets)

Notes: "Phase C5a: the roles (frontend upload, External Secrets)"

**9.1** Why can a GitHub-hosted runner not run `kubectl apply` against this cluster, and what does the project do
instead?

<details><summary>Answer</summary>

The EKS API accepts only my IP address (`public_access_cidrs`), and a GitHub-hosted runner gets a random address
every run: the connection times out. The project keeps the API closed: GitHub Actions (OIDC, after approval) starts
a CodeBuild build that runs inside the VPC and reaches the API through the private endpoint (phase C5b).

</details>

**9.2** The deploy roles trust `<repo>:environment:production`, not `<repo>:ref:refs/heads/main`. Why?

<details><summary>Answer</summary>

When a job uses a GitHub environment, the token's `sub` ends in `:environment:<name>`, not in the branch. The
`production` environment allows only `main` and needs my approval, so the role can be assumed only by an approved job
from `main`. With `:ref:refs/heads/main` any job on `main` could deploy, without an approval.

</details>

**9.3** Why is `s3:ListBucket` given on the bucket's ARN, but `s3:PutObject` on `<bucket ARN>/*`?

<details><summary>Answer</summary>

Listing is an action on the bucket itself, writing and deleting act on the objects in it. IAM matches the action
against the resource: `ListBucket` on `.../*` or `PutObject` on the bare bucket ARN never matches, and the request is
denied without any hint in the policy.

</details>

**9.4** The External Secrets role's association names a namespace and a ServiceAccount that do not exist yet. Is that
a problem, and what happens if phase D installs External Secrets under other names?

<details><summary>Answer</summary>

Not a problem: the association is only a mapping (cluster + namespace + ServiceAccount → role), checked when a pod
starts. With other names nothing matches: the pods start without AWS credentials, and every ExternalSecret fails
with an authentication error. So D must use exactly `external-secrets` / `external-secrets`.

</details>

## 10. Phase C5b: the backend deploy through CodeBuild

Notes: "Phase C5b: the backend deploy through CodeBuild in the VPC"

**10.1** How does a deploy started from GitHub Actions reach the EKS API, when the API accepts only my IP from the
internet?

<details><summary>Answer</summary>

GitHub Actions only starts a CodeBuild build (`codebuild:StartBuild`). The build runs in the private subnets of the
VPC and talks to the cluster's **private** endpoint, which the internet never sees; one security group rule lets the
build's security group in on 443. The GitHub role itself has no cluster access at all.

</details>

**10.2** Why is the buildspec in this repository and read by Terraform, and not in the source the build checks out?

<details><summary>Answer</summary>

With the buildspec in the checked-out source, the commit being deployed would decide what the deploy does: a change
to that file would run with the build's cluster rights. Read by Terraform, the steps change only through a reviewed
and applied Terraform change; the caller gives only `COMMIT_SHA`, checked by a regex first.

</details>

**10.3** Why does the build's role get a Kubernetes group and no `AmazonEKSEditPolicy`?

<details><summary>Answer</summary>

`AmazonEKSEditPolicy` is Kubernetes' built-in `edit` role: it has no rights on CRDs such as `HTTPRoute` and
`ExternalSecret`, which the app's manifests contain. A group with a Role written for exactly the app's objects in
`helpdesk` (phase D) gives what the deploy needs and nothing more.

</details>

**10.4** Why does the build get its own security group instead of the cluster security group, which would already
reach the API?

<details><summary>Answer</summary>

Everything that trusts the cluster security group would then trust the build too: the database's rule (C2) lets in
that group, so the build could connect to PostgreSQL. Its own group reaches only what is opened for it: the API, on 443.

</details>

## 11. Phase C6: the lifecycle scripts learn the app root

Notes: "Phase C6: the lifecycle scripts learn the app root"

**11.1** Why is the app root built after the platform, and destroyed before it?

<details><summary>Answer</summary>

It reads what the others made: the cluster, the Gateway's NLB, the subnets (data sources). Build: everything it reads
must exist first. Destroy: its data sources are read during the destroy's plan too, so they must still find the
cluster and the NLB; and what it built (RDS, the VPC origin's network interfaces) sits in the VPC and would block the
VPC delete. Build and destroy orders are each other's reverse.

</details>

**11.2** Why does the teardown's new step get the number 1b instead of renumbering the steps?

<details><summary>Answer</summary>

The template's notes and guides refer to the steps by number ("step 2", "step 6"). With the old numbers kept, the two
repositories' scripts and documents can still be compared line by line.

</details>

**11.3** The cluster is gone, but the app root still has resources. Why not just delete its state file?

<details><summary>Answer</summary>

The resources would stay in AWS (RDS, CloudFront, the secrets) and cost money, while no script knows about them any
more. The way out: build the platform again (a cluster and an NLB exist again for the data sources), then run the
teardown: step 1b destroys the app root normally.

</details>

**11.4** How does the smoke test know that the Gateway is internal, and why not from the NLB's DNS name?

<details><summary>Answer</summary>

It reads the scheme annotation from the LoadBalancer Service that Envoy Gateway made for the Gateway
(`gateway_scheme` in `lib/common.sh`): the cluster has the exact setting the NLB was created with. A DNS name
convention is a guess, and not every load balancer type follows it.

</details>

**11.5** Why are the app root's settings checked at the start of `apply-all.sh`, not at step 5?

<details><summary>Answer</summary>

Step 5 comes after ~30 minutes of infra and platform. A wrong value found there costs that time (and money); found at
the start it costs nothing, because nothing has been built yet. Fail fast, before the expensive part.

</details>

## 12. Phase D1: the app's place in the cluster

Notes: "Phase D1: the app's place in the cluster (namespace, deploy rights, values from Terraform)"

**12.1** Why does Terraform create the `helpdesk` namespace, and not the deploy build?

<details><summary>Answer</summary>

Creating a namespace is a cluster-wide right: the deploy would need more than its own namespace. And the namespace's
labels are rules (`gateway-access`, `pod-security`): what the deploy can create, a bad commit can change. Made by a
reviewed Terraform apply, they stay as decided.

</details>

**12.2** What does `pod-security.kubernetes.io/enforce: restricted` do, and what will the manifests have to contain?

<details><summary>Answer</summary>

The Pod Security admission refuses every pod in the namespace that breaks the `restricted` standard, at creation.
The manifests (phase E) must run as non-root (`runAsNonRoot: true`; the image is user 10001), set
`seccompProfile: RuntimeDefault`, `allowPrivilegeEscalation: false` and drop all capabilities.

</details>

**12.3** Why may the deploy not read Secrets or change RoleBindings, when it deploys the app that uses them?

<details><summary>Answer</summary>

It does not need to: the pods read the Secrets (`envFrom`), External Secrets writes them. A deploy that can read
secrets can leak them in its build log. And a deploy that can change RoleBindings can give itself any right in the
namespace: the Role would limit nothing.

</details>

**12.4** Why are `DB_HOST` and the CloudFront domain in a ConfigMap written by Terraform, not in the Kustomize files?

<details><summary>Answer</summary>

They exist only after this root's apply and change with every build of the lab. Terraform knows them (resource
attributes) and writes them where the pods read them. In the Kustomize files they would have to be copied by hand,
or synced by a script, after every build: a second copy that goes stale.

</details>

**12.5** `DJANGO_ALLOWED_HOSTS` is only the CloudFront domain. Why do the kubelet's probes, which send the pod's IP
as the Host, still pass?

<details><summary>Answer</summary>

The app's `HealthCheckMiddleware` is the first middleware: it answers `/healthz` and `/readyz` before Django's host
check runs. Every other request must carry the CloudFront domain as its Host.

</details>

## 13. Phase D2: External Secrets

Notes: "Phase D2: External Secrets (the secrets reach the namespace)"

**13.1** External Secrets reads Secrets Manager. With what credentials, and where are they stored?

<details><summary>Answer</summary>

With the controller's Pod Identity role (C5a): EKS gives its pods temporary credentials because their ServiceAccount
(`external-secrets` in `external-secrets`) is in the association. Nothing is stored: the SecretStore has no `auth`
block, so ESO uses the controller's own credentials, and the role may read exactly two secret ARNs.

</details>

**13.2** Why a namespaced `SecretStore` and not a `ClusterSecretStore`?

<details><summary>Answer</summary>

A `ClusterSecretStore` can be used from every namespace: any ExternalSecret anywhere could read the two secrets
through the controller's role. The namespaced `SecretStore` works only for ExternalSecrets in `helpdesk`.

</details>

**13.3** Why are the SecretStore and the ExternalSecrets in a local Helm chart, not `kubernetes_manifest` resources?

<details><summary>Answer</summary>

They are objects of CRDs that the External Secrets chart installs in the same apply. `kubernetes_manifest` checks the
CRD at plan time, before the chart has run, and fails. A local chart is not checked at plan time. The same reason the
template's Karpenter NodePool and Gateway are local charts.

</details>

**13.4** RDS rotates the database password. When does a running backend pod get the new one?

<details><summary>Answer</summary>

ESO updates the Kubernetes Secret within an hour (`refreshInterval: 1h`), but a pod reads its environment variables
only when it starts: it keeps the old password until it is restarted. Phase E decides how the restart happens. A lab
session is far shorter than the 7-day rotation, so it does not hit us yet.

</details>

**13.5** Why does the operator wait for its pods (`wait = true`) before our chart is installed?

<details><summary>Answer</summary>

The operator has a validating webhook: every SecretStore and ExternalSecret is sent to it at creation. If our chart
came while the webhook's pod was still starting, the API server could not reach it and would refuse the objects.

</details>

## 14. Phase E1: the backend's manifests

Notes: "Phase E1: the backend's manifests (Kustomize)"

**14.1** Why is the image in the Deployment only `backend`, without the ECR address and a tag?

<details><summary>Answer</summary>

The ECR registry's address contains the AWS account ID, and the repository is public. The deploy build sets the real
image at deploy time (`kustomize edit set image backend=<registry>/helpdesk/backend:<commit SHA>`), from values it
gets in AWS: nothing account-specific is in git.

</details>

**14.2** Why does the readiness probe check the database, but the liveness probe does not?

<details><summary>Answer</summary>

A failed readiness probe only takes the pod out of the traffic; a failed liveness probe restarts it. If the liveness
probe checked the database, a short database outage would restart every backend pod at the same time: the outage
would get longer, not shorter. The database belongs to "can it serve?", not to "is the process alive?".

</details>

**14.3** Why a memory limit, but no CPU limit?

<details><summary>Answer</summary>

Memory cannot be taken back: a leaking pod without a limit can fill the node and get other pods killed; with a limit
only it restarts. CPU can be shared: the request already guarantees the pod's share, and a limit would throttle it
even when the node has idle CPU, making responses slower for nothing.

</details>

**14.4** Why does the backend get only `DJANGO_SECRET_KEY` from `app-secrets`, not the whole Secret?

<details><summary>Answer</summary>

The Secret also holds the admin's password, which only the migration Job needs (to create the admin user). In the
server's environment it would be one more place it could leak from (an error page, a debug dump, a broken pod), for no
use at all.

</details>

**14.5** What does `preStop: sleep 5` prevent?

<details><summary>Answer</summary>

When a pod is deleted, removing it from the endpoints and stopping it happen at the same time. Without the pause
gunicorn could stop accepting while Envoy still sends it requests: a few 502 errors in every rollout. The 5 seconds
let Envoy learn first; then SIGTERM, and gunicorn finishes what is running.

</details>

## 15. Questions asked while building (not check questions)

Questions that came up during the work, with the answers that clarified them.

**15.1** `terraform/app` has `frontend.tf` and `database.tf`. Where is the backend?

<details><summary>Answer</summary>

The frontend and the database are AWS resources (S3, CloudFront, RDS), so Terraform makes them. The running backend is
Kubernetes objects (a Deployment, its pods), so the deploy makes them (`k8s/apps/helpdesk/`, phases E and F).
Everything around it is Terraform: the ECR repository, the nodes, the route, the database, the secrets, the settings,
the namespace and the deploy's rights. The split follows the speed of change: infrastructure a few times a month, the
backend with every merge. Notes: "Where is the backend?".

</details>

**15.2** Is CodeBuild something like Terraform, only AWS-native?

<details><summary>Answer</summary>

No: CodeBuild runs commands in a fresh container on demand, like a GitHub Actions runner, only on AWS's machines
(and here inside our VPC). AWS's counterpart of Terraform is CloudFormation (or the CDK). Notes: "What CodeBuild is".

</details>

**15.3** Does CodeBuild run inside the VPC because of the backend?

<details><summary>Answer</summary>

Because of the cluster's API, not the backend. The EKS API accepts only my IP from the internet; its private
endpoint is reachable only inside the VPC. The deploy must talk to the API (`kubectl apply`), so it runs there. Every
step that does not talk to the cluster (tests, image build and push, the frontend upload) stays on GitHub Actions.

</details>

**15.4** In phase F, do we save environment variables in the repository itself?

<details><summary>Answer</summary>

No. The repository has only names and expressions. The CodeBuild project's environment variables are computed by
Terraform at apply time and stored in AWS (the project's settings, the state in S3). The GitHub `production`
environment's secrets and variables are set by `github-ci-secrets.sh` and stored in GitHub's settings; the workflow
only names them (`${{ secrets.… }}`, `${{ vars.… }}`). Notes: "Phase F", "Where the values are".

</details>

## 16. Phase E2: the migration Job

Notes: "Phase E2: the database migration Job (and the admin user)"

**16.1** Why is the migration a separate Job before the rollout, and not a step at the start of every backend pod?

<details><summary>Answer</summary>

Two pods start at the same time: they would run the same migration at the same time. And a pod that migrates at
start is already part of the rollout: if the migration fails, the new pods crash-loop. A Job runs once, the deploy
waits for it, and if it fails the rollout never starts: the old pods keep serving.

</details>

**16.2** Why does the deploy delete the old Job before applying the new one?

<details><summary>Answer</summary>

A Job's pod template cannot be changed after creation. Applying the same Job with a new image is refused. Deleting
and creating it again is the usual way; the finished Job (and its pod's logs) stays until the next deploy.

</details>

**16.3** Why `ensure_superuser`, when Django has `createsuperuser --noinput`?

<details><summary>Answer</summary>

`createsuperuser` fails when the user already exists: from the second deploy on the Job would fail. Hiding that with
`|| true` would also hide every real error. `ensure_superuser` creates the user only if it is missing and changes
nothing otherwise: idempotent, so safe before every rollout.

</details>

**16.4** A release drops a column that the old code still reads. What happens during the rollout?

<details><summary>Answer</summary>

The Job migrates first, the old pods keep running for a minute against the new schema, and every request that reads
that column fails until the rollout has replaced them. The rule: a release only adds; the removal comes in a later
release ("expand and contract").

</details>

## 17. Phase E3: a CI check for the manifests

Notes: "Phase E3: a CI check for the manifests (kubeconform)"

**17.1** Why does the check validate the output of `kubectl kustomize`, not the YAML files one by one?

<details><summary>Answer</summary>

The deploy applies the rendered output: the namespace, the common labels and every other change of
`kustomization.yaml` are only there. Checking the files alone would miss a broken `kustomization.yaml` and would not
check what really reaches the cluster.

</details>

**17.2** Why not `kubectl apply --dry-run=server`, which also knows the CRDs and the pod security rules?

<details><summary>Answer</summary>

It needs the cluster's API, which GitHub's runners cannot reach (the API accepts only my IP, phase C5a), and the
cluster exists only during a lab session. kubeconform needs only the schemas: it runs on every pull request, with or
without a cluster.

</details>

**17.3** The CRD schemas come from a catalog at a pinned commit. What would `main` instead of the commit risk?

<details><summary>Answer</summary>

A change upstream (a new or broken schema) would change the check's result without any change in this repository:
a pull request could turn red, or green, for a reason nobody here can see. Pinned, the result changes only when the
pin changes, in a reviewed commit.

</details>

**17.4** What does this check not catch, and where is that found instead?

<details><summary>Answer</summary>

The pod security rules (the namespace's `restricted` admission refuses the pod in the cluster) and missing objects
the manifests refer to (`from-terraform`, `db-credentials`). Both need a running cluster: they show in the deploy's
log, in the live phase.

</details>

## 18. Phase F: the deployment

Notes: "Phase F: the deployment (GitHub Actions → CodeBuild in the VPC, and the frontend)"

**18.1** Why are the backend and the frontend deployed in ONE job?

<details><summary>Answer</summary>

Every job that uses the `production` environment waits for its own approval. In one job a release needs one
approval, and the order is guaranteed: the frontend starts only if the backend succeeded, so the new UI never calls
an API that is not there yet.

</details>

**18.2** The CodeBuild build gets only `COMMIT_SHA` from GitHub. Where do the image's address and the repository come
from, and why not from GitHub?

<details><summary>Answer</summary>

From Terraform: `ECR_REPOSITORY` and `GITHUB_REPOSITORY` are environment variables of the CodeBuild project
(`deploy.tf`). The image address contains the account ID, which so never travels through GitHub; and a caller cannot
point the deploy at another image or another repository: the only input is a checked 40-character commit SHA.

</details>

**18.3** Why does `kubectl apply --prune` get an explicit `--prune-allowlist`?

<details><summary>Answer</summary>

Without it kubectl checks its default list of kinds, which includes Secrets: the deploy's Role may not list Secrets
(D1), so every prune would fail. The allowlist names exactly the app's kinds, which the Role may list and delete.

</details>

**18.4** Why do the files in `assets/` get a one-year cache, but `index.html` `no-cache`?

<details><summary>Answer</summary>

The files in `assets/` have the hash of their content in their name: a new version is a new name, so a cached copy
is never stale. `index.html` keeps its name and points to the current `assets/` files: the browser must check for a
new one every time, or it keeps loading the old version.

</details>

**18.5** The rollout fails (the new pods never get ready). What does the user of the app see, and what does the
deploy do?

<details><summary>Answer</summary>

Nothing changes for the user: with `maxUnavailable: 0` the old pods are removed only after new ones are ready, so
they keep serving. The build prints the pods and the last events and fails; the GitHub job shows the log and fails;
the frontend is not uploaded. A human reads the log and decides (fix forward, or `kubectl rollout undo`).

</details>

## 19. Phase G: the Grafana dashboard

Notes: "Phase G: the Grafana dashboard (from the backend's logs)"

**19.1** Where do the dashboard's numbers (requests per second, 5xx share, latency) come from, without a metrics
endpoint in the app?

<details><summary>Answer</summary>

From the backend's request log: one JSON line per answer, with `status` and `durationMs`. Alloy sends the lines to
Loki, and LogQL computes from them: `rate()` for requests per second, a `status >= 500` filter for the errors,
`quantile_over_time(... unwrap durationMs)` for the latency.

</details>

**19.2** Why are `status` and `path` not Loki labels, when the queries filter on them?

<details><summary>Answer</summary>

Loki indexes only the labels, and every new label value makes a new stream. `path` has a ticket ID in it: the index
would grow with every ticket. So the labels stay few (`namespace`, `pod`, `container`, `app`), and `| json` parses the
fields from the lines at query time.

</details>

**19.3** How does the dashboard get into Grafana, and why not by building it in the UI?

<details><summary>Answer</summary>

Terraform makes a ConfigMap in `monitoring` with the label `grafana_dashboard: "1"`; Grafana's sidecar loads every
such ConfigMap as a dashboard. A dashboard built in the UI would be lost at every rebuild: Grafana's persistence is
off, everything in it comes from code.

</details>

**19.4** A backend pod crashes in the middle of a request. Does the dashboard show that request as an error?

<details><summary>Answer</summary>

No: the request log line is written after the answer, so a request that was never answered has no line at all. Only
Envoy's own metrics (or its access log) would show it: the limit of log-based numbers.

</details>

## 20. Phase H: the live test

Notes: "Phase H: the live test"

**20.1** The first deploy stopped: the migration Job was `Failed` with `0/1` and no pod at all. Where do you look
for the reason, and what was it?

<details><summary>Answer</summary>

In the Job's **events** (`kubectl describe job migrate`, or `kubectl get events`): without a pod there are no logs.
The events said `serviceaccount "backend" not found`: the Job used the backend's ServiceAccount, which the deploy
applies only after the migration. The fix: the Job has its own ServiceAccount (`migrate`) in its own folder, applied
together with it.

</details>

**20.2** Why did this error not show up in any test before the live test?

<details><summary>Answer</summary>

It happens only into an **empty** namespace. On a cluster where the app had been deployed once, the backend's
ServiceAccount already exists, and the wrong order stays hidden. A deploy must work from nothing: every object a step
uses must be made by that step or an earlier one.

</details>

**20.3** The SecretStore shows `CAPABILITIES ReadWrite`. Can External Secrets write into Secrets Manager?

<details><summary>Answer</summary>

No. The column is what the AWS provider can do in general (read, and write back with a PushSecret). What it may do
here is decided by the IAM policy of its Pod Identity role, which allows only reading the app's two secrets.

</details>

**20.4** The plan showed `api_groups = [null]` in the deploy's Role, where the code has `[""]`. A bug?

<details><summary>Answer</summary>

No, only how the Kubernetes provider displays the empty string. `""` is the core API group (pods, services,
configmaps); the Role in the cluster has `[""]`
(`kubectl -n helpdesk get role deployer -o jsonpath='{.rules[1].apiGroups}'`).

</details>

**20.5** Both backend pods had a PodDisruptionBudget (`minAvailable: 1`), yet a spot interruption left no pod for a
few seconds. How?

<details><summary>Answer</summary>

Both pods were on the interrupted node. The PDB let Karpenter evict one; the other had to wait for the replacement to
be ready. A spot interruption gives only 2 minutes, then the node goes, and a forced termination does not wait for
the PDB. The fix: a spread by `kubernetes.io/hostname` with `DoNotSchedule`, so one node never holds both pods.

</details>

**20.6** Why a topology spread and not pod anti-affinity for "never two pods on one node"?

<details><summary>Answer</summary>

For two pods both work. Required anti-affinity allows at most one pod per node, so a third replica on two nodes could
never schedule. A spread with `maxSkew: 1` only keeps the counts even (2 and 1 is fine), so it still works when the
Deployment grows.

</details>

**20.7** What does `matchLabelKeys: [pod-template-hash]` change during a rollout?

<details><summary>Answer</summary>

The spread counts only the pods of the same version (the same ReplicaSet). Without it, the old pods being replaced
are counted too, and with `DoNotSchedule` they could block the new pod's placement until they are gone.

</details>

**20.8** At the end of the teardown: `WARNING: CloudFront distributions still there: None`. Was a distribution left?

<details><summary>Answer</summary>

No. `None` is what the AWS CLI prints as text when a query finds nothing (the list is absent when there is no
distribution at all). The script took the word for a result; it treats `None` as empty now.

</details>

**20.9** After the teardown, the tagging API still listed 38 resources (instances, volumes, a NAT gateway). Are they
running? How do you know for sure?

<details><summary>Answer</summary>

Almost certainly not: the tagging API forgets deleted resources only after a while. For sure: ask each service
directly (`describe-instances` with the running states, `describe-volumes`, `describe-nat-gateways`,
`describe-load-balancers`, RDS, CloudFront). In the live test every answer was empty.

</details>

**20.10** `common.sh` now refuses to be sourced in a terminal. Why `return 1` and not `exit 1`?

<details><summary>Answer</summary>

A sourced file runs in the shell that sources it: `exit` would close that very terminal, the thing the check is
there to protect. `return` leaves only the sourced file. In a script `$-` has no `i`, so the scripts are not
affected.

</details>

## 21. After the project: lessons from the next one

Notes: "After the project: lessons from the next one"

**21.1** The `k8s-manifests` job ran `kubectl kustomize "$dir" | kubeconform ...` and was green for months. Why could
it have been green with a broken kustomization, and what changed?

<details><summary>Answer</summary>

GitHub's default shell for `run:` is `bash -e` without `pipefail`, and a pipeline's exit code is the LAST command's.
A failing kustomize printed nothing, kubeconform checked an empty input, found nothing wrong and exited 0. With
`defaults.run.shell: bash` GitHub runs `bash -eo pipefail`, so the failing kustomize fails the step.

**The trap:** "every pipe in the workflows should get pipefail then". Not blindly: in a line like
`grep -E '^Plan:' plan.txt | sanitize`, a grep that finds nothing exits 1, and with pipefail the step would fail on
a perfectly normal run. Pipefail goes where a failing first command is a real error, and only after checking what
each command returns on an empty result.

</details>

**21.2** The backend's spread is by `kubernetes.io/hostname`, `maxSkew: 1`, `DoNotSchedule`. One apps node runs. Where
do the two pods go?

<details><summary>Answer</summary>

Both onto that one node. The scheduler computes the skew only over the nodes that exist: with one node, that node is
also the emptiest, so 2 - 2 = 0 and the rule is kept. No pod waits, so Karpenter has no reason to start a node.
`minDomains: 2` counts the emptiest as 0 while fewer than 2 nodes exist: the second pod waits, and Karpenter adds a
node. In the live test there were always two or more apps nodes, so the gap did not show.

**The trap:** the phase H comment said "never two pods on the same node". `maxSkew: 1` means "even", not "one per
node": 6 pods on 2 nodes are 3 + 3 (the next project's load test), and with one node it allows both pods on it.

</details>

---

## 22. Brought up to the template; CodeBuild or GitOps

Notes: "Brought up to the template" and "CodeBuild or GitOps"

**22.1** An interviewer asks: "Why can GitHub Actions not just run `kubectl apply` on your cluster?"

<details><summary>Answer</summary>

Because the cluster's API accepts calls only from my own IP address, and a GitHub-hosted runner has another address
in every job. Opening the API to everyone would work (every call still needs AWS credentials), but then any future bug
of the API server can be reached from the internet. So GitHub only **starts** a CodeBuild build, and the build, which
runs inside the VPC, talks to the API through its private endpoint.

</details>

**22.2** "And why CodeBuild, when everybody uses Argo CD?"

<details><summary>Answer</summary>

It was a choice, not a judgement: this project shows a push deploy done safely, the three later ones show GitOps. Both
keep the API closed. Argo CD adds drift correction and a rollback by `git revert`, and nobody outside has a right on
the cluster; its price is that it runs all the time, and that the order of things lives in sync waves. CodeBuild does
everything in one readable script behind one approval and costs cents per build. For a new project, or for several
apps, I would start with GitOps.

**The trap:** "CodeBuild is the secure one". Argo CD solves the same network problem just as well. Security explains
why it is not a plain GitHub job, not why it is not GitOps.

</details>

**22.3** The template's update merged into `teardown.sh` without a conflict. Why was the result still wrong?

<details><summary>Answer</summary>

Both sides had a block that destroys the app root, but in different places: here before the namespaces are deleted
(1b), in the template after (2b). Git compares lines, not meaning: two blocks in two places do not conflict, so both
stayed. After a merge, read the files where both sides solved the same problem, even if git is silent.

</details>

**22.4** `maxSkew: 1` was already there. What does `minDomains: 2` add, and what does it cost?

<details><summary>Answer</summary>

The scheduler compares only the nodes that exist. With one apps node, both pods may go there: nothing is uneven.
`minDomains: 2` says that there must be at least two: until then the emptiest counts as 0, the second pod waits, and
Karpenter starts a node for it. The cost is a second small spot node for as long as the app runs, and a pod that stays
`Pending` if no second node can start.

</details>

**22.5** The GitHub role may only call `StartBuild` on one project. Why was that alone not enough?

<details><summary>Answer</summary>

Because `StartBuild` can replace the project's settings for that one build: its steps, its image, its role, its
variables. "May only start it" was in truth "may run anything with the build's rights". The Deny statements on
CodeBuild's condition keys close that: only `COMMIT_SHA` may be given.

**The trap:** denying the buildspec and stopping there. A variable such as `BASH_ENV` makes bash run a file before
every step, so the variables' names must be limited too.

</details>

# Check questions: helpdesk-cloud-native

The questions asked while THIS project was being built, phase by phase, with their answers. Try to answer before you
open the answer. Where the first guess was wrong or half right, **"The trap"** says what it missed: those are the
most useful to read again.

The platform's questions (the cluster, Karpenter, the Gateway, Argo CD...) are in the template's
[guides/questions/check-questions.md](guides/questions/check-questions.md). The reasons behind every answer are in
[project-notes.md](project-notes.md).

## Contents

1. [Phase A: the application and its CI](#1-phase-a-the-application-and-its-ci)
2. [Helm, Kustomize and Terraform](#2-helm-kustomize-and-terraform)
3. [Phase B: the platform's settings and the image pipeline](#3-phase-b-the-platforms-settings-and-the-image-pipeline)
4. [Phase C1: the app root's skeleton](#4-phase-c1-the-app-roots-skeleton)
5. [Phase C2: the database](#5-phase-c2-the-database)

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

Guide: [guides/infrastructure/12-helm-kustomize-terraform.md](guides/infrastructure/12-helm-kustomize-terraform.md)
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

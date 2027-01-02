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

  # The repository the build fetches the manifests from (public: no credentials), read from the OIDC subject
  # "repo:<owner>@<owner id>/<name>@<repo id>": regex() returns the two captured parts, join() makes <owner>/<name>.
  github_repository = join("/", regex("^repo:([^@/]+)@[0-9]+/([^@/]+)@[0-9]+$", var.github_oidc_subject_prefix))

  # The backend's image repository (terraform/infra makes <project>/<app>); the tag is the commit SHA (ecr-push.yml).
  ecr_repository = "${local.account_id}.dkr.ecr.${var.region}.amazonaws.com/${var.project_name}/backend"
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

    # Where the manifests come from (phase F): git fetch of exactly COMMIT_SHA from this public repository.
    environment_variable {
      name  = "GITHUB_REPOSITORY"
      value = local.github_repository
    }

    # Where the image is (phase F): <registry>/<project>/backend, tagged with COMMIT_SHA by ecr-push.yml.
    # Set here, not by the caller: the account ID never travels through GitHub.
    environment_variable {
      name  = "ECR_REPOSITORY"
      value = local.ecr_repository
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

  # StartBuild can replace almost everything of the project for one build: its steps, its image, its role. Whoever
  # held this role could then run anything inside the VPC. So every replacement is denied, except the one input the
  # build has: COMMIT_SHA. One statement each: conditions inside ONE statement must all be true (AND), here any
  # single one is enough. A Deny wins over the Allow above. The keys: AWS's service reference for CodeBuild.
  statement {
    sid       = "DenyOtherSteps"
    effect    = "Deny"
    actions   = ["codebuild:StartBuild"]
    resources = [aws_codebuild_project.deploy.arn]

    condition {
      test     = "Bool"
      variable = "codebuild:source.buildspec" # true: the call brings its own buildspec
      values   = ["true"]
    }
  }

  # Other variables are as dangerous as other steps: another GITHUB_REPOSITORY deploys a stranger's manifests, and
  # BASH_ENV runs a file before every step. ForAnyValue: one name that is not COMMIT_SHA is enough.
  statement {
    sid       = "DenyOtherVariables"
    effect    = "Deny"
    actions   = ["codebuild:StartBuild"]
    resources = [aws_codebuild_project.deploy.arn]

    condition {
      test     = "ForAnyValue:StringNotEquals"
      variable = "codebuild:environment.environmentVariables.name"
      values   = ["COMMIT_SHA"]
    }
  }

  # Another image, another role, another source. Null = "false" means: the key IS in the call, whatever its value.
  dynamic "statement" {
    for_each = {
      DenyAnotherImage  = "codebuild:environment.image"
      DenyAnotherRole   = "codebuild:serviceRole"
      DenyAnotherSource = "codebuild:source.location"
    }

    content {
      sid       = statement.key
      effect    = "Deny"
      actions   = ["codebuild:StartBuild"]
      resources = [aws_codebuild_project.deploy.arn]

      condition {
        test     = "Null"
        variable = statement.value
        values   = ["false"]
      }
    }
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

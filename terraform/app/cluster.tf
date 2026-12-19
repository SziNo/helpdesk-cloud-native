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
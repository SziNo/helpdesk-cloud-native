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
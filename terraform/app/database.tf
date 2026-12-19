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
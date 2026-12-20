#!/usr/bin/env bash
# ==========================================================================================
# Connect GitHub Actions to the AWS environment (or disconnect it).
# Run it AFTER the first local infra apply: the CI roles are created by that apply (md 10.2).
# Idempotent: run it again after a change in terraform/infra/terraform.tfvars, the secret is a COPY.
# Needs: gh (admin on the repo), terraform (infra and bootstrap initialized), jq.
#
# Usage:
#   ./scripts/github-ci-secrets.sh             # set the secrets, then CI_AWS_ENABLED=true
#   ./scripts/github-ci-secrets.sh --disable   # CI_AWS_ENABLED=false, delete the secrets (teardown.sh calls it)
#
#   Repository secrets (jobs WITHOUT an environment, the OIDC sub must stay ...:pull_request / ...:ref:...):
#     AWS_ROLE_PLAN_ARN, AWS_ROLE_ECR_PUSH_ARN, STATE_BUCKET, INFRA_TFVARS
#   Environment secrets of `production` (only the approved apply job can read them):
#     AWS_ROLE_APPLY_ARN, STATE_BUCKET, INFRA_TFVARS
#   Repository variables: INFRA_TFVARS_SHA256 (the hash of the uploaded tfvars), CI_AWS_ENABLED
#   The app's deploy (only once terraform/app is applied: run this script again after it; apply-all.sh offers it):
#     environment secrets of `production`: AWS_ROLE_DEPLOY_ARN, AWS_ROLE_FRONTEND_ARN, FRONTEND_BUCKET
#     environment variables of `production`: DEPLOY_PROJECT_NAME, CLOUDFRONT_DISTRIBUTION_ID
# ==========================================================================================
source "$(dirname "${BASH_SOURCE[0]}")/lib/common.sh"

ENVIRONMENT="production"
REPO_SECRETS=(AWS_ROLE_PLAN_ARN AWS_ROLE_ECR_PUSH_ARN STATE_BUCKET INFRA_TFVARS)
ENV_SECRETS=(AWS_ROLE_APPLY_ARN STATE_BUCKET INFRA_TFVARS)
# The app's deploy (.github/workflows/deploy.yml): environment-level, so only the approved deploy job reads them
APP_ENV_SECRETS=(AWS_ROLE_DEPLOY_ARN AWS_ROLE_FRONTEND_ARN FRONTEND_BUCKET)
APP_ENV_VARIABLES=(DEPLOY_PROJECT_NAME CLOUDFRONT_DISTRIBUTION_ID)

require_tools gh jq git terraform
require_gh
REPO=$(gh repo view --json nameWithOwner --jq .nameWithOwner)
echo "Repository: $REPO"

# ---------- --disable ----------
if [ "${1:-}" = "--disable" ]; then
  log "CI_AWS_ENABLED=false: the AWS jobs are skipped from now on"
  gh variable set CI_AWS_ENABLED --repo "$REPO" --body false

  log "Deleting the CI secrets (after a teardown the ARNs and the bucket do not exist any more)"
  for secret in "${REPO_SECRETS[@]}"; do
    if gh secret delete "$secret" --repo "$REPO" 2> /dev/null; then
      info "deleted $secret"
    else
      info "$secret: was not set"
    fi
  done
  for secret in "${ENV_SECRETS[@]}"; do
    if gh secret delete "$secret" --env "$ENVIRONMENT" --repo "$REPO" 2> /dev/null; then
      info "deleted $secret ($ENVIRONMENT)"
    else
      info "$secret ($ENVIRONMENT): was not set"
    fi
  done
  gh variable delete INFRA_TFVARS_SHA256 --repo "$REPO" 2> /dev/null && info "deleted INFRA_TFVARS_SHA256" || true
  for secret in "${APP_ENV_SECRETS[@]}"; do
    gh secret delete "$secret" --env "$ENVIRONMENT" --repo "$REPO" 2> /dev/null && info "deleted $secret ($ENVIRONMENT)" || true
  done
  for variable in "${APP_ENV_VARIABLES[@]}"; do
    gh variable delete "$variable" --env "$ENVIRONMENT" --repo "$REPO" 2> /dev/null \
      && info "deleted $variable ($ENVIRONMENT)" || true
  done
  exit 0
fi
[ $# -eq 0 ] || fail "unknown argument: $1 (only --disable is allowed)"

# ---------- Read the values (from the Terraform state and the local tfvars) ----------
log "Reading the CI role ARNs (terraform/infra output) and the state bucket (terraform/bootstrap output)"
roles=$(tf infra output -json ci_role_arns 2> /dev/null) || fail "no ci_role_arns output: apply terraform/infra first"
plan_arn=$(jq -r '.plan' <<< "$roles")
apply_arn=$(jq -r '.apply' <<< "$roles")
ecr_push_arn=$(jq -r '."ecr-push"' <<< "$roles")
for arn in "$plan_arn" "$apply_arn" "$ecr_push_arn"; do
  [[ "$arn" == arn:aws:iam::* ]] || fail "unexpected role ARN in ci_role_arns: $arn"
done

bucket=$(tf bootstrap output -raw state_bucket_name 2> /dev/null) || fail "no state_bucket_name output: apply terraform/bootstrap first"
tfvars="$INFRA_TFVARS_FILE"
[ -f "$tfvars" ] || fail "$tfvars not found"
info "roles: plan, apply, ecr-push; bucket and tfvars found (values are not printed)"

# ---------- Set them ----------
log "Repository secrets: $(IFS=' '; echo "${REPO_SECRETS[*]}")"
gh secret set AWS_ROLE_PLAN_ARN     --repo "$REPO" --body "$plan_arn"
gh secret set AWS_ROLE_ECR_PUSH_ARN --repo "$REPO" --body "$ecr_push_arn"
gh secret set STATE_BUCKET          --repo "$REPO" --body "$bucket"
gh secret set INFRA_TFVARS          --repo "$REPO" < "$tfvars" # the whole file, from stdin

log "Environment secrets of '$ENVIRONMENT': $(IFS=' '; echo "${ENV_SECRETS[*]}")"
gh secret set AWS_ROLE_APPLY_ARN --env "$ENVIRONMENT" --repo "$REPO" --body "$apply_arn"
gh secret set STATE_BUCKET       --env "$ENVIRONMENT" --repo "$REPO" --body "$bucket"
gh secret set INFRA_TFVARS       --env "$ENVIRONMENT" --repo "$REPO" < "$tfvars"

# ---------- The app's deploy: only if terraform/app has been applied (its outputs exist) ----------
# The values change with every build of the lab (new ARNs, a new bucket, a new distribution), so they are copied
# again every time, like the infra ones.
if app_outputs=$(tf app output -json 2> /dev/null) && [ -n "$(jq -r '.github_deploy_role_arn.value // empty' <<< "$app_outputs")" ]; then
  app_output() { jq -r --arg name "$1" '.[$name].value' <<< "$app_outputs"; }
  log "The app's deploy (terraform/app outputs): secrets and variables of '$ENVIRONMENT'"
  gh secret set AWS_ROLE_DEPLOY_ARN   --env "$ENVIRONMENT" --repo "$REPO" --body "$(app_output github_deploy_role_arn)"
  gh secret set AWS_ROLE_FRONTEND_ARN --env "$ENVIRONMENT" --repo "$REPO" --body "$(app_output github_frontend_role_arn)"
  gh secret set FRONTEND_BUCKET       --env "$ENVIRONMENT" --repo "$REPO" --body "$(app_output frontend_bucket_name)"
  gh variable set DEPLOY_PROJECT_NAME --env "$ENVIRONMENT" --repo "$REPO" --body "$(app_output deploy_project_name)"
  gh variable set CLOUDFRONT_DISTRIBUTION_ID --env "$ENVIRONMENT" --repo "$REPO" \
    --body "$(app_output cloudfront_distribution_id)"
else
  info "terraform/app has no outputs (not applied yet): the deploy gets its values when this script runs after it"
fi

# The hash of the uploaded file: scripts compare it with the local file (check_ci_tfvars_copy in common.sh)
gh variable set INFRA_TFVARS_SHA256 --repo "$REPO" --body "$(tfvars_hash)"

# Last: the switch. If anything above failed, the AWS jobs stay off.
log "CI_AWS_ENABLED=true: the AWS jobs run from now on"
gh variable set CI_AWS_ENABLED --repo "$REPO" --body true

# ---------- Result (names only: secret values can never be read back) ----------
log "Result"
echo "Repository secrets:";          gh secret list --repo "$REPO"
echo "Environment secrets ($ENVIRONMENT):"; gh secret list --env "$ENVIRONMENT" --repo "$REPO"
echo "Environment variables ($ENVIRONMENT):"; gh variable list --env "$ENVIRONMENT" --repo "$REPO"
echo "Variables:";                   gh variable list --repo "$REPO"
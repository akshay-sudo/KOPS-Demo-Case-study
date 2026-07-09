#!/usr/bin/env bash
# Applies the kOps cluster + instance group definitions from this repo.
# Assumes:
#   - KOPS_STATE_STORE=s3://kops-project-s3 is already exported (or set below)
#   - an EC2 SSH key pair named "kops_node" already exists and its
#     public key has been imported into kOps (see note at bottom)
set -euo pipefail

export KOPS_STATE_STORE=s3://kops-project-s3
CLUSTER_NAME=kops.k8s.local
SSH_KEY_NAME=kops_node

echo ">> Confirming EC2 key pair '${SSH_KEY_NAME}' exists in AWS..."
if ! aws ec2 describe-key-pairs --key-names "${SSH_KEY_NAME}" >/dev/null 2>&1; then
  echo "!! Key pair '${SSH_KEY_NAME}' not found in this AWS account/region."
  echo "   Import it first, e.g.:"
  echo "     aws ec2 import-key-pair --key-name ${SSH_KEY_NAME} --public-key-material fileb://~/.ssh/${SSH_KEY_NAME}.pub"
  exit 1
fi

echo ">> Creating cluster resources from spec..."
kops create -f cluster.yaml
kops create -f instancegroups.yaml

echo ">> Reviewing generated config..."
kops edit cluster --name "${CLUSTER_NAME}" || true

echo ">> Updating cluster (dry-run)..."
kops update cluster --name "${CLUSTER_NAME}"

read -p "Apply the above changes? [y/N] " confirm
if [[ "${confirm}" == "y" || "${confirm}" == "Y" ]]; then
  kops update cluster --name "${CLUSTER_NAME}" --yes
  echo ">> Waiting for cluster to become healthy..."
  kops validate cluster --wait 15m
else
  echo "Aborted. Re-run with --yes when ready."
fi

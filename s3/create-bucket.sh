#!/usr/bin/env bash
# Creates and configures the S3 bucket used by the CSV processor app:
#   - versioning ON (safe object history)
#   - default SSE-S3 encryption
#   - blocks all public access
#   - lifecycle: Standard -> Standard-IA (30d) -> Glacier (90d)
set -euo pipefail

BUCKET="${1:-soh-csv-processed}"
REGION="${2:-us-east-1}"

echo ">> Creating bucket ${BUCKET} in ${REGION}..."
if [ "${REGION}" = "us-east-1" ]; then
  aws s3api create-bucket --bucket "${BUCKET}" --region "${REGION}"
else
  aws s3api create-bucket --bucket "${BUCKET}" --region "${REGION}" \
    --create-bucket-configuration LocationConstraint="${REGION}"
fi

echo ">> Enabling versioning..."
aws s3api put-bucket-versioning \
  --bucket "${BUCKET}" \
  --versioning-configuration Status=Enabled

echo ">> Enabling default encryption (SSE-S3)..."
aws s3api put-bucket-encryption \
  --bucket "${BUCKET}" \
  --server-side-encryption-configuration '{
    "Rules": [{"ApplyServerSideEncryptionByDefault": {"SSEAlgorithm": "AES256"}}]
  }'

echo ">> Blocking all public access..."
aws s3api put-public-access-block \
  --bucket "${BUCKET}" \
  --public-access-block-configuration \
  BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true

echo ">> Applying bucket policy (deny insecure transport)..."
sed "s/soh-csv-processed/${BUCKET}/g" bucket-policy.json > /tmp/bucket-policy-rendered.json
aws s3api put-bucket-policy --bucket "${BUCKET}" --policy file:///tmp/bucket-policy-rendered.json

echo ">> Applying Glacier lifecycle policy..."
aws s3api put-bucket-lifecycle-configuration \
  --bucket "${BUCKET}" \
  --lifecycle-configuration file://lifecycle-policy.json

echo ">> Done. Bucket ${BUCKET} is ready with Standard-IA @30d, Glacier @90d."

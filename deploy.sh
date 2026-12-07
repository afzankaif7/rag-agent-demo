#!/usr/bin/env bash
# Deploy to AWS Lambda (container image + public Function URL). Run in Git Bash / WSL / Linux / Mac.
# Prereqs: AWS CLI configured (aws configure), Docker Desktop running.
# Usage:
#   export GROQ_API_KEY=...   export APP_API_KEY=...
#   ./deploy.sh
set -euo pipefail
export MSYS_NO_PATHCONV=1   # stop Git Bash from rewriting arguments

: "${GROQ_API_KEY:?Set GROQ_API_KEY first}"
: "${APP_API_KEY:?Set APP_API_KEY first}"
REGION="${AWS_REGION:-us-east-1}"
APP="rag-agent"
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
BUCKET="${APP}-${ACCOUNT}-${REGION}"
IMAGE="${ACCOUNT}.dkr.ecr.${REGION}.amazonaws.com/${APP}:latest"
ROLE="${APP}-lambda"
MODEL="${GROQ_MODEL:-openai/gpt-oss-120b}"

echo "==> 1/6 S3 bucket (stores your documents + search index)"
if ! aws s3api head-bucket --bucket "$BUCKET" 2>/dev/null; then
  if [ "$REGION" = "us-east-1" ]; then
    aws s3api create-bucket --bucket "$BUCKET" --region "$REGION" >/dev/null
  else
    aws s3api create-bucket --bucket "$BUCKET" --region "$REGION" \
      --create-bucket-configuration LocationConstraint="$REGION" >/dev/null
  fi
  aws s3api put-public-access-block --bucket "$BUCKET" \
    --public-access-block-configuration BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
fi

echo "==> 2/6 IAM role (what the function is allowed to do)"
cat > trust.json <<JSON
{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"Service":"lambda.amazonaws.com"},"Action":"sts:AssumeRole"}]}
JSON
cat > s3policy.json <<JSON
{"Version":"2012-10-17","Statement":[
 {"Effect":"Allow","Action":["s3:GetObject","s3:PutObject"],"Resource":"arn:aws:s3:::${BUCKET}/*"},
 {"Effect":"Allow","Action":["s3:ListBucket"],"Resource":"arn:aws:s3:::${BUCKET}"}]}
JSON
aws iam get-role --role-name "$ROLE" >/dev/null 2>&1 || {
  aws iam create-role --role-name "$ROLE" --assume-role-policy-document file://trust.json >/dev/null
  aws iam attach-role-policy --role-name "$ROLE" \
    --policy-arn arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole
  NEW_ROLE=1
}
aws iam put-role-policy --role-name "$ROLE" --policy-name "${APP}-s3" --policy-document file://s3policy.json
ROLE_ARN=$(aws iam get-role --role-name "$ROLE" --query Role.Arn --output text)
[ "${NEW_ROLE:-0}" = "1" ] && sleep 12   # let IAM settle

echo "==> 3/6 Build the Docker image (first time takes several minutes)"
aws ecr describe-repositories --repository-names "$APP" --region "$REGION" >/dev/null 2>&1 || \
  aws ecr create-repository --repository-name "$APP" --region "$REGION" >/dev/null
aws ecr get-login-password --region "$REGION" | docker login --username AWS --password-stdin "${ACCOUNT}.dkr.ecr.${REGION}.amazonaws.com"

echo "==> 4/6 Push the image to AWS"
# --provenance=false is required: Lambda rejects images with extra attestation manifests
docker buildx build --platform linux/amd64 --provenance=false --sbom=false -t "$IMAGE" --push .

echo "==> 5/6 Create / update the Lambda function"
cat > env.json <<JSON
{"Variables":{"GROQ_API_KEY":"${GROQ_API_KEY}","APP_API_KEY":"${APP_API_KEY}","GROQ_MODEL":"${MODEL}","S3_BUCKET":"${BUCKET}"}}
JSON
if aws lambda get-function --function-name "$APP" --region "$REGION" >/dev/null 2>&1; then
  aws lambda update-function-code --function-name "$APP" --image-uri "$IMAGE" --region "$REGION" >/dev/null
  aws lambda wait function-updated-v2 --function-name "$APP" --region "$REGION"
  aws lambda update-function-configuration --function-name "$APP" --environment file://env.json \
    --memory-size 2048 --timeout 120 --region "$REGION" >/dev/null
else
  aws lambda create-function --function-name "$APP" --package-type Image --code ImageUri="$IMAGE" \
    --role "$ROLE_ARN" --memory-size 2048 --timeout 120 --ephemeral-storage Size=1024 \
    --environment file://env.json --region "$REGION" >/dev/null
fi
aws lambda wait function-active-v2 --function-name "$APP" --region "$REGION"
aws lambda wait function-updated-v2 --function-name "$APP" --region "$REGION"

echo "==> 6/6 Public HTTPS URL"
if ! aws lambda get-function-url-config --function-name "$APP" --region "$REGION" >/dev/null 2>&1; then
  aws lambda create-function-url-config --function-name "$APP" --auth-type NONE --region "$REGION" >/dev/null
fi
# Public Function URLs need BOTH permissions (AWS requirement since late 2025).
aws lambda add-permission --function-name "$APP" --statement-id url-invoke-url \
  --action lambda:InvokeFunctionUrl --principal "*" --function-url-auth-type NONE --region "$REGION" >/dev/null 2>&1 || true
aws lambda add-permission --function-name "$APP" --statement-id url-invoke-fn \
  --action lambda:InvokeFunction --principal "*" --invoked-via-function-url --region "$REGION" >/dev/null 2>&1 || true

rm -f trust.json s3policy.json env.json
URL=$(aws lambda get-function-url-config --function-name "$APP" --region "$REGION" --query FunctionUrl --output text)
echo ""
echo "DONE. Open:  ${URL}docs"
echo "(The first request after idle takes 20-40 seconds: that is the cold start.)"

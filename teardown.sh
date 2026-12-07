#!/usr/bin/env bash
# Delete everything this project created on AWS.
export MSYS_NO_PATHCONV=1
REGION="${AWS_REGION:-us-east-1}"; APP="rag-agent"
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
aws lambda delete-function-url-config --function-name "$APP" --region "$REGION" 2>/dev/null
aws lambda delete-function --function-name "$APP" --region "$REGION" 2>/dev/null
aws ecr delete-repository --repository-name "$APP" --force --region "$REGION" >/dev/null 2>&1
aws s3 rb "s3://${APP}-${ACCOUNT}-${REGION}" --force 2>/dev/null
aws iam delete-role-policy --role-name "${APP}-lambda" --policy-name "${APP}-s3" 2>/dev/null
aws iam detach-role-policy --role-name "${APP}-lambda" --policy-arn arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole 2>/dev/null
aws iam delete-role --role-name "${APP}-lambda" 2>/dev/null
aws logs delete-log-group --log-group-name "/aws/lambda/${APP}" --region "$REGION" 2>/dev/null
echo "Cleanup finished."

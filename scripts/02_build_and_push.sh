#!/usr/bin/env bash
set -euo pipefail

REGION=${REGION:-us-east-1}
ECR_REPO=${ECR_REPO:-aiops-scorer}
ACC_ID=$(aws sts get-caller-identity --query Account --output text)
ECR_URI=$ACC_ID.dkr.ecr.$REGION.amazonaws.com/$ECR_REPO

aws ecr create-repository --repository-name $ECR_REPO 2>/dev/null || true
aws ecr get-login-password --region $REGION | docker login --username AWS --password-stdin $ECR_URI

docker build -t $ECR_REPO .
docker tag $ECR_REPO:latest $ECR_URI:latest
docker push $ECR_URI:latest

echo "ECR_URI=$ECR_URI"

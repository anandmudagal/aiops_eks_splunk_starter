#!/usr/bin/env bash
set -euo pipefail

REGION=${REGION:-us-east-1}
PROJECT=${PROJECT:-aiops-splunk}
CLUSTER=${CLUSTER:-aiops-eks}
NAMESPACE=aiops
SA=aiops-ml

kubectl create namespace $NAMESPACE || true

TOPIC_ARN=$(aws sns create-topic --name ${PROJECT}-alerts --query TopicArn --output text --region $REGION)
echo "SNS_TOPIC_ARN = $TOPIC_ARN"

eksctl create iamserviceaccount \
  --name $SA \
  --namespace $NAMESPACE \
  --cluster $CLUSTER \
  --attach-policy-arn arn:aws:iam::aws:policy/AmazonSNSFullAccess \
  --approve --override-existing-serviceaccounts

echo "Update k8s/deployment.yaml with SNS_TOPIC_ARN=$TOPIC_ARN and your ECR image URI."

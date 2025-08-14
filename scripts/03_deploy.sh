#!/usr/bin/env bash
set -euo pipefail
NAMESPACE=aiops
kubectl apply -f k8s/deployment.yaml
kubectl -n $NAMESPACE get svc aiops-scorer

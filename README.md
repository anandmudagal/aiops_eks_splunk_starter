# Predictive AIOps — Log Intelligence on AWS (EKS + Splunk + Python)

> **Detect anomalies and error spikes from logs in near-real time.**  
> Splunk ingests app logs → sends batched events via webhook → FastAPI service on **AWS EKS** runs **IsolationForest** + spike detection → alerts via **SNS (email)** and optional **Slack**.

(If you have the PNG diagram, place `architecture_diagram.png` in this folder and reference it here.)

## ✨ Features
- Unsupervised ML (IsolationForest) — no labels required
- Error spike detection (window + threshold)
- Accepts plain lines or Splunk webhook JSON
- Alerts via SNS email; optional Slack webhook
- Containerized FastAPI app on EKS

## 📦 Structure
```
.
├─ app/ (FastAPI + ML)
├─ k8s/ (Deployment + Service)
├─ scripts/ (IRSA+SNS, build+push, deploy)
├─ splunk/ (EC2 install & webhook)
└─ BEGINNER_RUNBOOK.txt
```

## 🚀 Quickstart
1) Create EKS: `eksctl create cluster --name aiops-eks --region us-east-1 --nodes 2 --node-type t3.large`
2) Build & push: `bash scripts/02_build_and_push.sh` (set image in `k8s/deployment.yaml`)
3) IRSA + SNS: `bash scripts/01_irsa_and_sns.sh` (set `SNS_TOPIC_ARN` in deployment env)
4) Deploy: `kubectl apply -f k8s/deployment.yaml` (copy EXTERNAL-IP)
5) Splunk → Webhook to `http://<EXTERNAL-IP>/score` (see `splunk/SPLUNK_SETUP.txt`)
6) Test: POST a sample error line to `/score`

## ⚙️ Env Vars
- `AWS_REGION`, `SNS_TOPIC_ARN`, `SLACK_WEBHOOK_URL`
- `CONTAMINATION`, `ERROR_THRESHOLD`, `WINDOW_SECONDS`

## 🧠 How it works
Parses `timestamp level message`, builds simple features, runs IsolationForest per batch, counts ERROR spikes per time window, alerts when suspicious.

## 🛠️ Troubleshooting
No EXTERNAL-IP → check LoadBalancer setup and cluster IAM. No emails → confirm SNS subscription; check pod logs.

## 🧾 License
MIT (or your choice).

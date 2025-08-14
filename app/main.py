# app/main.py
from fastapi import FastAPI, Request
from pydantic import BaseModel
import os, re, json, requests
from typing import List, Dict, Any
from datetime import datetime, timezone
import pandas as pd
import numpy as np
from sklearn.ensemble import IsolationForest
import boto3

app = FastAPI(title="Predictive AIOps Scorer")

LEVEL_MAP = {"INFO":1, "WARNING":2, "ERROR":3, "CRITICAL":4}
LOG_PATTERN = re.compile(r"(\\d{4}-\\d{2}-\\d{2} \\d{2}:\\d{2}:\\d{2})\\s+(\\w+)\\s+(.+)")

# Env config
AWS_REGION        = os.getenv("AWS_REGION", "us-east-1")
SNS_TOPIC_ARN     = os.getenv("SNS_TOPIC_ARN", "")
SLACK_WEBHOOK_URL = os.getenv("SLACK_WEBHOOK_URL", "")
CONTAMINATION     = float(os.getenv("CONTAMINATION", "0.03"))
ERROR_THRESHOLD   = int(os.getenv("ERROR_THRESHOLD", "3"))
WINDOW_SECONDS    = int(os.getenv("WINDOW_SECONDS", "30"))

sns = boto3.client("sns", region_name=AWS_REGION) if SNS_TOPIC_ARN else None

def now_utc():
    return datetime.now(timezone.utc)

def parse_lines(payload: Any) -> List[str]:
    # Accept {"lines": [...]}
    if isinstance(payload, dict) and "lines" in payload and isinstance(payload["lines"], list):
        return [str(x) for x in payload["lines"] if str(x).strip()]

    # Splunk single result: {"result": {"timestamp": "...", "level": "...", "message": "..."}}
    if isinstance(payload, dict) and "result" in payload and isinstance(payload["result"], dict):
        r = payload["result"]
        ts = r.get("timestamp") or r.get("_time") or now_utc().strftime("%Y-%m-%d %H:%M:%S")
        level = r.get("level") or r.get("severity") or "INFO"
        msg = r.get("message") or r.get("_raw") or json.dumps(r)
        return [f"{ts} {level} {msg}"]

    # Splunk results array
    if isinstance(payload, dict) and "results" in payload and isinstance(payload["results"], list):
        lines = []
        for r in payload["results"]:
            ts = r.get("timestamp") or r.get("_time") or now_utc().strftime("%Y-%m-%d %H:%M:%S")
            level = r.get("level") or r.get("severity") or "INFO"
            msg = r.get("message") or r.get("_raw") or json.dumps(r)
            lines.append(f"{ts} {level} {msg}")
        return lines

    # Fallback list of strings
    if isinstance(payload, list):
        return [str(x) for x in payload if str(x).strip()]

    return []

def to_dataframe(lines: List[str]) -> pd.DataFrame:
    rows = []
    for ln in lines:
        m = LOG_PATTERN.match(ln.strip())
        if not m:
            ts = now_utc().strftime("%Y-%m-%d %H:%M:%S")
            rows.append([ts, "INFO", ln])
            continue
        ts, level, msg = m.groups()
        rows.append([ts, level.upper(), msg])
    if not rows:
        return pd.DataFrame(columns=["timestamp","level","message"])
    df = pd.DataFrame(rows, columns=["timestamp","level","message"])
    df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce", utc=True)
    df = df.dropna(subset=["timestamp"]).sort_values("timestamp").reset_index(drop=True)
    return df

def featureize(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["level_score"] = out["level"].map(LEVEL_MAP).fillna(0).astype(int)
    out["message_length"] = out["message"].str.len().clip(upper=4096).fillna(0).astype(int)
    return out

def isolation_forest(df_feat: pd.DataFrame, contamination: float = None) -> pd.DataFrame:
    if contamination is None:
        contamination = CONTAMINATION
    if df_feat.empty:
        return df_feat.assign(anomaly_label=[], anomaly_score=[])
    feats = df_feat[["level_score","message_length"]].to_numpy()
    model = IsolationForest(contamination=contamination, random_state=42)
    labels = model.fit_predict(feats)          # 1 normal, -1 anomaly
    scores = -model.decision_function(feats)   # higher => more anomalous
    out = df_feat.copy()
    out["anomaly_label"] = labels
    out["anomaly_score"] = scores
    return out

def spike_count(df: pd.DataFrame, level="ERROR", window=WINDOW_SECONDS, threshold=ERROR_THRESHOLD):
    if df.empty:
        return []
    s = df[df["level"]==level].set_index("timestamp")["level"].resample(f"{window}S").count()
    spikes = s[s > threshold]
    return [{"window_start": str(idx), "count": int(val)} for idx, val in spikes.items()]

def notify(subject: str, text: str):
    if SNS_TOPIC_ARN:
        try:
            sns.publish(TopicArn=SNS_TOPIC_ARN, Subject=subject[:100], Message=text[:240000])
        except Exception as e:
            print(f"[WARN] SNS publish failed: {e}")
    if SLACK_WEBHOOK_URL:
        try:
            requests.post(SLACK_WEBHOOK_URL, json={"text": f"*{subject}*\n{text}"}, timeout=5)
        except Exception as e:
            print(f"[WARN] Slack post failed: {e}")

@app.get("/health")
def health():
    return {"ok": True, "time": now_utc().isoformat()}

@app.post("/score")
async def score(req: Request):
    try:
        payload = await req.json()
    except Exception:
        payload = {}
    lines = parse_lines(payload)
    df = to_dataframe(lines)
    df_feat = featureize(df)
    scored = isolation_forest(df_feat)

    anomalies = scored[scored["anomaly_label"]==-1].sort_values("anomaly_score", ascending=False)
    spikes = spike_count(df, level="ERROR")

    summary = [
        f"Parsed lines: {len(df)}",
        f"Anomalies: {len(anomalies)}",
        f"Spikes: {len(spikes)} (>{ERROR_THRESHOLD} ERRORs / {WINDOW_SECONDS}s)",
    ]
    text = "\n".join(summary)
    if len(anomalies) > 0 or len(spikes) > 0:
        notify("Predictive AIOps Alert", text)

    return {"ok": True, "summary": summary, "sample_anomalies": anomalies.head(5).to_dict(orient="records")}

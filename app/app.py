"""
CSV Processor web app.

- Upload a CSV file (format: "id","name","price" per line, no header).
- Parses it and prints the content of every line to the browser.
- Keeps a small history of previously processed files (local JSON index).
- Uploads the original CSV to S3 after processing.

Static assets (css/js) live under /app/static and are served by the Nginx
sidecar container in the same pod via a shared emptyDir volume - Flask
never serves them directly in the cluster deployment.
"""
import csv
import io
import json
import os
import uuid
from datetime import datetime, timezone

import boto3
from botocore.exceptions import BotoCoreError, ClientError
from flask import Flask, render_template, request, redirect, url_for, flash

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "dev-secret-change-me")

# --- Configuration (overridden via env vars / ConfigMap in k8s) ---
S3_BUCKET = os.environ.get("S3_BUCKET", "soh-csv-processed")
S3_PREFIX = os.environ.get("S3_PREFIX", "processed/")
AWS_REGION = os.environ.get("AWS_REGION", "us-east-1")
UPLOAD_DIR = os.environ.get("UPLOAD_DIR", "/data/uploads")
HISTORY_FILE = os.environ.get("HISTORY_FILE", "/data/history.json")
MAX_PREVIEW_LINES = int(os.environ.get("MAX_PREVIEW_LINES", "500"))

os.makedirs(UPLOAD_DIR, exist_ok=True)
if not os.path.exists(HISTORY_FILE):
    with open(HISTORY_FILE, "w") as f:
        json.dump([], f)

s3_client = boto3.client("s3", region_name=AWS_REGION)


def load_history():
    try:
        with open(HISTORY_FILE) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def save_history(entries):
    with open(HISTORY_FILE, "w") as f:
        json.dump(entries, f, indent=2)


def parse_csv_lines(raw_bytes):
    """Parse CSV bytes into a list of row dicts + raw line strings."""
    text = raw_bytes.decode("utf-8-sig", errors="replace")
    reader = csv.reader(io.StringIO(text))
    rows = []
    for row in reader:
        if not row:
            continue
        rows.append(row)
    return rows


def upload_to_s3(local_path, key):
    try:
        s3_client.upload_file(
            local_path,
            S3_BUCKET,
            key,
            ExtraArgs={"StorageClass": "STANDARD"},
        )
        return True, None
    except (ClientError, BotoCoreError) as e:
        return False, str(e)


@app.route("/", methods=["GET"])
def index():
    history = load_history()
    history_sorted = sorted(history, key=lambda h: h["processed_at"], reverse=True)
    return render_template("index.html", history=history_sorted)


@app.route("/upload", methods=["POST"])
def upload():
    if "csv_file" not in request.files or request.files["csv_file"].filename == "":
        flash("Please choose a CSV file first.", "error")
        return redirect(url_for("index"))

    file = request.files["csv_file"]
    if not file.filename.lower().endswith(".csv"):
        flash("Only .csv files are supported.", "error")
        return redirect(url_for("index"))

    raw_bytes = file.read()
    rows = parse_csv_lines(raw_bytes)

    file_id = uuid.uuid4().hex[:10]
    safe_name = f"{file_id}_{file.filename}"
    local_path = os.path.join(UPLOAD_DIR, safe_name)
    with open(local_path, "wb") as f:
        f.write(raw_bytes)

    s3_key = f"{S3_PREFIX}{safe_name}"
    uploaded, error = upload_to_s3(local_path, s3_key)

    entry = {
        "id": file_id,
        "filename": file.filename,
        "processed_at": datetime.now(timezone.utc).isoformat(),
        "row_count": len(rows),
        "s3_key": s3_key if uploaded else None,
        "s3_bucket": S3_BUCKET if uploaded else None,
        "upload_error": error,
    }
    history = load_history()
    history.append(entry)
    save_history(history)

    preview_rows = rows[:MAX_PREVIEW_LINES]
    truncated = len(rows) > MAX_PREVIEW_LINES

    if uploaded:
        flash(f"Processed {len(rows)} rows and uploaded to s3://{S3_BUCKET}/{s3_key}", "success")
    else:
        flash(f"Processed {len(rows)} rows, but S3 upload failed: {error}", "error")

    return render_template(
        "result.html",
        filename=file.filename,
        rows=preview_rows,
        row_count=len(rows),
        truncated=truncated,
        entry=entry,
    )


@app.route("/history/<file_id>", methods=["GET"])
def view_history_item(file_id):
    history = load_history()
    entry = next((h for h in history if h["id"] == file_id), None)
    if not entry:
        flash("File not found in history.", "error")
        return redirect(url_for("index"))

    local_path = os.path.join(UPLOAD_DIR, f"{file_id}_{entry['filename']}")
    rows = []
    if os.path.exists(local_path):
        with open(local_path, "rb") as f:
            rows = parse_csv_lines(f.read())[:MAX_PREVIEW_LINES]

    return render_template(
        "result.html",
        filename=entry["filename"],
        rows=rows,
        row_count=entry["row_count"],
        truncated=entry["row_count"] > MAX_PREVIEW_LINES,
        entry=entry,
    )


@app.route("/healthz", methods=["GET"])
def healthz():
    return {"status": "ok"}, 200


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)

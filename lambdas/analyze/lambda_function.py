import base64
import json
import math
import os
import uuid
from datetime import datetime, timezone

import boto3

s3 = boto3.client("s3")
BUCKET = os.environ["BUCKET_NAME"]
MAX_CHARS = 100_000  # reject huge inputs: keeps runs short and cheap

# Example values: replace with real figures from each model's official page.
# context_tokens = max input tokens; usd_per_1k_input = price per 1,000 input tokens.
MODELS = [
    {"name": "Small model (example)", "context_tokens": 128_000, "usd_per_1k_input": 0.0001},
    {"name": "Large model (example)", "context_tokens": 200_000, "usd_per_1k_input": 0.003},
]


def respond(status, body):
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(body),
    }


def lambda_handler(event, context):
    raw = event.get("body") or "{}"
    if event.get("isBase64Encoded"):
        raw = base64.b64decode(raw).decode("utf-8")
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return respond(400, {"error": 'Body must be JSON, e.g. {"text": "..."}'})

    text = payload.get("text")
    if not isinstance(text, str) or not text.strip():
        return respond(400, {"error": "Send a non-empty 'text' field."})
    if len(text) > MAX_CHARS:
        return respond(413, {"error": f"Text is over {MAX_CHARS} characters."})

    est_tokens = math.ceil(len(text) / 4)  # rough rule of thumb for English
    models = [
        {
            "name": m["name"],
            "fits_in_context": est_tokens <= m["context_tokens"],
            "context_used_percent": round(100 * est_tokens / m["context_tokens"], 2),
            "estimated_input_cost_usd": round(est_tokens / 1000 * m["usd_per_1k_input"], 6),
        }
        for m in MODELS
    ]

    analysis_id = str(uuid.uuid4())
    result = {
        "id": analysis_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "characters": len(text),
        "words": len(text.split()),
        "estimated_tokens": est_tokens,
        "method": "characters / 4 (rough estimate for English)",
        "models": models,
    }

    s3.put_object(
        Bucket=BUCKET,
        Key=f"analyses/{analysis_id}.json",
        Body=json.dumps({"input_text": text, **result}).encode("utf-8"),
        ContentType="application/json",
    )
    return respond(201, result)

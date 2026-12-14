import json
import os
import uuid

import boto3
from botocore.exceptions import ClientError

s3 = boto3.client("s3")
BUCKET = os.environ["BUCKET_NAME"]


def respond(status, body):
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(body),
    }


def lambda_handler(event, context):
    analysis_id = (event.get("pathParameters") or {}).get("id", "")
    try:
        uuid.UUID(analysis_id)  # only accept real IDs, nothing like ../ tricks
    except ValueError:
        return respond(400, {"error": "Not a valid analysis ID."})

    try:
        obj = s3.get_object(Bucket=BUCKET, Key=f"analyses/{analysis_id}.json")
    except ClientError as e:
        # Without s3:ListBucket, S3 answers AccessDenied (not NoSuchKey) for a missing file.
        if e.response["Error"]["Code"] in ("NoSuchKey", "AccessDenied"):
            return respond(404, {"error": "No analysis with that ID."})
        raise

    data = json.loads(obj["Body"].read())
    data.pop("input_text", None)  # return the result, not the original text
    return respond(200, data)

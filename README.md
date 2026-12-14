# GenAI Token & Cost Estimator API

A small serverless API on AWS that estimates how many tokens a piece of text uses, whether it fits in different models' context windows, and roughly what it would cost to send. Built as the Module 0 project of my preparation for the **AWS Certified Generative AI Developer – Professional (AIP-C01)** exam.

## Architecture

```
Client (PowerShell / Postman / browser)
        |
        v
API Gateway (HTTP API, stage: prod, throttled)
   |-- POST /analyze ------> Lambda analyze ----(s3:PutObject only)--> S3 bucket (private)
   |-- GET /analyses/{id} -> Lambda get-result -(s3:GetObject only)--> analyses/{id}.json
                                   |
                                   v
                            CloudWatch Logs
```

| Component | Purpose |
| --- | --- |
| API Gateway (HTTP API) | Public HTTPS front door with two routes and throttling |
| Lambda `analyze` (Python) | Validates the text, estimates tokens, compares against a model table, saves the result to S3 |
| Lambda `get-result` (Python) | Validates the ID and returns a saved result |
| S3 bucket | Private storage for analyses, encrypted (SSE-S3), Block Public Access on |
| CloudWatch Logs | Function logs with short retention |

## API

**POST `/analyze`**

```json
{ "text": "Students who wish to change programme must apply to the Faculty before the end of the first semester." }
```

Returns `201 Created`:

```json
{
  "id": "8856ff78-d5c3-4daf-b3ea-04c6d327bb28",
  "characters": 101,
  "words": 18,
  "estimated_tokens": 26,
  "method": "characters / 4 (rough estimate for English)",
  "models": [
    { "name": "Small model (example)", "fits_in_context": true, "context_used_percent": 0.02, "estimated_input_cost_usd": 0.000003 }
  ]
}
```

**GET `/analyses/{id}`** returns the saved result (`200 OK`), without the original text.

## How the estimate works

Tokens are estimated as **characters ÷ 4**, a common rule of thumb for English. It's a rough figure: real tokenizers differ by model and language. The model table in `lambdas/analyze/lambda_function.py` holds example context windows and prices; replace them with figures from each model's official page. A planned upgrade uses Amazon Bedrock's token counting for exact numbers.

## Security: least privilege

Each Lambda has its own IAM execution role with **one** S3 permission, scoped to the `analyses/` prefix of one bucket:

| Function | Allowed | Policy |
| --- | --- | --- |
| `analyze` | `s3:PutObject` only (write) | [`iam/analyze-s3-write-only.json`](iam/analyze-s3-write-only.json) |
| `get-result` | `s3:GetObject` only (read) | [`iam/get-result-s3-read-only.json`](iam/get-result-s3-read-only.json) |

**Proof:** I temporarily made `get-result` try to write a file. AWS refused with `AccessDenied` because no identity-based policy allows `s3:PutObject` for its role:

![AccessDenied when the read-only Lambda tries to write](docs/screenshots/least-privilege-accessdenied.png)

Other safeguards:

- **Input validation:** empty or oversized text is rejected; IDs must be valid UUIDs, so paths like `../` can't be requested.
- **No credentials in code:** Lambdas use temporary credentials from their roles (STS), never access keys.
- **Private bucket:** Block Public Access on, default encryption on.
- **Two kinds of permission:** each execution role says what a Lambda *can do*; a resource-based policy on each Lambda says *who can call it* (API Gateway).

## Testing

All tests run through the live API:

| Test | Expected | Result |
| --- | --- | --- |
| POST `/analyze` with real text | 201 | 201 Created |
| GET `/analyses/{id}` with that ID | 200 | 200 OK, same result |
| POST `/analyze` with empty text | 400 | 400 Bad Request |
| GET with a badly formed ID | 400 | 400 Bad Request |
| GET with an ID that doesn't exist | 404 | 404 Not Found |
| `get-result` tries to write to S3 | AccessDenied | AccessDenied |

## Cost

Designed to cost almost nothing (under USD 0.05 a month at light use):

- **HTTP API** instead of REST API (cheaper)
- **Throttling** on the API stage, so a flood of requests can't run up a bill
- **128 MB, 10-second** Lambdas
- **No VPC**, so no NAT Gateway charges
- **SSE-S3** encryption (free) instead of a customer-managed KMS key
- **Short CloudWatch log retention** and an **S3 lifecycle rule** that deletes old analyses
- AWS Budgets alerts on the account

## What I learned

- `NoSuchBucket` means the bucket name is wrong; `AccessDenied` means the name is right but the role lacks permission. Reading the full error message points straight to the fix.
- Without `s3:ListBucket`, S3 returns `AccessDenied` even when a file doesn't exist, so the API treats both as `404 Not Found`.
- Execution roles (what a Lambda can do) and resource-based policies (who can call a Lambda) are separate controls.
- HTTP API stage names in the console can't contain `$`, so this API uses a `prod` stage.

## Deploy it yourself

1. Create a private S3 bucket.
2. Create the two Lambda functions (Python, 128 MB, 10 s) with the code in `lambdas/`, and set the environment variable `BUCKET_NAME`.
3. Add the matching policy from `iam/` to each function's execution role, replacing `YOUR-BUCKET`.
4. Create an HTTP API with `POST /analyze` → `analyze` and `GET /analyses/{id}` → `get-result`, deploy it to a stage, and set throttling.

## Next steps

- [ ] Exact token counts with Amazon Bedrock
- [ ] Rebuild the infrastructure with AWS CDK
- [ ] CloudWatch dashboard for usage and latency

---

Built by Tashinga Elvis Chindeka as part of preparing for AWS Certified Generative AI Developer – Professional.

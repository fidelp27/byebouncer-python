# byebouncer-sdk

## Local IP checks (requires the updated server)

```python
result = client.lookup_ip("8.8.8.8", checks=["network_data", "tor", "geolocation"])
```

The same `checks` option is available on the async client. Combined validation accepts
`ip_checks` in `validate(...)`. Omit the option to keep the existing default.
Local checks do not call DNS/rDNS/DNSBL during IP validation. Catalogs must be installed
on the server; absent or expired evidence is unavailable. `no_match` does not prove
the absence of a VPN or proxy. Public IP pricing is unchanged.

Official Python SDK for the [ByeBouncer](https://byebouncer.com) data validation API.

Sync and async clients for email, IP and phone verification, email-only bulk jobs (up to 5,000 unique emails per job), CSV downloads and HMAC-signed webhooks.

Billable cache hits cost the same as fresh results: email 1 credit, public IP 1,
valid local phone 1 or conclusive carrier-enriched phone 3. Before the first
purchase, phone checks also use a shared 30-credit starter quota.

## Install

```bash
pip install byebouncer-sdk
```

Requires Python 3.9+.

The distribution is named `byebouncer-sdk`; the Python import remains `byebouncer`.
To upgrade an existing installation, run `pip install --upgrade byebouncer-sdk`.
The default API URL is `https://api.byebouncer.com`; each user supplies their own
secret API key from the dashboard. Keep keys in environment variables on your server.

## Production validation contract (0.4.1)

Choose an explicit service to control the information returned and its cost. The 0.4.0 methods use the factual `validation-v1` contract: independent checks and attributes without scores or a contact acceptance decision. Existing methods and routes remain available for compatibility.

```python
import os
from byebouncer import ByeBouncer
client = ByeBouncer(os.environ["BB_API_KEY"])
result = client.validate(email="person@example.com", phone="+12025550123", phone_mode="local", live=False)
print(result.results["email"]["deliverability"])
print(result.results["phone"]["checks"])

# One service at a time:
client.validate_email("person@example.com")      # POST /verify-email · 1 credit
client.lookup_ip("8.8.8.8")                       # POST /verify-ip · 1 credit
client.validate_phone_local("+12025550123")       # POST /verify-phone/local · 1 credit
client.lookup_phone_carrier("+12025550123")        # POST /verify-phone/carrier · 3 credits
client.lookup_phone_network("+12025550123")        # POST /verify-phone/live · 6 credits
# In client.validate(...), pass phone_mode="local" | "carrier" to choose the phone service.
# Factual email CSV: client.bulk(emails, result_format="validation-v1").
# AsyncByeBouncer exposes the same methods with await.
```

Examples are illustrative. `completed` describes execution, not a favorable finding. `unavailable` does not mean invalid. Domain attributes, number format and network observations do not establish identity, ownership or commercial intent. Mobile network lookup is optional and has its own cost; it does not prove someone will answer.

Existing methods below keep the legacy contract for compatibility. Do not interpret legacy scores as fraud probabilities.

## Three phone validation levels

| Level | Information | Credits per billable request |
|---|---|---:|
| 1 · Local | Numbering-plan format, normalization, country and estimated type; no remote provider call | 1 |
| 2 · Carrier | Format validation and available carrier data; no extra format charge | 3 total |
| 3 · Mobile network | Last network observation and timestamp; no call or message sent | 6 |

The levels are independent. Network status needs no prior carrier lookup. Local plus network costs up to 7 credits; carrier plus network, up to 9. A valid format does not prove a live line; network registration does not guarantee an answered call. `unknown` can be a billable network answer, while provider errors and inapplicable lookups are not charged. Billable cache hits retain the same price.

## Legacy quickstart

```python
import os
from byebouncer import ByeBouncer

with ByeBouncer(api_key=os.environ["BB_API_KEY"]) as client:
    result = client.verify("user@gmail.com")
    print(result.status)             # "deliverable" | "undeliverable" | "risky" | "unknown"
    print(result.action)             # "allow" | "review" | "block"
    print(result.signals)            # ["valid_syntax", "mx_found", ...]
    print(result.credits_remaining)
```

Get your API key from https://byebouncer.com/dashboard. Server-side keys use the
`bb_live_...` prefix; browser-restricted keys use `bb_pub_...`. Keep `bb_live_...`
keys on your server. A `bb_pub_...` key is only for explicitly allowed browser
origins and cannot read credits or create a checkout.

### Validation-v1 responses and credits

The dedicated methods and `validate(...)` use `result_format=validation-v1`.
The response is factual and per-channel: inspect `execution_status`, `checks`,
and `attributes`. It does not provide a general score or an authenticity,
bot, fraud, accept, or reject decision. `completed` describes execution, not a
favorable result; `unavailable` describes missing evidence and does not mean
invalid. A successful response can be partial.

Every billable response may include `credits_charged` and `credits_remaining`.
HTTP 402 with `error=insufficient_credits` means the key has no spendable
credits. HTTP 402 with `error=credit_cap_not_set` means a public-key allocation
(`credit_cap`) has not been assigned in the dashboard; assigning a cap is a
dashboard operation, not something the SDK can do.

### Credits and checkout

Use a live key to read the balance and create a checkout. `pack` is an internal
pack code, not a display label; use the code supplied by the current dashboard
catalog (for example `M25`) and never expose it as a secret. The checkout
response contains a `checkout_url`; redirect the user there. Credits are added
only after the verified payment webhook completes, so creating or opening a
checkout does not immediately increase the balance.

```python
import os
import httpx

api_key = os.environ["BB_API_KEY"]  # bb_live_... only
headers = {"Authorization": f"Bearer {api_key}"}

with httpx.Client(base_url="https://api.byebouncer.com", timeout=30) as http:
    balance = http.get("/api/v1/credits", headers=headers)
    balance.raise_for_status()
    print(balance.json()["credits"])

    checkout = http.post(
        "/api/v1/credits/checkout",
        headers=headers,
        json={"pack": "M25"},  # replace with a current internal pack code
    )
    checkout.raise_for_status()
    print(checkout.json()["checkout_url"])
```

`credits` is the spendable balance of the selected live key. When returned,
`wallet_balance` is the shared account total; buying credits does not
automatically allocate them to every key.

## Async

```python
import asyncio
import os
from byebouncer import AsyncByeBouncer

async def main():
    async with AsyncByeBouncer(api_key=os.environ["BB_API_KEY"]) as client:
        result = await client.verify("user@gmail.com")
        print(result.status)

asyncio.run(main())
```

## Bulk verification

```python
with ByeBouncer(api_key=os.environ["BB_API_KEY"]) as client:
    created = client.bulk(
        emails=["a@gmail.com", "b@outlook.com"],  # up to 5,000 unique emails
        filename="my_list.csv",
        webhook_url="https://api.myapp.com/hooks/byebouncer",  # optional
    )
job = created.job
print(f"Job {job.id}, {job.total_emails} emails")
print(f"Estimated duration: {created.estimated_seconds}s")

# Present when webhook_url is supplied (generated or supplied).
# Store it now: it is never returned by later job reads.
webhook_secret = created.webhook_secret
```

### Polling for completion

Download URLs expire after 15 minutes (900 seconds); request a fresh one when
needed. Result CSVs are retained for 7 days after the job reaches a terminal state.

```python
import httpx

with ByeBouncer(api_key=os.environ["BB_API_KEY"]) as client:
    final = client.bulk_wait_for_completion(
        job.id,
        interval_seconds=3,
        timeout_seconds=120,
        on_progress=lambda j: print(f"{j.processed}/{j.total_emails}"),
    )
    if final.status != "completed" or not final.result_available:
        raise RuntimeError(f"Job finished without results: {final.status}")
    download = client.bulk_download_url(final.id)

response = httpx.get(download.url, timeout=30)
response.raise_for_status()
with open("results.csv", "w", encoding="utf-8") as output:
    output.write(response.text)
```

### Webhooks (recommended for large jobs)

Prefer webhooks over polling. On completion ByeBouncer POSTs to your URL with:

```
X-ByeBouncer-Event: bulk.completed
X-ByeBouncer-Signature: <hex HMAC-SHA256(body, webhook_secret)>
```

Attach or rotate the webhook after creating the job:

```python
with ByeBouncer(api_key=os.environ["BB_API_KEY"]) as client:
    result = client.bulk_set_webhook(
        job.id,
        webhook_url="https://api.myapp.com/hooks/byebouncer",
    )
webhook_secret = result.webhook_secret  # store it NOW, returned only once
```

### Cancel

Cancel a pending or processing job; a completed job can no longer be cancelled.

```python
with ByeBouncer(api_key=os.environ["BB_API_KEY"]) as client:
    cancelled = client.bulk_cancel(job.id)
print(f"Refunded {cancelled.credits_refunded} credits")
```

## Error handling

Non-2xx responses raise `ByeBouncerError` or a subclass with `code`, `status`, `detail`.

```python
import os
from byebouncer import InsufficientCreditsError, RateLimitError, ByeBouncer

with ByeBouncer(api_key=os.environ["BB_API_KEY"]) as client:
    try:
        client.verify("user@gmail.com")
    except InsufficientCreditsError as e:
        print(f"Out of credits (remaining: {e.credits_remaining})")
    except RateLimitError as e:
        print(f"Rate limited, retry after {e.retry_after_seconds}s")
```

## API reference

The supported methods are listed below. Endpoints are relative to `/api/v1`;
see the [public API documentation](https://www.byebouncer.com/docs#sdks) for
complete setup and REST examples. Async clients expose the same methods with `await`.

| Method | Endpoint | Description |
|--------|----------|-------------|
| `verify(email)` | `POST /verify` | Verify a single email |
| `verify_ip(ip)` | `POST /verify-ip` | Analyze a single IP |
| `verify_phone(phone, ...)` | `POST /verify-phone` | Validate and enrich a phone number |
| `add_phone_blacklist(phone, ...)` | `POST /phone/blacklist` | Add a number to your blacklist |
| `remove_phone_blacklist(phone, ...)` | `DELETE /phone/blacklist` | Remove a number from your blacklist |
| `credits()` | `GET /credits` | Get balance |
| `bulk(emails, ...)` | `POST /bulk` | Enqueue a bulk job |
| `bulk_status(job_id)` | `GET /bulk/{id}` | Fetch job |
| `bulk_cancel(job_id)` | `DELETE /bulk/{id}` | Cancel |
| `bulk_download_url(job_id)` | `GET /bulk/{id}/download` | Signed CSV URL |
| `bulk_set_webhook(job_id, ...)` | `POST /bulk/{id}/webhook` | Attach/rotate webhook |
| `bulk_wait_for_completion(job_id, ...)` | polls | Convenience helper |
| `bulk_and_wait(emails, ...)` | create+poll+download | Available in sync and async clients |

The score-free data-validation methods (return `validation-v1`) let you pick one service at a time:

| Method | Endpoint | Credits |
|--------|----------|---------|
| `validate(...)` | `POST /lead/verify` | per channel; `phone_mode="local" \| "carrier"` picks the phone service |
| `validate_email(email)` | `POST /verify-email` | 1 |
| `lookup_ip(ip, ...)` | `POST /verify-ip` | 1 |
| `validate_phone_local(phone, ...)` | `POST /verify-phone/local` | 1 |
| `lookup_phone_carrier(phone, ...)` | `POST /verify-phone/carrier` | 3 |
| `lookup_phone_network(phone, ...)` | `POST /verify-phone/live` | 6 |

`validate_phone(phone, ...)` keeps the legacy behavior: carrier when configured, otherwise local.
The older `verify(...)`, `verify_ip(...)`, and `verify_phone(...)` methods also
remain available for compatibility. Legacy results may contain `status`,
`action`, or risk-oriented fields; do not interpret those fields as a new
fraud score or as a replacement for the factual `validation-v1` contract.
Suggestions and domain lookups remain available through REST.
`bulk_ip()` and `bulk_phone()` are retired and fail locally; bulk supports email only.

Use a live server key for credits, bulk and blacklist operations. Public keys
can verify email, IP and phone with an allowed Origin and an explicit allocation.
`credits` is spendable key balance; `wallet_balance`, when present, is the shared
account total. Buying credits does not automatically increase key allocations.

## Production use

Clients use a 30-second network timeout by default, including CSV downloads.
Configure `timeout=` for slower connections. When supplying your own `httpx`
client, configure its timeout directly and close it yourself.
Avoid default Authorization headers on an injected client: it is also used for
signed CSV downloads, which must not receive API credentials.

Bulk helpers raise `bulk_not_completed` for failed, cancelled or expired jobs
and for completed jobs without downloadable results. Prefer webhooks for large jobs.
Requests are not automatically retried: a timed-out verification may already have
consumed credits. To retry bulk creation safely, reuse the same `idempotency_key`
with `bulk()`.

`bulk_and_wait()` does not accept an idempotency key. If creation needs safe
retries, use `bulk()` with a unique key per logical import and preserve that key
and its request body across retries, then poll and download separately.

## Charges and limits

- Email: 1 credit per verification, including cached answers.
- IP: 1 credit per public, routable IP; `invalid_scope` results are free.
- Phone: 1 credit for a valid local result or 3 for a billable enriched result.
  Inconclusive and blacklisted results are free; billable cached answers are charged.
- HLR is an optional REST operation costing 6 additional credits per conclusive lookup.
- Bulk: email only, up to 5,000 unique emails per job. Credits are reserved on
  creation. Cancellation refunds unprocessed items; failed jobs refund the full debit.

## Support

- Docs: https://byebouncer.com/docs
- Email: hello@byebouncer.com
- Issues: https://github.com/fidelp27/byebouncer/issues

## License

MIT © ByeBouncer

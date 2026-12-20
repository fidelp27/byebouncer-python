"""Tests for the sync + async clients using respx mocks."""

from __future__ import annotations

import json
from importlib.metadata import metadata, version
from pathlib import Path

import httpx
import pytest
import respx

from byebouncer import (
    AsyncByeBouncer,
    ByeBouncer,
    InsufficientCreditsError,
    UnauthorizedError,
    __version__,
)

BASE = "https://api.example.com"


def test_distribution_version_and_install_documentation():
    distribution = metadata("byebouncer-sdk")
    assert version("byebouncer-sdk") == __version__
    readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
    assert f"pip install {distribution['Name']}" in readme


@respx.mock
def test_user_agent_matches_installed_version():
    route = respx.get(f"{BASE}/api/v1/credits").mock(return_value=httpx.Response(200, json={
        "api_key_id": "test", "key_prefix": "test", "credits": 50, "auto_topup": False,
    }))
    with ByeBouncer("local_test", base_url=BASE) as client:
        assert client.credits().credits == 50
    assert route.calls.last.request.headers["User-Agent"] == f"byebouncer-python/{__version__}"


@pytest.mark.parametrize("wallet_balance", [None, 500])
def test_credits_preserves_optional_shared_wallet(wallet_balance):
    payload = {"api_key_id": "key", "key_prefix": "bb_live_test", "credits": 40, "auto_topup": False}
    if wallet_balance is not None:
        payload["wallet_balance"] = wallet_balance
    with respx.mock:
        respx.get(f"{BASE}/api/v1/credits").mock(return_value=httpx.Response(200, json=payload))
        result = ByeBouncer("bb_live_test", base_url=BASE).credits()
    assert result.credits == 40
    assert result.wallet_balance == wallet_balance


def _verify_payload() -> dict:
    return {
        "email": "jane@gmail.com",
        "status": "deliverable",
        "action": "allow",
        "flagged": False,
        "signals": ["valid_syntax"],
        "domain": {
            "name": "gmail.com",
            "type": "free",
            "disposable": False,
            "free_provider": True,
            "has_mx": True,
        },
        "cached": False,
        "response_time_ms": 184,
        "verified_at": "2026-09-05T23:30:00Z",
        "credits_remaining": 4999,
    }


def _bulk_job_payload(*, status: str = "pending", result_available: bool = False) -> dict:
    return {
        "id": "job_1",
        "source": "api",
        "job_type": "email",
        "status": status,
        "total_emails": 2,
        "processed": 2 if status == "completed" else 0,
        "valid": 2 if status == "completed" else 0,
        "invalid": 0,
        "unknown": 0,
        "credits_debited": 2,
        "credits_refunded": 0,
        "result_available": result_available,
        "created_at": "2026-09-05T00:00:00Z",
        "expires_at": "2026-09-12T00:00:00Z",
    }


def _ip_payload() -> dict:
    return {
        "ip": "8.8.8.8",
        "version": 4,
        "status": "ok",
        "score": 0,
        "risk": "low",
        "classification": {"scope": "public", "is_bogon": False, "is_cgnat": False},
        "network": {"asn": 15169, "fcrdns_valid": True},
        "reputation": {"listed": True, "listed_on": ["zen.spamhaus.org"], "tor_exit": False, "dnsbl": [{"provider": "ZEN", "zone": "zen.spamhaus.org", "state": "listed", "codes": ["127.0.0.10"], "categories": ["PBL"], "affects_score": False}]},
        "signals": [],
        "checked_at": "2026-09-12T00:00:00Z",
        "credits_remaining": 99,
    }


def _phone_payload() -> dict:
    return {
        "phone_hash": "a" * 64,
        "normalized_e164": "+34612345678",
        "is_valid": True,
        "status": "valid",
        "country": "ES",
        "country_calling_code": 34,
        "line_type": "mobile",
        "signals": ["valid_format"],
        "level": "l1",
        "cached": False,
        "credits_remaining": 98,
        "response_time_ms": 1,
        "verified_at": "2026-09-13T00:00:00Z",
    }


@respx.mock
def test_verify_returns_result():
    respx.post(f"{BASE}/api/v1/verify").mock(
        return_value=httpx.Response(200, json=_verify_payload())
    )
    with ByeBouncer(api_key="bb_live_test", base_url=BASE) as client:
        result = client.verify("jane@gmail.com")
    assert result.status == "deliverable"
    assert result.credits_remaining == 4999
    assert result.domain.free_provider is True


@respx.mock
def test_verify_401_raises_unauthorized():
    respx.post(f"{BASE}/api/v1/verify").mock(
        return_value=httpx.Response(401, json={"error": "invalid_api_key"})
    )
    with ByeBouncer(api_key="bb_live_bad", base_url=BASE) as client:
        with pytest.raises(UnauthorizedError):
            client.verify("x@y.com")


@respx.mock
def test_verify_402_raises_insufficient_credits():
    respx.post(f"{BASE}/api/v1/verify").mock(
        return_value=httpx.Response(
            402, json={"error": "insufficient_credits", "credits_remaining": 0}
        )
    )
    with ByeBouncer(api_key="bb_live_test", base_url=BASE) as client:
        with pytest.raises(InsufficientCreditsError) as excinfo:
            client.verify("x@y.com")
    assert excinfo.value.credits_remaining == 0


@respx.mock
def test_verify_ip_returns_typed_result():
    respx.post(f"{BASE}/api/v1/verify-ip").mock(
        return_value=httpx.Response(200, json=_ip_payload())
    )
    with ByeBouncer(api_key="bb_live_test", base_url=BASE) as client:
        result = client.verify_ip("8.8.8.8")
    assert result.network["asn"] == 15169
    assert result.reputation["dnsbl"][0]["categories"] == ["PBL"]
    assert result.reputation["dnsbl"][0]["affects_score"] is False
    assert result.credits_remaining == 99


@respx.mock
def test_verify_phone_returns_typed_result_and_sends_country():
    route = respx.post(f"{BASE}/api/v1/verify-phone").mock(
        return_value=httpx.Response(200, json=_phone_payload())
    )
    with ByeBouncer(api_key="bb_live_test", base_url=BASE) as client:
        result = client.verify_phone("612345678", default_country="ES")
    assert result.country == "ES"
    assert route.calls.last.request.content == b'{"phone":"612345678","default_country":"ES"}'


@respx.mock
def test_verify_phone_sends_enrichment_context_and_parses_score():
    payload = _phone_payload()
    payload.update({"level": "l2", "score": 85, "verdict": "high", "whatsapp": "likely"})
    payload["provider_data"] = {"carrier": {"http_status": 200, "complete": True, "received_at": "2026-10-17T00:00:00Z", "body": {"future_field": False}}}
    route = respx.post(f"{BASE}/api/v1/verify-phone").mock(
        return_value=httpx.Response(200, json=payload)
    )
    with ByeBouncer(api_key="bb_live_test", base_url=BASE) as client:
        result = client.verify_phone(
            "612345678", default_country="ES", expected_country="ES",
            ip_country="AR", ip="181.46.0.1",
        )
    assert result.score == 85
    assert result.provider_data["carrier"]["body"] == {"future_field": False}
    assert result.verdict == "high"
    assert json.loads(route.calls.last.request.content) == {
        "phone": "612345678", "default_country": "ES",
        "expected_country": "ES", "ip_country": "AR", "ip": "181.46.0.1",
    }


# bulk_ip y bulk_phone fueron retirados del servidor el 2026-10-03 (bulk solo
# email). Los stubs del SDK ahora tiran RuntimeError inmediato en vez de pegar
# al backend; estos tests validan la deprecación.
def test_bulk_ip_is_retired():
    with ByeBouncer(api_key="bb_live_test", base_url=BASE) as client:
        with pytest.raises(RuntimeError, match="retired on 2026-10-03"):
            client.bulk_ip(["8.8.8.8", "10.0.0.1"], idempotency_key="ip-import-1")


def test_bulk_phone_is_retired():
    with ByeBouncer(api_key="bb_live_test", base_url=BASE) as client:
        with pytest.raises(RuntimeError, match="retired on 2026-10-03"):
            client.bulk_phone(
                ["+5491155551234", "1155559999"],
                default_country="AR",
                idempotency_key="phone-import-1",
            )


@respx.mock
def test_bulk_returns_job():
    respx.post(f"{BASE}/api/v1/bulk").mock(
        return_value=httpx.Response(
            202,
            json={
                "job": _bulk_job_payload(),
                "estimated_seconds": 5,
                "webhook_secret": "generated-secret",
            },
        )
    )
    with ByeBouncer(api_key="bb_live_test", base_url=BASE) as client:
        created = client.bulk(
            emails=["a@x.com", "b@y.com"],
            webhook_url="https://example.com/webhook",
            idempotency_key="import-2026-09-09",
        )
    assert created.job.id == "job_1"
    assert created.job.status == "pending"
    assert created.estimated_seconds == 5
    assert created.webhook_secret == "generated-secret"
    assert respx.calls.last.request.headers["Idempotency-Key"] == "import-2026-09-09"


@respx.mock
def test_bulk_set_webhook_returns_typed_secret():
    respx.post(f"{BASE}/api/v1/bulk/job_1/webhook").mock(
        return_value=httpx.Response(
            200,
            json={
                "job_id": "job_1",
                "webhook_url": "https://example.com/webhook",
                "webhook_secret": "generated-secret",
            },
        )
    )
    with ByeBouncer(api_key="bb_live_test", base_url=BASE) as client:
        webhook = client.bulk_set_webhook(
            "job_1", webhook_url="https://example.com/webhook"
        )
    assert webhook.job_id == "job_1"
    assert webhook.webhook_secret == "generated-secret"


@respx.mock
async def test_async_verify():
    respx.post(f"{BASE}/api/v1/verify").mock(
        return_value=httpx.Response(200, json=_verify_payload())
    )
    async with AsyncByeBouncer(api_key="bb_live_test", base_url=BASE) as client:
        result = await client.verify("jane@gmail.com")
    assert result.status == "deliverable"


@respx.mock
async def test_async_verify_phone():
    respx.post(f"{BASE}/api/v1/verify-phone").mock(
        return_value=httpx.Response(200, json=_phone_payload())
    )
    async with AsyncByeBouncer(api_key="bb_live_test", base_url=BASE) as client:
        result = await client.verify_phone("+34612345678")
    assert result.line_type == "mobile"


@respx.mock
async def test_async_bulk_exposes_generated_webhook_secret():
    respx.post(f"{BASE}/api/v1/bulk").mock(
        return_value=httpx.Response(
            202,
            json={
                "job": _bulk_job_payload(),
                "estimated_seconds": 5,
                "webhook_secret": "generated-secret",
            },
        )
    )
    async with AsyncByeBouncer(api_key="bb_live_test", base_url=BASE) as client:
        created = await client.bulk(
            emails=["a@x.com", "b@y.com"],
            webhook_url="https://example.com/webhook",
        )
    assert created.job.id == "job_1"
    assert created.webhook_secret == "generated-secret"


@respx.mock
async def test_async_bulk_and_wait_downloads_csv():
    respx.post(f"{BASE}/api/v1/bulk").mock(
        return_value=httpx.Response(
            202,
            json={"job": _bulk_job_payload(), "estimated_seconds": 5},
        )
    )
    respx.get(f"{BASE}/api/v1/bulk/job_1").mock(
        return_value=httpx.Response(
            200,
            json={"job": _bulk_job_payload(status="completed", result_available=True)},
        )
    )
    respx.get(f"{BASE}/api/v1/bulk/job_1/download").mock(
        return_value=httpx.Response(
            200,
            json={"url": "https://storage.example.com/result.csv", "expires_in_seconds": 86400},
        )
    )
    respx.get("https://storage.example.com/result.csv").mock(
        return_value=httpx.Response(200, text="email,status\na@x.com,deliverable\n")
    )

    async with AsyncByeBouncer(api_key="bb_live_test", base_url=BASE) as client:
        job, csv = await client.bulk_and_wait(
            emails=["a@x.com", "b@y.com"], interval_seconds=0.001
        )

    assert job.status == "completed"
    assert "a@x.com,deliverable" in csv


@respx.mock
def test_factual_validation_and_empty_input():
    payload = {"result_format": "validation-v1", "execution_status": "partial", "results": {"phone": {"checks": {"carrier": {"state": "unavailable"}}, "attributes": {}}}}
    route = respx.post(f"{BASE}/api/v1/lead/verify?result_format=validation-v1").mock(return_value=httpx.Response(200, json=payload))
    with ByeBouncer("local_test", base_url=BASE) as client:
        with pytest.raises(ValueError, match="at least one"):
            client.validate()
        assert not route.called
        result = client.validate(phone="+34612345678")
        assert result.results == payload["results"]
        assert result.execution_status == "partial"


@respx.mock
def test_local_ip_checks_sync_and_combined():
    payload = {"result_format": "validation-v1", "execution_status": "completed", "results": {"ip": {"checks": {"anonymization_catalog": {"state": "completed", "value": "no_match"}}, "attributes": {}}}}
    route = respx.post(f"{BASE}/api/v1/verify-ip?result_format=validation-v1").mock(return_value=httpx.Response(200, json=payload))
    combined = respx.post(f"{BASE}/api/v1/lead/verify?result_format=validation-v1").mock(return_value=httpx.Response(200, json=payload))
    with ByeBouncer("local_test", base_url=BASE) as client:
        assert client.lookup_ip("8.8.8.8", checks=["network_data", "anonymization_catalog"]).results == payload["results"]
        assert json.loads(route.calls.last.request.content)["ip_checks"] == ["network_data", "anonymization_catalog"]
        client.validate(ip="8.8.8.8", ip_checks=["tor"])
        assert json.loads(combined.calls.last.request.content)["ip_checks"] == ["tor"]


@pytest.mark.asyncio
@respx.mock
async def test_local_ip_checks_async():
    payload = {"result_format": "validation-v1", "execution_status": "completed", "results": {"ip": {"checks": {}, "attributes": {}}}}
    route = respx.post(f"{BASE}/api/v1/verify-ip?result_format=validation-v1").mock(return_value=httpx.Response(200, json=payload))
    async with AsyncByeBouncer("local_test", base_url=BASE) as client:
        await client.lookup_ip("8.8.8.8", checks=["tor"])
        assert json.loads(route.calls.last.request.content)["ip_checks"] == ["tor"]


@pytest.mark.asyncio
@respx.mock
async def test_async_factual_validation_and_api_error():
    payload = {"result_format": "validation-v1", "execution_status": "completed", "results": {"email": {"deliverability": "undetermined", "checks": {}, "attributes": {}}}}
    route = respx.post(f"{BASE}/api/v1/verify-email?result_format=validation-v1").mock(return_value=httpx.Response(200, json=payload))
    async with AsyncByeBouncer("local_test", base_url=BASE) as client:
        assert (await client.validate_email("person@example.test")).results == payload["results"]
        route.mock(return_value=httpx.Response(402, json={"error": "insufficient_credits"}))
        with pytest.raises(InsufficientCreditsError):
            await client.validate_email("person@example.test")


@respx.mock
def test_email_routing_facts_and_utf8_limitation_are_preserved():
    payload = {"result_format": "validation-v1", "execution_status": "partial", "results": {"email": {
        "normalized": "José@xn--bcher-kva.de", "deliverability": "undetermined",
        "checks": {"smtp": {"state": "unavailable", "reason": "smtputf8_unsupported"}},
        "attributes": {"requires_smtputf8": True, "mail_hosting": "microsoft", "mx_records": [{"host": "mx.example.com", "pref": 10}], "catalog_version": "fixture"},
    }}}
    respx.post(f"{BASE}/api/v1/verify-email?result_format=validation-v1").mock(return_value=httpx.Response(200, json=payload))
    with ByeBouncer("local_test", base_url=BASE) as client:
        assert client.validate_email("José@bücher.de").results == payload["results"]

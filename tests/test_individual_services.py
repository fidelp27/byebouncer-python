"""Each service uses one explicit endpoint, in sync and async clients."""

import json

import httpx
import pytest
import respx

from byebouncer import AsyncByeBouncer, ByeBouncer, ByeBouncerError

SERVICES = [
    ("validate_email", "verify-email", "email"),
    ("validate_phone_local", "verify-phone/local", "phone"),
    ("lookup_phone_carrier", "verify-phone/carrier", "phone"),
    ("lookup_phone_network", "verify-phone/live", "phone"),
]
BASE = "https://api.example.com"


@pytest.mark.parametrize("method,path,field", SERVICES)
@respx.mock
def test_sync_service_scope_and_errors(method, path, field):
    payload = {"result_format": "validation-v1", "execution_status": "partial", "results": {field: {"checks": {}, "attributes": {}}}}
    route = respx.post(f"{BASE}/api/v1/{path}?result_format=validation-v1").mock(return_value=httpx.Response(200, json=payload))
    with ByeBouncer("local_test", base_url=BASE) as client:
        assert getattr(client, method)("example").results == payload["results"]
        body = json.loads(route.calls.last.request.content)
        assert body[field] == "example"
        assert set(body) <= {field, "default_country"}
        assert route.call_count == 1
        route.mock(return_value=httpx.Response(503, json={"error": "service_unavailable"}))
        with pytest.raises(ByeBouncerError) as exc:
            getattr(client, method)("example")
        assert exc.value.status == 503
        assert route.call_count == 2


@pytest.mark.asyncio
@pytest.mark.parametrize("method,path,field", SERVICES)
@respx.mock
async def test_async_service_scope_and_errors(method, path, field):
    payload = {"result_format": "validation-v1", "execution_status": "partial", "results": {field: {"checks": {}, "attributes": {}}}}
    route = respx.post(f"{BASE}/api/v1/{path}?result_format=validation-v1").mock(return_value=httpx.Response(200, json=payload))
    async with AsyncByeBouncer("local_test", base_url=BASE) as client:
        assert (await getattr(client, method)("example")).results == payload["results"]
        body = json.loads(route.calls.last.request.content)
        assert body[field] == "example"
        assert set(body) <= {field, "default_country"}
        assert route.call_count == 1
        route.mock(return_value=httpx.Response(503, json={"error": "service_unavailable"}))
        with pytest.raises(ByeBouncerError) as exc:
            await getattr(client, method)("example")
        assert exc.value.status == 503
        assert route.call_count == 2

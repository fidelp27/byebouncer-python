"""Sync and async clients for the ByeBouncer API.

Same surface as the Node SDK. `ByeBouncer` is sync, `AsyncByeBouncer` is async;
they share `_request` semantics and error translation via helpers.
"""

from __future__ import annotations

import asyncio
import time
from json import JSONDecodeError
from typing import Any, Callable, Optional
from urllib.parse import quote

import httpx

from .errors import (
    ByeBouncerError,
    InsufficientCreditsError,
    RateLimitError,
    UnauthorizedError,
)
from .models import (
    TERMINAL_STATUSES,
    BulkJob,
    CreateBulkResponse,
    CreditsInfo,
    DownloadResponse,
    IPVerifyResult,
    PhoneVerifyResult,
    SetWebhookResponse,
    ValidationResult,
    VerifyResult,
)

DEFAULT_BASE_URL = "https://api.byebouncer.com"
DEFAULT_TIMEOUT = 30.0
USER_AGENT = "byebouncer-python/0.4.1"


def _parse_error(response: httpx.Response) -> ByeBouncerError:
    payload: dict[str, Any] = {}
    try:
        payload = response.json()
    except (JSONDecodeError, ValueError):
        payload = {}
    code = payload.get("error") or f"http_{response.status_code}"
    detail = payload.get("detail")
    status = response.status_code
    if status == 401:
        return UnauthorizedError(detail=detail, response=payload)
    if status == 402:
        return InsufficientCreditsError(
            detail=detail,
            response=payload,
            credits_remaining=payload.get("credits_remaining"),
        )
    if status == 429:
        ra = response.headers.get("retry-after")
        return RateLimitError(
            detail=detail,
            response=payload,
            retry_after_seconds=int(ra) if ra and ra.isdigit() else None,
        )
    return ByeBouncerError(code=code, status=status, detail=detail, response=payload)


class ByeBouncer:
    """Synchronous client. For high-throughput usage prefer `AsyncByeBouncer`."""

    def __init__(
        self,
        api_key: str,
        *,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = DEFAULT_TIMEOUT,
        client: Optional[httpx.Client] = None,
    ) -> None:
        if not api_key:
            raise ValueError("api_key is required")
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._owns_client = client is None
        self._client = client or httpx.Client(timeout=timeout)

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> "ByeBouncer":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    # ─── Endpoints ────────────────────────────────────────────

    def validate(
        self,
        *,
        email: Optional[str] = None,
        phone: Optional[str] = None,
        ip: Optional[str] = None,
        default_country: Optional[str] = None,
        live: bool = False,
        ip_checks: Optional[list[str]] = None,
        phone_mode: Optional[str] = None,
    ) -> ValidationResult:
        if not any(value and value.strip() for value in (email, phone, ip)):
            raise ValueError("Provide at least one field to validate")
        data = self._request(
            "POST",
            "/api/v1/lead/verify?result_format=validation-v1",
            json={
                "email": email,
                "phone": phone,
                "ip": ip,
                "default_country": default_country,
                "live": live,
                **({"phone_mode": phone_mode} if phone_mode is not None else {}),
                **({"ip_checks": ip_checks} if ip_checks is not None else {}),
            },
        )
        return ValidationResult.from_dict(data)

    def validate_email(self, email: str) -> ValidationResult:
        data = self._request(
            "POST", "/api/v1/verify-email?result_format=validation-v1", json={"email": email}
        )
        return ValidationResult.from_dict(data)

    def validate_phone(
        self, phone: str, default_country: Optional[str] = None, *, live: bool = False
    ) -> ValidationResult:
        data = self._request(
            "POST",
            "/api/v1/verify-phone?result_format=validation-v1",
            json={"phone": phone, "default_country": default_country, "live": live},
        )
        return ValidationResult.from_dict(data)

    def validate_phone_local(
        self, phone: str, default_country: Optional[str] = None
    ) -> ValidationResult:
        """Local numbering-plan validation only; 1 credit per billable result."""
        data = self._request(
            "POST", "/api/v1/verify-phone/local?result_format=validation-v1",
            json={"phone": phone, "default_country": default_country},
        )
        return ValidationResult.from_dict(data)

    def lookup_phone_carrier(
        self, phone: str, default_country: Optional[str] = None
    ) -> ValidationResult:
        """Carrier data including local format; 3 credits total per billable result."""
        data = self._request(
            "POST", "/api/v1/verify-phone/carrier?result_format=validation-v1",
            json={"phone": phone, "default_country": default_country},
        )
        return ValidationResult.from_dict(data)

    def lookup_phone_network(
        self, phone: str, default_country: Optional[str] = None
    ) -> ValidationResult:
        """Mobile network observation only; 6 credits per billable answer."""
        data = self._request(
            "POST", "/api/v1/verify-phone/live?result_format=validation-v1",
            json={"phone": phone, "default_country": default_country},
        )
        return ValidationResult.from_dict(data)

    def lookup_ip(self, ip: str, *, checks: Optional[list[str]] = None) -> ValidationResult:
        data = self._request(
            "POST", "/api/v1/verify-ip?result_format=validation-v1",
            json={"ip": ip, **({"ip_checks": checks} if checks is not None else {})},
        )
        return ValidationResult.from_dict(data)

    def verify(self, email: str) -> VerifyResult:
        data = self._request("POST", "/api/v1/verify", json={"email": email})
        return VerifyResult.from_dict(data)

    def verify_ip(self, ip: str) -> IPVerifyResult:
        """Verify a single IP. Charges 1 credit for public IPs; non-routable
        IPs (status ``invalid_scope``) are not charged."""
        data = self._request("POST", "/api/v1/verify-ip", json={"ip": ip})
        return IPVerifyResult.from_dict(data)

    def verify_phone(
        self,
        phone: str,
        default_country: Optional[str] = None,
        *,
        expected_country: Optional[str] = None,
        ip_country: Optional[str] = None,
        ip: Optional[str] = None,
    ) -> PhoneVerifyResult:
        """Validate numbering-plan format; this does not prove line activity."""
        body = {"phone": phone}
        if default_country:
            body["default_country"] = default_country
        if expected_country:
            body["expected_country"] = expected_country
        if ip_country:
            body["ip_country"] = ip_country
        if ip:
            body["ip"] = ip
        data = self._request("POST", "/api/v1/verify-phone", json=body)
        return PhoneVerifyResult.from_dict(data)

    def add_phone_blacklist(
        self,
        phone: str,
        *,
        default_country: Optional[str] = None,
        reason: Optional[str] = None,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {"phone": phone}
        if default_country:
            body["default_country"] = default_country
        if reason:
            body["reason"] = reason
        return self._request("POST", "/api/v1/phone/blacklist", json=body)

    def remove_phone_blacklist(
        self,
        phone: str,
        *,
        default_country: Optional[str] = None,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {"phone": phone}
        if default_country:
            body["default_country"] = default_country
        return self._request("DELETE", "/api/v1/phone/blacklist", json=body)

    def bulk_ip(self, *_args: Any, **_kwargs: Any) -> CreateBulkResponse:
        """Removed on 2026-10-03. Bulk is email-only; use :meth:`bulk`.

        .. deprecated:: next
            The ByeBouncer API retired ``POST /api/v1/bulk/ip`` on 2026-10-03;
            the route is unregistered and would return 404. This stub raises
            instead of hitting the server. Will be removed in the next major.
        """
        raise RuntimeError(
            "ByeBouncer: bulk_ip was retired on 2026-10-03. "
            "Bulk is email-only; use .bulk(). See CHANGELOG.md 'Archivado'."
        )

    def bulk_phone(self, *_args: Any, **_kwargs: Any) -> CreateBulkResponse:
        """Removed on 2026-10-03. Bulk is email-only; use :meth:`bulk`.

        .. deprecated:: next
            See :meth:`bulk_ip`.
        """
        raise RuntimeError(
            "ByeBouncer: bulk_phone was retired on 2026-10-03. "
            "Bulk is email-only; use .bulk(). See CHANGELOG.md 'Archivado'."
        )

    def credits(self) -> CreditsInfo:
        return CreditsInfo.from_dict(self._request("GET", "/api/v1/credits"))

    def bulk(
        self,
        emails: list[str],
        *,
        filename: Optional[str] = None,
        webhook_url: Optional[str] = None,
        webhook_secret: Optional[str] = None,
        idempotency_key: Optional[str] = None,
        result_format: Optional[str] = None,
    ) -> CreateBulkResponse:
        body: dict[str, Any] = {"emails": emails}
        if filename:
            body["filename"] = filename
        if webhook_url:
            body["webhook_url"] = webhook_url
        if webhook_secret:
            body["webhook_secret"] = webhook_secret
        headers = {"Idempotency-Key": idempotency_key} if idempotency_key else None
        if result_format not in (None, "validation-v1"):
            raise ValueError("Unsupported result_format")
        path = "/api/v1/bulk" + ("?result_format=validation-v1" if result_format else "")
        data = self._request("POST", path, json=body, headers=headers)
        return CreateBulkResponse.from_dict(data)

    def bulk_status(self, job_id: str) -> BulkJob:
        data = self._request("GET", f"/api/v1/bulk/{quote(job_id, safe='')}")
        return BulkJob.from_dict(data["job"])

    def bulk_cancel(self, job_id: str) -> BulkJob:
        data = self._request("DELETE", f"/api/v1/bulk/{quote(job_id, safe='')}")
        return BulkJob.from_dict(data["job"])

    def bulk_download_url(self, job_id: str) -> DownloadResponse:
        return DownloadResponse.from_dict(
            self._request("GET", f"/api/v1/bulk/{quote(job_id, safe='')}/download")
        )

    def bulk_set_webhook(
        self, job_id: str, *, webhook_url: str, webhook_secret: Optional[str] = None
    ) -> SetWebhookResponse:
        body: dict[str, Any] = {"webhook_url": webhook_url}
        if webhook_secret:
            body["webhook_secret"] = webhook_secret
        data = self._request("POST", f"/api/v1/bulk/{quote(job_id, safe='')}/webhook", json=body)
        return SetWebhookResponse.from_dict(data)

    def bulk_wait_for_completion(
        self,
        job_id: str,
        *,
        interval_seconds: float = 3.0,
        timeout_seconds: Optional[float] = None,
        on_progress: Optional[Callable[[BulkJob], None]] = None,
    ) -> BulkJob:
        deadline = time.monotonic() + timeout_seconds if timeout_seconds else None
        while True:
            job = self.bulk_status(job_id)
            if on_progress:
                on_progress(job)
            if job.status in TERMINAL_STATUSES:
                return job
            if deadline and time.monotonic() + interval_seconds > deadline:
                raise TimeoutError(f"bulk_wait_for_completion timed out after {timeout_seconds}s")
            time.sleep(interval_seconds)

    def bulk_and_wait(
        self,
        emails: list[str],
        *,
        filename: Optional[str] = None,
        webhook_url: Optional[str] = None,
        interval_seconds: float = 3.0,
        timeout_seconds: Optional[float] = None,
        on_progress: Optional[Callable[[BulkJob], None]] = None,
    ) -> tuple[BulkJob, str]:
        created = self.bulk(emails=emails, filename=filename, webhook_url=webhook_url)
        job = created.job
        final = self.bulk_wait_for_completion(
            job.id,
            interval_seconds=interval_seconds,
            timeout_seconds=timeout_seconds,
            on_progress=on_progress,
        )
        if final.status != "completed" or not final.result_available:
            raise ByeBouncerError(
                code="bulk_not_completed", status=0, detail=f"status={final.status}"
            )
        download = self.bulk_download_url(final.id)
        csv_res = self._client.get(download.url)
        if csv_res.status_code >= 300:
            raise ByeBouncerError(
                code="csv_download_failed",
                status=csv_res.status_code,
                detail=csv_res.text[:200],
            )
        return final, csv_res.text

    # ─── Internal ────────────────────────────────────────────

    def _headers(self, has_body: bool) -> dict[str, str]:
        h = {
            "Accept": "application/json",
            "Authorization": f"Bearer {self._api_key}",
            "User-Agent": USER_AGENT,
        }
        if has_body:
            h["Content-Type"] = "application/json"
        return h

    def _request(
        self,
        method: str,
        path: str,
        *,
        json: Any = None,
        headers: Optional[dict[str, str]] = None,
    ) -> dict[str, Any]:
        url = f"{self._base_url}{path}"
        request_headers = self._headers(json is not None)
        if headers:
            request_headers.update(headers)
        res = self._client.request(method, url, headers=request_headers, json=json)
        if res.status_code >= 300:
            raise _parse_error(res)
        if not res.content:
            return {}
        return res.json()


class AsyncByeBouncer:
    """Async client using httpx.AsyncClient."""

    def __init__(
        self,
        api_key: str,
        *,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = DEFAULT_TIMEOUT,
        client: Optional[httpx.AsyncClient] = None,
    ) -> None:
        if not api_key:
            raise ValueError("api_key is required")
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(timeout=timeout)

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def __aenter__(self) -> "AsyncByeBouncer":
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.aclose()

    async def validate(
        self,
        *,
        email: Optional[str] = None,
        phone: Optional[str] = None,
        ip: Optional[str] = None,
        default_country: Optional[str] = None,
        live: bool = False,
        ip_checks: Optional[list[str]] = None,
        phone_mode: Optional[str] = None,
    ) -> ValidationResult:
        if not any(value and value.strip() for value in (email, phone, ip)):
            raise ValueError("Provide at least one field to validate")
        data = await self._request(
            "POST",
            "/api/v1/lead/verify?result_format=validation-v1",
            json={
                "email": email,
                "phone": phone,
                "ip": ip,
                "default_country": default_country,
                "live": live,
                **({"phone_mode": phone_mode} if phone_mode is not None else {}),
                **({"ip_checks": ip_checks} if ip_checks is not None else {}),
            },
        )
        return ValidationResult.from_dict(data)

    async def validate_email(self, email: str) -> ValidationResult:
        data = await self._request(
            "POST", "/api/v1/verify-email?result_format=validation-v1", json={"email": email}
        )
        return ValidationResult.from_dict(data)

    async def validate_phone(
        self, phone: str, default_country: Optional[str] = None, *, live: bool = False
    ) -> ValidationResult:
        data = await self._request(
            "POST",
            "/api/v1/verify-phone?result_format=validation-v1",
            json={"phone": phone, "default_country": default_country, "live": live},
        )
        return ValidationResult.from_dict(data)

    async def validate_phone_local(
        self, phone: str, default_country: Optional[str] = None
    ) -> ValidationResult:
        """Local numbering-plan validation only; 1 credit per billable result."""
        data = await self._request(
            "POST", "/api/v1/verify-phone/local?result_format=validation-v1",
            json={"phone": phone, "default_country": default_country},
        )
        return ValidationResult.from_dict(data)

    async def lookup_phone_carrier(
        self, phone: str, default_country: Optional[str] = None
    ) -> ValidationResult:
        """Carrier data including local format; 3 credits total per billable result."""
        data = await self._request(
            "POST", "/api/v1/verify-phone/carrier?result_format=validation-v1",
            json={"phone": phone, "default_country": default_country},
        )
        return ValidationResult.from_dict(data)

    async def lookup_phone_network(
        self, phone: str, default_country: Optional[str] = None
    ) -> ValidationResult:
        """Mobile network observation only; 6 credits per billable answer."""
        data = await self._request(
            "POST", "/api/v1/verify-phone/live?result_format=validation-v1",
            json={"phone": phone, "default_country": default_country},
        )
        return ValidationResult.from_dict(data)

    async def lookup_ip(self, ip: str, *, checks: Optional[list[str]] = None) -> ValidationResult:
        data = await self._request(
            "POST", "/api/v1/verify-ip?result_format=validation-v1",
            json={"ip": ip, **({"ip_checks": checks} if checks is not None else {})},
        )
        return ValidationResult.from_dict(data)

    async def verify(self, email: str) -> VerifyResult:
        data = await self._request("POST", "/api/v1/verify", json={"email": email})
        return VerifyResult.from_dict(data)

    async def verify_ip(self, ip: str) -> IPVerifyResult:
        """Verify a single IP. Charges 1 credit for public IPs; non-routable
        IPs (status ``invalid_scope``) are not charged."""
        data = await self._request("POST", "/api/v1/verify-ip", json={"ip": ip})
        return IPVerifyResult.from_dict(data)

    async def verify_phone(
        self,
        phone: str,
        default_country: Optional[str] = None,
        *,
        expected_country: Optional[str] = None,
        ip_country: Optional[str] = None,
        ip: Optional[str] = None,
    ) -> PhoneVerifyResult:
        """Validate numbering-plan format; this does not prove line activity."""
        body = {"phone": phone}
        if default_country:
            body["default_country"] = default_country
        if expected_country:
            body["expected_country"] = expected_country
        if ip_country:
            body["ip_country"] = ip_country
        if ip:
            body["ip"] = ip
        data = await self._request("POST", "/api/v1/verify-phone", json=body)
        return PhoneVerifyResult.from_dict(data)

    async def add_phone_blacklist(
        self,
        phone: str,
        *,
        default_country: Optional[str] = None,
        reason: Optional[str] = None,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {"phone": phone}
        if default_country:
            body["default_country"] = default_country
        if reason:
            body["reason"] = reason
        return await self._request("POST", "/api/v1/phone/blacklist", json=body)

    async def remove_phone_blacklist(
        self,
        phone: str,
        *,
        default_country: Optional[str] = None,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {"phone": phone}
        if default_country:
            body["default_country"] = default_country
        return await self._request("DELETE", "/api/v1/phone/blacklist", json=body)

    async def bulk_ip(self, *_args: Any, **_kwargs: Any) -> CreateBulkResponse:
        """Async counterpart of :meth:`ByeBouncer.bulk_ip`. Removed 2026-10-03."""
        raise RuntimeError(
            "ByeBouncer: bulk_ip was retired on 2026-10-03. "
            "Bulk is email-only; use .bulk(). See CHANGELOG.md 'Archivado'."
        )

    async def bulk_phone(self, *_args: Any, **_kwargs: Any) -> CreateBulkResponse:
        """Async counterpart of :meth:`ByeBouncer.bulk_phone`. Removed 2026-10-03."""
        raise RuntimeError(
            "ByeBouncer: bulk_phone was retired on 2026-10-03. "
            "Bulk is email-only; use .bulk(). See CHANGELOG.md 'Archivado'."
        )

    async def credits(self) -> CreditsInfo:
        return CreditsInfo.from_dict(await self._request("GET", "/api/v1/credits"))

    async def bulk(
        self,
        emails: list[str],
        *,
        filename: Optional[str] = None,
        webhook_url: Optional[str] = None,
        webhook_secret: Optional[str] = None,
        idempotency_key: Optional[str] = None,
        result_format: Optional[str] = None,
    ) -> CreateBulkResponse:
        body: dict[str, Any] = {"emails": emails}
        if filename:
            body["filename"] = filename
        if webhook_url:
            body["webhook_url"] = webhook_url
        if webhook_secret:
            body["webhook_secret"] = webhook_secret
        headers = {"Idempotency-Key": idempotency_key} if idempotency_key else None
        if result_format not in (None, "validation-v1"):
            raise ValueError("Unsupported result_format")
        path = "/api/v1/bulk" + ("?result_format=validation-v1" if result_format else "")
        data = await self._request("POST", path, json=body, headers=headers)
        return CreateBulkResponse.from_dict(data)

    async def bulk_status(self, job_id: str) -> BulkJob:
        data = await self._request("GET", f"/api/v1/bulk/{quote(job_id, safe='')}")
        return BulkJob.from_dict(data["job"])

    async def bulk_cancel(self, job_id: str) -> BulkJob:
        data = await self._request("DELETE", f"/api/v1/bulk/{quote(job_id, safe='')}")
        return BulkJob.from_dict(data["job"])

    async def bulk_download_url(self, job_id: str) -> DownloadResponse:
        return DownloadResponse.from_dict(
            await self._request("GET", f"/api/v1/bulk/{quote(job_id, safe='')}/download")
        )

    async def bulk_set_webhook(
        self, job_id: str, *, webhook_url: str, webhook_secret: Optional[str] = None
    ) -> SetWebhookResponse:
        body: dict[str, Any] = {"webhook_url": webhook_url}
        if webhook_secret:
            body["webhook_secret"] = webhook_secret
        data = await self._request(
            "POST", f"/api/v1/bulk/{quote(job_id, safe='')}/webhook", json=body
        )
        return SetWebhookResponse.from_dict(data)

    async def bulk_wait_for_completion(
        self,
        job_id: str,
        *,
        interval_seconds: float = 3.0,
        timeout_seconds: Optional[float] = None,
        on_progress: Optional[Callable[[BulkJob], None]] = None,
    ) -> BulkJob:
        deadline = time.monotonic() + timeout_seconds if timeout_seconds else None
        while True:
            job = await self.bulk_status(job_id)
            if on_progress:
                on_progress(job)
            if job.status in TERMINAL_STATUSES:
                return job
            if deadline and time.monotonic() + interval_seconds > deadline:
                raise TimeoutError(f"bulk_wait_for_completion timed out after {timeout_seconds}s")
            await asyncio.sleep(interval_seconds)

    async def bulk_and_wait(
        self,
        emails: list[str],
        *,
        filename: Optional[str] = None,
        webhook_url: Optional[str] = None,
        interval_seconds: float = 3.0,
        timeout_seconds: Optional[float] = None,
        on_progress: Optional[Callable[[BulkJob], None]] = None,
    ) -> tuple[BulkJob, str]:
        created = await self.bulk(emails=emails, filename=filename, webhook_url=webhook_url)
        final = await self.bulk_wait_for_completion(
            created.job.id,
            interval_seconds=interval_seconds,
            timeout_seconds=timeout_seconds,
            on_progress=on_progress,
        )
        if final.status != "completed" or not final.result_available:
            raise ByeBouncerError(
                code="bulk_not_completed", status=0, detail=f"status={final.status}"
            )
        download = await self.bulk_download_url(final.id)
        csv_res = await self._client.get(download.url)
        if csv_res.status_code >= 300:
            raise ByeBouncerError(
                code="csv_download_failed",
                status=csv_res.status_code,
                detail=csv_res.text[:200],
            )
        return final, csv_res.text

    def _headers(self, has_body: bool) -> dict[str, str]:
        h = {
            "Accept": "application/json",
            "Authorization": f"Bearer {self._api_key}",
            "User-Agent": USER_AGENT,
        }
        if has_body:
            h["Content-Type"] = "application/json"
        return h

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json: Any = None,
        headers: Optional[dict[str, str]] = None,
    ) -> dict[str, Any]:
        url = f"{self._base_url}{path}"
        request_headers = self._headers(json is not None)
        if headers:
            request_headers.update(headers)
        res = await self._client.request(method, url, headers=request_headers, json=json)
        if res.status_code >= 300:
            raise _parse_error(res)
        if not res.content:
            return {}
        return res.json()

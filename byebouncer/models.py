"""Response models mirroring docs/api/openapi.yaml.

We keep them as plain dataclasses so the SDK stays dependency-light and Pydantic
version conflicts don't affect users. All fields are populated from the parsed
JSON response dict.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, Optional

VerifyStatus = Literal["deliverable", "undeliverable", "risky", "unknown"]
VerifyAction = Literal["allow", "review", "block"]
DomainType = Literal["business", "free", "disposable", "education", "unknown"]
BulkJobStatus = Literal["pending", "processing", "completed", "failed", "cancelled", "expired"]


@dataclass
class DomainInfo:
    name: str
    type: DomainType
    disposable: bool
    free_provider: bool
    has_mx: bool

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "DomainInfo":
        return cls(
            name=d["name"],
            type=d["type"],
            disposable=d["disposable"],
            free_provider=d["free_provider"],
            has_mx=d["has_mx"],
        )


@dataclass
class VerifyResult:
    email: str
    status: VerifyStatus
    action: VerifyAction
    flagged: bool
    signals: list[str]
    domain: DomainInfo
    cached: bool
    response_time_ms: int
    verified_at: str
    credits_remaining: int
    suggestion: Optional[str] = None

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "VerifyResult":
        return cls(
            email=d["email"],
            status=d["status"],
            action=d["action"],
            flagged=d["flagged"],
            signals=list(d.get("signals") or []),
            domain=DomainInfo.from_dict(d["domain"]),
            cached=d["cached"],
            response_time_ms=d["response_time_ms"],
            verified_at=d["verified_at"],
            credits_remaining=d["credits_remaining"],
            suggestion=d.get("suggestion"),
        )


@dataclass
class CreditsInfo:
    api_key_id: str
    key_prefix: str
    credits: int
    auto_topup: bool
    wallet_balance: int | None = None

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "CreditsInfo":
        return cls(
            api_key_id=d["api_key_id"],
            key_prefix=d["key_prefix"],
            credits=d["credits"],
            auto_topup=d["auto_topup"],
            wallet_balance=d.get("wallet_balance"),
        )


@dataclass
class BulkJob:
    id: str
    source: Literal["api", "dashboard"]
    job_type: Literal["email", "ip", "phone"]
    status: BulkJobStatus
    total_emails: int
    processed: int
    valid: int
    invalid: int
    unknown: int
    credits_debited: int
    credits_refunded: int
    result_available: bool
    created_at: str
    expires_at: str
    result_format: Optional[str] = None
    filename: Optional[str] = None
    webhook_url: Optional[str] = None
    error_message: Optional[str] = None
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    estimated_seconds_remaining: Optional[int] = None
    estimated_finish_from: Optional[str] = None
    estimated_finish_to: Optional[str] = None
    progress_updated_at: Optional[str] = None
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    risky: int = 0
    unbilled: int = 0

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "BulkJob":
        return cls(
            id=d["id"],
            source=d["source"],
            job_type=d.get("job_type", "email"),
            result_format=d.get("result_format"),
            status=d["status"],
            total_emails=d["total_emails"],
            processed=d["processed"],
            valid=d["valid"],
            invalid=d["invalid"],
            unknown=d["unknown"],
            risky=d.get("risky", 0),
            unbilled=d.get("unbilled", 0),
            credits_debited=d["credits_debited"],
            credits_refunded=d["credits_refunded"],
            result_available=d["result_available"],
            created_at=d["created_at"],
            expires_at=d["expires_at"],
            filename=d.get("filename"),
            webhook_url=d.get("webhook_url"),
            error_message=d.get("error_message"),
            started_at=d.get("started_at"),
            completed_at=d.get("completed_at"),
            estimated_seconds_remaining=d.get("estimated_seconds_remaining"),
            estimated_finish_from=d.get("estimated_finish_from"),
            estimated_finish_to=d.get("estimated_finish_to"),
            progress_updated_at=d.get("progress_updated_at"),
            raw=d,
        )


@dataclass
class DownloadResponse:
    url: str
    expires_in_seconds: int

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "DownloadResponse":
        return cls(url=d["url"], expires_in_seconds=d["expires_in_seconds"])


@dataclass
class CreateBulkResponse:
    job: BulkJob
    estimated_seconds: int
    webhook_secret: Optional[str] = None

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "CreateBulkResponse":
        return cls(
            job=BulkJob.from_dict(d["job"]),
            estimated_seconds=d["estimated_seconds"],
            webhook_secret=d.get("webhook_secret"),
        )


@dataclass
class SetWebhookResponse:
    job_id: str
    webhook_url: str
    webhook_secret: str

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "SetWebhookResponse":
        return cls(
            job_id=d["job_id"],
            webhook_url=d["webhook_url"],
            webhook_secret=d["webhook_secret"],
        )


TERMINAL_STATUSES: frozenset[BulkJobStatus] = frozenset(
    {"completed", "failed", "cancelled", "expired"}
)


# ─── IP Validator ────────────────────────────────────────────
IPStatus = Literal["ok", "invalid_scope"]
IPRisk = Literal["low", "medium", "high", "critical"]

PhoneStatus = Literal["valid", "invalid", "possible", "unknown"]
PhoneLineType = Literal[
    "mobile",
    "fixed_line",
    "fixed_line_or_mobile",
    "voip",
    "toll_free",
    "premium_rate",
    "shared_cost",
    "personal_number",
    "pager",
    "uan",
    "voicemail",
    "unknown",
]


@dataclass
class PhoneVerifyResult:
    is_valid: bool
    status: PhoneStatus
    line_type: PhoneLineType
    signals: list[str]
    level: Literal["l1", "l2", "l2-cached"]
    cached: bool
    credits_remaining: int
    response_time_ms: int
    verified_at: str
    phone_hash: Optional[str] = None
    normalized_e164: Optional[str] = None
    country: Optional[str] = None
    country_calling_code: Optional[int] = None
    carrier: Optional[str] = None
    phone: Optional[str] = None
    normalized: Optional[str] = None
    national_format: Optional[str] = None
    mcc: Optional[str] = None
    mnc: Optional[str] = None
    score: Optional[int] = None
    verdict: Optional[Literal["high", "medium", "low", "no", "unknown"]] = None
    whatsapp: Optional[Literal["likely", "possible", "unlikely", "unknown"]] = None
    reasons: list[str] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)
    provider_data: dict[str, Any] = field(default_factory=dict)
    provider_used: Optional[str] = None
    duration_ms: Optional[int] = None
    checked_at: Optional[str] = None

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "PhoneVerifyResult":
        return cls(
            is_valid=d["is_valid"],
            status=d["status"],
            line_type=d["line_type"],
            signals=list(d.get("signals") or []),
            level=d["level"],
            cached=d["cached"],
            credits_remaining=d["credits_remaining"],
            response_time_ms=d["response_time_ms"],
            verified_at=d["verified_at"],
            phone_hash=d.get("phone_hash"),
            normalized_e164=d.get("normalized_e164"),
            country=d.get("country"),
            country_calling_code=d.get("country_calling_code"),
            carrier=d.get("carrier"),
            phone=d.get("phone"),
            normalized=d.get("normalized"),
            national_format=d.get("national_format"),
            mcc=d.get("mcc"),
            mnc=d.get("mnc"),
            score=d.get("score"),
            verdict=d.get("verdict"),
            whatsapp=d.get("whatsapp"),
            reasons=list(d.get("reasons") or []),
            flags=list(d.get("flags") or []),
            provider_data=dict(d.get("provider_data") or {}),
            provider_used=d.get("provider_used"),
            duration_ms=d.get("duration_ms"),
            checked_at=d.get("checked_at"),
        )


@dataclass
class IPSignal:
    id: str
    weight: int
    detail: str

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "IPSignal":
        return cls(id=d["id"], weight=d["weight"], detail=d.get("detail", ""))


@dataclass
class IPVerifyResult:
    ip: str
    version: int
    status: IPStatus
    score: int
    risk: IPRisk
    classification: dict[str, Any]
    network: dict[str, Any]
    reputation: dict[str, Any]
    signals: list[IPSignal]
    checked_at: str
    credits_remaining: int = 0

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "IPVerifyResult":
        return cls(
            ip=d["ip"],
            version=d["version"],
            status=d["status"],
            score=d.get("score", 0),
            risk=d.get("risk", "low"),
            classification=dict(d.get("classification") or {}),
            network=dict(d.get("network") or {}),
            reputation=dict(d.get("reputation") or {}),
            signals=[IPSignal.from_dict(s) for s in (d.get("signals") or [])],
            checked_at=d.get("checked_at", ""),
            credits_remaining=d["credits_remaining"],
        )


@dataclass
class ValidationResult:
    """Factual observations, without a score or contact acceptance decision."""

    result_format: str
    execution_status: str
    results: dict[str, Any]
    checked_at: Optional[str] = None
    credits_remaining: Optional[int] = None
    credits_charged: Optional[int] = None

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "ValidationResult":
        if d.get("result_format") != "validation-v1":
            raise ValueError("Expected validation-v1 result")
        return cls(
            result_format=d["result_format"],
            execution_status=d["execution_status"],
            results=d["results"],
            checked_at=d.get("checked_at"),
            credits_remaining=d.get("credits_remaining"),
            credits_charged=d.get("credits_charged"),
        )

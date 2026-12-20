"""Official Python SDK for the ByeBouncer email, phone and IP data validation API."""

from .client import AsyncByeBouncer, ByeBouncer
from .errors import (
    ByeBouncerError,
    InsufficientCreditsError,
    RateLimitError,
    UnauthorizedError,
)
from .models import (
    BulkJob,
    BulkJobStatus,
    CreateBulkResponse,
    CreditsInfo,
    DomainInfo,
    DownloadResponse,
    IPSignal,
    IPVerifyResult,
    PhoneVerifyResult,
    SetWebhookResponse,
    ValidationResult,
    VerifyResult,
)

__version__ = "0.4.1"

__all__ = [
    "AsyncByeBouncer",
    "BulkJob",
    "BulkJobStatus",
    "ByeBouncer",
    "ByeBouncerError",
    "CreateBulkResponse",
    "CreditsInfo",
    "DomainInfo",
    "DownloadResponse",
    "IPSignal",
    "IPVerifyResult",
    "PhoneVerifyResult",
    "InsufficientCreditsError",
    "RateLimitError",
    "SetWebhookResponse",
    "UnauthorizedError",
    "VerifyResult",
    "ValidationResult",
]

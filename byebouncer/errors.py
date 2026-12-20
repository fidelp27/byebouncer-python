"""Exceptions raised by the SDK on non-2xx responses."""

from __future__ import annotations

from typing import Any, Optional


class ByeBouncerError(Exception):
    """Base error. Access `code`, `status`, and `detail`."""

    def __init__(
        self,
        code: str,
        status: int,
        detail: Optional[str] = None,
        response: Optional[Any] = None,
    ) -> None:
        super().__init__(detail or code)
        self.code = code
        self.status = status
        self.detail = detail
        self.response = response


class UnauthorizedError(ByeBouncerError):
    """Raised on HTTP 401."""

    def __init__(self, detail: Optional[str] = None, response: Optional[Any] = None) -> None:
        super().__init__("invalid_api_key", 401, detail, response)


class InsufficientCreditsError(ByeBouncerError):
    """Raised on HTTP 402."""

    def __init__(
        self,
        detail: Optional[str] = None,
        response: Optional[Any] = None,
        credits_remaining: Optional[int] = None,
    ) -> None:
        super().__init__("insufficient_credits", 402, detail, response)
        self.credits_remaining = credits_remaining


class RateLimitError(ByeBouncerError):
    """Raised on HTTP 429."""

    def __init__(
        self,
        detail: Optional[str] = None,
        response: Optional[Any] = None,
        retry_after_seconds: Optional[int] = None,
    ) -> None:
        super().__init__("rate_limited", 429, detail, response)
        self.retry_after_seconds = retry_after_seconds

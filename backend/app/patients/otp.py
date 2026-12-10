"""Provider-neutral OTP delivery abstraction (never leaks OTPs into logs or API responses)."""

from __future__ import annotations

from typing import Protocol


class OtpProviderPort(Protocol):
    provider_name: str

    async def send_otp(
        self,
        *,
        method: str,
        masked_destination: str | None,
        otp_code: str,
        language: str,
    ) -> tuple[bool, str | None]: ...


class MockOtpProvider:
    """Development mock OTP provider storing synthetic codes strictly into test/dev otp_sink."""

    provider_name = "mock"

    async def send_otp(
        self,
        *,
        method: str,
        masked_destination: str | None,
        otp_code: str,
        language: str,
    ) -> tuple[bool, str | None]:
        return True, None

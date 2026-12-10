"""Refresh short-lived local supervisor JWT in supervisor-dashboard `.env.local`.

Guardrails:
- Runs ONLY when `APP_ENV=development` (never production/staging/test).
- Enforces TTL <= 1800 seconds (30 minutes maximum).
- Strips any UTF-8 BOM from `.env.local` while preserving all unrelated keys.
- Never prints `JWT_SECRET_KEY` or the generated bearer token to stdout/logs.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
from uuid import UUID

_BACKEND_ROOT = Path(__file__).resolve().parents[1]
_REPO_ROOT = _BACKEND_ROOT.parent
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

from app.core.config import get_settings  # noqa: E402
from app.core.security import create_service_jwt  # noqa: E402

MAX_DEV_JWT_TTL_SECONDS = 1800
DEFAULT_HOSPITAL_ID = UUID("11111111-1111-1111-1111-111111111111")
DEFAULT_ENV_LOCAL = _REPO_ROOT / "apps" / "supervisor-dashboard" / ".env.local"


def refresh_dashboard_env_local(
    env_path: Path = DEFAULT_ENV_LOCAL,
    *,
    hospital_id: UUID = DEFAULT_HOSPITAL_ID,
    ttl_seconds: int = MAX_DEV_JWT_TTL_SECONDS,
) -> datetime:
    """Mint a short-lived supervisor JWT and write it cleanly to `.env.local` without BOM."""
    settings = get_settings()
    if settings.app_env.strip().lower() != "development":
        raise RuntimeError(
            f"Refusing to refresh dev env: APP_ENV is '{settings.app_env}', expected 'development'."
        )
    if ttl_seconds <= 0 or ttl_seconds > MAX_DEV_JWT_TTL_SECONDS:
        raise ValueError(f"ttl_seconds must be between 1 and {MAX_DEV_JWT_TTL_SECONDS}.")

    token = create_service_jwt(
        settings=settings,
        subject="supervisor-dev",
        role="supervisor",
        hospital_id=hospital_id,
        scopes=["supervisor:read", "supervisor:write"],
        ttl_seconds=ttl_seconds,
    )
    expires_at = datetime.now(timezone.utc) + timedelta(seconds=ttl_seconds)

    existing_lines: list[str] = []
    if env_path.exists():
        raw = env_path.read_text(encoding="utf-8-sig")
        existing_lines = raw.splitlines()

    updated_lines: list[str] = []
    replaced = False
    for line in existing_lines:
        stripped = line.lstrip("\ufeff")
        if stripped.startswith("VITE_ANVAYA_SUPERVISOR_JWT="):
            updated_lines.append(f"VITE_ANVAYA_SUPERVISOR_JWT={token}")
            replaced = True
        else:
            updated_lines.append(stripped)

    if not replaced:
        if not updated_lines:
            updated_lines.extend(
                [
                    "VITE_ANVAYA_DASHBOARD_MODE=live",
                    "VITE_ANVAYA_API_BASE_URL=http://127.0.0.1:8000/api/v1",
                    "VITE_ANVAYA_EVENTS_STREAM_URL=http://127.0.0.1:8000/api/v1/events/stream",
                    f"VITE_ANVAYA_HOSPITAL_ID={hospital_id}",
                    "VITE_ANVAYA_BRANCH_ID=aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
                ]
            )
        updated_lines.append(f"VITE_ANVAYA_SUPERVISOR_JWT={token}")

    env_path.parent.mkdir(parents=True, exist_ok=True)
    env_path.write_text("\n".join(updated_lines) + "\n", encoding="utf-8")
    return expires_at


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Refresh short-lived development supervisor JWT in dashboard .env.local cleanly."
    )
    parser.add_argument("--ttl-seconds", type=int, default=MAX_DEV_JWT_TTL_SECONDS)
    parser.add_argument("--hospital-id", default=str(DEFAULT_HOSPITAL_ID))
    parser.add_argument("--env-path", default=str(DEFAULT_ENV_LOCAL))
    args = parser.parse_args(argv)

    expires_at = refresh_dashboard_env_local(
        Path(args.env_path),
        hospital_id=UUID(args.hospital_id),
        ttl_seconds=args.ttl_seconds,
    )
    print(
        f"Updated {args.env_path} without UTF-8 BOM. "
        f"Short-lived supervisor token valid until {expires_at.isoformat()} (redacted)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

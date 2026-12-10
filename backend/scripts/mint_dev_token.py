"""Local development-only CLI to mint short-lived, tenant-scoped ANVAYA JWTs.

Guardrails:
- Runs ONLY when `APP_ENV=development` (refuses production/staging/test overrides).
- Enforces TTL <= 1800 seconds (30 minutes maximum).
- Delegates signing to `app.core.security.create_service_jwt` and `get_settings()`.
- Never prints or logs `JWT_SECRET_KEY`.
- Intended strictly for local Person 1 -> Person 2 development handoff; never expose over HTTP.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from uuid import UUID

_BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

from app.core.config import get_settings  # noqa: E402
from app.core.security import create_service_jwt  # noqa: E402

MAX_DEV_JWT_TTL_SECONDS = 1800
DEFAULT_SEEDED_HOSPITAL_ID = UUID("11111111-1111-1111-1111-111111111111")

DEFAULT_SCOPES_BY_ROLE: dict[str, list[str]] = {
    "supervisor": ["supervisor:read", "supervisor:write"],
    "voice_agent": [
        "calls:write",
        "patients:lookup",
        "patients:verify",
        "patients:write",
        "appointments:write",
        "journeys:write",
        "safety:evaluate",
        "escalations:create",
        "notifications:create",
    ],
}


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Mint a short-lived (<=30 min) development-only JWT for ANVAYA.",
    )
    parser.add_argument(
        "--role",
        choices=("supervisor", "voice_agent"),
        default="supervisor",
        help="Caller role claim (default: supervisor).",
    )
    parser.add_argument(
        "--subject",
        default=None,
        help="Subject (`sub`) claim (defaults: supervisor-dev or livekit-voice-worker).",
    )
    parser.add_argument(
        "--hospital-id",
        default=str(DEFAULT_SEEDED_HOSPITAL_ID),
        help="Tenant hospital UUID (required for supervisor role; pass 'none' for pre-tenant voice_agent resolve).",
    )
    parser.add_argument(
        "--branch-id",
        default=None,
        help="Optional branch UUID to bind in the token.",
    )
    parser.add_argument(
        "--ttl-seconds",
        type=int,
        default=1800,
        help="Token lifetime in seconds (1..1800, default: 1800 / 30 min).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit safe metadata JSON (without signing secret) alongside the token.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    settings = get_settings()

    if settings.app_env.strip().lower() != "development":
        print(
            f"Refusing to mint dev token: APP_ENV is '{settings.app_env}', expected 'development'.",
            file=sys.stderr,
        )
        return 1

    if args.ttl_seconds <= 0 or args.ttl_seconds > MAX_DEV_JWT_TTL_SECONDS:
        print(
            f"Refusing to mint token: ttl-seconds must be between 1 and {MAX_DEV_JWT_TTL_SECONDS}.",
            file=sys.stderr,
        )
        return 1

    hospital_uuid: UUID | None
    if args.hospital_id.strip().lower() == "none":
        if args.role == "supervisor":
            print("Supervisor tokens must include a tenant hospital_id.", file=sys.stderr)
            return 1
        hospital_uuid = None
    else:
        hospital_uuid = UUID(args.hospital_id)

    branch_uuid = UUID(args.branch_id) if args.branch_id else None
    subject = args.subject or (
        "supervisor-dev" if args.role == "supervisor" else "livekit-voice-worker"
    )
    scopes = DEFAULT_SCOPES_BY_ROLE[args.role]

    token = create_service_jwt(
        settings=settings,
        subject=subject,
        role=args.role,
        hospital_id=hospital_uuid,
        branch_id=branch_uuid,
        scopes=scopes,
        ttl_seconds=args.ttl_seconds,
    )

    if args.json:
        issuer = (
            settings.supervisor_jwt_issuer
            if args.role == "supervisor"
            else settings.voice_agent_jwt_issuer
        )
        print(
            json.dumps(
                {
                    "token": token,
                    "token_type": "Bearer",
                    "expires_in": args.ttl_seconds,
                    "claims": {
                        "iss": issuer,
                        "aud": settings.voice_agent_jwt_audience,
                        "sub": subject,
                        "role": args.role,
                        "hospital_id": str(hospital_uuid) if hospital_uuid else None,
                        "branch_id": str(branch_uuid) if branch_uuid else None,
                        "scopes": scopes,
                    },
                },
                indent=2,
            )
        )
    else:
        print(token)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

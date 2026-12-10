"""Repeatable interactive hackathon demonstration runner for ANVAYA.

Exercises REAL FastAPI + PostgreSQL + Supervisor Dashboard workflows without
mocking API responses or writing directly to PostgreSQL:
  - Demo 1: New Patient Registration, Discovery, Confirmation & Booking
  - Demo 2: Returning Patient Privacy, Failed OTP & Supervisor-Assisted Reschedule
  - Demo 3: Critical Emergency Safety Evaluation, Escalation & UI Resolution

Guardrails:
  - Requires APP_ENV=development.
  - Never prints raw JWTs, verification tokens, database credentials, or secrets.
  - Uses existing running FastAPI (port 8000) and Vite dashboard (port 5173).
  - Never runs destructive resets unless --reset-demo is explicitly passed and confirmed.
"""

from __future__ import annotations

import argparse
from datetime import date, datetime, time, timedelta, timezone
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
from typing import Any
from urllib.parse import urlparse
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

import httpx

_BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

from app.core.config import Settings, get_settings  # noqa: E402
from app.core.security import create_service_jwt  # noqa: E402
from app.seed import (  # noqa: E402
    BRANCH_BGR_ID,
    HOSPITAL_ID,
    PATIENT_RETURNING_ID,
)

DEFAULT_API_BASE = "http://127.0.0.1:8000/api/v1"
DEFAULT_DASHBOARD_URL = "http://127.0.0.1:5173/"
INDIA_TZ = ZoneInfo("Asia/Kolkata")
MIN_SLOT_LEAD_MINUTES = 60
DEMO_DIALED_NUMBER = "+918040001100"
RETURNING_PATIENT_PHONE = "+919876500001"
RETURNING_PATIENT_MRN = "MRN-2026-00412"
RETURNING_BOOKING_REF = "ANV-2026-SEED01"

VOICE_DEMO_SCOPES = [
    "calls:write",
    "patients:lookup",
    "patients:verify",
    "patients:write",
    "appointments:write",
    "journeys:write",
    "safety:evaluate",
    "escalations:create",
    "notifications:create",
]
SUPERVISOR_DEMO_SCOPES = [
    "supervisor:read",
    "supervisor:write",
    "appointments:write",
]

_SECRET_KEYS = {
    "verification_token",
    "access_token",
    "authorization",
    "x-verification-token",
    "jwt_secret_key",
    "candidate_ref",
}


class DemoBlockedError(RuntimeError):
    """Raised when a preflight check or sub-demo precondition fails safely."""


def redact_sensitive_data(obj: Any) -> Any:
    """Recursively redact tokens and sensitive internal refs before terminal display."""
    if isinstance(obj, dict):
        sanitized: dict[str, Any] = {}
        for k, v in obj.items():
            if k.lower() in _SECRET_KEYS and v is not None:
                sanitized[k] = "[REDACTED]"
            else:
                sanitized[k] = redact_sensitive_data(v)
        return sanitized
    if isinstance(obj, list):
        return [redact_sensitive_data(item) for item in obj]
    return obj


def pretty_json(data: Any) -> str:
    """Format JSON safely with secrets redacted."""
    return json.dumps(redact_sensitive_data(data), indent=2, ensure_ascii=False)


def format_api_error(response: httpx.Response) -> str:
    """Extract safe HTTP status and error payload without leaking headers or tokens."""
    try:
        body = response.json()
    except Exception:
        body = {"raw_text": response.text[:300]}
    return f"HTTP {response.status_code}: {pretty_json(body)}"


def extract_error_code(response: httpx.Response) -> str | None:
    """Return canonical backend error code if present."""
    try:
        body = response.json()
    except Exception:
        return None
    if isinstance(body, dict):
        err = body.get("error")
        if isinstance(err, dict):
            code = err.get("code")
            return str(code) if code is not None else None
        detail = body.get("detail")
        if isinstance(detail, dict):
            code = detail.get("code")
            return str(code) if code is not None else None
    return None


def new_idempotency_key(prefix: str) -> str:
    """Generate a unique >= 8 char Idempotency-Key for state-mutating requests."""
    return f"{prefix}-{uuid4().hex[:16]}"


def _banner(title: str) -> None:
    line = "=" * 76
    print(f"\n{line}\n{title}\n{line}", flush=True)


def _step(msg: str) -> None:
    print(f"  -> {msg}", flush=True)


def prompt_yes_no(prompt_text: str, *, auto_confirm: bool = False) -> bool:
    """Prompt presenter for explicit confirmation before committing mutations."""
    if auto_confirm:
        print(f"  [auto-confirm] {prompt_text} -> y", flush=True)
        return True
    try:
        answer = input(f"\n  [CONFIRM] {prompt_text} [y/N]: ").strip().lower()
    except EOFError:
        return False
    return answer in {"y", "yes"}


def prompt_enter(prompt_text: str, *, auto_confirm: bool = False) -> None:
    """Pause until presenter presses Enter (used for Supervisor UI interaction)."""
    if auto_confirm:
        print(f"  [auto-confirm] {prompt_text}", flush=True)
        return
    input(f"\n  [ACTION] {prompt_text} ")


def _mint_demo_tokens(settings: Settings) -> tuple[str, str]:
    """Mint short-lived in-memory development JWTs using app.core.security."""
    if settings.app_env.strip().lower() != "development":
        raise DemoBlockedError(
            f"Refusing to run demo: APP_ENV='{settings.app_env}' (must be 'development')."
        )
    voice_token = create_service_jwt(
        settings=settings,
        subject="anvaya-hackathon-demo-voice",
        role="voice_agent",
        issuer=settings.voice_agent_jwt_issuer,
        hospital_id=HOSPITAL_ID,
        branch_id=BRANCH_BGR_ID,
        scopes=VOICE_DEMO_SCOPES,
        ttl_seconds=600,
    )
    supervisor_token = create_service_jwt(
        settings=settings,
        subject="anvaya-hackathon-demo-supervisor",
        role="supervisor",
        issuer=settings.supervisor_jwt_issuer,
        hospital_id=HOSPITAL_ID,
        branch_id=BRANCH_BGR_ID,
        scopes=SUPERVISOR_DEMO_SCOPES,
        ttl_seconds=900,
    )
    return voice_token, supervisor_token


class HackathonDemoClient:
    """Reusable HTTP API client + active call cleanup tracker."""

    def __init__(
        self,
        *,
        api_base: str,
        dashboard_url: str,
        voice_token: str,
        supervisor_token: str,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.api_base = api_base.rstrip("/")
        self.dashboard_url = dashboard_url
        self._tokens = {
            "voice": voice_token,
            "supervisor": supervisor_token,
        }
        self._owns_client = http_client is None
        self.http = http_client or httpx.Client(timeout=15.0)
        self.active_call_ids: list[str] = []

    def close(self) -> None:
        if self._owns_client:
            self.http.close()

    def build_headers(
        self,
        *,
        role: str,
        include_branch: bool = True,
        verification_token: str | None = None,
        idempotency_key: str | None = None,
    ) -> dict[str, str]:
        headers = {
            "Authorization": f"Bearer {self._tokens[role]}",
            "X-Hospital-ID": str(HOSPITAL_ID),
        }
        if include_branch:
            headers["X-Branch-ID"] = str(BRANCH_BGR_ID)
        if verification_token:
            headers["X-Verification-Token"] = verification_token
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        return headers

    def request(
        self,
        method: str,
        path: str,
        *,
        role: str = "voice",
        json_body: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
        include_branch: bool = True,
        verification_token: str | None = None,
        idempotency_key: str | None = None,
        expected_statuses: tuple[int, ...] = (200,),
    ) -> httpx.Response:
        url = f"{self.api_base}{path}"
        headers = self.build_headers(
            role=role,
            include_branch=include_branch,
            verification_token=verification_token,
            idempotency_key=idempotency_key,
        )
        try:
            resp = self.http.request(
                method,
                url,
                headers=headers,
                json=json_body,
                params=params,
            )
        except httpx.HTTPError as exc:
            raise DemoBlockedError(
                f"HTTP error calling {method} {path}: {exc}"
            ) from exc

        if resp.status_code not in expected_statuses:
            raise DemoBlockedError(
                f"Unexpected response on {method} {path} -> {format_api_error(resp)}"
            )
        return resp

    def start_call(
        self,
        *,
        caller_number: str,
        scenario_tag: str,
        language: str = "en",
    ) -> dict[str, Any]:
        resp = self.request(
            "POST",
            "/calls",
            role="voice",
            idempotency_key=new_idempotency_key(f"call-{scenario_tag}"),
            json_body={
                "external_call_sid": f"demo-{scenario_tag}-{uuid4().hex[:10]}",
                "channel": "WEBRTC",
                "caller_number": caller_number,
                "dialed_number": DEMO_DIALED_NUMBER,
                "language": language,
            },
            expected_statuses=(201,),
        )
        data = resp.json()
        self.active_call_ids.append(str(data["call_id"]))
        return data

    def end_call(
        self,
        call_id: str,
        *,
        end_reason: str = "COMPLETED",
        summary_note: str | None = None,
    ) -> dict[str, Any]:
        resp = self.request(
            "POST",
            f"/calls/{call_id}/end",
            role="voice",
            json_body={
                "end_reason": end_reason,
                "duration_seconds": 60,
                "summary_note": summary_note,
            },
            expected_statuses=(200,),
        )
        if call_id in self.active_call_ids:
            self.active_call_ids.remove(call_id)
        return resp.json()

    def cleanup_active_calls(self) -> None:
        """Terminate any still-active demo calls cleanly without masking errors."""
        for call_id in list(self.active_call_ids):
            try:
                self.end_call(
                    call_id,
                    end_reason="CALL_DROPPED",
                    summary_note="Automatic cleanup on demo exit",
                )
                print(f"  [cleanup] Ended leftover active call {call_id}", flush=True)
            except Exception as exc:
                print(
                    f"  [cleanup-warn] Could not close call {call_id}: {exc}",
                    flush=True,
                )

    def check_dashboard_overview(self, label: str) -> dict[str, Any]:
        """Query /dashboard/overview using supervisor token and verify schema."""
        resp = self.request(
            "GET",
            "/dashboard/overview",
            role="supervisor",
            expected_statuses=(200,),
        )
        overview = resp.json()
        required = {
            "hospital_id",
            "active_calls_count",
            "open_escalations_count",
            "critical_escalations_count",
            "journeys_by_state",
            "appointments_booked_today",
        }
        missing = required.difference(overview.keys())
        if missing:
            raise DemoBlockedError(
                f"Dashboard overview missing expected fields: {sorted(missing)}"
            )
        print(
            f"\n  [Dashboard Overview — {label}] ({self.dashboard_url})\n"
            f"    active_calls={overview['active_calls_count']} | "
            f"open_escalations={overview['open_escalations_count']} | "
            f"critical_escalations={overview['critical_escalations_count']} | "
            f"appointments_booked_today={overview['appointments_booked_today']}",
            flush=True,
        )
        return overview


def _is_port_listening(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(1.0)
        return sock.connect_ex((host, port)) == 0


def run_preflight(client: HackathonDemoClient) -> None:
    """Verify FastAPI backend, Dashboard Vite port, and supervisor overview connectivity."""
    _banner("PREFLIGHT — BACKEND, DASHBOARD & AUTHENTICATION CHECKS")

    parsed_api = urlparse(client.api_base)
    api_host = parsed_api.hostname or "127.0.0.1"
    api_port = parsed_api.port or 8000

    try:
        health = client.http.get(f"{client.api_base}/health")
    except httpx.HTTPError as exc:
        port_busy = _is_port_listening(api_host, api_port)
        note = (
            f"Port {api_port} is open but HTTP /health failed. Inspect existing process via: "
            f"`Get-NetTCPConnection -LocalPort {api_port}` (do not spawn duplicate servers)."
            if port_busy
            else f"Backend port {api_port} is not reachable. Start FastAPI per docs/single-laptop-runbook.md."
        )
        raise DemoBlockedError(f"Backend health check failed: {exc}. {note}") from exc

    if health.status_code != 200:
        raise DemoBlockedError(
            f"Backend /health returned unhealthy status -> {format_api_error(health)}"
        )
    _step(f"Backend /health OK: {pretty_json(health.json())}")

    parsed_dash = urlparse(client.dashboard_url)
    dash_host = parsed_dash.hostname or "127.0.0.1"
    dash_port = parsed_dash.port or 5173
    try:
        dash_resp = client.http.get(client.dashboard_url)
    except httpx.HTTPError as exc:
        port_busy = _is_port_listening(dash_host, dash_port)
        note = (
            f"Port {dash_port} is occupied; inspect with `Get-NetTCPConnection -LocalPort {dash_port}` "
            "instead of spawning another Vite instance on 5174."
            if port_busy
            else f"Dashboard port {dash_port} is not listening. Start Vite on port 5173 per docs/single-laptop-runbook.md."
        )
        raise DemoBlockedError(f"Dashboard reachability check failed: {exc}. {note}") from exc

    if dash_resp.status_code != 200:
        raise DemoBlockedError(
            f"Dashboard {client.dashboard_url} returned HTTP {dash_resp.status_code}."
        )
    _step(
        f"Supervisor Dashboard reachable at {client.dashboard_url} "
        f"(HTTP {dash_resp.status_code}; verify header badge reads 'LIVE · connected')."
    )
    _step(
        "Minted short-lived in-memory development JWTs for voice_agent and supervisor (redacted)."
    )
    client.check_dashboard_overview("Initial Baseline")


def india_now() -> datetime:
    """Return current timezone-aware timestamp in Asia/Kolkata (never naive or UTC-date biased)."""
    return datetime.now(INDIA_TZ)


def format_ist(dt: datetime) -> str:
    """Format a timezone-aware datetime clearly in Asia/Kolkata."""
    aware = dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)
    return aware.astimezone(INDIA_TZ).strftime("%Y-%m-%d %H:%M %Z (%z)")


def parse_slot_ist_datetime(slot: dict[str, Any]) -> datetime:
    """Parse returned slot date/time and validate against Asia/Kolkata timezone."""
    raw_date = slot.get("local_date")
    raw_time = slot.get("local_start_time")
    raw_start = slot.get("start_time")

    local_dt: datetime | None = None
    if raw_date and raw_time:
        parsed_date = date.fromisoformat(str(raw_date))
        parsed_time = time.fromisoformat(str(raw_time))
        local_dt = datetime.combine(parsed_date, parsed_time, tzinfo=INDIA_TZ)

    start_ist: datetime | None = None
    if raw_start:
        iso_str = str(raw_start).replace("Z", "+00:00")
        parsed_start = datetime.fromisoformat(iso_str)
        if parsed_start.tzinfo is None:
            parsed_start = parsed_start.replace(tzinfo=timezone.utc)
        start_ist = parsed_start.astimezone(INDIA_TZ)

    if local_dt is not None and start_ist is not None:
        if abs((start_ist - local_dt).total_seconds()) > 60:
            raise ValueError(
                f"Inconsistent slot timestamp: start_time={start_ist.isoformat()} "
                f"vs local={local_dt.isoformat()}"
            )
        return local_dt
    if start_ist is not None:
        return start_ist
    if local_dt is not None:
        return local_dt
    raise ValueError("Slot lacks parseable date/time fields.")


def select_future_slot(
    slots: list[dict[str, Any]],
    *,
    now_ist: datetime,
    exclude_slot_id: str | None = None,
    required_consultation_type: str | None = None,
    min_lead_minutes: int = MIN_SLOT_LEAD_MINUTES,
) -> tuple[dict[str, Any] | None, datetime | None, list[str]]:
    """Select an available slot strictly in the future in Asia/Kolkata.

    Rejects all unavailable or past slots (<= now_ist) without ever fabricating data.
    Prefers slots at least `min_lead_minutes` ahead and on a future India calendar day.
    """
    candidates: list[tuple[tuple[int, int, datetime], datetime, dict[str, Any]]] = []
    rejected: list[str] = []
    min_lead_dt = now_ist + timedelta(minutes=min_lead_minutes)

    for slot in slots:
        slot_id = str(slot.get("slot_id", "unknown"))
        if exclude_slot_id and slot_id == str(exclude_slot_id):
            rejected.append(f"{slot_id}: matches current slot")
            continue
        if required_consultation_type and slot.get("consultation_type") != required_consultation_type:
            rejected.append(
                f"{slot_id}: consultation_type '{slot.get('consultation_type')}' != '{required_consultation_type}'"
            )
            continue
        if not slot.get("available"):
            rejected.append(f"{slot_id}: unavailable")
            continue

        try:
            slot_ist = parse_slot_ist_datetime(slot)
        except Exception as exc:
            rejected.append(f"{slot_id}: unparseable date/time ({exc})")
            continue

        if slot_ist <= now_ist:
            rejected.append(
                f"{slot_id} ({slot.get('local_date')} {slot.get('local_start_time')} IST): "
                f"not in the future relative to {format_ist(now_ist)}"
            )
            continue

        lead_rank = 0 if slot_ist >= min_lead_dt else 1
        next_day_rank = 0 if slot_ist.date() > now_ist.date() else 1
        candidates.append(((lead_rank, next_day_rank, slot_ist), slot_ist, slot))

    if not candidates:
        return None, None, rejected

    candidates.sort(key=lambda item: item[0])
    _, chosen_ist, chosen_slot = candidates[0]
    return chosen_slot, chosen_ist, rejected


def _demo_date_window(now_ist: datetime | None = None) -> tuple[str, str]:
    """Return [today, today + 14 days] in Asia/Kolkata (never queries past dates)."""
    ref_now = now_ist or india_now()
    start_date = ref_now.date()
    return start_date.isoformat(), (start_date + timedelta(days=14)).isoformat()


def _reverify_slot_still_valid(
    client: HackathonDemoClient,
    *,
    role: str,
    params: dict[str, Any],
    selected_slot_id: str,
    now_ist: datetime,
    required_consultation_type: str | None = None,
) -> tuple[dict[str, Any], datetime]:
    """Re-query availability immediately before booking/rescheduling and confirm slot is still future & open."""
    avail = client.request(
        "GET",
        "/appointments/availability",
        role=role,
        params=params,
    ).json()
    matching = [
        s for s in avail.get("slots", []) if str(s.get("slot_id")) == str(selected_slot_id)
    ]
    slot, slot_ist, rejected = select_future_slot(
        matching,
        now_ist=now_ist,
        required_consultation_type=required_consultation_type,
    )
    if slot is None or slot_ist is None:
        reason = "; ".join(rejected) if rejected else "slot disappeared from availability"
        raise DemoBlockedError(
            f"Selected slot {selected_slot_id} is no longer available or valid in Asia/Kolkata ({reason})."
        )
    return slot, slot_ist


def run_demo_1(client: HackathonDemoClient, *, auto_confirm: bool) -> dict[str, Any]:
    """Demo 1 — New Patient Registration, Discovery & Future Appointment Booking."""
    _banner("DEMO 1 — NEW PATIENT REGISTRATION & APPOINTMENT BOOKING")

    synthetic_phone = f"+9199{secrets.randbelow(90000000) + 10000000}"
    _step(f"1. Starting new call session (synthetic caller={synthetic_phone})...")
    call_data = client.start_call(caller_number=synthetic_phone, scenario_tag="d1")
    call_id = str(call_data["call_id"])
    _step(f"   Active call_id={call_id} journey_id={call_data['journey_id']} status={call_data['status']}")

    try:
        _step("2. Querying departments: GET /departments?query=Cardiology")
        dept_resp = client.request(
            "GET", "/departments", role="voice", params={"query": "Cardiology"}
        ).json()
        departments = dept_resp.get("departments", [])
        if not departments:
            raise DemoBlockedError("No Cardiology department found in backend response.")
        dept = departments[0]
        dept_id = str(dept["department_id"])
        _step(f"   Department: {dept['name']} ({dept_id})")

        _step(f"3. Querying doctors: GET /doctors?department_id={dept_id}")
        doc_resp = client.request(
            "GET", "/doctors", role="voice", params={"department_id": dept_id}
        ).json()
        doctors = doc_resp.get("doctors", [])
        if not doctors:
            raise DemoBlockedError("No Cardiology doctors returned by backend.")
        _step(f"   Doctor(s) available: {', '.join(d['full_name'] for d in doctors)}")

        _step("4. Registering new synthetic patient (consent_recorded=true): POST /patients")
        reg_payload = {
            "call_id": call_id,
            "full_name": "Aarav Kulkarni (Synthetic Demo)",
            "date_of_birth": "1992-05-14",
            "gender": "MALE",
            "phone_number": synthetic_phone,
            "email": f"aarav.demo.{uuid4().hex[:6]}@example.org",
            "preferred_language": "en",
            "consent_recorded": True,
            "is_provisional": False,
        }
        reg_data = client.request(
            "POST",
            "/patients",
            role="voice",
            idempotency_key=new_idempotency_key("reg-d1"),
            json_body=reg_payload,
            expected_statuses=(201,),
        ).json()
        patient_id = str(reg_data["patient"]["patient_id"])
        journey_id = str(reg_data["journey_id"])
        verification_token = str(reg_data["verification_token"])
        print(f"\n  [API Response POST /patients]\n{pretty_json(reg_data)}", flush=True)

        now_ist = india_now()
        date_from, date_to = _demo_date_window(now_ist)
        avail_params = {
            "department_id": dept_id,
            "date_from": date_from,
            "date_to": date_to,
        }
        _step(
            f"5. Checking future cardiology availability in Asia/Kolkata ({date_from} .. {date_to}): "
            "GET /appointments/availability"
        )
        avail = client.request(
            "GET",
            "/appointments/availability",
            role="voice",
            params=avail_params,
        ).json()
        slot, slot_ist, rejected = select_future_slot(
            avail.get("slots", []),
            now_ist=now_ist,
        )
        if slot is None or slot_ist is None:
            detail_msg = "; ".join(rejected) if rejected else "backend returned 0 slots"
            raise DemoBlockedError(
                f"No valid future Cardiology slot found after {format_ist(now_ist)} "
                f"(rejected: {detail_msg}). Run with --reset-demo after confirming to "
                "regenerate tomorrow's Asia/Kolkata demo slots."
            )

        _step(
            "6. Proposed Future Booking Summary:\n"
            f"     Current India Time: {format_ist(now_ist)}\n"
            f"     Proposed Slot Time: {format_ist(slot_ist)}\n"
            f"     Doctor:             {slot['doctor_name']}\n"
            f"     Department:         {dept['name']}\n"
            f"     Date / Time:        {slot['local_date']} at {slot['local_start_time']}\n"
            f"     Consultation Type:  {slot['consultation_type']}\n"
            f"     Slot ID:            {slot['slot_id']}"
        )

        if not prompt_yes_no(
            f"Confirm booking {dept['name']} ({slot['consultation_type']}) on "
            f"{slot['local_date']} {slot['local_start_time']} IST with {slot['doctor_name']}?",
            auto_confirm=auto_confirm,
        ):
            client.end_call(
                call_id,
                end_reason="CALLER_HANGUP",
                summary_note="Presenter declined booking",
            )
            return {"status": "CANCELLED_BY_PRESENTER"}

        # Re-query availability immediately before booking to avoid stale selection
        fresh_now_ist = india_now()
        slot, slot_ist = _reverify_slot_still_valid(
            client,
            role="voice",
            params=avail_params,
            selected_slot_id=str(slot["slot_id"]),
            now_ist=fresh_now_ist,
            required_consultation_type=str(slot["consultation_type"]),
        )

        _step("7. Committing appointment with explicit_confirmation=true: POST /appointments")
        appt_resp = client.request(
            "POST",
            "/appointments",
            role="voice",
            verification_token=verification_token,
            idempotency_key=new_idempotency_key("book-d1"),
            json_body={
                "call_id": call_id,
                "journey_id": journey_id,
                "patient_id": patient_id,
                "slot_id": slot["slot_id"],
                "consultation_type": slot["consultation_type"],
                "visit_reason": "New patient cardiology consultation (hackathon demo)",
                "explicit_confirmation": True,
            },
            expected_statuses=(201,),
        ).json()
        if appt_resp.get("status") != "CONFIRMED":
            raise DemoBlockedError(f"Expected status CONFIRMED, got {appt_resp.get('status')}")
        print(f"\n  [API Response POST /appointments]\n{pretty_json(appt_resp)}", flush=True)
        _step(f"8. Booking confirmed -> booking_reference={appt_resp['booking_reference']}")

        _step(f"9. Ending call session: POST /calls/{call_id}/end")
        ended = client.end_call(
            call_id,
            end_reason="COMPLETED",
            summary_note=f"Demo 1 booked {appt_resp['booking_reference']}",
        )
        _step(f"   Call ended (status={ended['status']})")

        _step("10. Verifying call-bound X-Verification-Token revocation after call end...")
        stale_probe = client.request(
            "GET",
            f"/patients/{patient_id}",
            role="voice",
            verification_token=verification_token,
            expected_statuses=(403,),
        )
        err_code = extract_error_code(stale_probe)
        if err_code != "PATIENT_NOT_VERIFIED":
            raise DemoBlockedError(
                f"Expected PATIENT_NOT_VERIFIED after call end, got {format_api_error(stale_probe)}"
            )
        _step(
            f"   Verified token revocation: HTTP {stale_probe.status_code} ({err_code})"
        )

        return {
            "call_id": call_id,
            "patient_id": patient_id,
            "booking_reference": appt_resp["booking_reference"],
            "appointment_id": appt_resp["appointment_id"],
            "appointment_date": slot["local_date"],
            "appointment_time": slot["local_start_time"],
            "appointment_ist": format_ist(slot_ist),
            "india_now": format_ist(fresh_now_ist),
            "status": appt_resp["status"],
            "post_end_token_status": stale_probe.status_code,
        }
    finally:
        if call_id in client.active_call_ids:
            client.end_call(
                call_id,
                end_reason="CALL_DROPPED",
                summary_note="Demo 1 call cleanup on exit",
            )
        client.check_dashboard_overview("After Demo 1")


def run_demo_2(client: HackathonDemoClient, *, auto_confirm: bool) -> dict[str, Any]:
    """Demo 2 — Returning Patient Privacy, Failed OTP & Staff-Assisted Reschedule."""
    _banner("DEMO 2 — RETURNING PATIENT PRIVACY & STAFF-ASSISTED RESCHEDULING")

    _step(f"1. Starting call session for returning caller {RETURNING_PATIENT_PHONE}...")
    call_data = client.start_call(caller_number=RETURNING_PATIENT_PHONE, scenario_tag="d2")
    call_id = str(call_data["call_id"])
    journey_id = str(call_data["journey_id"])
    _step(f"   Active call_id={call_id} journey_id={journey_id}")

    try:
        _step("2. Running zero-PHI lookup: POST /patients/lookup")
        lookup = client.request(
            "POST",
            "/patients/lookup",
            role="voice",
            json_body={
                "call_id": call_id,
                "phone_number": RETURNING_PATIENT_PHONE,
            },
        ).json()
        print(
            "\n  [Zero-PHI Lookup Display]\n"
            f"    match_found:         {lookup.get('match_found')}\n"
            f"    masked_contact_hint: {lookup.get('masked_contact_hint')}\n"
            "    (PHI suppressed: caller ID alone NEVER authenticates the patient.)",
            flush=True,
        )
        if not lookup.get("match_found") or not lookup.get("candidate_ref"):
            raise DemoBlockedError(
                f"Seeded returning patient {RETURNING_PATIENT_MRN} was not found."
            )

        _step("3. Starting SMS_OTP challenge: POST /patients/verification/start")
        verif_start = client.request(
            "POST",
            "/patients/verification/start",
            role="voice",
            idempotency_key=new_idempotency_key("vstart-d2"),
            json_body={
                "call_id": call_id,
                "candidate_ref": lookup["candidate_ref"],
                "method": "SMS_OTP",
            },
        ).json()
        _step(
            f"   Verification challenge created (status={verif_start['status']}, "
            f"masked_destination={verif_start.get('masked_destination')})"
        )
        _step(
            "   NOTE: External SMS gateway is NOT configured (NOTIFICATION_PROVIDER_MODE=mock). "
            "No live SMS OTP was delivered to a phone."
        )

        _step("4. Submitting invalid alphanumeric code 'WRONG1': POST /patients/verification/verify")
        bad_otp_resp = client.request(
            "POST",
            "/patients/verification/verify",
            role="voice",
            json_body={
                "call_id": call_id,
                "verification_id": verif_start["verification_id"],
                "otp_code": "WRONG1",
            },
            expected_statuses=(403,),
        )
        bad_code = extract_error_code(bad_otp_resp)
        if bad_code != "INVALID_OTP":
            raise DemoBlockedError(
                f"Expected INVALID_OTP on wrong code, got {format_api_error(bad_otp_resp)}"
            )
        _step(
            f"   Verified fail-closed OTP enforcement: HTTP {bad_otp_resp.status_code} ({bad_code}). "
            "Caller remains unverified; PHI access stays blocked."
        )

        print(
            "\n  --- STAFF-ASSISTED FALLBACK (SUPERVISOR-ASSISTED RESCHEDULING) ---\n"
            "  Caller failed OTP verification. Escalating workflow to an authorized hospital\n"
            "  supervisor token (appointments:write). Patient did NOT pass OTP verification.",
            flush=True,
        )

        _step(
            f"5. Listing patient appointments as supervisor: GET /appointments?patient_id={PATIENT_RETURNING_ID}"
        )
        appts_resp = client.request(
            "GET",
            "/appointments",
            role="supervisor",
            include_branch=False,
            params={"patient_id": str(PATIENT_RETURNING_ID)},
        ).json()
        target_appt = next(
            (
                a
                for a in appts_resp.get("appointments", [])
                if a.get("booking_reference") == RETURNING_BOOKING_REF
            ),
            None,
        )
        if target_appt is None:
            _step(
                f"STOPPING DEMO 2 SAFELY: Seeded appointment {RETURNING_BOOKING_REF} was not found. "
                "Run with --reset-demo to restore the baseline appointment."
            )
            return {"status": "SKIPPED_APPOINTMENT_UNAVAILABLE"}

        if target_appt.get("status") not in {"CONFIRMED", "RESCHEDULED", "CHECKED_IN"}:
            _step(
                f"STOPPING DEMO 2 SAFELY: Appointment {RETURNING_BOOKING_REF} has non-active "
                f"status '{target_appt.get('status')}'. Run with --reset-demo to restore baseline."
            )
            return {"status": "SKIPPED_NON_ACTIVE_APPOINTMENT"}

        depts = client.request(
            "GET",
            "/departments",
            role="supervisor",
            params={"query": target_appt["department_name"]},
        ).json().get("departments", [])
        dept_id = str(depts[0]["department_id"]) if depts else None

        now_ist = india_now()
        date_from, date_to = _demo_date_window(now_ist)
        _step(
            f"6. Checking real future availability in Asia/Kolkata ({date_from} .. {date_to}) "
            f"for {target_appt['doctor_name']} ({target_appt['consultation_type']})..."
        )
        avail_params: dict[str, Any] = {
            "doctor_id": target_appt["doctor_id"],
            "consultation_type": target_appt["consultation_type"],
            "date_from": date_from,
            "date_to": date_to,
        }
        if dept_id:
            avail_params["department_id"] = dept_id
        avail = client.request(
            "GET",
            "/appointments/availability",
            role="supervisor",
            params=avail_params,
        ).json()
        new_slot, new_slot_ist, rejected = select_future_slot(
            avail.get("slots", []),
            now_ist=now_ist,
            exclude_slot_id=str(target_appt["slot_id"]),
            required_consultation_type=str(target_appt["consultation_type"]),
        )
        if new_slot is None or new_slot_ist is None:
            detail_msg = "; ".join(rejected) if rejected else "backend returned 0 slots"
            _step(
                "STOPPING DEMO 2 SAFELY: No alternative valid future slot in Asia/Kolkata "
                f"after {format_ist(now_ist)} ({detail_msg}). "
                "Run with --reset-demo to restore two future Cardiology slots."
            )
            return {
                "status": "SKIPPED_NO_ALTERNATIVE_FUTURE_SLOT",
                "booking_reference": RETURNING_BOOKING_REF,
                "india_now": format_ist(now_ist),
            }

        current_start_ist = format_ist(
            datetime.fromisoformat(str(target_appt["start_time"]).replace("Z", "+00:00"))
        )
        _step(
            "7. Proposed Supervisor-Assisted Reschedule:\n"
            f"     Current India Time: {format_ist(now_ist)}\n"
            f"     Booking Ref:        {RETURNING_BOOKING_REF} (status={target_appt['status']})\n"
            f"     Current Slot ID:    {target_appt['slot_id']} ({current_start_ist})\n"
            f"     New Doctor:         {new_slot['doctor_name']}\n"
            f"     New Date / Time:    {new_slot['local_date']} at {new_slot['local_start_time']} IST\n"
            f"     New Slot Time:      {format_ist(new_slot_ist)}\n"
            f"     Consultation Type:  {new_slot['consultation_type']}"
        )

        if not prompt_yes_no(
            f"Authorize supervisor-assisted reschedule of {RETURNING_BOOKING_REF} to "
            f"{new_slot['local_date']} {new_slot['local_start_time']} IST?",
            auto_confirm=auto_confirm,
        ):
            return {"status": "CANCELLED_BY_PRESENTER"}

        # Re-query availability immediately before rescheduling
        fresh_now_ist = india_now()
        new_slot, new_slot_ist = _reverify_slot_still_valid(
            client,
            role="supervisor",
            params=avail_params,
            selected_slot_id=str(new_slot["slot_id"]),
            now_ist=fresh_now_ist,
            required_consultation_type=str(target_appt["consultation_type"]),
        )

        _step(
            f"8. Executing supervisor-assisted reschedule: POST /appointments/{target_appt['appointment_id']}/reschedule"
        )
        resched = client.request(
            "POST",
            f"/appointments/{target_appt['appointment_id']}/reschedule",
            role="supervisor",
            idempotency_key=new_idempotency_key("resched-d2"),
            json_body={
                "call_id": call_id,
                "journey_id": journey_id,
                "new_slot_id": new_slot["slot_id"],
                "reason": "Supervisor-assisted rescheduling after failed caller OTP verification",
                "explicit_confirmation": True,
            },
            expected_statuses=(200,),
        ).json()
        if resched.get("status") != "RESCHEDULED":
            raise DemoBlockedError(
                f"Expected status RESCHEDULED, got {resched.get('status')}"
            )
        print(f"\n  [API Response POST /appointments/.../reschedule]\n{pretty_json(resched)}", flush=True)
        _step(
            f"9. Staff-assisted reschedule succeeded: {resched['booking_reference']} -> "
            f"{new_slot['local_date']} {new_slot['local_start_time']} IST (status={resched['status']})"
        )

        return {
            "call_id": call_id,
            "lookup_match_found": lookup["match_found"],
            "lookup_masked_contact_hint": lookup["masked_contact_hint"],
            "failed_otp_status": bad_otp_resp.status_code,
            "failed_otp_code": bad_code,
            "booking_reference": resched["booking_reference"],
            "new_date": new_slot["local_date"],
            "new_time": new_slot["local_start_time"],
            "new_appointment_ist": format_ist(new_slot_ist),
            "india_now": format_ist(fresh_now_ist),
            "status": resched["status"],
            "label": "supervisor-assisted rescheduling after failed patient verification",
        }
    finally:
        if call_id in client.active_call_ids:
            client.end_call(
                call_id,
                end_reason="COMPLETED",
                summary_note="Demo 2 privacy & supervisor-assisted reschedule completed",
            )
            _step(f"10. Call ended: {call_id}")
        client.check_dashboard_overview("After Demo 2")


def run_demo_3(client: HackathonDemoClient, *, auto_confirm: bool) -> dict[str, Any]:
    """Demo 3 — Critical Red-Flag Evaluation, Escalation & Supervisor Dashboard Resolution."""
    _banner("DEMO 3 — CRITICAL EMERGENCY ESCALATION & LIVE DASHBOARD RESOLUTION")

    red_flag_text = "I have severe chest pain and shortness of breath."
    _step("1. Starting emergency demo call session: POST /calls")
    call_data = client.start_call(caller_number="+919988776655", scenario_tag="d3")
    call_id = str(call_data["call_id"])
    journey_id = str(call_data["journey_id"])
    _step(f"   Active call_id={call_id} journey_id={journey_id}")

    try:
        _step(f"2. Evaluating utterance with deterministic safety engine: POST /safety/evaluate")
        safety_resp = client.request(
            "POST",
            "/safety/evaluate",
            role="voice",
            json_body={
                "call_id": call_id,
                "journey_id": journey_id,
                "utterance_text": red_flag_text,
                "language": "en",
            },
        ).json()
        print(f"\n  [API Response POST /safety/evaluate]\n{pretty_json(safety_resp)}", flush=True)

        if safety_resp.get("risk_level") != "CRITICAL":
            raise DemoBlockedError(f"Expected risk_level CRITICAL, got {safety_resp.get('risk_level')}")
        if safety_resp.get("requires_escalation") is not True:
            raise DemoBlockedError("Expected requires_escalation=true")
        if safety_resp.get("recommended_action") != "IMMEDIATE_ESCALATION":
            raise DemoBlockedError(
                f"Expected recommended_action IMMEDIATE_ESCALATION, got {safety_resp.get('recommended_action')}"
            )

        _step("3. Creating structured escalation record (SSE broadcast): POST /escalations")
        esc_resp = client.request(
            "POST",
            "/escalations",
            role="voice",
            idempotency_key=new_idempotency_key("esc-d3"),
            json_body={
                "call_id": call_id,
                "journey_id": journey_id,
                "is_patient_verified": False,
                "reason_code": "CLINICAL_RED_FLAG",
                "severity": "CRITICAL",
                "safety_evaluation_id": safety_resp["evaluation_id"],
                "summary": (
                    "Caller reported severe chest pain and shortness of breath "
                    "(synthetic emergency escalation demo)."
                ),
                "transcript_excerpt": red_flag_text,
                "recommended_next_action": (
                    "Immediate ER / triage nurse callback and emergency ambulance advisory."
                ),
                "language": "en",
            },
            expected_statuses=(201,),
        ).json()
        if esc_resp.get("status") != "OPEN":
            raise DemoBlockedError(f"Expected escalation status OPEN, got {esc_resp.get('status')}")
        escalation_id = str(esc_resp["escalation_id"])
        print(f"\n  [API Response POST /escalations]\n{pretty_json(esc_resp)}", flush=True)

        print(
            "\n  +----------------------------------------------------------------------+\n"
            f"  | LIVE PRESENTER ACTION REQUIRED IN SUPERVISOR DASHBOARD               |\n"
            f"  | URL: {client.dashboard_url:<64}|\n"
            f"  | Escalation ID: {escalation_id:<54}|\n"
            "  | Steps:                                                               |\n"
            "  |   1. Open 'Escalation Centre' tab in the live dashboard.             |\n"
            "  |   2. Click 'Acknowledge & Assign to Me' on the new CRITICAL item.    |\n"
            "  |   3. Click 'Resolve Escalation'.                                     |\n"
            "  |   4. Open 'Audit History' tab to confirm recorded actions.           |\n"
            "  +----------------------------------------------------------------------+",
            flush=True,
        )
        prompt_enter(
            f"Press Enter after you have claimed and resolved escalation {escalation_id} in the UI...",
            auto_confirm=auto_confirm,
        )

        _step(f"4. Querying real escalation status: GET /escalations/{escalation_id}")
        latest_esc = client.request(
            "GET",
            f"/escalations/{escalation_id}",
            role="supervisor",
        ).json()
        print(f"\n  [API Response GET /escalations/{escalation_id}]\n{pretty_json(latest_esc)}", flush=True)
        if latest_esc.get("status") != "RESOLVED":
            raise DemoBlockedError(
                f"Escalation {escalation_id} status is '{latest_esc.get('status')}', expected 'RESOLVED'. "
                "Complete resolution in the Supervisor Dashboard UI."
            )
        _step(f"   Confirmed UI resolution -> escalation {escalation_id} status=RESOLVED")

        return {
            "call_id": call_id,
            "safety_evaluation_id": safety_resp["evaluation_id"],
            "escalation_id": escalation_id,
            "severity": latest_esc["severity"],
            "status": latest_esc["status"],
        }
    finally:
        if call_id in client.active_call_ids:
            client.end_call(
                call_id,
                end_reason="TRANSFERRED_TO_HUMAN",
                summary_note="Demo 3 critical emergency escalation",
            )
            _step(f"5. Call ended: {call_id}")
        client.check_dashboard_overview("After Demo 3")


def handle_reset_demo(settings: Settings, *, auto_confirm: bool) -> int:
    """Delegate --reset-demo safely to documented `python -m app.seed --reset-demo`."""
    _banner("OPTIONAL DEMO FIXTURE RESET (--reset-demo)")
    if settings.app_env.strip().lower() != "development":
        print(
            f"ERROR: Refusing reset because APP_ENV='{settings.app_env}' (must be 'development').",
            file=sys.stderr,
        )
        return 1

    parsed_db = urlparse(settings.database_url)
    db_host = (parsed_db.hostname or "").lower()
    db_name = parsed_db.path.lstrip("/").lower()
    if db_host not in {"127.0.0.1", "localhost", "postgres"} or db_name != "anvaya":
        print(
            "ERROR: Refusing reset because DATABASE_URL does not target the documented local "
            "synthetic 'anvaya' database.",
            file=sys.stderr,
        )
        return 1

    print(
        "  Running `python -m app.seed --reset-demo` will:\n"
        "    - Restore the seeded demonstration appointment slots\n"
        "    - Restore Demo 2's returning-patient ANV-2026-SEED01 baseline\n"
        "    - Cancel synthetic appointments currently occupying those seeded demo slots",
        flush=True,
    )
    if not prompt_yes_no("Proceed with documented demo fixture reset?", auto_confirm=auto_confirm):
        print("  Reset cancelled by user.", flush=True)
        return 0

    proc = subprocess.run(
        [sys.executable, "-m", "app.seed", "--reset-demo"],
        cwd=str(_BACKEND_ROOT),
        check=False,
    )
    return int(proc.returncode)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="ANVAYA repeatable interactive hackathon demo harness (FastAPI + PostgreSQL + Dashboard).",
    )
    parser.add_argument(
        "--api-base",
        default=os.getenv("ANVAYA_DEMO_API_BASE", DEFAULT_API_BASE),
        help=f"Backend API v1 base URL (default: {DEFAULT_API_BASE}).",
    )
    parser.add_argument(
        "--dashboard-url",
        default=os.getenv("ANVAYA_DEMO_DASHBOARD_URL", DEFAULT_DASHBOARD_URL),
        help=f"Supervisor Dashboard URL (default: {DEFAULT_DASHBOARD_URL}).",
    )
    parser.add_argument(
        "--preflight-only",
        action="store_true",
        help="Validate APP_ENV, in-memory JWT minting, /health, dashboard port, and /dashboard/overview, then exit.",
    )
    parser.add_argument(
        "--reset-demo",
        action="store_true",
        help="Optionally restore seeded synthetic demo slots and ANV-2026-SEED01 after explicit confirmation.",
    )
    parser.add_argument(
        "--auto-confirm",
        action="store_true",
        help="Skip interactive prompts (requires escalation resolution before timeout unless resolving in UI).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    settings = get_settings()

    if args.reset_demo:
        rc = handle_reset_demo(settings, auto_confirm=args.auto_confirm)
        if rc != 0:
            return rc

    try:
        voice_token, supervisor_token = _mint_demo_tokens(settings)
    except DemoBlockedError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    client = HackathonDemoClient(
        api_base=args.api_base,
        dashboard_url=args.dashboard_url,
        voice_token=voice_token,
        supervisor_token=supervisor_token,
    )

    try:
        run_preflight(client)
        if args.preflight_only:
            print("\nPreflight completed successfully.", flush=True)
            return 0

        d1 = run_demo_1(client, auto_confirm=args.auto_confirm)
        d2 = run_demo_2(client, auto_confirm=args.auto_confirm)
        d3 = run_demo_3(client, auto_confirm=args.auto_confirm)

        _banner("HACKATHON DEMO SUMMARY")
        print(
            pretty_json(
                {
                    "demo_1": d1,
                    "demo_2": d2,
                    "demo_3": d3,
                    "dashboard_url": args.dashboard_url,
                    "provider_notes": (
                        "Real PostgreSQL + FastAPI REST/SSE + Supervisor Dashboard; "
                        "external LiveKit/Gemini/Deepgram/Cartesia and live SMS delivery remain mocked/unconfigured."
                    ),
                }
            ),
            flush=True,
        )
        return 0
    except DemoBlockedError as exc:
        print(f"\nDEMO BLOCKED: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nInterrupted by presenter; cleaning up active calls...", file=sys.stderr)
        return 130
    finally:
        client.cleanup_active_calls()
        client.close()


if __name__ == "__main__":
    raise SystemExit(main())

"""Repeatable, idempotent synthetic seed data for ANVAYA demonstration hospital."""

import argparse
import asyncio
from datetime import date, datetime, time, timedelta, timezone
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.common.enums import ConsultationType, Gender
from app.database.session import AsyncSessionLocal
from app.models import (
    Appointment,
    AppointmentSlot,
    BillingRecord,
    Branch,
    Department,
    Doctor,
    DoctorDepartment,
    DoctorSchedule,
    Hospital,
    InboundNumber,
    KnowledgeDocument,
    Patient,
    PatientIdentifier,
    QueueRecord,
    ReportStatusRecord,
    ServiceIdentity,
)

# Deterministic UUIDs for repeatable seeding
HOSPITAL_ID = UUID("11111111-1111-1111-1111-111111111111")
BRANCH_BGR_ID = UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")
BRANCH_WFD_ID = UUID("bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb")

DEPT_CARD_ID = UUID("cccccccc-cccc-cccc-cccc-cccccccccccc")
DEPT_GENMED_ID = UUID("cccccccc-cccc-cccc-cccc-cccccccccc02")
DEPT_ORTHO_ID = UUID("cccccccc-cccc-cccc-cccc-cccccccccc03")
DEPT_LAB_ID = UUID("cccccccc-cccc-cccc-cccc-cccccccccc04")

DOC_RAO_ID = UUID("dddddddd-dddd-dddd-dddd-dddddddddddd")
DOC_VERMA_ID = UUID("dddddddd-dddd-dddd-dddd-dddddddddd02")
DOC_IYER_ID = UUID("dddddddd-dddd-dddd-dddd-dddddddddd03")
DOC_DESHMUKH_ID = UUID("dddddddd-dddd-dddd-dddd-dddddddddd04")

PATIENT_RETURNING_ID = UUID("77777777-7777-7777-7777-777777777777")
PATIENT_PROVISIONAL_ID = UUID("77777777-7777-7777-7777-777777777702")

SLOT_RAO_1_ID = UUID("88888888-8888-8888-8888-888888888801")
SLOT_RAO_2_ID = UUID("88888888-8888-8888-8888-888888888802")
SLOT_RAO_BOOKED_ID = UUID("88888888-8888-8888-8888-888888888803")
SLOT_VERMA_1_ID = UUID("88888888-8888-8888-8888-888888888804")
SLOT_IYER_1_ID = UUID("88888888-8888-8888-8888-888888888805")
SLOT_LAB_1_ID = UUID("88888888-8888-8888-8888-888888888806")


async def _upsert_by_id(
    db: AsyncSession, model_cls, obj_id: UUID, values: dict, *, overwrite: bool = False
) -> None:
    existing = (await db.execute(select(model_cls).where(model_cls.id == obj_id))).scalar_one_or_none()
    if existing is None:
        db.add(model_cls(id=obj_id, **values))
    elif overwrite:
        for key, val in values.items():
            setattr(existing, key, val)


async def seed_demo_hospital(
    db: AsyncSession,
    *,
    base_date: date | None = None,
    reset_demo: bool = False,
) -> dict[str, str]:
    """Idempotently populate one demonstration hospital and synthetic operational fixtures.

    When `reset_demo=True`, restores seeded demo slots and Demo 2's returning-patient
    appointment baseline so live Demo 1 / Demo 2 / Demo 3 flows can be repeated cleanly.
    """
    india_tz = ZoneInfo("Asia/Kolkata")
    target_date = base_date or (datetime.now(india_tz).date() + timedelta(days=1))

    try:
        await _upsert_by_id(
            db,
            Hospital,
            HOSPITAL_ID,
            {
                "name": "Anvaya Multispecialty Hospital",
                "code": "anvaya-blr",
                "default_timezone": "Asia/Kolkata",
                "supported_languages": ["en", "hi", "kn", "ta"],
                "emergency_number": "108",
                "is_active": True,
            },
        )
        await db.flush()

        await _upsert_by_id(
            db,
            Branch,
            BRANCH_BGR_ID,
            {
                "hospital_id": HOSPITAL_ID,
                "name": "Bannerghatta Road Campus",
                "code": "BLR-BGR",
                "address": "154 Bannerghatta Main Rd, Bengaluru 560076",
                "phone": "+918040001100",
                "timezone": "Asia/Kolkata",
                "supported_languages": ["en", "hi", "kn"],
                "is_active": True,
            },
        )
        await _upsert_by_id(
            db,
            Branch,
            BRANCH_WFD_ID,
            {
                "hospital_id": HOSPITAL_ID,
                "name": "Whitefield Campus",
                "code": "BLR-WFD",
                "address": "88 ITPL Main Rd, Whitefield, Bengaluru 560066",
                "phone": "+918040002200",
                "timezone": "Asia/Kolkata",
                "supported_languages": ["en", "hi", "kn", "ta"],
                "is_active": True,
            },
        )
        await db.flush()

        await _upsert_by_id(
            db,
            InboundNumber,
            UUID("10101010-1010-1010-1010-101010101001"),
            {
                "hospital_id": HOSPITAL_ID,
                "branch_id": BRANCH_BGR_ID,
                "phone_number": "+918040001100",
                "is_active": True,
            },
        )
        await _upsert_by_id(
            db,
            InboundNumber,
            UUID("10101010-1010-1010-1010-101010101002"),
            {
                "hospital_id": HOSPITAL_ID,
                "branch_id": BRANCH_WFD_ID,
                "phone_number": "+918040002200",
                "is_active": True,
            },
        )

        await _upsert_by_id(
            db,
            ServiceIdentity,
            UUID("20202020-2020-2020-2020-202020202001"),
            {
                "hospital_id": HOSPITAL_ID,
                "subject": "livekit-voice-worker",
                "role": "voice_agent",
                "allowed_scopes": [
                    "calls:write",
                    "patients:verify",
                    "patients:write",
                    "appointments:write",
                    "journeys:write",
                ],
                "is_active": True,
            },
        )

        # Departments
        departments = [
            (DEPT_CARD_ID, BRANCH_BGR_ID, "Cardiology", "CARD", "Heart & vascular outpatient care", "2nd Floor, Wing A"),
            (DEPT_GENMED_ID, BRANCH_BGR_ID, "General Medicine", "GENMED", "Primary & internal medicine consultations", "1st Floor, Wing B"),
            (DEPT_ORTHO_ID, BRANCH_WFD_ID, "Orthopedics", "ORTHO", "Bone, joint & sports injury clinic", "3rd Floor, Wing A"),
            (DEPT_LAB_ID, BRANCH_BGR_ID, "Diagnostics & Lab", "LAB", "Blood work, ECG & imaging diagnostics", "Ground Floor"),
        ]
        for dept_id, br_id, name, code, desc, floor in departments:
            await _upsert_by_id(
                db,
                Department,
                dept_id,
                {
                    "hospital_id": HOSPITAL_ID,
                    "branch_id": br_id,
                    "name": name,
                    "code": code,
                    "description": desc,
                    "floor_location": floor,
                },
            )
        await db.flush()

        # Doctors & patients (parent entities for mappings, schedules, slots, and appointments)
        doctors = [
            (DOC_RAO_ID, BRANCH_BGR_ID, DEPT_CARD_ID, "Dr. Meenakshi Rao", "Non-Invasive Cardiology", "MD, DM (Cardiology)", ["en", "hi", "kn"], 900.0),
            (DOC_VERMA_ID, BRANCH_BGR_ID, DEPT_GENMED_ID, "Dr. Arjun Verma", "Internal Medicine", "MBBS, MD (General Medicine)", ["en", "hi"], 600.0),
            (DOC_IYER_ID, BRANCH_WFD_ID, DEPT_ORTHO_ID, "Dr. Kavita Iyer", "Joint & Spine Orthopedics", "MS (Ortho)", ["en", "ta", "kn"], 800.0),
            (DOC_DESHMUKH_ID, BRANCH_BGR_ID, DEPT_LAB_ID, "Dr. Rohan Deshmukh", "Clinical Pathology", "MD (Pathology)", ["en", "hi"], 400.0),
        ]
        for doc_id, br_id, _dept_id, name, spec, qual, langs, fee in doctors:
            await _upsert_by_id(
                db,
                Doctor,
                doc_id,
                {
                    "hospital_id": HOSPITAL_ID,
                    "branch_id": br_id,
                    "full_name": name,
                    "specialty": spec,
                    "qualifications": qual,
                    "languages": langs,
                    "consultation_fee": fee,
                    "currency": "INR",
                    "accepting_new_patients": True,
                },
            )

        # Synthetic returning & provisional patients
        await _upsert_by_id(
            db,
            Patient,
            PATIENT_RETURNING_ID,
            {
                "hospital_id": HOSPITAL_ID,
                "home_branch_id": BRANCH_BGR_ID,
                "mrn": "MRN-2026-00412",
                "full_name": "Priya Nair",
                "date_of_birth": date(1988, 7, 22),
                "gender": Gender.FEMALE.value,
                "phone_number": "+919876500001",
                "email": "priya.nair.synthetic@example.org",
                "preferred_language": "en",
                "is_provisional": False,
                "consent_recorded": True,
                "consent_recorded_at": datetime.now(timezone.utc),
            },
        )
        await _upsert_by_id(
            db,
            Patient,
            PATIENT_PROVISIONAL_ID,
            {
                "hospital_id": HOSPITAL_ID,
                "home_branch_id": BRANCH_WFD_ID,
                "mrn": "MRN-2026-00999",
                "full_name": "Karthik Gowda",
                "date_of_birth": date(1995, 2, 10),
                "gender": Gender.MALE.value,
                "phone_number": "+919876500002",
                "email": None,
                "preferred_language": "kn",
                "is_provisional": True,
                "consent_recorded": True,
                "consent_recorded_at": datetime.now(timezone.utc),
            },
        )
        await db.flush()

        for idx, (doc_id, br_id, dept_id, _name, _spec, _qual, _langs, _fee) in enumerate(doctors, start=1):
            await _upsert_by_id(
                db,
                DoctorDepartment,
                UUID(f"30303030-3030-3030-3030-30303030300{idx}"),
                {
                    "hospital_id": HOSPITAL_ID,
                    "doctor_id": doc_id,
                    "department_id": dept_id,
                    "is_primary": True,
                },
            )
            await _upsert_by_id(
                db,
                DoctorSchedule,
                UUID(f"40404040-4040-4040-4040-40404040400{idx}"),
                {
                    "hospital_id": HOSPITAL_ID,
                    "branch_id": br_id,
                    "doctor_id": doc_id,
                    "department_id": dept_id,
                    "day_of_week": target_date.weekday(),
                    "start_time_local": time(9, 0),
                    "end_time_local": time(13, 0),
                    "slot_duration_minutes": 20,
                    "consultation_type": ConsultationType.DIAGNOSTIC_LAB.value if dept_id == DEPT_LAB_ID else ConsultationType.IN_PERSON.value,
                    "is_active": True,
                },
            )

        await _upsert_by_id(
            db,
            PatientIdentifier,
            UUID("50505050-5050-5050-5050-505050505001"),
            {
                "hospital_id": HOSPITAL_ID,
                "patient_id": PATIENT_RETURNING_ID,
                "identifier_type": "PHONE",
                "identifier_value": "+919876500001",
                "is_primary": True,
            },
        )

        # Available & unavailable slots
        def _dt(hour: int, minute: int) -> datetime:
            return datetime.combine(target_date, time(hour, minute), tzinfo=india_tz).astimezone(timezone.utc)

        slots = [
            (SLOT_RAO_1_ID, BRANCH_BGR_ID, DOC_RAO_ID, DEPT_CARD_ID, 10, 0, 10, 20, "10:00", ConsultationType.IN_PERSON, True),
            (SLOT_RAO_2_ID, BRANCH_BGR_ID, DOC_RAO_ID, DEPT_CARD_ID, 10, 30, 10, 50, "10:30", ConsultationType.IN_PERSON, True),
            (SLOT_RAO_BOOKED_ID, BRANCH_BGR_ID, DOC_RAO_ID, DEPT_CARD_ID, 11, 0, 11, 20, "11:00", ConsultationType.IN_PERSON, False),
            (SLOT_VERMA_1_ID, BRANCH_BGR_ID, DOC_VERMA_ID, DEPT_GENMED_ID, 11, 30, 11, 50, "11:30", ConsultationType.TELECONSULTATION, True),
            (SLOT_IYER_1_ID, BRANCH_WFD_ID, DOC_IYER_ID, DEPT_ORTHO_ID, 12, 0, 12, 20, "12:00", ConsultationType.IN_PERSON, True),
            (SLOT_LAB_1_ID, BRANCH_BGR_ID, DOC_DESHMUKH_ID, DEPT_LAB_ID, 9, 0, 9, 20, "09:00", ConsultationType.DIAGNOSTIC_LAB, True),
        ]
        seeded_slot_ids = [s[0] for s in slots]
        seeded_appt_id = UUID("99999999-9999-9999-9999-999999999901")
        if reset_demo:
            await db.execute(
                update(Appointment)
                .where(
                    Appointment.hospital_id == HOSPITAL_ID,
                    Appointment.slot_id.in_(seeded_slot_ids),
                    Appointment.id != seeded_appt_id,
                    Appointment.status.in_(["CONFIRMED", "RESCHEDULED", "CHECKED_IN"]),
                )
                .values(status="CANCELLED", cancelled_reason="Reset for repeatable demo run")
            )
            await db.flush()

        for s_id, br_id, doc_id, dept_id, h1, m1, h2, m2, lbl, ctype, avail in slots:
            await _upsert_by_id(
                db,
                AppointmentSlot,
                s_id,
                {
                    "hospital_id": HOSPITAL_ID,
                    "branch_id": br_id,
                    "doctor_id": doc_id,
                    "department_id": dept_id,
                    "start_time": _dt(h1, m1),
                    "end_time": _dt(h2, m2),
                    "local_date": target_date,
                    "local_start_time": lbl,
                    "consultation_type": ctype.value,
                    "is_available": avail,
                    "version": 1,
                },
                overwrite=reset_demo,
            )
        await db.flush()

        # Returning patient existing confirmed appointment on SLOT_RAO_BOOKED_ID (for Demo 2)
        await _upsert_by_id(
            db,
            Appointment,
            seeded_appt_id,
            {
                "hospital_id": HOSPITAL_ID,
                "branch_id": BRANCH_BGR_ID,
                "patient_id": PATIENT_RETURNING_ID,
                "doctor_id": DOC_RAO_ID,
                "department_id": DEPT_CARD_ID,
                "slot_id": SLOT_RAO_BOOKED_ID,
                "booking_reference": "ANV-2026-SEED01",
                "consultation_type": ConsultationType.IN_PERSON.value,
                "visit_reason": "Routine cardiac review",
                "status": "CONFIRMED",
                "preparation_required": True,
                "preparation_instructions": [
                    "Bring prior ECG, echo reports, and current medication list.",
                    "Arrive 15 minutes before scheduled consultation.",
                ],
                "explicit_confirmation": True,
                "confirmed_at": datetime.now(timezone.utc),
            },
            overwrite=reset_demo,
        )

        # Approved Knowledge Documents
        await _upsert_by_id(
            db,
            KnowledgeDocument,
            UUID("12121212-1212-1212-1212-121212121201"),
            {
                "hospital_id": HOSPITAL_ID,
                "branch_id": BRANCH_BGR_ID,
                "title": "ICU Visitor Policy — Bannerghatta Campus",
                "category": "VISITING_HOURS",
                "language": "en",
                "content": "ICU visiting hours are 11:00 AM to 12:00 PM and 5:00 PM to 6:00 PM daily. One visitor per patient at a time.",
                "is_approved": True,
            },
        )
        await _upsert_by_id(
            db,
            KnowledgeDocument,
            UUID("12121212-1212-1212-1212-121212121202"),
            {
                "hospital_id": HOSPITAL_ID,
                "branch_id": None,
                "title": "Lipid Profile Fasting Preparation",
                "category": "PREPARATION",
                "language": "en",
                "content": "Fast for 10 to 12 hours before a lipid profile blood draw. Plain water is permitted.",
                "is_approved": True,
            },
        )
        await _upsert_by_id(
            db,
            KnowledgeDocument,
            UUID("12121212-1212-1212-1212-121212121203"),
            {
                "hospital_id": HOSPITAL_ID,
                "branch_id": None,
                "title": "Cashless Insurance Panel & TPA Desk",
                "category": "INSURANCE",
                "language": "en",
                "content": "Cashless pre-authorization is available for Star Health, HDFC ERGO, ICICI Lombard, and CGHS panels at the Ground Floor Insurance Desk.",
                "is_approved": True,
            },
        )
        await _upsert_by_id(
            db,
            KnowledgeDocument,
            UUID("12121212-1212-1212-1212-121212121204"),
            {
                "hospital_id": HOSPITAL_ID,
                "branch_id": None,
                "title": "Cardiology & General Medicine OPD Directions",
                "category": "DIRECTIONS",
                "language": "en",
                "content": "Cardiology OPD is on the 2nd Floor Wing A and General Medicine OPD is on the 1st Floor Wing B at Bannerghatta Road Campus.",
                "is_approved": True,
            },
        )
        await _upsert_by_id(
            db,
            KnowledgeDocument,
            UUID("12121212-1212-1212-1212-121212121299"),
            {
                "hospital_id": HOSPITAL_ID,
                "branch_id": None,
                "title": "Draft Unapproved Tariff Policy",
                "category": "BILLING_POLICY",
                "language": "en",
                "content": "INTERNAL DRAFT: Unapproved experimental pricing schedule.",
                "is_approved": False,
            },
        )

        # Sample Queue, Billing, and Report Status records
        await _upsert_by_id(
            db,
            QueueRecord,
            UUID("60606060-6060-6060-6060-606060606001"),
            {
                "hospital_id": HOSPITAL_ID,
                "branch_id": BRANCH_BGR_ID,
                "department_id": DEPT_CARD_ID,
                "doctor_id": DOC_RAO_ID,
                "current_token": "CARD-014",
                "waiting_count": 4,
                "estimated_wait_minutes": 25,
            },
        )
        await _upsert_by_id(
            db,
            QueueRecord,
            UUID("60606060-6060-6060-6060-606060606002"),
            {
                "hospital_id": HOSPITAL_ID,
                "branch_id": BRANCH_WFD_ID,
                "department_id": DEPT_ORTHO_ID,
                "doctor_id": DOC_IYER_ID,
                "current_token": "ORTHO-007",
                "waiting_count": 2,
                "estimated_wait_minutes": 12,
            },
        )
        await _upsert_by_id(
            db,
            BillingRecord,
            UUID("70707070-7070-7070-7070-707070707001"),
            {
                "hospital_id": HOSPITAL_ID,
                "patient_id": PATIENT_RETURNING_ID,
                "invoice_number": "INV-2026-5501",
                "description": "Outpatient Cardiology Consultation & ECG",
                "total_amount": 1350.0,
                "amount_paid": 900.0,
                "amount_due": 450.0,
                "currency": "INR",
                "payment_status": "PARTIAL",
            },
        )
        await _upsert_by_id(
            db,
            ReportStatusRecord,
            UUID("80808080-8080-8080-8080-808080808001"),
            {
                "hospital_id": HOSPITAL_ID,
                "patient_id": PATIENT_RETURNING_ID,
                "test_name": "Lipid Profile",
                "category": "PATHOLOGY",
                "status": "READY_FOR_PICKUP",
                "expected_ready_at": datetime.now(timezone.utc),
                "pickup_location": "Ground Floor Diagnostics Counter 2",
            },
        )

        await db.commit()
    except Exception:
        await db.rollback()
        raise

    return {
        "hospital_id": str(HOSPITAL_ID),
        "branch_bgr_id": str(BRANCH_BGR_ID),
        "branch_wfd_id": str(BRANCH_WFD_ID),
        "returning_patient_id": str(PATIENT_RETURNING_ID),
        "slot_date": target_date.isoformat(),
    }


async def _main() -> None:
    parser = argparse.ArgumentParser(description="Seed ANVAYA demonstration hospital fixtures.")
    parser.add_argument(
        "--reset-demo",
        action="store_true",
        help="Restore deterministic seeded demo slots and Demo 2 returning appointment baseline.",
    )
    args = parser.parse_args()
    async with AsyncSessionLocal() as db:
        summary = await seed_demo_hospital(db, reset_demo=args.reset_demo)
        print("Seed completed:", summary)


if __name__ == "__main__":
    asyncio.run(_main())

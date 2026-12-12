"""Hospital and branch resolution domain service."""

from uuid import UUID

from fastapi import status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.models.tenant import Branch, Hospital, InboundNumber
from app.schemas.tenants import BranchListResponse, BranchSummary, HospitalResolutionResponse
from app.telephony.phone import did_lookup_candidates


def _to_branch_summary(branch: Branch) -> BranchSummary:
    return BranchSummary(
        branch_id=branch.id,
        hospital_id=branch.hospital_id,
        name=branch.name,
        code=branch.code,
        address=branch.address,
        phone=branch.phone,
        timezone=branch.timezone,
        supported_languages=list(branch.supported_languages or []),
        is_active=branch.is_active,
    )


async def resolve_hospital(
    db: AsyncSession,
    *,
    did_number: str | None = None,
    hospital_code: str | None = None,
) -> HospitalResolutionResponse:
    """Resolve hospital and default branch by dialed DID number or hospital code."""
    if not did_number and not hospital_code:
        raise AppError(
            status.HTTP_400_BAD_REQUEST,
            "BAD_REQUEST",
            "Provide either 'did_number' or 'hospital_code'.",
        )

    hospital: Hospital | None = None
    branch: Branch | None = None

    if did_number:
        candidates = did_lookup_candidates(did_number)
        res = await db.execute(
            select(InboundNumber, Hospital, Branch)
            .join(Hospital, InboundNumber.hospital_id == Hospital.id)
            .outerjoin(Branch, InboundNumber.branch_id == Branch.id)
            .where(
                InboundNumber.phone_number.in_(candidates),
                InboundNumber.is_active.is_(True),
                Hospital.is_active.is_(True),
            )
        )
        row = res.first()
        if row:
            _, hospital, branch = row

    if hospital is None and hospital_code:
        hosp_res = await db.execute(
            select(Hospital).where(
                Hospital.code == hospital_code.strip().lower(),
                Hospital.is_active.is_(True),
            )
        )
        hospital = hosp_res.scalar_one_or_none()
        if hospital is not None:
            branch_res = await db.execute(
                select(Branch)
                .where(Branch.hospital_id == hospital.id, Branch.is_active.is_(True))
                .order_by(Branch.created_at.asc())
                .limit(1)
            )
            branch = branch_res.scalar_one_or_none()

    if hospital is None:
        raise AppError(
            status.HTTP_404_NOT_FOUND,
            "RESOURCE_NOT_FOUND",
            "No active hospital matched the provided identifier.",
        )

    return HospitalResolutionResponse(
        hospital_id=hospital.id,
        hospital_name=hospital.name,
        hospital_code=hospital.code,
        branch=_to_branch_summary(branch) if branch else None,
        default_timezone=hospital.default_timezone,
        supported_languages=list(hospital.supported_languages or []),
        emergency_number=hospital.emergency_number,
    )


async def list_branches(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    path_hospital_id: UUID,
    active_only: bool = True,
) -> BranchListResponse:
    """List branches for the verified tenant hospital."""
    if hospital_id != path_hospital_id:
        raise AppError(
            status.HTTP_403_FORBIDDEN,
            "TENANT_MISMATCH",
            "Path hospital_id does not match X-Hospital-ID header.",
        )

    hosp_res = await db.execute(select(Hospital).where(Hospital.id == hospital_id))
    if hosp_res.scalar_one_or_none() is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "RESOURCE_NOT_FOUND", "Hospital not found.")

    stmt = select(Branch).where(Branch.hospital_id == hospital_id)
    if active_only:
        stmt = stmt.where(Branch.is_active.is_(True))
    stmt = stmt.order_by(Branch.name.asc())
    branches = (await db.execute(stmt)).scalars().all()

    return BranchListResponse(
        hospital_id=hospital_id,
        branches=[_to_branch_summary(b) for b in branches],
    )

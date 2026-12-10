"""HIS adapter factory and readiness inspection."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.his.fhir_r4_adapter import FhirR4HISAdapter
from app.his.local_db_adapter import LocalDatabaseHISAdapter
from app.his.models import HISProviderHealth
from app.his.port import HISAdapterPort


def build_his_adapter(settings: Settings, db: AsyncSession) -> HISAdapterPort:
    mode = settings.hospital_adapter_mode.strip().lower()
    if mode == "fhir_r4":
        return FhirR4HISAdapter(settings)
    return LocalDatabaseHISAdapter(db, mode_label=mode or "mock_his")


async def get_his_readiness(
    settings: Settings,
    db: AsyncSession,
    *,
    injected_adapter: HISAdapterPort | None = None,
) -> HISProviderHealth:
    adapter = injected_adapter or build_his_adapter(settings, db)
    return await adapter.health_check()

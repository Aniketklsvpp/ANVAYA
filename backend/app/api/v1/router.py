"""API v1 router aggregation across all OpenAPI operations."""

from fastapi import APIRouter

from app.api.v1 import (
    appointments,
    calls,
    dashboard,
    discovery,
    escalations,
    health,
    his,
    hospitals,
    journeys,
    knowledge,
    notifications,
    operations,
    patients,
    safety,
    telephony,
)

api_v1_router = APIRouter()
api_v1_router.include_router(health.router)
api_v1_router.include_router(hospitals.router)
api_v1_router.include_router(calls.router)
api_v1_router.include_router(patients.router)
api_v1_router.include_router(journeys.router)
api_v1_router.include_router(discovery.router)
api_v1_router.include_router(appointments.router)
api_v1_router.include_router(knowledge.router)
api_v1_router.include_router(safety.router)
api_v1_router.include_router(escalations.router)
api_v1_router.include_router(operations.router)
api_v1_router.include_router(notifications.router)
api_v1_router.include_router(dashboard.router)
api_v1_router.include_router(telephony.router)
api_v1_router.include_router(his.router)

"""API v1 router aggregation."""

from fastapi import APIRouter

from app.api.v1 import appointments, calls, discovery, health, hospitals, journeys, patients

api_v1_router = APIRouter()
api_v1_router.include_router(health.router)
api_v1_router.include_router(hospitals.router)
api_v1_router.include_router(calls.router)
api_v1_router.include_router(patients.router)
api_v1_router.include_router(journeys.router)
api_v1_router.include_router(discovery.router)
api_v1_router.include_router(appointments.router)

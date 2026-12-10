"""HIS/EMR readiness schemas matching contracts/openapi.yaml."""

from pydantic import BaseModel


class HISReadinessResponse(BaseModel):
    provider_mode: str
    configured: bool
    operational: bool
    fhir_base_url_configured: bool
    detail: str

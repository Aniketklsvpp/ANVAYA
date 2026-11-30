"""Hospital and branch schemas matching contracts/openapi.yaml."""

from uuid import UUID

from pydantic import BaseModel, ConfigDict


class BranchSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    branch_id: UUID
    hospital_id: UUID
    name: str
    code: str
    address: str = ""
    phone: str = ""
    timezone: str
    supported_languages: list[str]
    is_active: bool


class HospitalResolutionResponse(BaseModel):
    hospital_id: UUID
    hospital_name: str
    hospital_code: str
    branch: BranchSummary | None = None
    default_timezone: str
    supported_languages: list[str]
    emergency_number: str


class BranchListResponse(BaseModel):
    hospital_id: UUID
    branches: list[BranchSummary]

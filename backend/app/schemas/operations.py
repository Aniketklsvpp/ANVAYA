"""Hospital operations schemas (queues, billing, reports) matching contracts/openapi.yaml."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel


class DepartmentQueueItem(BaseModel):
    department_id: UUID
    department_name: str
    doctor_id: UUID | None = None
    doctor_name: str | None = None
    current_token: str
    waiting_count: int
    estimated_wait_minutes: int
    patient_token: str | None = None
    patients_ahead_of_caller: int | None = None


class QueueStatusResponse(BaseModel):
    hospital_id: UUID
    branch_id: UUID
    updated_at: datetime
    queues: list[DepartmentQueueItem]


class InvoiceSummary(BaseModel):
    invoice_id: UUID
    invoice_number: str
    description: str = ""
    total_amount: float
    amount_paid: float = 0.0
    amount_due: float
    currency: str
    payment_status: Literal["PAID", "PARTIAL", "PENDING", "INSURANCE_PROCESSING"]
    issued_at: datetime


class BillingStatusResponse(BaseModel):
    hospital_id: UUID
    patient_id: UUID
    total_outstanding: float
    currency: str
    invoices: list[InvoiceSummary]


class ReportStatusItem(BaseModel):
    order_id: UUID
    test_name: str
    category: Literal["PATHOLOGY", "RADIOLOGY", "CARDIOLOGY_DIAGNOSTIC"]
    status: Literal["SAMPLE_COLLECTED", "PROCESSING", "READY_FOR_PICKUP", "RELEASED_TO_PORTAL"]
    expected_ready_at: datetime | None = None
    pickup_location: str | None = None
    ordered_at: datetime


class ReportStatusResponse(BaseModel):
    hospital_id: UUID
    patient_id: UUID
    disclaimer: str
    reports: list[ReportStatusItem]

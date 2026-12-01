from enum import StrEnum

class InvoiceSummaryPaymentStatus(StrEnum):
    INSURANCE_PROCESSING = "INSURANCE_PROCESSING"
    PAID = "PAID"
    PARTIAL = "PARTIAL"
    PENDING = "PENDING"

    def __str__(self) -> str:
        return str(self.value)

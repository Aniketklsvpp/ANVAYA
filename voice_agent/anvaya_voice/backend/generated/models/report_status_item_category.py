from enum import StrEnum

class ReportStatusItemCategory(StrEnum):
    CARDIOLOGY_DIAGNOSTIC = "CARDIOLOGY_DIAGNOSTIC"
    PATHOLOGY = "PATHOLOGY"
    RADIOLOGY = "RADIOLOGY"

    def __str__(self) -> str:
        return str(self.value)

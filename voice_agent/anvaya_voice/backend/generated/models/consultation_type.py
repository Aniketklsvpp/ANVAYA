from enum import StrEnum

class ConsultationType(StrEnum):
    DIAGNOSTIC_LAB = "DIAGNOSTIC_LAB"
    IN_PERSON = "IN_PERSON"
    TELECONSULTATION = "TELECONSULTATION"

    def __str__(self) -> str:
        return str(self.value)

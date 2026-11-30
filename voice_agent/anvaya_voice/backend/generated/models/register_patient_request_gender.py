from enum import StrEnum

class RegisterPatientRequestGender(StrEnum):
    FEMALE = "FEMALE"
    MALE = "MALE"
    OTHER = "OTHER"
    UNDISCLOSED = "UNDISCLOSED"

    def __str__(self) -> str:
        return str(self.value)

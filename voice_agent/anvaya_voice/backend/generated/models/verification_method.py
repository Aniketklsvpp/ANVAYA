from enum import StrEnum

class VerificationMethod(StrEnum):
    EMAIL_OTP = "EMAIL_OTP"
    SMS_OTP = "SMS_OTP"
    STAFF_ASSISTED = "STAFF_ASSISTED"
    WHATSAPP_OTP = "WHATSAPP_OTP"

    def __str__(self) -> str:
        return str(self.value)

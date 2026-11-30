from enum import StrEnum

class StartCallRequestChannel(StrEnum):
    PSTN = "PSTN"
    WEBRTC = "WEBRTC"
    WHATSAPP_VOICE = "WHATSAPP_VOICE"

    def __str__(self) -> str:
        return str(self.value)

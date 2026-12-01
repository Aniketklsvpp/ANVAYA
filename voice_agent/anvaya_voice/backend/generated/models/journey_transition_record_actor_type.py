from enum import StrEnum

class JourneyTransitionRecordActorType(StrEnum):
    SUPERVISOR = "SUPERVISOR"
    SYSTEM = "SYSTEM"
    VOICE_AGENT = "VOICE_AGENT"

    def __str__(self) -> str:
        return str(self.value)

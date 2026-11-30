from enum import StrEnum

class KnowledgeQueryResponseAnswerPolicy(StrEnum):
    DO_NOT_FABRICATE = "DO_NOT_FABRICATE"
    USE_ONLY_APPROVED_SNIPPETS = "USE_ONLY_APPROVED_SNIPPETS"

    def __str__(self) -> str:
        return str(self.value)

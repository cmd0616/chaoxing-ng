class ChaoxingNgError(RuntimeError):
    """Base exception for expected runtime failures."""


class SessionInvalid(ChaoxingNgError):
    """Cookie is missing or no longer valid."""


class IncompleteAnswers(ChaoxingNgError):
    """Submitting a paper with empty answers was refused."""


class TaskUnsupported(ChaoxingNgError):
    """Task type is outside the MVP scope."""


class WorkClosedError(ChaoxingNgError):
    """The work endpoint reports that the quiz is no longer answerable."""

    def __init__(self, message: str, definitive: bool = False):
        super().__init__(message)
        self.definitive = definitive

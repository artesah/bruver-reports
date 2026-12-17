from datetime import datetime
from typing import TypedDict


class DayFragment(TypedDict):
    created_at: datetime
    text: str


class ReportGraphState(TypedDict, total=False):
    kind: str
    text: str | None
    audio: bytes | None
    language: str
    reglament_prompt: str
    instruction: str | None
    fragments: list[DayFragment]
    already_submitted: bool
    relevant: bool | None
    accepted: bool | None
    reason: str | None
    content: str | None
    check_failed: bool

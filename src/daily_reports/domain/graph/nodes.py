from pathlib import Path

from pydantic import BaseModel

from daily_reports.clients.audio import to_mp3
from daily_reports.clients.llm import LLMClient
from daily_reports.config import settings
from daily_reports.domain.clock import to_local
from daily_reports.domain.graph.state import ReportGraphState

PROMPTS = Path(__file__).parent / "prompts"


def load(name: str) -> str:
    return (PROMPTS / f"{name}.md").read_text()


ROLE = load("role")
FILTER_PROMPT = f"{ROLE}\n{load('filter')}"
CHECK_PROMPT = f"{ROLE}\n{load('check')}"
COMPOSE_PROMPT = f"{ROLE}\n{load('compose')}"


class FilterResult(BaseModel):
    relevant: bool


class CheckResult(BaseModel):
    accepted: bool
    reason: str


class ComposeResult(BaseModel):
    content: str


def as_data(text: str) -> str:
    return text.replace("<", "‹").replace(">", "›")


def report_input(state: ReportGraphState) -> str:
    earlier = "\n".join(
        f"[{to_local(fragment['created_at']).strftime('%H:%M')}] {as_data(fragment['text'])}"
        for fragment in state["fragments"]
    )
    instruction = state.get("instruction") or "none"
    return (
        f"<reglament>\n{state['reglament_prompt']}\n</reglament>\n\n"
        f"<instruction>\n{instruction}\n</instruction>\n\n"
        f"<earlier_messages>\n{earlier}\n</earlier_messages>\n\n"
        f"<new_message>\n{as_data(state['text'])}\n</new_message>"
    )


class Nodes:
    def __init__(self, llm: LLMClient) -> None:
        self.llm = llm

    async def transcribe(self, state: ReportGraphState) -> dict:
        mp3 = await to_mp3(state["audio"])
        text = await self.llm.transcribe(settings.model_transcribe, mp3)
        return {"text": text}

    async def filter(self, state: ReportGraphState) -> dict:
        result = await self.llm.complete(
            settings.model_filter,
            FILTER_PROMPT,
            f"<reglament>\n{state['reglament_prompt']}\n</reglament>\n\n"
            f"<message>\n{as_data(state['text'])}\n</message>",
            FilterResult,
            settings.reasoning_filter,
        )
        return {"relevant": result.relevant}

    async def check(self, state: ReportGraphState) -> dict:
        result = await self.llm.complete(
            settings.model_check,
            CHECK_PROMPT,
            report_input(state),
            CheckResult,
            settings.reasoning_check,
        )
        return {"accepted": result.accepted, "reason": result.reason}

    async def compose(self, state: ReportGraphState) -> dict:
        result = await self.llm.complete(
            settings.model_compose,
            COMPOSE_PROMPT,
            report_input(state),
            ComposeResult,
            settings.reasoning_compose,
        )
        return {"content": result.content}

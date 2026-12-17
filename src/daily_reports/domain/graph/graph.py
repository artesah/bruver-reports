import httpx
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command, RetryPolicy

from daily_reports.clients.llm import LLMClient, LLMError
from daily_reports.domain.graph.nodes import Nodes
from daily_reports.domain.graph.state import ReportGraphState


def after_start(state: ReportGraphState) -> str:
    return "transcribe" if state["kind"] == "voice" else "filter"


def after_filter(state: ReportGraphState) -> str:
    if not state["relevant"] or state["already_submitted"]:
        return END
    return "check"


def after_check(state: ReportGraphState) -> str:
    return "compose" if state["accepted"] else END


async def mark_failed(state: ReportGraphState) -> Command:
    return Command(update={"check_failed": True}, goto=END)


def build_graph(llm: LLMClient, retry_policy: RetryPolicy | None = None) -> CompiledStateGraph:
    retry_policy = retry_policy or RetryPolicy(
        max_attempts=3, retry_on=(LLMError, httpx.TransportError)
    )
    nodes = Nodes(llm)
    builder = StateGraph(ReportGraphState)
    builder.add_node("transcribe", nodes.transcribe)
    builder.add_node("filter", nodes.filter)
    builder.add_node("check", nodes.check, retry_policy=retry_policy, error_handler=mark_failed)
    builder.add_node("compose", nodes.compose, retry_policy=retry_policy, error_handler=mark_failed)
    builder.add_conditional_edges(START, after_start, ["transcribe", "filter"])
    builder.add_edge("transcribe", "filter")
    builder.add_conditional_edges("filter", after_filter, ["check", END])
    builder.add_conditional_edges("check", after_check, ["compose", END])
    builder.add_edge("compose", END)
    return builder.compile()

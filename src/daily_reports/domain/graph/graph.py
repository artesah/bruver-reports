from langgraph.graph.state import CompiledStateGraph

from daily_reports.clients.llm import LLMClient


def build_graph(llm: LLMClient) -> CompiledStateGraph:
    raise NotImplementedError

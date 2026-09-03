"""
One agent graph shape, parameterized by role. Uses a hand-rolled
tool-calling loop (bind_tools + ToolNode) rather than a prebuilt helper,
so the control flow is explicit: call model -> if it requested tools,
run them and loop back -> otherwise return.

A compiled graph is cached per role_id since compiling is cheap but
pointless to redo on every request.
"""
import logging
import operator
from typing import Annotated, TypedDict

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langchain_ollama import ChatOllama
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode

from agents.roles import get_role
from agents.tools import TOOLS
from config import get_settings

logger = logging.getLogger(__name__)

_compiled_graphs: dict[str, object] = {}


class AgentState(TypedDict):
    messages: Annotated[list[BaseMessage], operator.add]


def _llm() -> ChatOllama:
    settings = get_settings()
    return ChatOllama(
        model=settings.chat_model,
        base_url=settings.ollama_base_url,
        temperature=settings.llm_temperature,
        keep_alive="30m",
    ).bind_tools(TOOLS)


def _agent_node(state: AgentState) -> dict:
    response = _llm().invoke(state["messages"])
    return {"messages": [response]}


def _should_continue(state: AgentState) -> str:
    last = state["messages"][-1]
    if isinstance(last, AIMessage) and last.tool_calls:
        return "tools"
    return "end"


def _build_graph():
    workflow = StateGraph(AgentState)
    workflow.add_node("agent", _agent_node)
    workflow.add_node("tools", ToolNode(TOOLS))
    workflow.add_edge(START, "agent")
    workflow.add_conditional_edges("agent", _should_continue, {"tools": "tools", "end": END})
    workflow.add_edge("tools", "agent")
    return workflow.compile()


def _get_graph(role_id: str):
    if role_id not in _compiled_graphs:
        _compiled_graphs[role_id] = _build_graph()
    return _compiled_graphs[role_id]


def run_agent(role_id: str, message: str, history: list[tuple[str, str]] | None = None) -> str:
    """history is a list of (speaker, content) tuples, oldest first —
    matches what db.get_chat_history returns, reshaped by the API layer."""
    settings = get_settings()
    role = get_role(role_id)
    graph = _get_graph(role_id)

    messages: list[BaseMessage] = [SystemMessage(content=role["system_prompt"])]
    for speaker, content in (history or []):
        messages.append(HumanMessage(content=content) if speaker == "user" else AIMessage(content=content))
    messages.append(HumanMessage(content=message))

    # Fallback to a minimum limit of 25 if settings value is set low
    recursion_limit = max(settings.max_agent_iterations * 2, 25)

    result = graph.invoke(
        {"messages": messages},
        config={"recursion_limit": recursion_limit},
    )
    final = result["messages"][-1]
    return final.content if isinstance(final.content, str) else str(final.content)
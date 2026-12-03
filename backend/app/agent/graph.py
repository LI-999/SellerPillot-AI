"""LangGraph StateGraph wiring the agent LLM node and deterministic ToolNode."""

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import SystemMessage
from langchain_openai import ChatOpenAI
from langgraph.graph import START, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from app.agent.prompts import SYSTEM_PROMPT
from app.agent.state import AgentState
from app.agent.tools import TOOLS
from app.core.config import settings


def create_default_llm() -> ChatOpenAI:
    """Instantiate the streaming OpenAI-compatible chat model from settings."""
    return ChatOpenAI(
        model=settings.LLM_MODEL,
        api_key=settings.LLM_API_KEY,
        base_url=settings.LLM_BASE_URL,
        temperature=0,
        streaming=True,
        timeout=60.0,
    )


def build_agent_graph(llm: BaseChatModel | None = None):
    """Compile the LangGraph ``agent <-> tools`` graph."""
    model = (llm or create_default_llm()).bind_tools(TOOLS)

    async def agent_node(state: AgentState) -> dict[str, list]:
        messages = [SystemMessage(content=SYSTEM_PROMPT), *state["messages"]]
        response = await model.ainvoke(messages)
        return {"messages": [response]}

    workflow = StateGraph(AgentState)
    workflow.add_node("agent", agent_node)
    workflow.add_node("tools", ToolNode(TOOLS))
    workflow.add_edge(START, "agent")
    workflow.add_conditional_edges("agent", tools_condition)
    workflow.add_edge("tools", "agent")
    return workflow.compile()

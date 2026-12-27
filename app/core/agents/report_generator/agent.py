import os

from langchain.agents import AgentExecutor, create_openai_tools_agent

from app.core.session import setup_logger
from app.core.utils import get_module_prefix, import_tools

from .prompt import CHAT_PROMPT, MODEL_CHOICE
from .tool_kb_search import kb_search_tool

logger = setup_logger(__name__)


def create_agent(llms, graph, session_id, llm_instance=None) -> AgentExecutor:
    directory = os.path.dirname(__file__)
    module_prefix = get_module_prefix(__name__)

    tools = import_tools(directory, module_prefix, session_id=session_id)

    # Ensure KB_SEARCH is bound exactly once (import_tools usually finds it already).
    if kb_search_tool.name not in {t.name for t in tools}:
        tools.append(kb_search_tool)

    try:
        model_to_use = llm_instance if llm_instance is not None else llms[MODEL_CHOICE]
        agent = create_openai_tools_agent(model_to_use, tools, CHAT_PROMPT)
        executor = AgentExecutor(agent=agent, tools=tools)
        logger.info(f"ReportGenerator agent created successfully with {len(tools)} tools.")
        return executor
    except Exception as e:
        logger.error("Failed to create ReportGenerator agent", exc_info=True)
        raise

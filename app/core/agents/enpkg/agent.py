import os

from langchain.agents import AgentExecutor, create_openai_tools_agent

from app.core.utils import get_module_prefix, import_tools

from app.core.session import setup_logger

from .prompt import CHAT_PROMPT, MODEL_CHOICE
from .tool_pubchem import pubchem_lookup_tool, pubchem_compound_info_tool
from .tool_chembl_activity import chembl_activity_search_tool
from .tool_kegg import kegg_link_tool, kegg_pathway_list_tool
from .tool_uniprot import uniprot_search_tool
from .tool_gnps_extended import gnps_smiles_resolver_tool, mass_spectrum_search_tool


logger = setup_logger(__name__)

# Bio API tool instances (UPGRADE_PLAN_v2) that must always be bound to the
# LLM, in addition to whatever import_tools discovers in this directory.
BIO_API_TOOLS = [
    pubchem_lookup_tool,
    pubchem_compound_info_tool,
    chembl_activity_search_tool,
    kegg_link_tool,
    kegg_pathway_list_tool,
    uniprot_search_tool,
    gnps_smiles_resolver_tool,
    mass_spectrum_search_tool,
]


def create_agent(llms, graph, openai_key, llm_instance=None) -> AgentExecutor:
    logger.info("Creating agent with tools...")
    directory = os.path.dirname(__file__)
    module_prefix = get_module_prefix(__name__)

    tool_parameters = {
        "openai_key": openai_key,
    }

    tools = import_tools(directory, module_prefix, **tool_parameters)

    # Append the bio API tool instances, skipping any whose module was already
    # picked up by import_tools (dedupe by tool name to avoid double binding).
    existing_names = {tool.name for tool in tools}
    for bio_tool in BIO_API_TOOLS:
        if bio_tool.name not in existing_names:
            tools.append(bio_tool)
            existing_names.add(bio_tool.name)

    try:
        model_to_use = llm_instance if llm_instance is not None else llms[MODEL_CHOICE]
        agent = create_openai_tools_agent(model_to_use, tools, CHAT_PROMPT)
        executor = AgentExecutor(agent=agent, tools=tools)
        logger.info(f"Agent created successfully with {len(tools)} tools.")
        return executor
    except Exception as e:
        logger.error("Failed to create agent", exc_info=True)
        raise

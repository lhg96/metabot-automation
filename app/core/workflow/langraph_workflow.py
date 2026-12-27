# langchain imports for agent and prompt handling
import functools
import os

import operator
from typing import (
    Annotated,
    Any,
    Dict,
    NoReturn,
    Sequence,
    TypedDict,
    Literal,
    Optional,
    Tuple,
)
import pickle
from pathlib import Path

from langchain.schema import HumanMessage
from langchain.agents import AgentExecutor
from langchain_core.messages import BaseMessage, HumanMessage
from langgraph.graph import StateGraph

from app.core.memory.database_manager import memory_database, tools_database
from app.core.session import create_user_session
from app.core.utils import load_config, setup_logger
from app.core.graph_management.RdfGraphCustom import RdfGraph
from app.core.agents.agents_factory import create_all_agents
from app.core.llm_handler import llm_creation

logger = setup_logger(__name__)
parent_dir = Path(__file__).resolve().parent.parent.parent
graph_path = parent_dir / "graphs" / "graph.pkl"


class AgentState(TypedDict):
    # The annotation tells the graph that new messages will always
    # be added to the current states
    messages: Annotated[Sequence[BaseMessage], operator.add]
    # The 'next' field indicates where to route to next
    next: str
    # --- MetaboT-Automation extensions ---
    # structured JSON extracted from the uploaded request document / MS data (FileParser)
    parsed_request: dict
    # ko -> en/ontology entity mappings applied during entity resolution
    korean_mappings: list
    # final markdown report produced by ReportGenerator
    report: str

# def link_kg_database(endpoint_url: str):
#     """
#     Checks if an RDF graph is already created, and if not, it initializes and saves a new RDF graph object using a specified endpoint URL.

#     Returns:
#         RdfGraph: An RDF graph object.
#     """

#     graph_path = parent_dir / "graphs" / "graph.pkl"

#     # check if the graph is already created if not create it.
#     try:
#         with open(graph_path, "rb") as input_file:
#             graph = pickle.load(input_file)
#             # logger.info(f"schema: {graph.get_schema}")
#             return graph
#     except FileNotFoundError:
#         pass

#     # Initialize the RdfGraph object with the given endpoint and the standard set to 'rdf'
#     graph = RdfGraph(query_endpoint=endpoint_url, standard="rdf")

#     with open(graph_path, "wb") as output_file:
#         pickle.dump(graph, output_file)
#     # logger.info(f"schema: {graph.get_schema}")
#     return graph
def link_kg_database(endpoint_url: str, auth: Optional[Tuple[str, str]] = None):
    """
    Checks if an RDF graph is already created, and if not, it initializes and saves a new RDF graph object using a specified endpoint URL.
    
    Args:
        endpoint_url (str): The URL of the SPARQL endpoint.
        auth (Optional[Tuple[str, str]]): Optional tuple of (username, password) for authentication.
            If not provided, will try to use SPARQL_USERNAME and SPARQL_PASSWORD from environment.

    Returns:
        RdfGraph: An RDF graph object.
    """

    # Try to get authentication from environment if not provided
    if auth is None:
        username = os.getenv("SPARQL_USERNAME")
        password = os.getenv("SPARQL_PASSWORD")
        if username and password:
            auth = (username, password)

    # check if the graph is already created if not create it.
    try:
        with open(graph_path, "rb") as input_file:
            graph = pickle.load(input_file)
            # logger.info(f"schema: {graph.get_schema}")
            return graph
    except FileNotFoundError:
        pass

    # Initialize the RdfGraph object with the given endpoint and the standard set to 'rdf'
    graph = RdfGraph(query_endpoint=endpoint_url, standard="rdf", auth=auth)

    with open(graph_path, "wb") as output_file:
        pickle.dump(graph, output_file)
    # logger.info(f"schema: {graph.get_schema}")
    return graph


def create_workflow(
    models: Dict,
    session_id: Optional[str] = None,
    endpoint_url: Optional[str] = None,
    evaluation=bool,
    api_key: Optional[str] = None
) -> StateGraph:
    """
    Create a unified workflow that internally manages agents, models, and graphs.
    This function combines the functionality previously split across different files.

    Args:
        models (Dict): Dictionary of language models to use
        session_id (Optional[str]): Session ID for memory management
        endpoint_url (Optional[str]): URL for the knowledge graph endpoint
        evaluation (bool): Whether to run in evaluation mode
        api_key (Optional[str]): OpenAI API key for model creation (if needed)

    Returns:
        StateGraph: The compiled workflow
    """
    # Initialize the graph
    if endpoint_url is None:
        endpoint_url = os.environ.get("KG_ENDPOINT_URL")
    
    graph = link_kg_database(endpoint_url)
    
    # Create agents with the initialized components
    agents = create_all_agents(
        llms=models,
        graph=graph,
        openai_key=api_key,
        session_id=session_id
    )

    # Initialize workflow
    workflow = StateGraph(AgentState)

    # Load configuration
    config = load_config()

    # Add nodes to the workflow based on JSON configuration
    for node_config in config["agents"]:
        node_id = node_config["name"]
        if node_id == "FileParser_agent":
            node = functools.partial(file_parser_node, agent=agents[node_id], name=node_id)
        elif node_id == "ReportGenerator":
            node = functools.partial(
                report_generator_node,
                agent=agents[node_id],
                name=node_id,
                session_id=session_id,
            )
        elif node_id != "supervisor":
            node = functools.partial(agent_node, agent=agents[node_id], name=node_id)
        else:
            node = agents["supervisor"]
        workflow.add_node(node_id, node)

    # Add static edges based on JSON configuration
    for edge in config["edges"]:
        workflow.add_edge(edge["source"], edge["target"])

    # Add conditional edges based on JSON configuration
    for cond_edge in config["conditional_edges"]:
        if cond_edge["source"] == "supervisor":
            workflow.add_conditional_edges(
                cond_edge["source"],
                lambda x: x["next"],
                {
                    target["condition_value"]: target["target"]
                    for target in cond_edge["targets"]
                },
            )

        if cond_edge["source"] == "Validator":
            workflow.add_conditional_edges(
                cond_edge["source"],
                router,
                {
                    target["condition_value"]: target["target"]
                    for target in cond_edge["targets"]
                },
            )

        elif cond_edge["source"] == "Entry_Agent":
            workflow.add_conditional_edges(
                cond_edge["source"],
                router_entry,
                {
                    target["condition_value"]: target["target"]
                    for target in cond_edge["targets"]
                },
            )


    try:
        db_manager = tools_database()
        db_manager.initialize_db()
    except Exception as e:
        logger.warning(f"Database initialization failed: {e}")

    # Set entry point
    workflow.set_entry_point(config.get("entry_point", "FileParser_agent"))

    # Compile workflow based on mode
    if evaluation == True:
        app = workflow.compile()

    else:
        memory = memory_database()
        app = workflow.compile(checkpointer=memory)

    return app

def agent_node(state, agent, name: str) -> Dict[str, Any]:
    """Execute an agent node in the workflow."""
    result = agent.invoke(state)
    return {"messages": [HumanMessage(content=result["output"], name=name)]}


# --- MetaboT-Automation: structured nodes -----------------------------------
import json as _json
import re as _re


def file_parser_node(state, agent, name: str = "FileParser_agent") -> Dict[str, Any]:
    """Run the FileParser agent and extract its structured JSON into state.parsed_request."""
    result = agent.invoke(state)
    output = result["output"]
    parsed: dict = {}
    match = _re.search(r"PARSED_REQUEST_JSON:\s*(\{.*\})", output, _re.DOTALL)
    if match:
        raw = match.group(1).strip()
        raw = _re.sub(r"^```(?:json)?|```$", "", raw, flags=_re.MULTILINE).strip()
        try:
            parsed = _json.loads(raw)
        except Exception as exc:
            parsed = {"parse_error": str(exc), "raw": raw[:2000]}
    else:
        parsed = {"parse_error": "PARSED_REQUEST_JSON block not found", "raw": output[:2000]}
    return {"messages": [HumanMessage(content=output, name=name)], "parsed_request": parsed}


def _extract_identified_compounds(state: Dict[str, Any]) -> list:
    """보고서 생성 전 상태에서 동정 화합물 후보를 추출한다 (KB 축적·검색 쿼리용).

    우선순위: parsed_request.detected_metabolites > korean_mappings의 영어 매핑.
    문자열/딕셔너리 형태 모두 허용하며, 실패해도 항상 리스트를 반환한다.
    """
    compounds: list = []
    try:
        parsed = state.get("parsed_request") or {}
        detected = parsed.get("detected_metabolites") or []
        for item in detected:
            if isinstance(item, dict):
                name = item.get("name") or item.get("compound_name") or ""
                entry = dict(item)
                entry.setdefault("name", name)
                if name:
                    compounds.append(entry)
            elif isinstance(item, str) and item.strip():
                compounds.append({"name": item.strip()})
        if not compounds:
            for mapping in state.get("korean_mappings") or []:
                if isinstance(mapping, dict):
                    english = mapping.get("english") or mapping.get("en") or ""
                    if english.strip():
                        compounds.append(
                            {
                                "name": english.strip(),
                                "korean": mapping.get("korean") or mapping.get("ko") or "",
                                "chebi_id": mapping.get("ontology_id") or "",
                            }
                        )
    except Exception as exc:
        logger.warning("identified compounds extraction failed (ignored): %s", exc)
    return compounds


def _build_kb_context(state: Dict[str, Any], compounds: list) -> str:
    """보고서 생성 전 KB(RAG) 검색 컨텍스트를 만든다. 실패/비활성 시 빈 문자열."""
    try:
        from app.core.kb import KnowledgeBaseRetriever

        retriever = KnowledgeBaseRetriever()
        if not retriever.available:
            return ""
        query_terms = [c.get("name", "") for c in compounds if c.get("name")]
        parsed = state.get("parsed_request") or {}
        objective = (parsed.get("research_objective") or "").strip()
        query = " ".join([objective] + query_terms).strip()
        if not query:
            messages = state.get("messages") or []
            if messages:
                query = getattr(messages[0], "content", "") or ""
        if not query:
            return ""
        docs = retriever.search(query, k=6)
        context = retriever.format_context(docs)
        if context:
            logger.info("KB 컨텍스트 주입: %d자 (질문: %s...)", len(context), query[:80])
        return context
    except Exception as exc:
        logger.warning("KB context retrieval failed (ignored): %s", exc)
        return ""


def _ingest_report_to_kb(state, session_id, question, compounds, report_text) -> None:
    """생성된 보고서를 KB에 축적한다. 절대 워크플로를 실패시키지 않는다."""
    try:
        from app.core.kb import KnowledgeBaseStore, ingest_analysis_result

        store = KnowledgeBaseStore()
        ingest_analysis_result(
            store,
            session_id=session_id or "unknown-session",
            question=question,
            identified_compounds=compounds,
            report_md=report_text,
        )
    except Exception as exc:
        logger.warning("KB accumulation failed (ignored): %s", exc)


def report_generator_node(state, agent, name: str = "ReportGenerator", session_id: str = None) -> Dict[str, Any]:
    """Run the ReportGenerator agent, persist the markdown report to the session dir and
    store it in state.report."""
    compounds = _extract_identified_compounds(state)
    kb_context = _build_kb_context(state, compounds)
    agent_state = dict(state)
    if kb_context:
        agent_state["kb_context"] = kb_context
        agent_state["messages"] = list(state.get("messages") or []) + [
            HumanMessage(
                content=(
                    "[축적된 지식베이스 컨텍스트 — 과거 분석·논문·온톨로지 매핑]\n"
                    f"{kb_context}"
                ),
                name="KnowledgeBase",
            )
        ]

    result = agent.invoke(agent_state)
    report_text = result["output"].strip()
    saved_path = None
    if session_id:
        try:
            session_dir = create_user_session(session_id, user_session_dir=True)
            report_path = session_dir / "final_report.md"
            report_path.write_text(report_text, encoding="utf-8")
            saved_path = str(report_path)
        except Exception as exc:
            logger.warning(f"Could not persist report file: {exc}")
    # KB 축적 훅 (UPGRADE_PLAN_v2 §2.2): 비활성/실패 시 조용히 통과
    question = (state.get("parsed_request") or {}).get("research_objective") or ""
    if not question:
        messages = state.get("messages") or []
        if messages:
            question = getattr(messages[0], "content", "") or ""
    _ingest_report_to_kb(state, session_id, question, compounds, report_text)
    message = report_text
    if saved_path:
        message += f"\n\n[보고서 저장 경로: {saved_path}]"
    return {"messages": [HumanMessage(content=message, name=name)], "report": report_text}

def router(state) -> Literal["supervisor", "__end__"]:
    """Route messages based on validation results."""
    messages = state["messages"]
    last_message = messages[-1]

    if "The question is valid" in last_message.content:
        return "supervisor"
    return "__end__"

def router_entry(state) -> Literal["supervisor", "Validator"]:
    """Route entry messages to appropriate handlers."""
    messages = state["messages"]
    last_message = messages[-1]

    if "Calling the supervisor" in last_message.content:
        return "supervisor"
    return "Validator"

def process_workflow(app: StateGraph, question: str, thread_id: int = 1) -> NoReturn:
    """Process a workflow with the given question."""
    try:
        for s in app.stream(
            {
                "messages": [
                    HumanMessage(content=question)
                ]
            },
            {
                "configurable": {"thread_id": thread_id}
            },
        ):
            if "__end__" not in s:
                logger.info(s)
                logger.info("----")
    except Exception as e:
        logger.error(f"An error occurred: {e}", exc_info=True)


"""Tests verifying that the 8 bio API tool instances are bound in enpkg.create_agent.

All LLM interaction is mocked (fake model + fake agent factory) and no external
network calls are made. Run with::

    venv/bin/python -m pytest app/core/agents/enpkg/tests_bio_tools/test_registration.py -v
"""

import app.core.agents.enpkg.agent as enpkg_agent


class FakeModel:
    """Minimal stand-in for a chat model; never invoked for real."""


def _fake_import_tools_factory(extra_tools):
    def fake_import_tools(directory, module_prefix, **kwargs):
        return list(extra_tools)

    return fake_import_tools


def _create_agent_with_mocks(monkeypatch, extra_tools=None):
    captured = {}

    monkeypatch.setattr(
        enpkg_agent,
        "import_tools",
        _fake_import_tools_factory(extra_tools or []),
    )
    monkeypatch.setattr(
        enpkg_agent,
        "create_openai_tools_agent",
        lambda model, tools, prompt: captured.update(
            agent_model=model, agent_tools=tools
        )
        or "agent",
    )
    monkeypatch.setattr(
        enpkg_agent,
        "AgentExecutor",
        lambda agent, tools: captured.update(executor_tools=tools) or "executor",
    )

    executor = enpkg_agent.create_agent(
        llms={enpkg_agent.MODEL_CHOICE: FakeModel()},
        graph="graph",
        openai_key="test-key",
        llm_instance=FakeModel(),
    )
    return executor, captured


EXPECTED_TOOL_NAMES = [
    "PUBCHEM_LOOKUP",
    "PUBCHEM_COMPOUND_INFO",
    "CHEMBL_ACTIVITY_SEARCH",
    "KEGG_LINK",
    "KEGG_PATHWAY_LIST",
    "UNIPROT_SEARCH",
    "SMILES_RESOLVER",
    "MASS_SPECTRUM_SEARCH",
]


def test_all_8_bio_tools_bound_to_agent(monkeypatch):
    executor, captured = _create_agent_with_mocks(monkeypatch)

    assert executor == "executor"
    bound_names = [tool.name for tool in captured["executor_tools"]]
    for expected in EXPECTED_TOOL_NAMES:
        assert expected in bound_names, f"{expected} not bound to the agent"
    # The same tool list must be handed to the agent constructor.
    assert captured["agent_tools"] is captured["executor_tools"]


def test_bio_tools_are_module_level_instances(monkeypatch):
    _, captured = _create_agent_with_mocks(monkeypatch)

    bound = {tool.name: tool for tool in captured["executor_tools"]}
    for attr, name in [
        ("pubchem_lookup_tool", "PUBCHEM_LOOKUP"),
        ("pubchem_compound_info_tool", "PUBCHEM_COMPOUND_INFO"),
        ("chembl_activity_search_tool", "CHEMBL_ACTIVITY_SEARCH"),
        ("kegg_link_tool", "KEGG_LINK"),
        ("kegg_pathway_list_tool", "KEGG_PATHWAY_LIST"),
        ("uniprot_search_tool", "UNIPROT_SEARCH"),
        ("gnps_smiles_resolver_tool", "SMILES_RESOLVER"),
        ("mass_spectrum_search_tool", "MASS_SPECTRUM_SEARCH"),
    ]:
        module_instance = getattr(enpkg_agent, attr)
        assert bound[name] is module_instance, (
            f"{name} bound to the agent is not the module-level instance"
        )


def test_no_duplicate_tool_bindings(monkeypatch):
    _, captured = _create_agent_with_mocks(monkeypatch)

    bound_names = [tool.name for tool in captured["executor_tools"]]
    assert len(bound_names) == len(set(bound_names))


def test_import_tools_discovered_tools_are_kept(monkeypatch):
    class FakeDiscoveredTool:
        name = "DISCOVERED_TOOL"

    executor, captured = _create_agent_with_mocks(
        monkeypatch, extra_tools=[FakeDiscoveredTool()]
    )

    assert executor == "executor"
    bound_names = [tool.name for tool in captured["executor_tools"]]
    assert "DISCOVERED_TOOL" in bound_names
    for expected in EXPECTED_TOOL_NAMES:
        assert expected in bound_names


def test_bio_tool_instances_are_base_tools():
    from langchain.tools import BaseTool

    for attr in [
        "pubchem_lookup_tool",
        "pubchem_compound_info_tool",
        "chembl_activity_search_tool",
        "kegg_link_tool",
        "kegg_pathway_list_tool",
        "uniprot_search_tool",
        "gnps_smiles_resolver_tool",
        "mass_spectrum_search_tool",
    ]:
        tool = getattr(enpkg_agent, attr)
        assert isinstance(tool, BaseTool), f"{attr} is not a BaseTool"

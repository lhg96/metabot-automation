"""Tests for the federated SPARQL fallback (ENPKG -> ChEBI -> Wikidata).

``SPARQLWrapper`` is mocked so no real network traffic happens. Run with::

    venv/bin/python -m pytest app/core/tests/test_federated_sparql.py -v
"""

import pytest
import requests

from app.core.agents.sparql import tool_sparql


def _construct_tool(**kwargs):
    return tool_sparql.GraphSparqlQAChain.model_construct(**kwargs)


class FakeSPARQLWrapper:
    """Records per-endpoint queries and replays scripted results."""

    script = {}
    calls = []

    def __init__(self, endpoint_url):
        self.endpoint_url = endpoint_url
        self._query = None
        FakeSPARQLWrapper.calls.append(endpoint_url)

    def setQuery(self, query):
        self._query = query

    def setReturnFormat(self, fmt):
        self.return_format = fmt

    def setTimeout(self, timeout):
        self.timeout = timeout

    def query(self):
        outer = self

        class _Result:
            def convert(self):
                handler = FakeSPARQLWrapper.script.get(outer.endpoint_url)
                if callable(handler):
                    return handler(outer._query)
                return handler

        return _Result()


@pytest.fixture
def mock_sparqlwrapper(monkeypatch):
    FakeSPARQLWrapper.calls = []
    FakeSPARQLWrapper.script = {}
    monkeypatch.setattr(tool_sparql, "SPARQLWrapper", FakeSPARQLWrapper)
    monkeypatch.setattr(
        requests, "get", lambda *a, **k: (_ for _ in ()).throw(
            AssertionError("Real network access attempted during tests")
        )
    )
    return FakeSPARQLWrapper


def _bindings_response(rows):
    return {"results": {"bindings": rows}}


CHEBI_URL = "https://rdf.ebi.ac.uk/sparql/chebi"
WIKIDATA_URL = "https://query.wikidata.org/sparql"


def test_chebi_fallback_when_enpkg_empty(mock_sparqlwrapper):
    mock_sparqlwrapper.script = {
        CHEBI_URL: _bindings_response(
            [{"compound": {"value": "http://purl.obolibrary.org/obo/CHEBI_15416"}}]
        ),
    }
    tool = _construct_tool(graph=object())
    results, fallback_used = tool.run_federated_fallback(
        question="Find reserpine data",
        entities="reserpine has the CHEBI IRI http://purl.obolibrary.org/obo/CHEBI_15416",
    )

    assert fallback_used == "chebi"
    assert results["results"]["bindings"][0]["compound"]["value"].endswith("15416")
    # Only the ChEBI endpoint was contacted (Wikidata never needed).
    assert mock_sparqlwrapper.calls == [CHEBI_URL]


def test_search_term_extracted_from_entities(mock_sparqlwrapper):
    captured_queries = {}

    def record_chebi_query(query):
        captured_queries[CHEBI_URL] = query
        return _bindings_response([{"name": {"value": "reserpine"}}])

    mock_sparqlwrapper.script = {CHEBI_URL: record_chebi_query}
    tool = _construct_tool(graph=object())
    tool.run_federated_fallback(
        question="Find reserpine data",
        entities="reserpine has the CHEBI IRI http://purl.obolibrary.org/obo/CHEBI_15416",
    )

    sent = captured_queries[CHEBI_URL]
    assert "reserpine" in sent  # term taken from the entity name
    assert "obo/chebi" in sent  # ChEBI-specific template
    assert "ns1:" not in sent  # ENPKG schema query was not reused


def test_wikidata_fallback_when_chebi_empty(mock_sparqlwrapper):
    mock_sparqlwrapper.script = {
        CHEBI_URL: _bindings_response([]),
        WIKIDATA_URL: _bindings_response(
            [{"compoundLabel": {"value": "reserpine"}}]
        ),
    }
    tool = _construct_tool(graph=object())
    results, fallback_used = tool.run_federated_fallback(
        question="reserpine", entities=""
    )

    assert fallback_used == "wikidata"
    assert results["results"]["bindings"][0]["compoundLabel"]["value"] == "reserpine"
    assert mock_sparqlwrapper.calls == [CHEBI_URL, WIKIDATA_URL]


def test_endpoint_specific_templates_exist():
    tool = _construct_tool(graph=object())
    templates = tool.FALLBACK_QUERY_TEMPLATES

    # Templates are endpoint-specific and distinct from each other and from
    # the ENPKG schema query style (ns1:/ns2: predicates).
    assert set(templates.keys()) == {"chebi", "wikidata"}
    assert templates["chebi"] != templates["wikidata"]
    assert "ns1:" not in templates["chebi"]
    assert "ns1:" not in templates["wikidata"]
    assert "obo/chebi" in templates["chebi"]
    assert "wikidata.org/prop/direct" in templates["wikidata"]


def test_all_fallbacks_fail_returns_error_json(mock_sparqlwrapper, monkeypatch):
    # Every endpoint raises during the HTTP call: convert() never succeeds.
    def raise_on_convert(query):
        raise ConnectionError("endpoint down")

    mock_sparqlwrapper.script = {CHEBI_URL: raise_on_convert, WIKIDATA_URL: raise_on_convert}

    tool = _construct_tool(graph=object())
    results, fallback_used = tool.run_federated_fallback(
        question="reserpine", entities="reserpine"
    )

    assert results is None
    assert fallback_used is None
    assert mock_sparqlwrapper.calls == [CHEBI_URL, WIKIDATA_URL]


def test_fallback_exception_swallowed_per_endpoint(mock_sparqlwrapper):
    def raise_for_chebi(query):
        raise TimeoutError("chebi timeout")

    mock_sparqlwrapper.script = {
        CHEBI_URL: raise_for_chebi,
        WIKIDATA_URL: _bindings_response(
            [{"compoundLabel": {"value": "caffeic acid"}}]
        ),
    }
    tool = _construct_tool(graph=object())
    results, fallback_used = tool.run_federated_fallback(
        question="caffeic acid", entities=""
    )

    assert fallback_used == "wikidata"
    assert results is not None


def test_run_marks_fallback_used_in_result(mock_sparqlwrapper, monkeypatch):
    """Integration through _run: ENPKG 0 rows -> ChEBI fallback marks result."""

    class FakeGraph:
        def get_schema(self):
            return "schema"

        def query(self, sparql):
            return []  # ENPKG returns 0 rows (also after regeneration)

    class FakeChain:
        def __init__(self, llm=None, prompt=None):
            pass

        def run(self, inputs):
            return "SELECT ?x WHERE { ?x ns1:fake ?y }"

    monkeypatch.setattr(tool_sparql, "LLMChain", FakeChain)
    monkeypatch.setattr(
        tool_sparql.GraphSparqlQAChain,
        "search_nodes",
        lambda self, query: [],
    )
    monkeypatch.setattr(
        tool_sparql.GraphSparqlQAChain,
        "find_similar_query",
        lambda self, query: {"query": ""},
    )

    def chebi_handler(query):
        assert "obo/chebi" in query  # endpoint-specific template, not ENPKG SPARQL
        return _bindings_response([{"name": {"value": "reserpine"}}])

    mock_sparqlwrapper.script = {CHEBI_URL: chebi_handler}

    tool = _construct_tool(
        graph=FakeGraph(),
        session_id="session-test",
        sparql_generation_select_chain=FakeChain(),
        sparql_improvement_chain=FakeChain(),
    )
    output = tool._run(
        question="reserpine data",
        entities="reserpine has the CHEBI IRI http://purl.obolibrary.org/obo/CHEBI_15416",
    )

    inner = output["result"]
    assert inner.get("fallback_used") == "chebi"
    assert inner.get("fallback_endpoint") == CHEBI_URL
    assert "fallback" in inner.get("note", "").lower()
    assert inner["result"][0]["name"]["value"] == "reserpine"


def test_run_returns_error_json_when_all_fallbacks_fail(
    mock_sparqlwrapper, monkeypatch
):
    class FakeGraph:
        def get_schema(self):
            return "schema"

        def query(self, sparql):
            return []

    class FakeChain:
        def __init__(self, llm=None, prompt=None):
            pass

        def run(self, inputs):
            return "SELECT ?x WHERE { ?x ns1:fake ?y }"

    monkeypatch.setattr(tool_sparql, "LLMChain", FakeChain)
    monkeypatch.setattr(
        tool_sparql.GraphSparqlQAChain,
        "search_nodes",
        lambda self, query: [],
    )
    monkeypatch.setattr(
        tool_sparql.GraphSparqlQAChain,
        "find_similar_query",
        lambda self, query: {"query": ""},
    )

    mock_sparqlwrapper.script = {
        CHEBI_URL: _bindings_response([]),
        WIKIDATA_URL: _bindings_response([]),
    }

    tool = _construct_tool(
        graph=FakeGraph(),
        session_id="session-test",
        sparql_generation_select_chain=FakeChain(),
        sparql_improvement_chain=FakeChain(),
    )
    output = tool._run(question="reserpine", entities="reserpine")

    inner = output["result"]
    assert "error" in inner
    assert "fallback" in inner["error"].lower()
    assert "chebi" in inner["error"].lower()
    assert "wikidata" in inner["error"].lower()

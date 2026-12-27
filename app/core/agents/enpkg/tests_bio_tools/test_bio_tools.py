"""Unit tests for the bio API BaseTool suite (no real network calls).

All HTTP traffic is mocked via monkeypatching ``requests.get`` so the tests
run fully offline. Run with::

    venv/bin/python -m pytest app/core/agents/enpkg/tests_bio_tools -v
"""

import json
from unittest.mock import MagicMock

import pytest
import requests

from app.core.agents.enpkg.tool_chembl_activity import (
    ChEMBLActivitySearchTool,
    chembl_activity_search_tool,
)
from app.core.agents.enpkg.tool_gnps_extended import (
    MassSpectrumSearchTool,
    SMILESResolverTool,
    gnps_smiles_resolver_tool,
    mass_spectrum_search_tool,
)
from app.core.agents.enpkg.tool_kegg import (
    KEGLinkTool,
    KEGGPathwayListTool,
    kegg_link_tool,
    kegg_pathway_list_tool,
)
from app.core.agents.enpkg.tool_pubchem import (
    PubChemCompoundInfoTool,
    PubChemLookupTool,
    pubchem_compound_info_tool,
    pubchem_lookup_tool,
)
from app.core.agents.enpkg.tool_uniprot import (
    UniProtSearchTool,
    uniprot_search_tool,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def make_response(status_code=200, json_data=None, text=""):
    """Build a mock ``requests.Response``."""
    response = MagicMock(spec=requests.Response)
    response.status_code = status_code
    response.text = text
    if json_data is not None:
        response.json.return_value = json_data
    else:
        response.json.side_effect = json.JSONDecodeError("no json", "", 0)
    if status_code >= 400:
        response.raise_for_status.side_effect = requests.HTTPError(
            f"{status_code} error", response=response
        )
    else:
        response.raise_for_status.return_value = None
    return response


@pytest.fixture
def no_network(monkeypatch):
    """Block any real network access by failing every requests.get call."""
    def _fail(*args, **kwargs):
        raise AssertionError("Real network access attempted during tests")

    monkeypatch.setattr(requests, "get", _fail)


# ---------------------------------------------------------------------------
# Module-level instances (export style)
# ---------------------------------------------------------------------------


def test_module_level_instances(no_network):
    assert isinstance(pubchem_lookup_tool, PubChemLookupTool)
    assert isinstance(pubchem_compound_info_tool, PubChemCompoundInfoTool)
    assert isinstance(chembl_activity_search_tool, ChEMBLActivitySearchTool)
    assert isinstance(kegg_link_tool, KEGLinkTool)
    assert isinstance(kegg_pathway_list_tool, KEGGPathwayListTool)
    assert isinstance(uniprot_search_tool, UniProtSearchTool)
    assert isinstance(gnps_smiles_resolver_tool, SMILESResolverTool)
    assert isinstance(mass_spectrum_search_tool, MassSpectrumSearchTool)


# ---------------------------------------------------------------------------
# PubChemLookupTool
# ---------------------------------------------------------------------------


def test_pubchem_lookup_by_name(monkeypatch):
    captured = {}

    def fake_get(url, **kwargs):
        captured["url"] = url
        captured["kwargs"] = kwargs
        return make_response(
            json_data={"IdentifierList": {"CID": [257054, 44256900]}}
        )

    monkeypatch.setattr(requests, "get", fake_get)
    result = json.loads(pubchem_lookup_tool._run("reserpine"))

    assert "/compound/name/reserpine/cids/JSON" in captured["url"]
    assert captured["kwargs"]["timeout"] == 15
    assert "User-Agent" in captured["kwargs"]["headers"]
    assert result["cids"] == [257054, 44256900]


def test_pubchem_lookup_by_inchikey(monkeypatch):
    captured = {}

    def fake_get(url, **kwargs):
        captured["url"] = url
        return make_response(json_data={"IdentifierList": {"CID": [257054]}})

    monkeypatch.setattr(requests, "get", fake_get)
    result = json.loads(
        pubchem_lookup_tool._run("QWITJSONWJHPRQ-ZDUSSCGKSA-N")
    )

    assert "/compound/inchikey/" in captured["url"]
    assert result["cids"] == [257054]


def test_pubchem_lookup_no_result(monkeypatch):
    monkeypatch.setattr(
        requests,
        "get",
        lambda url, **kwargs: make_response(
            json_data={"IdentifierList": {"CID": []}}
        ),
    )
    result = json.loads(pubchem_lookup_tool._run("notarealcompound"))
    assert "error" in result


def test_pubchem_lookup_request_exception(monkeypatch):
    def fake_get(url, **kwargs):
        raise requests.ConnectionError("boom")

    monkeypatch.setattr(requests, "get", fake_get)
    result = json.loads(pubchem_lookup_tool._run("reserpine"))
    assert "error" in result


def test_pubchem_lookup_http_error(monkeypatch):
    monkeypatch.setattr(
        requests,
        "get",
        lambda url, **kwargs: make_response(status_code=404, text="Not Found"),
    )
    result = json.loads(pubchem_lookup_tool._run("reserpine"))
    assert "error" in result


# ---------------------------------------------------------------------------
# PubChemCompoundInfoTool
# ---------------------------------------------------------------------------


def test_pubchem_compound_info_success(monkeypatch):
    captured = {}

    def fake_get(url, **kwargs):
        captured["url"] = url
        return make_response(
            json_data={
                "PropertyTable": {
                    "Properties": [
                        {
                            "CID": 257054,
                            "MolecularFormula": "C33H40N2O9",
                            "MolecularWeight": "608.68",
                            "IUPACName": "methyl ...",
                        }
                    ]
                }
            }
        )

    monkeypatch.setattr(requests, "get", fake_get)
    result = json.loads(pubchem_compound_info_tool._run(257054))

    assert "/compound/cid/257054/property/" in captured["url"]
    assert result["properties"]["MolecularFormula"] == "C33H40N2O9"


def test_pubchem_compound_info_unexpected_format(monkeypatch):
    monkeypatch.setattr(
        requests,
        "get",
        lambda url, **kwargs: make_response(json_data={"unexpected": True}),
    )
    result = json.loads(pubchem_compound_info_tool._run(123))
    assert "error" in result


# ---------------------------------------------------------------------------
# ChEMBLActivitySearchTool
# ---------------------------------------------------------------------------


def test_chembl_activity_success(monkeypatch):
    captured = {}

    def fake_get(url, **kwargs):
        captured["url"] = url
        captured["params"] = kwargs.get("params")
        captured["kwargs"] = kwargs
        return make_response(
            json_data={
                "activities": [
                    {
                        "molecule_chembl_id": "CHEMBL25",
                        "value": "5.4",
                        "units": "nM",
                        "canonical_smiles": "CCO",
                        "assay_chembl_id": "CHEMBL615117",
                    }
                ]
            }
        )

    monkeypatch.setattr(requests, "get", fake_get)
    result = json.loads(
        chembl_activity_search_tool._run("CHEMBL214", max_ic50_nm=100.0)
    )

    assert captured["url"].endswith("/activity.json")
    assert captured["params"]["target_chembl_id"] == "CHEMBL214"
    assert captured["params"]["activity_type"] == "IC50"
    assert captured["params"]["activity_value__lte"] == 100.0
    assert captured["params"]["limit"] == 25
    assert captured["kwargs"]["timeout"] == 30
    act = result["activities"][0]
    assert act["compound_chembl_id"] == "CHEMBL25"
    assert act["unit"] == "nM"
    assert act["smiles"] == "CCO"


def test_chembl_activity_empty(monkeypatch):
    monkeypatch.setattr(
        requests,
        "get",
        lambda url, **kwargs: make_response(json_data={"activities": []}),
    )
    result = json.loads(chembl_activity_search_tool._run("CHEMBL999999"))
    assert "error" in result


def test_chembl_activity_request_exception(monkeypatch):
    def fake_get(url, **kwargs):
        raise requests.Timeout("timed out")

    monkeypatch.setattr(requests, "get", fake_get)
    result = json.loads(chembl_activity_search_tool._run("CHEMBL214"))
    assert "error" in result


def test_chembl_activity_invalid_json(monkeypatch):
    monkeypatch.setattr(
        requests,
        "get",
        lambda url, **kwargs: make_response(text="<html>oops</html>"),
    )
    result = json.loads(chembl_activity_search_tool._run("CHEMBL214"))
    assert "error" in result


# ---------------------------------------------------------------------------
# KEGLinkTool
# ---------------------------------------------------------------------------


def test_kegg_link_by_compound_id(monkeypatch):
    calls = []

    def fake_get(url, **kwargs):
        calls.append(url)
        if "/link/pathway/" in url:
            return make_response(
                text="cpd:C00389\tpath:map00340\n"
                     "cpd:C00389\tpath:map01100\n"
            )
        if "/list/pathway:" in url:
            return make_response(
                text="path:map00340\tHistidine metabolism\n"
                     "path:map01100\tMetabolic pathways\n"
            )
        return make_response(status_code=404)

    monkeypatch.setattr(requests, "get", fake_get)
    result = json.loads(kegg_link_tool._run("C00389", org="map"))

    assert any("/link/pathway/C00389" in c for c in calls)
    assert len(result["pathways"]) == 2
    assert result["pathways"][0]["name"] == "Histidine metabolism"


def test_kegg_link_by_name_resolves_first(monkeypatch):
    calls = []

    def fake_get(url, **kwargs):
        calls.append(url)
        if "/find/compound/" in url:
            return make_response(text="C01469\tCaffeic acid\n")
        if "/link/pathway/" in url:
            return make_response(text="cpd:C01469\tpath:map00360\n")
        if "/list/pathway:" in url:
            return make_response(text="path:map00360\tPhenylalanine metabolism\n")
        return make_response(status_code=404)

    monkeypatch.setattr(requests, "get", fake_get)
    result = json.loads(kegg_link_tool._run("caffeic acid"))

    assert any("/find/compound/" in c for c in calls)
    assert result["compound"] == "C01469"
    assert result["pathways"][0]["pathway_id"] == "path:map00360"


def test_kegg_link_name_not_found(monkeypatch):
    monkeypatch.setattr(
        requests,
        "get",
        lambda url, **kwargs: make_response(text=""),
    )
    result = json.loads(kegg_link_tool._run("unknown molecule"))
    assert "error" in result


def test_kegg_link_no_pathways(monkeypatch):
    def fake_get(url, **kwargs):
        if "/link/pathway/" in url:
            return make_response(text="")
        return make_response(status_code=404)

    monkeypatch.setattr(requests, "get", fake_get)
    result = json.loads(kegg_link_tool._run("C00389"))
    assert "error" in result


def test_kegg_link_request_exception(monkeypatch):
    def fake_get(url, **kwargs):
        raise requests.ConnectionError("boom")

    monkeypatch.setattr(requests, "get", fake_get)
    result = json.loads(kegg_link_tool._run("C00389"))
    assert "error" in result


# ---------------------------------------------------------------------------
# KEGGPathwayListTool
# ---------------------------------------------------------------------------


def test_kegg_pathway_list_success(monkeypatch):
    captured = {}

    def fake_get(url, **kwargs):
        captured["url"] = url
        captured["kwargs"] = kwargs
        return make_response(
            text="path:hsa00010\tGlycolysis / Gluconeogenesis\n"
                 "path:hsa00020\tCitrate cycle (TCA cycle)\n"
        )

    monkeypatch.setattr(requests, "get", fake_get)
    result = json.loads(kegg_pathway_list_tool._run("hsa"))

    assert "list/pathway:hsa" in captured["url"]
    assert captured["kwargs"]["timeout"] == 15
    assert len(result["pathways"]) == 2
    assert result["pathways"][1]["name"] == "Citrate cycle (TCA cycle)"


def test_kegg_pathway_list_empty(monkeypatch):
    monkeypatch.setattr(
        requests,
        "get",
        lambda url, **kwargs: make_response(text=""),
    )
    result = json.loads(kegg_pathway_list_tool._run("hsa"))
    assert "error" in result


def test_kegg_pathway_list_http_error(monkeypatch):
    monkeypatch.setattr(
        requests,
        "get",
        lambda url, **kwargs: make_response(status_code=500, text="err"),
    )
    result = json.loads(kegg_pathway_list_tool._run("hsa"))
    assert "error" in result


# ---------------------------------------------------------------------------
# UniProtSearchTool
# ---------------------------------------------------------------------------


def _uniprot_payload():
    return {
        "results": [
            {
                "primaryAccession": "P02768",
                "uniProtkbId": "ALBU_HUMAN",
                "proteinDescription": {
                    "recommendedName": {"fullName": {"value": "Albumin"}}
                },
                "organism": {"scientificName": "Homo sapiens"},
                "comments": [
                    {
                        "commentType": "FUNCTION",
                        "texts": [{"value": "Serum albumin function"}],
                    }
                ],
            }
        ]
    }


def test_uniprot_search_success(monkeypatch):
    captured = {}

    def fake_get(url, **kwargs):
        captured["url"] = url
        captured["params"] = kwargs.get("params")
        captured["kwargs"] = kwargs
        return make_response(json_data=_uniprot_payload())

    monkeypatch.setattr(requests, "get", fake_get)
    result = json.loads(uniprot_search_tool._run("albumin", size=5))

    assert "rest.uniprot.org/uniprotkb/search" in captured["url"]
    assert captured["params"]["format"] == "json"
    assert captured["params"]["size"] == 5
    assert captured["kwargs"]["timeout"] == 30
    protein = result["proteins"][0]
    assert protein["accession"] == "P02768"
    assert protein["protein_name"] == "Albumin"
    assert protein["organism"] == "Homo sapiens"
    assert protein["function"] == "Serum albumin function"


def test_uniprot_search_no_results(monkeypatch):
    monkeypatch.setattr(
        requests,
        "get",
        lambda url, **kwargs: make_response(json_data={"results": []}),
    )
    result = json.loads(uniprot_search_tool._run("nothingmatches"))
    assert "error" in result


def test_uniprot_search_request_exception(monkeypatch):
    def fake_get(url, **kwargs):
        raise requests.ConnectionError("boom")

    monkeypatch.setattr(requests, "get", fake_get)
    result = json.loads(uniprot_search_tool._run("albumin"))
    assert "error" in result


def test_uniprot_search_unexpected_format(monkeypatch):
    monkeypatch.setattr(
        requests,
        "get",
        lambda url, **kwargs: make_response(json_data={"weird": 1}),
    )
    result = json.loads(uniprot_search_tool._run("albumin"))
    assert isinstance(result, dict)


# ---------------------------------------------------------------------------
# GNPS extended tools
# ---------------------------------------------------------------------------


def test_gnps_smiles_resolver_success(monkeypatch):
    captured = {}

    def fake_get(url, **kwargs):
        captured["url"] = url
        captured["params"] = kwargs.get("params")
        captured["kwargs"] = kwargs
        return make_response(text="XQLMNMVWBSJLNR-UHFFFAOYSA-N\n")

    monkeypatch.setattr(requests, "get", fake_get)
    result = json.loads(gnps_smiles_resolver_tool._run("CCO"))

    assert "structure.gnps2.org/inchikey" in captured["url"]
    assert captured["kwargs"]["timeout"] == 20
    assert result["InChIKey"] == "XQLMNMVWBSJLNR-UHFFFAOYSA-N"
    assert result["SMILES"] == "CCO"


def test_gnps_smiles_resolver_empty_response(monkeypatch):
    monkeypatch.setattr(
        requests,
        "get",
        lambda url, **kwargs: make_response(text=""),
    )
    result = json.loads(gnps_smiles_resolver_tool._run("CCO"))
    assert "error" in result


def test_gnps_smiles_resolver_request_exception(monkeypatch):
    def fake_get(url, **kwargs):
        raise requests.ConnectionError("boom")

    monkeypatch.setattr(requests, "get", fake_get)
    result = json.loads(gnps_smiles_resolver_tool._run("CCO"))
    assert "error" in result


def test_mass_spectrum_search_json_success(monkeypatch):
    captured = {}

    def fake_get(url, **kwargs):
        captured["url"] = url
        captured["params"] = kwargs.get("params")
        return make_response(
            json_data={"result": [{"spectrum_id": "CCMSLIB0000001"}]}
        )

    monkeypatch.setattr(requests, "get", fake_get)
    result = json.loads(
        mass_spectrum_search_tool._run(
            "XQLMNMVWBSJLNR", polarity="positive"
        )
    )

    assert "structure.gnps2.org" in captured["url"]
    assert captured["params"]["inchikey"] == "XQLMNMVWBSJLNR"
    assert captured["params"]["polarity"] == "Positive"
    assert result["entries"][0]["spectrum_id"] == "CCMSLIB0000001"


def test_mass_spectrum_search_non_json_payload(monkeypatch):
    monkeypatch.setattr(
        requests,
        "get",
        lambda url, **kwargs: make_response(text="some plain text payload"),
    )
    result = json.loads(mass_spectrum_search_tool._run("XQLMNMVWBSJLNR"))
    assert result.get("raw_response") == "some plain text payload"
    assert "note" in result


def test_mass_spectrum_search_empty_payload(monkeypatch):
    monkeypatch.setattr(
        requests,
        "get",
        lambda url, **kwargs: make_response(text=""),
    )
    result = json.loads(mass_spectrum_search_tool._run("XQLMNMVWBSJLNR"))
    assert "error" in result


def test_mass_spectrum_search_request_exception(monkeypatch):
    def fake_get(url, **kwargs):
        raise requests.Timeout("timed out")

    monkeypatch.setattr(requests, "get", fake_get)
    result = json.loads(mass_spectrum_search_tool._run("XQLMNMVWBSJLNR"))
    assert "error" in result


def test_mass_spectrum_search_http_error(monkeypatch):
    monkeypatch.setattr(
        requests,
        "get",
        lambda url, **kwargs: make_response(status_code=503, text="unavailable"),
    )
    result = json.loads(mass_spectrum_search_tool._run("XQLMNMVWBSJLNR"))
    assert "error" in result

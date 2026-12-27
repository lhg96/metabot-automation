"""GNPS extended tools.

기존 GNPS InChIKey 툴(tool_smiles.py)을 확장한 대량질 스펙트럼 조회.

Mass spectrum lookup via GNPS2/MassIVE services: convert SMILES to
InChIKey, and query spectral library entries defensively (the GNPS2
spectral endpoints may fail or change; all failures return an error JSON
string instead of raising).
"""

import json
from typing import Optional

import requests

from langchain.callbacks.manager import CallbackManagerForToolRun
from langchain.tools import BaseTool
from pydantic import BaseModel, Field

from app.core.session import setup_logger

logger = setup_logger(__name__)

GNPS2_BASE_URL = "https://structure.gnps2.org"
MASSIVE_BASE_URL = "https://massive.ucsd.edu"
REQUEST_TIMEOUT = 20
USER_AGENT = "metabot-automation/2.0 (bio-tools; GNPS2/MassIVE client)"


class SMILESInput(BaseModel):
    smiles: str = Field(
        description=(
            "A string containing the SMILES representation of a molecule. "
            "분자의 SMILES 문자열."
        )
    )


class SpectrumSearchInput(BaseModel):
    inchikey: str = Field(
        description=(
            "A full InChIKey (27 chars) or its first skeleton block "
            "(14 chars, recommended for spectral matching). "
            "스펙트럼 검색용 InChIKey(또는 첫 14자 skeleton)."
        )
    )
    polarity: str = Field(
        default="positive",
        description=(
            "Ionization polarity: 'positive' or 'negative' "
            "(default 'positive'). 이온화 극성."
        ),
    )


class SMILESResolverTool(BaseTool):
    """Convert a SMILES string to InChIKey using GNPS2."""

    name: str = "SMILES_RESOLVER"
    description: str = """
    SMILES 문자열을 InChIKey로 변환합니다 (GNPS2 API).
    PUBCHEM_LOOKUP이나 스펙트럼 검색 전 전처리로 사용하세요.
    Convert a SMILES string to InChIKey notation using the GNPS2 API.
    Use it as a preprocessing step before spectral or PubChem lookups.

    Args:
        smiles (str): A SMILES string, e.g. 'CC(=O)OC1=CC=CC=C1C(=O)O'.
    Returns:
        str: JSON string {'SMILES': ..., 'InChIKey': ...}, or {'error': ...}.
    """

    args_schema: type[BaseModel] = SMILESInput
    BASE_URL: str = GNPS2_BASE_URL

    def _run(
        self, smiles: str, run_manager: Optional[CallbackManagerForToolRun] = None
    ) -> str:
        url = f"{self.BASE_URL}/inchikey"
        params = {"smiles": smiles}
        try:
            logger.info("Requesting InChIKey from GNPS2 API with params %s", params)
            response = requests.get(
                url,
                params=params,
                headers={"User-Agent": USER_AGENT},
                timeout=REQUEST_TIMEOUT,
            )
            response.raise_for_status()

            inchikey = response.text.strip()
            if not inchikey:
                return json.dumps(
                    {"error": f"GNPS2 returned an empty InChIKey for {smiles}"}
                )

            logger.info("InChIKey response: %s", inchikey)
            return json.dumps({"SMILES": smiles, "InChIKey": inchikey})

        except requests.RequestException as e:
            logger.exception("GNPS2 request failed: %s", str(e))
            return json.dumps({"error": f"GNPS2 request failed: {str(e)}"})
        except (KeyError, IndexError) as e:
            logger.exception("Unexpected GNPS2 response format: %s", str(e))
            return json.dumps({"error": f"Unexpected response format: {str(e)}"})


class MassSpectrumSearchTool(BaseTool):
    """Search GNPS spectral library entries by InChIKey (defensive)."""

    name: str = "MASS_SPECTRUM_SEARCH"
    description: str = """
    InChIKey로 GNPS 라이브러리 대량질 스펙트럼 정보를 조회합니다.
    스펙트럼 일치 후보(라이브러리 ID, 접근번호)를 확인할 때 사용하세요.
    외부 서비스 특성상 응답이 불안정할 수 있으며, 실패 시에도
    {'error': ...} JSON을 반환합니다.
    Look up GNPS library mass spectrum entries for an InChIKey via the
    GNPS2/MassIVE services. Use it to check spectral library matches for a
    candidate compound. The endpoint may be unstable; all failures are
    returned as an {'error': ...} JSON string.

    Args:
        inchikey (str): Full InChIKey or its first 14-char skeleton block.
        polarity (str): 'positive' or 'negative' (default 'positive').
    Returns:
        str: JSON string with library entries, or {'error': ...}.
    """

    args_schema: type[BaseModel] = SpectrumSearchInput
    BASE_URL: str = GNPS2_BASE_URL

    def _run(
        self,
        inchikey: str,
        polarity: str = "positive",
        run_manager: Optional[CallbackManagerForToolRun] = None,
    ) -> str:
        inchikey = inchikey.strip()

        # GNPS2 lookup endpoint: InChIKey -> library spectrum information.
        url = f"{self.BASE_URL}/smiles2spectrum"
        params = {
            "inchikey": inchikey,
            "polarity": "Positive" if polarity.lower().startswith("pos") else "Negative",
        }

        try:
            logger.debug(
                "Requesting GNPS2 spectrum lookup %s with params %s", url, params
            )
            response = requests.get(
                url,
                params=params,
                headers={"User-Agent": USER_AGENT},
                timeout=REQUEST_TIMEOUT,
            )
            response.raise_for_status()

            try:
                data = response.json()
            except json.JSONDecodeError:
                # The endpoint may return plain text (e.g. SMILES or empty).
                text = response.text.strip()
                if not text:
                    return json.dumps(
                        {"error": f"No spectrum entries found for {inchikey}"}
                    )
                logger.info(
                    "GNPS2 spectrum lookup returned non-JSON text for %s", inchikey
                )
                return json.dumps(
                    {
                        "inchikey": inchikey,
                        "polarity": params["polarity"],
                        "raw_response": text[:2000],
                        "note": (
                            "GNPS2 returned a non-JSON payload; see "
                            "'raw_response'. Treat this as a best-effort result."
                        ),
                    }
                )

            # Best-effort normalization across possible GNPS2 response shapes.
            entries = data.get("result", data) if isinstance(data, dict) else data

            if not entries:
                return json.dumps(
                    {"error": f"No spectrum entries found for {inchikey}"}
                )

            logger.info(
                "GNPS2 spectrum lookup succeeded for %s", inchikey
            )
            return json.dumps(
                {
                    "inchikey": inchikey,
                    "polarity": params["polarity"],
                    "entries": entries,
                }
            )

        except requests.RequestException as e:
            logger.exception("GNPS2 spectrum request failed: %s", str(e))
            return json.dumps(
                {
                    "error": (
                        f"GNPS2 spectrum lookup failed: {str(e)}. The GNPS2 "
                        "spectral service may be unavailable; retry later or "
                        "use MASS_SPECTRUM_SEARCH via MassIVE manually."
                    )
                }
            )
        except (KeyError, IndexError) as e:
            logger.exception("Unexpected GNPS2 response format: %s", str(e))
            return json.dumps({"error": f"Unexpected response format: {str(e)}"})


gnps_smiles_resolver_tool = SMILESResolverTool()
mass_spectrum_search_tool = MassSpectrumSearchTool()

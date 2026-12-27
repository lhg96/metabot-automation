"""PubChem PUG-REST tools.

화합물 이름/InChIKey → CID 조회 및 CID → 화합물 속성 조회.

Lookup PubChem CIDs from a compound name or InChIKey, and fetch compound
properties (MolecularFormula, MolecularWeight, IUPACName) from a CID using
the PubChem PUG-REST API.
"""

import json
from typing import Optional
from urllib.parse import quote

import requests

from langchain.callbacks.manager import CallbackManagerForToolRun
from langchain.tools import BaseTool
from pydantic import BaseModel, Field

from app.core.session import setup_logger

logger = setup_logger(__name__)

PUG_REST_BASE_URL = "https://pubchem.ncbi.nlm.nih.gov/rest/pug"
REQUEST_TIMEOUT = 15
USER_AGENT = "metabot-automation/2.0 (bio-tools; PubChem PUG-REST client)"


class PubChemLookupInput(BaseModel):
    identifier: str = Field(
        description=(
            "A compound name (e.g. 'reserpine') or an InChIKey "
            "(e.g. 'QWITJSONWJHPRQ-ZDUSSCGKSA-N'). "
            "화합물 이름 또는 InChIKey 문자열."
        )
    )


class PubChemCompoundInfoInput(BaseModel):
    cid: int = Field(
        description=(
            "A PubChem Compound ID (CID), a positive integer "
            "(e.g. 257054 for reserpine). PubChem CID 정수."
        )
    )


class PubChemLookupTool(BaseTool):
    """Resolve a compound name or InChIKey to PubChem CID(s)."""

    name: str = "PUBCHEM_LOOKUP"
    description: str = """
    화합물 이름 또는 InChIKey를 PubChem CID로 변환합니다.
    대사체 동정 교차검증 시 GNPS InChIKey 결과를 확인할 때 사용하세요.
    Convert a compound name or InChIKey to PubChem CID(s) using the PubChem
    PUG-REST API. Use this to cross-check GNPS/ENPKG identifications.

    Args:
        identifier (str): A compound name or an InChIKey string.
    Returns:
        str: JSON string with a list of matching CIDs, or {'error': ...}.
    """

    args_schema: type[BaseModel] = PubChemLookupInput
    BASE_URL: str = PUG_REST_BASE_URL

    def _run(
        self, identifier: str, run_manager: Optional[CallbackManagerForToolRun] = None
    ) -> str:
        identifier = identifier.strip()
        is_inchikey = len(identifier) == 27 and "-" in identifier

        if is_inchikey:
            url = f"{self.BASE_URL}/compound/inchikey/{quote(identifier)}/cids/JSON"
        else:
            url = f"{self.BASE_URL}/compound/name/{quote(identifier)}/cids/JSON"

        try:
            response = requests.get(
                url,
                headers={"User-Agent": USER_AGENT},
                timeout=REQUEST_TIMEOUT,
            )
            response.raise_for_status()
            data = response.json()

            cids = data["IdentifierList"]["CID"]

            if not cids:
                logger.warning("No CID found for %s in PubChem.", identifier)
                return json.dumps({"error": f"No CID found for {identifier}"})

            logger.info("PubChem CIDs for %s: %s", identifier, cids)
            return json.dumps({"identifier": identifier, "cids": cids})

        except requests.RequestException as e:
            logger.exception("PubChem PUG-REST request failed: %s", str(e))
            return json.dumps({"error": f"PubChem request failed: {str(e)}"})
        except json.JSONDecodeError as e:
            logger.exception("Invalid JSON from PubChem API: %s", str(e))
            return json.dumps({"error": f"Invalid JSON response: {str(e)}"})
        except KeyError as e:
            logger.exception("Unexpected PubChem response format: %s", str(e))
            return json.dumps({"error": f"Unexpected response format: {str(e)}"})


class PubChemCompoundInfoTool(BaseTool):
    """Fetch compound properties from a PubChem CID."""

    name: str = "PUBCHEM_COMPOUND_INFO"
    description: str = """
    PubChem CID로부터 화합물 속성(분자식, 분자량, IUPAC 이름 등)을 조회합니다.
    동정 후보 화합물의 물성 확인·검증에 사용하세요.
    Fetch compound properties (MolecularFormula, MolecularWeight, IUPACName)
    from a PubChem CID using the PubChem PUG-REST API. Use this to verify
    candidate identifications.

    Args:
        cid (int): A PubChem Compound ID (positive integer).
    Returns:
        str: JSON string with compound properties, or {'error': ...}.
    """

    args_schema: type[BaseModel] = PubChemCompoundInfoInput
    BASE_URL: str = PUG_REST_BASE_URL

    def _run(
        self, cid: int, run_manager: Optional[CallbackManagerForToolRun] = None
    ) -> str:
        url = (
            f"{self.BASE_URL}/compound/cid/{cid}/property/"
            "MolecularFormula,MolecularWeight,IUPACName/JSON"
        )

        try:
            response = requests.get(
                url,
                headers={"User-Agent": USER_AGENT},
                timeout=REQUEST_TIMEOUT,
            )
            response.raise_for_status()
            data = response.json()

            properties = data["PropertyTable"]["Properties"][0]
            logger.info("PubChem properties for CID %s: %s", cid, properties)
            return json.dumps({"cid": cid, "properties": properties})

        except requests.RequestException as e:
            logger.exception("PubChem PUG-REST request failed: %s", str(e))
            return json.dumps({"error": f"PubChem request failed: {str(e)}"})
        except json.JSONDecodeError as e:
            logger.exception("Invalid JSON from PubChem API: %s", str(e))
            return json.dumps({"error": f"Invalid JSON response: {str(e)}"})
        except (KeyError, IndexError) as e:
            logger.exception("Unexpected PubChem response format: %s", str(e))
            return json.dumps({"error": f"Unexpected response format: {str(e)}"})


pubchem_lookup_tool = PubChemLookupTool()
pubchem_compound_info_tool = PubChemCompoundInfoTool()

"""KEGG REST tools.

KEGG 화합물 ID/이름 → 관련 pathway 목록 조회.

Map a KEGG compound ID or name to related pathways, and list pathways for
an organism, using the KEGG REST API (rest.kegg.jp).
"""

import json
import re
from typing import Optional
from urllib.parse import quote

import requests

from langchain.callbacks.manager import CallbackManagerForToolRun
from langchain.tools import BaseTool
from pydantic import BaseModel, Field

from app.core.session import setup_logger

logger = setup_logger(__name__)

KEGG_BASE_URL = "https://rest.kegg.jp"
REQUEST_TIMEOUT = 15
USER_AGENT = "metabot-automation/2.0 (bio-tools; KEGG REST client)"

KEGG_COMPOUND_ID_RE = re.compile(r"^C\d{5}$", re.IGNORECASE)


class KEGGPathwayLookupInput(BaseModel):
    compound: str = Field(
        description=(
            "A KEGG compound ID (e.g. 'C00389') or a compound name "
            "(e.g. 'caffeic acid'). KEGG 화합물 ID 또는 이름."
        )
    )
    org: str = Field(
        default="map",
        description=(
            "KEGG organism code (e.g. 'hsa' for human) or 'map' for "
            "reference pathways (default 'map'). KEGG 유기체 코드."
        ),
    )


class KEGGPathwayListInput(BaseModel):
    org: str = Field(
        default="hsa",
        description="KEGG organism code (e.g. 'hsa' for human). 유기체 코드.",
    )


class KEGLinkTool(BaseTool):
    """Map a KEGG compound to related pathways."""

    name: str = "KEGG_LINK"
    description: str = """
    KEGG 화합물(ID 또는 이름)에 연결된 대사 경로(pathway) 목록을 조회합니다.
    동정된 화합물이 어떤 대사 경로에 속하는지 확인할 때 사용하세요.
    Map a KEGG compound ID or name to related metabolic pathways via the
    KEGG REST API. Use it after compound identification to place the
    compound in its metabolic context.

    Args:
        compound (str): KEGG compound ID (e.g. 'C00389') or name.
        org (str): KEGG organism code (default 'map' = reference pathways).
    Returns:
        str: JSON string with a list of pathways, or {'error': ...}.
    """

    args_schema: type[BaseModel] = KEGGPathwayLookupInput
    BASE_URL: str = KEGG_BASE_URL

    def _run(
        self,
        compound: str,
        org: str = "map",
        run_manager: Optional[CallbackManagerForToolRun] = None,
    ) -> str:
        compound_id = compound.strip()

        try:
            # Step 1: resolve a compound name to a KEGG compound ID if needed.
            if not KEGG_COMPOUND_ID_RE.match(compound_id):
                conv_url = f"{self.BASE_URL}/find/compound/{quote(compound_id)}"
                logger.debug("Resolving compound name via %s", conv_url)
                conv_response = requests.get(
                    conv_url,
                    headers={"User-Agent": USER_AGENT},
                    timeout=REQUEST_TIMEOUT,
                )
                conv_response.raise_for_status()
                lines = conv_response.text.strip().splitlines()
                if not lines or not lines[0].strip():
                    return json.dumps(
                        {"error": f"No KEGG compound found for '{compound}'"}
                    )
                compound_id = lines[0].split("\t")[0]
                logger.info("Resolved compound name to %s", compound_id)

            # Step 2: link the compound ID to pathways.
            link_url = f"{self.BASE_URL}/link/pathway/{quote(compound_id)}"
            logger.debug("Requesting KEGG link via %s", link_url)
            link_response = requests.get(
                link_url,
                headers={"User-Agent": USER_AGENT},
                timeout=REQUEST_TIMEOUT,
            )
            link_response.raise_for_status()

            pathway_ids = []
            for line in link_response.text.strip().splitlines():
                parts = line.split("\t")
                if len(parts) >= 2:
                    pathway_ids.append(parts[1])

            if not pathway_ids:
                logger.warning("No pathways linked to %s in KEGG.", compound_id)
                return json.dumps(
                    {"error": f"No pathways found for {compound_id}"}
                )

            # Step 3: fetch pathway names for the requested organism scope.
            list_url = f"{self.BASE_URL}/list/pathway:{quote(org)}"
            logger.debug("Requesting KEGG pathway list via %s", list_url)
            list_response = requests.get(
                list_url,
                headers={"User-Agent": USER_AGENT},
                timeout=REQUEST_TIMEOUT,
            )
            list_response.raise_for_status()

            name_map = {}
            for line in list_response.text.strip().splitlines():
                parts = line.split("\t", 1)
                if len(parts) == 2:
                    name_map[parts[0]] = parts[1]

            pathways = [
                {"pathway_id": pid, "name": name_map.get(pid, "")}
                for pid in pathway_ids
            ]
            logger.info(
                "Found %d pathways for %s (org=%s)", len(pathways), compound_id, org
            )
            return json.dumps(
                {"compound": compound_id, "org": org, "pathways": pathways}
            )

        except requests.RequestException as e:
            logger.exception("KEGG REST request failed: %s", str(e))
            return json.dumps({"error": f"KEGG request failed: {str(e)}"})
        except json.JSONDecodeError as e:
            logger.exception("Invalid JSON from KEGG API: %s", str(e))
            return json.dumps({"error": f"Invalid JSON response: {str(e)}"})
        except (KeyError, IndexError) as e:
            logger.exception("Unexpected KEGG response format: %s", str(e))
            return json.dumps({"error": f"Unexpected response format: {str(e)}"})


class KEGGPathwayListTool(BaseTool):
    """List KEGG pathways for an organism."""

    name: str = "KEGG_PATHWAY_LIST"
    description: str = """
    지정한 유기체의 KEGG pathway 목록을 조회합니다.
    유기체별 대사 경로 후보를 확인할 때 사용하세요.
    List KEGG pathways for a given organism via the KEGG REST API.

    Args:
        org (str): KEGG organism code, e.g. 'hsa' (human).
    Returns:
        str: JSON string with a list of pathways, or {'error': ...}.
    """

    args_schema: type[BaseModel] = KEGGPathwayListInput
    BASE_URL: str = KEGG_BASE_URL

    def _run(
        self, org: str = "hsa", run_manager: Optional[CallbackManagerForToolRun] = None
    ) -> str:
        url = f"{self.BASE_URL}/list/pathway:{quote(org.strip())}"
        try:
            logger.debug("Requesting KEGG pathway list via %s", url)
            response = requests.get(
                url,
                headers={"User-Agent": USER_AGENT},
                timeout=REQUEST_TIMEOUT,
            )
            response.raise_for_status()

            pathways = []
            for line in response.text.strip().splitlines():
                parts = line.split("\t", 1)
                if len(parts) == 2:
                    pathways.append({"pathway_id": parts[0], "name": parts[1]})

            if not pathways:
                return json.dumps(
                    {"error": f"No pathways found for organism {org}"}
                )

            logger.info("Found %d KEGG pathways for %s", len(pathways), org)
            return json.dumps({"org": org, "pathways": pathways})

        except requests.RequestException as e:
            logger.exception("KEGG REST request failed: %s", str(e))
            return json.dumps({"error": f"KEGG request failed: {str(e)}"})
        except json.JSONDecodeError as e:
            logger.exception("Invalid JSON from KEGG API: %s", str(e))
            return json.dumps({"error": f"Invalid JSON response: {str(e)}"})
        except (KeyError, IndexError) as e:
            logger.exception("Unexpected KEGG response format: %s", str(e))
            return json.dumps({"error": f"Unexpected response format: {str(e)}"})


kegg_link_tool = KEGLinkTool()
kegg_pathway_list_tool = KEGGPathwayListTool()

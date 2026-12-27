"""ChEMBL activity REST tool.

ChEMBL 표적에 대한 bioactivity(IC50 등) 기록을 조회합니다.

Search ChEMBL bioactivity records (e.g. IC50 values in nM) for a given
target ChEMBL ID, returning compound IDs, activity values, units and SMILES.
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

CHEMBL_BASE_URL = "https://www.ebi.ac.uk/chembl/api/data"
REQUEST_TIMEOUT = 30
USER_AGENT = "metabot-automation/2.0 (bio-tools; ChEMBL activity client)"


class ChEMBLActivityInput(BaseModel):
    target_chembl_id: str = Field(
        description=(
            "A ChEMBL target ID (e.g. 'CHEMBL214'). "
            "ChEMBL 표적 ID 문자열."
        )
    )
    max_ic50_nm: float = Field(
        default=1000.0,
        description=(
            "Maximum IC50 value in nanomolar to filter potent activities "
            "(default 1000.0 = 1 uM). IC50 상한값(nM)."
        ),
    )
    limit: int = Field(
        default=25,
        description=(
            "Maximum number of activity records to return (default 25, "
            "capped at 100). 반환할 최대 레코드 수."
        ),
    )


class ChEMBLActivitySearchTool(BaseTool):
    """Search ChEMBL /activity records (IC50) for a target."""

    name: str = "CHEMBL_ACTIVITY_SEARCH"
    description: str = """
    ChEMBL 표적 ID에 대해 IC50 활성 레코드(화합물ID, IC50, 단위, SMILES)를
    조회합니다. TARGET_RESOLVER로 얻은 ChEMBL ID와 함께 사용하여
    표적에 강하게 결합하는 화합물을 찾을 때 사용하세요.
    Search ChEMBL bioactivity records (IC50) for a given target ChEMBL ID
    via the ChEMBL REST API. Use it to find potent compounds against a
    target resolved by TARGET_RESOLVER.

    Args:
        target_chembl_id (str): ChEMBL target ID, e.g. 'CHEMBL214'.
        max_ic50_nm (float): Maximum IC50 (nM) filter, default 1000.0.
        limit (int): Max records to return, default 25.
    Returns:
        str: JSON string with a list of activities, or {'error': ...}.
    """

    args_schema: type[BaseModel] = ChEMBLActivityInput
    BASE_URL: str = CHEMBL_BASE_URL

    def _run(
        self,
        target_chembl_id: str,
        max_ic50_nm: float = 1000.0,
        limit: int = 25,
        run_manager: Optional[CallbackManagerForToolRun] = None,
    ) -> str:
        limit = max(1, min(int(limit), 100))
        url = f"{self.BASE_URL}/activity.json"
        params = {
            "target_chembl_id": quote(str(target_chembl_id).strip()),
            "activity_type": "IC50",
            "activity_value__lte": max_ic50_nm,
            "limit": limit,
        }

        try:
            logger.debug(
                "Requesting ChEMBL activity API %s with params %s", url, params
            )
            response = requests.get(
                url,
                params=params,
                headers={"User-Agent": USER_AGENT},
                timeout=REQUEST_TIMEOUT,
            )
            response.raise_for_status()
            data = response.json()

            activities = data.get("activities", []) or []
            if not activities:
                logger.warning(
                    "No IC50 activities <= %s nM found for %s.",
                    max_ic50_nm,
                    target_chembl_id,
                )
                return json.dumps(
                    {
                        "error": (
                            f"No IC50 activities found for {target_chembl_id} "
                            f"with IC50 <= {max_ic50_nm} nM"
                        )
                    }
                )

            results = []
            for act in activities:
                results.append(
                    {
                        "compound_chembl_id": act.get("molecule_chembl_id"),
                        "activity_value": act.get("value"),
                        "unit": act.get("units"),
                        "smiles": act.get("canonical_smiles"),
                        "assay_chembl_id": act.get("assay_chembl_id"),
                    }
                )

            logger.info(
                "Found %d IC50 activities for %s", len(results), target_chembl_id
            )
            return json.dumps(
                {"target_chembl_id": target_chembl_id, "activities": results}
            )

        except requests.RequestException as e:
            logger.exception("ChEMBL activity request failed: %s", str(e))
            return json.dumps({"error": f"ChEMBL request failed: {str(e)}"})
        except json.JSONDecodeError as e:
            logger.exception("Invalid JSON from ChEMBL API: %s", str(e))
            return json.dumps({"error": f"Invalid JSON response: {str(e)}"})
        except KeyError as e:
            logger.exception("Unexpected ChEMBL response format: %s", str(e))
            return json.dumps({"error": f"Unexpected response format: {str(e)}"})


chembl_activity_search_tool = ChEMBLActivitySearchTool()

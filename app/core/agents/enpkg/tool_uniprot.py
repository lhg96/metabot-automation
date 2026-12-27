"""UniProt REST tool.

UniProt 단백질 검색 (accession, 이름, 유기체, 기능 요약).

Search the UniProt knowledgebase (UniProtKB) for proteins by query,
returning accession, name, organism and function summary.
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

UNIPROT_BASE_URL = "https://rest.uniprot.org/uniprotkb/search"
REQUEST_TIMEOUT = 30
USER_AGENT = "metabot-automation/2.0 (bio-tools; UniProt REST client)"


class UniProtSearchInput(BaseModel):
    query: str = Field(
        description=(
            "A UniProt search query, e.g. a protein name ('acetylcholine "
            "receptor'), gene name, or 'gene:BRCA1 AND organism_id:9606'. "
            "UniProt 검색 질의 문자열."
        )
    )
    size: int = Field(
        default=5,
        description=(
            "Maximum number of results to return (1-25, default 5). "
            "반환할 최대 결과 수."
        ),
    )


class UniProtSearchTool(BaseTool):
    """Search UniProtKB for proteins."""

    name: str = "UNIPROT_SEARCH"
    description: str = """
    UniProt 단백질 데이터베이스에서 단백질을 검색하여 accession, 이름,
    유기체, 기능 요약을 반환합니다. 표적 단백질 정보를 보강할 때 사용하세요.
    Search the UniProt knowledgebase for proteins and return accession,
    protein name, organism and function summary. Use it to enrich target
    protein information during analysis.

    Args:
        query (str): UniProt search query (protein/gene name or advanced
            query syntax, e.g. 'gene:BRCA1 AND organism_id:9606').
        size (int): Max results (1-25, default 5).
    Returns:
        str: JSON string with a list of protein entries, or {'error': ...}.
    """

    args_schema: type[BaseModel] = UniProtSearchInput
    BASE_URL: str = UNIPROT_BASE_URL

    def _run(
        self,
        query: str,
        size: int = 5,
        run_manager: Optional[CallbackManagerForToolRun] = None,
    ) -> str:
        size = max(1, min(int(size), 25))
        params = {
            "query": query.strip(),
            "format": "json",
            "size": size,
        }

        try:
            logger.debug("Requesting UniProt search %s with params %s", self.BASE_URL, params)
            response = requests.get(
                self.BASE_URL,
                params=params,
                headers={"User-Agent": USER_AGENT},
                timeout=REQUEST_TIMEOUT,
            )
            response.raise_for_status()
            data = response.json()

            results_list = data.get("results", []) or []
            if not results_list:
                logger.warning("No UniProt results for query '%s'.", query)
                return json.dumps({"error": f"No UniProt results for '{query}'"})

            proteins = []
            for entry in results_list:
                # Primary protein name lives in
                # proteinDescription.recommendedName.fullName (may be absent
                # for unreviewed entries -> fall back to submissionNames).
                names = []
                description = entry.get("proteinDescription", {}) or {}
                recommended = (description.get("recommendedName") or {}).get(
                    "fullName", {}
                )
                if isinstance(recommended, dict):
                    names.append(recommended.get("value", ""))
                else:
                    names.append(recommended if recommended else "")
                if not names[0] and description.get("submissionNames"):
                    names[0] = (
                        description["submissionNames"][0]
                        .get("fullName", {})
                        .get("value", "")
                    )

                organisms = entry.get("organism", {}).get("scientificName", {})
                organism = (
                    organisms[0] if isinstance(organisms, list) and organisms else organisms
                )

                function_comments = [
                    c.get("texts", [{}])[0].get("value", "")
                    for c in entry.get("comments", [])
                    if c.get("commentType") == "FUNCTION" and c.get("texts")
                ]

                proteins.append(
                    {
                        "accession": entry.get("primaryAccession"),
                        "protein_name": names[0] or None,
                        "organism": organism or None,
                        "function": function_comments[0] if function_comments else None,
                        "uniprot_id": entry.get("uniProtkbId"),
                    }
                )

            logger.info("Found %d UniProt entries for '%s'", len(proteins), query)
            return json.dumps({"query": query, "proteins": proteins})

        except requests.RequestException as e:
            logger.exception("UniProt request failed: %s", str(e))
            return json.dumps({"error": f"UniProt request failed: {str(e)}"})
        except json.JSONDecodeError as e:
            logger.exception("Invalid JSON from UniProt API: %s", str(e))
            return json.dumps({"error": f"Invalid JSON response: {str(e)}"})
        except (KeyError, IndexError) as e:
            logger.exception("Unexpected UniProt response format: %s", str(e))
            return json.dumps({"error": f"Unexpected response format: {str(e)}"})


uniprot_search_tool = UniProtSearchTool()

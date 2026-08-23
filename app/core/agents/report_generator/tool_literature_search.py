"""LITERATURE_SEARCH tool: retrieves peer-reviewed papers (OpenAlex, free API, no key)
relevant to the analysed compounds/taxa/bioassays, so the ReportGenerator can combine
knowledge-graph results with published evidence (RAG-style grounding).
"""
import json
from typing import List, Type

import requests
from langchain.tools import BaseTool
from pydantic import BaseModel, Field

from app.core.session import setup_logger

logger = setup_logger(__name__)

OPENALEX = "https://api.openalex.org/works"


class LiteratureSearchInput(BaseModel):
    query: str = Field(description="Search query, e.g. a compound/taxon/bioactivity keyword (English).")
    per_page: int = Field(default=5, description="Number of papers to return (max 10).")


class LiteratureSearchTool(BaseTool):
    name: str = "LITERATURE_SEARCH"
    description: str = (
        "Searches OpenAlex for peer-reviewed scientific papers matching a query "
        "(compound, taxon, or bioactivity keyword in English). Returns the top papers with "
        "title, year, venue, DOI, citation count and abstract snippet. Use it to ground the "
        "report in published literature."
    )
    args_schema: Type[BaseModel] = LiteratureSearchInput

    def _run(self, query: str, per_page: int = 5) -> str:
        per_page = max(1, min(int(per_page), 10))
        try:
            resp = requests.get(
                OPENALEX,
                params={
                    "search": query,
                    "per-page": per_page,
                    "sort": "relevance_score:desc",
                    "select": "title,publication_year,doi,primary_location,cited_by_count,abstract_inverted_index",
                },
                headers={"User-Agent": "MetaboT-Automation/1.0 (mailto:local@example.com)"},
                timeout=30,
            )
            resp.raise_for_status()
            data = resp.json()
        except Exception as exc:
            return json.dumps({"error": f"Literature search failed: {exc}"}, ensure_ascii=False)

        papers = []
        for work in data.get("results", [])[:per_page]:
            title = work.get("title")
            venue = None
            loc = work.get("primary_location") or {}
            src = loc.get("source") or {}
            venue = src.get("display_name")
            # reconstruct abstract from inverted index (OpenAlex format)
            inv = work.get("abstract_inverted_index")
            abstract = ""
            if inv:
                pos = [(w, i) for w, idxs in inv.items() for i in idxs]
                pos.sort(key=lambda x: x[1])
                abstract = " ".join(w for w, _ in pos)[:600]
            papers.append(
                {
                    "title": title,
                    "year": work.get("publication_year"),
                    "venue": venue,
                    "doi": work.get("doi"),
                    "citations": work.get("cited_by_count", 0),
                    "abstract": abstract,
                }
            )
        return json.dumps(papers, ensure_ascii=False, indent=2)

"""KB_SEARCH tool: searches the accumulating RAG knowledge base (KB v2) for
past analysis results, papers and ontology mappings, so the ReportGenerator can
ground the report in previously accumulated knowledge (UPGRADE_PLAN_v2 §2.2).

LITERATURE_SEARCH (OpenAlex)와 동일한 BaseTool 스타일. KB가 비활성화되어 있으면
(임베딩 API 키 없음) 에러 대신 안내 메시지를 반환한다.
"""
from typing import Any, Type

from langchain.tools import BaseTool
from pydantic import BaseModel, Field

from app.core.session import setup_logger

logger = setup_logger(__name__)


class KBSearchInput(BaseModel):
    query: str = Field(
        description=(
            "Search query for the knowledge base, e.g. a compound/taxon/bioactivity "
            "keyword (English or Korean, e.g. 'quercetin 항산화')."
        )
    )
    k: int = Field(default=6, description="Maximum number of KB documents to return (1-10).")


class KBSearchTool(BaseTool):
    name: str = "KB_SEARCH"
    description: str = (
        "Searches the accumulating knowledge base (past analysis results, published "
        "papers, and Korean-English ontology mappings from previous sessions) for "
        "entries relevant to the query. Returns formatted context blocks with source "
        "labels (collection, session ID, DOI, ChEBI ID). Use it to reuse accumulated "
        "knowledge when writing the report. If the knowledge base is disabled, a "
        "notice is returned instead of an error."
    )
    args_schema: Type[BaseModel] = KBSearchInput
    retriever: Any = None  # 테스트/재사용용 주입 지점 (기본: 모듈 기본 스토어)

    def _run(self, query: str, k: int = 6) -> str:
        k = max(1, min(int(k), 10))
        try:
            retriever = self.retriever
            if retriever is None:
                from app.core.kb import KnowledgeBaseRetriever

                retriever = KnowledgeBaseRetriever()
            if not retriever.available:
                return (
                    "지식베이스가 비활성화되어 있습니다 (임베딩 API 키 없음). "
                    "KB 컨텍스트 없이 보고서를 작성하세요."
                )
            docs = retriever.search(query, k=k)
            context = retriever.format_context(docs)
            if not context:
                return (
                    "지식베이스에서 관련 문서를 찾지 못했습니다. "
                    "KB 컨텍스트 없이 진행하세요."
                )
            return context
        except Exception as exc:
            logger.warning("KB_SEARCH failed (graceful): %s", exc)
            return "지식베이스 검색에 실패했습니다. KB 컨텍스트 없이 진행하세요."


kb_search_tool = KBSearchTool()

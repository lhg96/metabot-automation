"""RAG 지식베이스 v2 (KB v2) 패키지.

docs/UPGRADE_PLAN_v2.md §2.2 — 분석 결과·논문·온톨로지를 축적하는
영속 FAISS 벡터스토어 (컬렉션 분리: app/data/kb/<collection>/).

구성:
- vector_store.KnowledgeBaseStore — FAISS 컬렉션 관리 (적재·검색·저장)
- ingest — 적재기 (분석 결과 / OpenAlex 논문 / 온톨로지 용어)
- retriever.KnowledgeBaseRetriever — 컬렉션 통합 검색 + LLM 컨텍스트 포맷
"""

from app.core.kb.vector_store import KnowledgeBaseStore
from app.core.kb.ingest import (
    ingest_analysis_result,
    ingest_papers,
    ingest_ontology_terms,
)
from app.core.kb.retriever import KnowledgeBaseRetriever

__all__ = [
    "KnowledgeBaseStore",
    "KnowledgeBaseRetriever",
    "ingest_analysis_result",
    "ingest_papers",
    "ingest_ontology_terms",
]

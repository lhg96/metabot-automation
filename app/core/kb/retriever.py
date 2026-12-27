"""KB v2 검색기 — 컬렉션 통합 검색 + LLM 컨텍스트 포맷.

보고서 생성·SPARQL 노드 검색 등 상위 워크플로에서
공용 인터페이스로 사용하기 위한 자기완결형 모듈.
"""

from __future__ import annotations

import logging
from typing import Dict, List, Optional

from langchain.schema import Document

from app.core.kb.vector_store import KB_COLLECTIONS, KnowledgeBaseStore

logger = logging.getLogger(__name__)

# format_context에서 컬렉션별 한국어 라벨
COLLECTION_LABELS: Dict[str, str] = {
    "papers": "논문",
    "analysis_results": "과거 분석 결과",
    "ontology": "온톨로지 용어",
}


class KnowledgeBaseRetriever:
    """여러 KB 컬렉션을 통합 검색하는 인터페이스."""

    def __init__(self, store: Optional[KnowledgeBaseStore] = None):
        self.store = store if store is not None else KnowledgeBaseStore()

    @property
    def available(self) -> bool:
        return bool(self.store and self.store.available)

    def search(
        self,
        query: str,
        collections: Optional[List[str]] = None,
        k: int = 8,
    ) -> List[Document]:
        """지정 컬렉션(기본: 3개 전체)에서 검색 후 합쳐서 반환.

        각 문서의 metadata에 출처 컬렉션이 기록된다 ('collection' 키).
        존재하지 않는 컬렉션은 조용히 건너뛴다.
        """
        if not self.available:
            logger.warning("KB 비활성화 — 검색은 빈 결과를 반환")
            return []

        targets = collections if collections else list(KB_COLLECTIONS.keys())
        docs: List[Document] = []
        for col in targets:
            if col not in KB_COLLECTIONS:
                logger.warning("알 수 없는 컬렉션 무시: %r", col)
                continue
            for doc in self.store.similarity_search(col, query, k):
                if not hasattr(doc, "metadata") or doc.metadata is None:
                    doc.metadata = {}
                doc.metadata.setdefault("collection", col)
                docs.append(doc)
        return docs

    @staticmethod
    def format_context(docs: List[Document]) -> str:
        """검색 결과를 LLM 프롬프트용 텍스트 블록으로 포맷한다.

        각 항목에 출처 표기(컬렉션·세션/DOI/온톨로지 ID)를 포함한다.
        결과가 없으면 빈 문자열을 반환한다.
        """
        if not docs:
            return ""

        lines: List[str] = ["=== 지식베이스 검색 결과 ==="]
        for i, doc in enumerate(docs, start=1):
            meta = getattr(doc, "metadata", None) or {}
            col = meta.get("collection", meta.get("source", "unknown"))
            label = COLLECTION_LABELS.get(col, col)

            source_bits = [f"출처: {label}"]
            if meta.get("session_id"):
                source_bits.append(f"세션 {meta['session_id']}")
            if meta.get("date"):
                source_bits.append(str(meta["date"]))
            if meta.get("title"):
                source_bits.append(str(meta["title"]))
            if meta.get("doi"):
                source_bits.append(f"DOI: {meta['doi']}")
            if meta.get("ontology_id"):
                source_bits.append(f"CHEBI:{meta['ontology_id']}")

            lines.append(f"[{i}] ({' | '.join(source_bits)})")
            lines.append(doc.page_content.strip())
            lines.append("")
        return "\n".join(lines).strip()

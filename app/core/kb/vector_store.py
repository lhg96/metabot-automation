"""FAISS 기반 지식베이스 스토어 (KB v2).

기존 app/data/faiss_db (스키마 노드 검색 전용)는 건드리지 않고,
kb 전용 디렉토리 app/data/kb/<collection>/ 만 사용한다.

임베딩 키(OPENAI_API_KEY)가 없는 환경에서는 graceful degrade:
available=False 상태가 되어 모든 호출이 에러 대신 빈 결과를 반환한다.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import List, Optional

from langchain.schema import Document
from langchain_community.vectorstores import FAISS
from langchain_openai import OpenAIEmbeddings

logger = logging.getLogger(__name__)

# 지식베이스 컬렉션 정의: 이름 -> app/data/kb/ 하위 디렉토리명
KB_COLLECTIONS = {
    "papers": "papers",
    "analysis_results": "analysis_results",
    "ontology": "ontology",
}

# kb 전용 루트 디렉토리 (기존 app/data/faiss_db와 공존)
KB_ROOT_ENV = "KB_ROOT"  # 테스트 시 임시 디렉토리 주입용


def _default_kb_root() -> Path:
    """app/data/kb 기본 경로. KB_ROOT 환경변수로 재정의 가능."""
    env_root = os.environ.get(KB_ROOT_ENV)
    if env_root:
        return Path(env_root)
    current_dir = Path(__file__).resolve().parent
    return current_dir.parents[1] / "data" / "kb"


class KnowledgeBaseStore:
    """컬렉션 분리형 FAISS 벡터스토어.

    컬렉션: 'papers' | 'analysis_results' | 'ontology'
    각 컬렉션은 app/data/kb/<name>/ 에 FAISS 인덱스로 영속화된다.
    """

    def __init__(self, openai_key: Optional[str] = None, kb_root: Optional[str] = None):
        self.kb_root = Path(kb_root) if kb_root else _default_kb_root()

        api_key = openai_key or os.environ.get("OPENAI_API_KEY")
        self.available = bool(api_key)
        self._embeddings: Optional[OpenAIEmbeddings] = None

        if self.available:
            try:
                embedding_kwargs = {"api_key": api_key}
                self._embeddings = OpenAIEmbeddings(**embedding_kwargs)
            except Exception as exc:  # 임베딩 초기화 실패 시 graceful degrade
                logger.warning("KB 임베딩 초기화 실패, graceful degrade: %s", exc)
                self.available = False
                self._embeddings = None

        if not self.available:
            logger.warning(
                "OPENAI_API_KEY 없음 — KnowledgeBaseStore 비활성화 "
                "(모든 적재/검색 호출이 빈 결과를 반환합니다)"
            )

        for name in KB_COLLECTIONS.values():
            (self.kb_root / name).mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------
    # 내부 유틸
    # ------------------------------------------------------------------
    def _collection_path(self, collection: str) -> Path:
        if collection not in KB_COLLECTIONS:
            raise ValueError(
                f"알 수 없는 컬렉션: {collection!r} "
                f"(가능 값: {sorted(KB_COLLECTIONS)})"
            )
        return self.kb_root / KB_COLLECTIONS[collection]

    def _index_path(self, collection: str) -> Path:
        return self._collection_path(collection) / "index.faiss"

    def _embeddings_or_none(self) -> Optional[OpenAIEmbeddings]:
        if not self.available or self._embeddings is None:
            return None
        return self._embeddings

    # ------------------------------------------------------------------
    # 공개 API
    # ------------------------------------------------------------------
    def exists(self, collection: str) -> bool:
        """해당 컬렉션의 FAISS 인덱스가 디스크에 존재하는지 확인."""
        return self._index_path(collection).exists()

    def add_documents(self, collection: str, documents: List[Document]) -> int:
        """컬렉션에 문서를 적재하고 영속화한다.

        - 인덱스가 없으면 FAISS.from_documents로 생성
        - 있으면 load_local → add_documents → save_local (축적형)

        Returns:
            적재된 문서 수 (available=False 또는 빈 입력이면 0).
        """
        embeddings = self._embeddings_or_none()
        # 유효하지 않은 컬렉션은 빈 입력이어도 즉시 에러 (조기 검증)
        col_path = self._collection_path(collection)
        if embeddings is None or not documents:
            return 0
        if self.exists(collection):
            db = FAISS.load_local(
                str(col_path), embeddings, allow_dangerous_deserialization=True
            )
            db.add_documents(documents)
            db.save_local(str(col_path))
            added = len(documents)
        else:
            db = FAISS.from_documents(documents, embeddings)
            db.save_local(str(col_path))
            added = len(documents)

        logger.info(
            "KB 컬렉션 %r에 %d개 문서 적재 (총 경로: %s)", collection, added, col_path
        )
        return added

    def similarity_search(
        self, collection: str, query: str, k: int = 8
    ) -> List[Document]:
        """컬렉션에서 유사 문서를 검색한다.

        컬렉션/인덱스 파일이 없거나 available=False이면 에러가 아닌
        빈 리스트를 반환한다 (graceful).
        """
        embeddings = self._embeddings_or_none()
        if embeddings is None or not self.exists(collection):
            return []

        try:
            db = FAISS.load_local(
                str(self._collection_path(collection)),
                embeddings,
                allow_dangerous_deserialization=True,
            )
            return db.similarity_search(query, k)
        except Exception as exc:
            logger.warning("KB 컬렉션 %r 검색 실패, 빈 결과 반환: %s", collection, exc)
            return []

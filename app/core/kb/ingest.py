"""KB v2 적재기 — 분석 결과 / OpenAlex 논문 / 온톨로지 용어.

모든 함수는 KnowledgeBaseStore의 available 여부에 따라 graceful degrade:
임베딩 키가 없으면 적재 없이 조용히 반환한다.
"""

from __future__ import annotations

import logging
from datetime import date
from typing import Dict, List, Optional

from langchain.schema import Document

from app.core.kb.vector_store import KnowledgeBaseStore

logger = logging.getLogger(__name__)


def ingest_analysis_result(
    store: KnowledgeBaseStore,
    session_id: str,
    question: str,
    identified_compounds: List[Dict],
    report_md: str,
) -> int:
    """동정 화합물·보고서 요약을 analysis_results 컬렉션에 축적한다.

    Args:
        store: KnowledgeBaseStore 인스턴스.
        session_id: 분석 세션 ID.
        question: 사용자의 원래 질문/의뢰 내용.
        identified_compounds: 동정 화합물 리스트
            (예: [{"name": ..., "chebi_id": ..., "smiles": ...}, ...]).
        report_md: 보고서 전체 마크다운.

    Returns:
        적재된 문서 수 (available=False면 0).
    """
    if not store.available:
        logger.warning("KB 비활성화 — analysis_results 적재 생략")
        return 0

    compounds_lines = []
    for i, c in enumerate(identified_compounds or [], start=1):
        name = c.get("name") or c.get("compound_name") or "unknown"
        chebi = c.get("chebi_id") or c.get("chebi") or ""
        smiles = c.get("smiles") or ""
        line = f"{i}. {name}"
        if chebi:
            line += f" (ChEBI:{chebi})"
        if smiles:
            line += f" — SMILES: {smiles}"
        compounds_lines.append(line)

    text_parts = [
        f"[질문] {question}",
        "[동정 화합물]",
        "\n".join(compounds_lines) if compounds_lines else "(없음)",
    ]
    if report_md:
        # 보고서는 요약으로 축적 (전문은 길어 무한 증식 방지)
        summary = report_md.strip()
        if len(summary) > 4000:
            summary = summary[:4000] + " …(요약 생략)"
        text_parts.append("[보고서 요약]")
        text_parts.append(summary)

    doc = Document(
        page_content="\n".join(text_parts),
        metadata={
            "source": "analysis",
            "session_id": session_id,
            "date": date.today().isoformat(),
            "num_compounds": len(identified_compounds or []),
        },
    )
    return store.add_documents("analysis_results", [doc])


def ingest_papers(store: KnowledgeBaseStore, papers: List[Dict]) -> int:
    """OpenAlex 형식 논문({title, doi, abstract})을 papers 컬렉션에 적재한다.

    Returns:
        적재된 문서 수 (available=False면 0).
    """
    if not store.available:
        logger.warning("KB 비활성화 — papers 적재 생략")
        return 0

    documents: List[Document] = []
    for p in papers or []:
        title = (p.get("title") or "").strip()
        doi = (p.get("doi") or "").strip()
        abstract = (p.get("abstract") or p.get("abstract_inverted_index_text") or "").strip()
        if not title and not abstract:
            continue
        text = title
        if abstract:
            text = f"{title}\n\n{abstract}" if title else abstract
        documents.append(
            Document(
                page_content=text,
                metadata={
                    "source": "paper",
                    "title": title,
                    "doi": doi,
                },
            )
        )
    if not documents:
        return 0
    return store.add_documents("papers", documents)


def ingest_ontology_terms(store: KnowledgeBaseStore, terms: List[Dict]) -> int:
    """한국어↔영어 온톨로지 매핑({korean, english, ontology_id})을
    ontology 컬렉션에 적재한다.

    텍스트 형식: '한국어 X = 영어 Y (CHEBI:12345)'

    Returns:
        적재된 문서 수 (available=False면 0).
    """
    if not store.available:
        logger.warning("KB 비활성화 — ontology 적재 생략")
        return 0

    documents: List[Document] = []
    for t in terms or []:
        korean = (t.get("korean") or "").strip()
        english = (t.get("english") or "").strip()
        ontology_id = (t.get("ontology_id") or "").strip()
        if not korean and not english:
            continue
        text = f"한국어 {korean} = 영어 {english}"
        if ontology_id:
            text += f" (CHEBI:{ontology_id})"
        documents.append(
            Document(
                page_content=text,
                metadata={
                    "source": "ontology",
                    "korean": korean,
                    "english": english,
                    "ontology_id": ontology_id,
                },
            )
        )
    if not documents:
        return 0
    return store.add_documents("ontology", documents)

"""KB v2 단위테스트.

실제 OpenAI API·외부 네트워크 호출 없음 — FakeEmbeddings로 대체.
tmp_path의 임시 kb_root만 사용하며 실 app/data/kb는 절대 오염하지 않는다.
"""

from __future__ import annotations

import numpy as np
import pytest
from langchain.schema import Document
from langchain_core.embeddings import Embeddings

from app.core.kb import (
    KnowledgeBaseRetriever,
    KnowledgeBaseStore,
    ingest_analysis_result,
    ingest_ontology_terms,
    ingest_papers,
)
from app.core.kb.vector_store import KB_COLLECTIONS


class FakeEmbeddings(Embeddings):
    """결정적 문자 n-gram 해시 임베딩 — 네트워크 호출 없음, 텍스트 유사성 반영."""

    dim = 128

    def _ngrams(self, text):
        text = text.lower().replace(" ", "")
        grams = [text[i:i + 2] for i in range(len(text) - 1)]
        return grams or [text]

    def _bucket(self, gram):
        import hashlib
        return int(hashlib.md5(gram.encode("utf-8")).hexdigest(), 16) % self.dim

    def _embed(self, texts):
        vectors = []
        for text in texts:
            vec = np.zeros(self.dim, dtype="float32")
            for gram in self._ngrams(text):
                vec[self._bucket(gram)] += 1.0
            norm = np.linalg.norm(vec)
            if norm > 0:
                vec = vec / norm
            vectors.append(vec.tolist())
        return vectors

    def embed_documents(self, texts):
        return self._embed(list(texts))

    def embed_query(self, text):
        return self._embed([text])[0]


@pytest.fixture
def store(tmp_path):
    """FakeEmbeddings가 주입된 임시 KB 스토어."""
    kb = KnowledgeBaseStore.__new__(KnowledgeBaseStore)
    kb.kb_root = tmp_path / "kb"
    kb.available = True
    kb._embeddings = FakeEmbeddings()
    for name in KB_COLLECTIONS.values():
        (kb.kb_root / name).mkdir(parents=True, exist_ok=True)
    return kb


# ----------------------------------------------------------------------
# vector_store
# ----------------------------------------------------------------------
def test_store_graceful_degrade_without_key(tmp_path, monkeypatch):
    """OPENAI_API_KEY 없는 환경: available=False, 호출 시 빈 결과."""
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    kb = KnowledgeBaseStore(kb_root=str(tmp_path / "nokey"))
    assert kb.available is False
    assert kb.similarity_search("papers", "아무거나") == []
    assert kb.add_documents("papers", [Document(page_content="x")]) == 0


def test_similarity_search_empty_collection_returns_empty_list(store):
    """인덱스가 없는 컬렉션 검색은 에러가 아니라 빈 리스트."""
    assert store.similarity_search("papers", "항산화") == []


def test_invalid_collection_raises(store):
    with pytest.raises(ValueError):
        store.similarity_search("not_a_collection", "q")
    with pytest.raises(ValueError):
        store.add_documents("not_a_collection", [])


def test_add_documents_creates_index(store):
    docs = [
        Document(page_content="quercetin is a flavonoid", metadata={"source": "paper"}),
        Document(page_content="resveratrol antioxidant", metadata={"source": "paper"}),
    ]
    n = store.add_documents("papers", docs)
    assert n == 2
    assert store.exists("papers")
    assert (store.kb_root / "papers" / "index.faiss").exists()


def test_roundtrip_add_then_search(store):
    """적재 → 검색 round-trip (신규 생성 경로 + 기존 축적 경로)."""
    docs1 = [
        Document(page_content="케르세틴은 플라보노이드이다", metadata={"id": "a"}),
        Document(page_content="레스베라트롤 항산화 물질", metadata={"id": "b"}),
    ]
    store.add_documents("papers", docs1)
    # 두 번째 적재: load_local → add_documents → save_local 경로
    docs2 = [
        Document(page_content="카테킨 녹차 폴리페놀", metadata={"id": "c"}),
        Document(page_content="완전히 다른 주제의 문장", metadata={"id": "d"}),
    ]
    store.add_documents("papers", docs2)

    hits = store.similarity_search("papers", "케르세틴 플라보노이드", k=3)
    assert len(hits) == 3
    texts = " ".join(d.page_content for d in hits)
    assert "케르세틴" in texts
    # 관련 없는 문서보다 관련 문서가 상위에 온다 (결정적 해시 임베딩 특성은
    # 보장 못 하므로 단순히 '검색 결과에 포함'까지만 검증)
    assert all(isinstance(d.metadata.get("id"), str) for d in hits)


def test_add_documents_empty_list_noop(store):
    assert store.add_documents("ontology", []) == 0
    assert not store.exists("ontology")


# ----------------------------------------------------------------------
# ingest
# ----------------------------------------------------------------------
def test_ingest_analysis_result(store):
    compounds = [
        {"name": "Quercetin", "chebi_id": "16848", "smiles": "O=c1c(O)c(-c2ccc(O)c(O)c2)oc2cc(O)cc(O)c12"},
        {"name": "Resveratrol", "chebi_id": "45856"},
    ]
    report = "# 보고서\n\nquercetin 동정 완료." 
    n = ingest_analysis_result(
        store,
        session_id="sess-001",
        question="이 식물 추출물의 주요 화합물은?",
        identified_compounds=compounds,
        report_md=report,
    )
    assert n == 1
    hits = store.similarity_search("analysis_results", "케르세틴 동정", k=5)
    assert len(hits) == 1
    meta = hits[0].metadata
    assert meta["source"] == "analysis"
    assert meta["session_id"] == "sess-001"
    assert meta["date"]
    assert "Quercetin" in hits[0].page_content
    assert "ChEBI:16848" in hits[0].page_content
    assert "보고서" in hits[0].page_content


def test_ingest_analysis_result_long_report_truncated(store):
    long_report = "x" * 10000
    ingest_analysis_result(store, "s2", "q", [], long_report)
    doc = store.similarity_search("analysis_results", "q", k=1)[0]
    assert len(doc.page_content) < len(long_report)
    assert "요약 생략" in doc.page_content


def test_ingest_papers(store):
    papers = [
        {"title": "Antioxidant activity of flavonoids", "doi": "10.1000/abc", "abstract": "Flavonoids show strong antioxidant effects in vitro."},
        {"title": "", "doi": "", "abstract": ""},  # 빈 문서는 스킵
        {"abstract": "Only abstract, no title paper"},
    ]
    n = ingest_papers(store, papers)
    assert n == 2
    hits = store.similarity_search("papers", "antioxidant flavonoids", k=5)
    assert len(hits) == 2
    assert {h.metadata["source"] for h in hits} == {"paper"}
    dois = {h.metadata["doi"] for h in hits}
    assert "10.1000/abc" in dois


def test_ingest_ontology_terms(store):
    terms = [
        {"korean": "항산화", "english": "antioxidant", "ontology_id": "22586"},
        {"korean": "플라보노이드", "english": "flavonoid", "ontology_id": "48603"},
    ]
    n = ingest_ontology_terms(store, terms)
    assert n == 2
    hits = store.similarity_search("ontology", "항산화", k=5)
    assert len(hits) == 2
    for h in hits:
        assert h.metadata["source"] == "ontology"
    joined = "\n".join(h.page_content for h in hits)
    assert "한국어 항산화 = 영어 antioxidant (CHEBI:22586)" in joined
    assert "한국어 플라보노이드 = 영어 flavonoid (CHEBI:48603)" in joined


def test_ingest_degrades_when_unavailable(tmp_path, monkeypatch):
    """available=False 스토어에 대한 적재는 0 반환 (에러 아님)."""
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    kb = KnowledgeBaseStore(kb_root=str(tmp_path / "nokey2"))
    assert ingest_analysis_result(kb, "s", "q", [], "r") == 0
    assert ingest_papers(kb, [{"title": "t"}]) == 0
    assert ingest_ontology_terms(kb, [{"korean": "k", "english": "e"}]) == 0


# ----------------------------------------------------------------------
# retriever
# ----------------------------------------------------------------------
def test_retriever_search_all_collections(store):
    ingest_papers(store, [{"title": "flavonoid paper", "doi": "10.1/x", "abstract": "flavonoids"}])
    ingest_analysis_result(store, "sess-9", "질문", [{"name": "Quercetin"}], "보고서")
    ingest_ontology_terms(store, [{"korean": "항산화", "english": "antioxidant", "ontology_id": "22586"}])

    r = KnowledgeBaseRetriever(store)
    docs = r.search("플라보노이드 항산화", k=2)
    # 컬렉션별 1문서씩 → 총 3개 (k=2는 상한)
    assert len(docs) == 3
    assert {d.metadata["collection"] for d in docs} == set(KB_COLLECTIONS)


def test_retriever_search_single_collection_and_metadata_default(store):
    ingest_papers(store, [{"title": "flavonoid paper", "doi": "10.1/x", "abstract": "a"}])
    r = KnowledgeBaseRetriever(store)
    docs = r.search("flavonoid", collections=["papers"], k=4)
    assert len(docs) == 1
    assert docs[0].metadata["collection"] == "papers"


def test_retriever_search_empty_kb(tmp_path, monkeypatch):
    """키 없는 환경: 검색은 항상 빈 리스트."""
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    kb = KnowledgeBaseStore(kb_root=str(tmp_path / "nokey3"))
    r = KnowledgeBaseRetriever(kb)
    assert r.available is False
    assert r.search("아무거나") == []


def test_format_context_includes_sources(store):
    ingest_papers(store, [{"title": "A paper", "doi": "10.1/y", "abstract": "text"}])
    ingest_analysis_result(store, "sess-5", "q", [{"name": "C"}], "r")
    ingest_ontology_terms(store, [{"korean": "k", "english": "e", "ontology_id": "1"}])
    r = KnowledgeBaseRetriever(store)
    docs = r.search("t", k=3)
    ctx = r.format_context(docs)
    assert "=== 지식베이스 검색 결과 ===" in ctx
    assert "출처:" in ctx
    assert "논문" in ctx and "DOI: 10.1/y" in ctx
    assert "세션 sess-5" in ctx
    assert "CHEBI:1" in ctx


def test_format_context_empty(store):
    r = KnowledgeBaseRetriever(store)
    assert r.format_context([]) == ""

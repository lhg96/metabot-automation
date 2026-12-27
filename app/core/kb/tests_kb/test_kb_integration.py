"""파이프라인-KB 통합 테스트 — report_generator_node의 RAG 주입·축적 훅.

- langraph_workflow.report_generator_node를 직접 import해 상태 dict 주입 방식으로 검증.
- LLM은 mock agent (invoke만 가로챔), 임베딩은 FakeEmbeddings (네트워크 호출 없음).
- KB 정상 시: 보고서 생성 전 KB 컨텍스트가 프롬프트에 주입되고, 생성 후 analysis_results에 적재.
- KB unavailable 시: 예외 없이 통과 (적재 없음, 주입 없음).
"""

from __future__ import annotations

import numpy as np
import pytest
from langchain.schema import Document
from langchain_core.embeddings import Embeddings

from app.core.kb.vector_store import KB_COLLECTIONS, KnowledgeBaseStore
from app.core.workflow.langraph_workflow import (
    _extract_identified_compounds,
    report_generator_node,
)


class FakeEmbeddings(Embeddings):
    """결정적 문자 n-gram 해시 임베딩 — 네트워크 호출 없음."""

    dim = 128

    def _ngrams(self, text):
        text = text.lower().replace(" ", "")
        grams = [text[i : i + 2] for i in range(len(text) - 1)]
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


def _make_store(tmp_path) -> KnowledgeBaseStore:
    """FakeEmbeddings가 주입된 임시 KB 스토어 (실 app/data/kb 오염 없음)."""
    kb = KnowledgeBaseStore.__new__(KnowledgeBaseStore)
    kb.kb_root = tmp_path / "kb"
    kb.available = True
    setattr(kb, "_embeddings", FakeEmbeddings())  # 타입 우회: 테스트 전용 주입
    for name in KB_COLLECTIONS.values():
        (kb.kb_root / name).mkdir(parents=True, exist_ok=True)
    return kb


class MockAgent:
    """agent.invoke를 가로채 받은 상태를 기록하고 고정 응답을 돌려준다."""

    def __init__(self, output: str = "# 대사체 분석 보고서\n\n테스트 보고서 본문."):
        self.output = output
        self.invoked_states = []

    def invoke(self, state):
        self.invoked_states.append(state)
        return {"output": self.output}


@pytest.fixture
def kb_store(tmp_path):
    return _make_store(tmp_path)


def _patch_kb(monkeypatch, store):
    """langraph_workflow 노드 내부의 KnowledgeBaseStore/Retriever 생성을 임시 스토어로 고정.

    노드가 함수 내부에서 'from app.core.kb import ...' 하므로 패키지 속성을 패치한다.
    """
    from app.core.kb import KnowledgeBaseRetriever

    def fake_store(*args, **kwargs):
        return store

    def fake_retriever(*args, **kwargs):
        return KnowledgeBaseRetriever(store=store)

    monkeypatch.setattr("app.core.kb.KnowledgeBaseStore", fake_store)
    monkeypatch.setattr("app.core.kb.KnowledgeBaseRetriever", fake_retriever)


# ----------------------------------------------------------------------
# _extract_identified_compounds
# ----------------------------------------------------------------------
def test_extract_compounds_from_parsed_request():
    state = {
        "parsed_request": {
            "detected_metabolites": [
                {"name": "Quercetin", "chebi_id": "16848"},
                "Resveratrol",
            ]
        }
    }
    compounds = _extract_identified_compounds(state)
    names = [c["name"] for c in compounds]
    assert names == ["Quercetin", "Resveratrol"]
    assert compounds[0]["chebi_id"] == "16848"


def test_extract_compounds_falls_back_to_korean_mappings():
    state = {
        "parsed_request": {},
        "korean_mappings": [{"korean": "케르세틴", "english": "Quercetin", "ontology_id": "16848"}],
    }
    compounds = _extract_identified_compounds(state)
    assert compounds[0]["name"] == "Quercetin"
    assert compounds[0]["chebi_id"] == "16848"


def test_extract_compounds_empty_state():
    assert _extract_identified_compounds({}) == []
    assert _extract_identified_compounds({"parsed_request": None}) == []


# ----------------------------------------------------------------------
# 축적 훅 — KB 정상 시
# ----------------------------------------------------------------------
def test_node_accumulates_report_to_kb(kb_store, monkeypatch, tmp_path):
    """KB 정상: 노드 실행 후 analysis_results 컬렉션에 분석 결과 문서가 적재된다."""
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")  # ingest 훅 내 KnowledgeBaseStore()용
    _patch_kb(monkeypatch, kb_store)

    state = {
        "messages": [],
        "parsed_request": {
            "research_objective": "식물 추출물의 항산화 화합물 동정",
            "detected_metabolites": [{"name": "Quercetin", "chebi_id": "16848"}],
        },
        "korean_mappings": [],
    }
    agent = MockAgent()
    result = report_generator_node(
        state, agent, name="ReportGenerator", session_id="sess-kb-001"
    )

    assert result["report"].startswith("# 대사체 분석 보고서")
    assert kb_store.exists("analysis_results")
    hits = kb_store.similarity_search("analysis_results", "Quercetin 항산화", k=5)
    assert len(hits) >= 1
    doc_texts = " ".join(d.page_content for d in hits)
    assert "Quercetin" in doc_texts
    assert "sess-kb-001" in [d.metadata.get("session_id") for d in hits]


def test_node_injects_kb_context_into_agent_state(kb_store, monkeypatch):
    """KB에 과거 분석이 있으면 노드가 agent에게 전달하는 상태에 KB 컨텍스트를 주입한다."""
    _patch_kb(monkeypatch, kb_store)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    kb_store.add_documents(
        "analysis_results",
        [
            Document(
                page_content="[질문] 케르세틴 관련 과거 분석\n[동정 화합물]\n1. Quercetin",
                metadata={"source": "analysis", "session_id": "past-1"},
            )
        ],
    )

    state = {
        "messages": [],
        "parsed_request": {
            "research_objective": "케르세틴 항산화 분석",
            "detected_metabolites": [{"name": "Quercetin"}],
        },
    }
    agent = MockAgent()
    report_generator_node(state, agent, session_id="sess-test")

    assert agent.invoked_states, "agent.invoke가 호출되어야 함"
    invoked = agent.invoked_states[0]
    assert "kb_context" in invoked
    assert "지식베이스 검색 결과" in invoked["kb_context"]
    # messages에도 컨텍스트 메시지가 추가되어야 함
    contents = " ".join(
        str(getattr(m, "content", "")) for m in invoked.get("messages", [])
    )
    assert "축적된 지식베이스 컨텍스트" in contents
    # 원본 state는 오염되지 않아야 함
    assert "kb_context" not in state


def test_node_kb_context_empty_kb_no_injection(kb_store, monkeypatch):
    """KB는 available이지만 비어 있으면: 주입 없이 정상 동작."""
    _patch_kb(monkeypatch, kb_store)

    state = {"messages": [], "parsed_request": {"research_objective": "아무 질문"}}
    agent = MockAgent()
    report_generator_node(state, agent, session_id="sess-test")

    invoked = agent.invoked_states[0]
    assert "kb_context" not in invoked


# ----------------------------------------------------------------------
# 축적 훅 — KB unavailable 시 (graceful)
# ----------------------------------------------------------------------
def test_node_kb_unavailable_no_exception(monkeypatch, tmp_path):
    """임베딩 키 없음: 예외 없이 통과, 적재도 없음."""

    def unavailable_store(*args, **kwargs):
        return KnowledgeBaseStore(kb_root=str(tmp_path / "nokey"))

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(
        "app.core.workflow.langraph_workflow.KnowledgeBaseStore",
        unavailable_store,
        raising=False,
    )

    state = {
        "messages": [],
        "parsed_request": {
            "research_objective": "테스트",
            "detected_metabolites": [{"name": "Quercetin"}],
        },
    }
    agent = MockAgent()
    result = report_generator_node(state, agent, session_id="sess-x")
    assert result["report"]
    assert not (tmp_path / "nokey" / "analysis_results" / "index.faiss").exists()


def test_node_kb_ingest_failure_does_not_break_workflow(monkeypatch):
    """ingest 훅 내부 예외가 워크플로로 전파되지 않는다."""

    def broken_store(*args, **kwargs):
        raise RuntimeError("KB disk failure")

    monkeypatch.setattr(
        "app.core.workflow.langraph_workflow.KnowledgeBaseStore",
        broken_store,
        raising=False,
    )

    state = {
        "messages": [],
        "parsed_request": {"research_objective": "테스트", "detected_metabolites": []},
    }
    agent = MockAgent()
    result = report_generator_node(state, agent, session_id="sess-y")
    assert result["report"].startswith("# 대사체 분석 보고서")


def test_node_kb_retrieval_failure_does_not_break_workflow(monkeypatch):
    """KB 컨텍스트 검색 중 예외 발생 시에도 노드는 정상 완료된다."""

    def broken_retriever(*args, **kwargs):
        raise RuntimeError("FAISS index corrupt")

    monkeypatch.setattr(
        "app.core.workflow.langraph_workflow.KnowledgeBaseRetriever",
        broken_retriever,
        raising=False,
    )

    state = {
        "messages": [],
        "parsed_request": {"research_objective": "테스트", "detected_metabolites": []},
    }
    agent = MockAgent()
    result = report_generator_node(state, agent, session_id="sess-test")
    assert result["report"]

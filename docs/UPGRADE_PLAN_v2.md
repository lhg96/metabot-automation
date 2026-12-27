# MetaboT-Automation 고도화 계획서 — v2 (바이오 API 연동 + 지식베이스 확장)

> **작성일**: 2026-12-27
> **기반**: v1 파이프라인 (의뢰서 파싱 → ENPKG 지식그래프 → SPARQL → 보고서, 커밋 `b96df3d`)
> **목표**: 단일 ENPKG 지식그래프 조회 시스템을 **멀티 소스 바이오 API + 축적형 RAG 지식베이스** 기반 분석 플랫폼으로 확장

---

## 1. 재검토 요약 (v1 → v2 변경점)

| 영역 | v1 (현황) | v2 (고도화) |
|---|---|---|
| 화합물 동정 | ENPKG SPARQL + GNPS InChIKey 단일조회 | + **PubChem** (화합물 정보·동정 교차검증) |
| 생물활성 | ChEMBL target 단일 엔드포인트 | + ChEMBL **REST 확장** (activity/IC50 전면 조회) |
| 경로/단백질 연계 | 없음 | + **KEGG** (대사 경로) · **UniProt** (단백질) |
| 지식베이스 | FAISS 1개 (스키마 노드 검색 전용, 재구축 없음) | + **KB v2**: 분석 결과·논문·온톨로지를 축적하는 영속 벡터스토어 (컬렉션 분리) |
| 보고서 | OpenAlex RAG만 | + KB 축적 지식 검색 주입 → 보고서 품질 누적 향상 |
| 지식그래프 | ENPKG 단일 (env 주입) | + **연합 SPARQL** (Union/서비스 스캐줄 — Wikidata·ChEBI 연동) |

## 2. 신규 모듈 설계

### 2.1 바이오 API 클라이언트 (BaseTool 패턴 준수)

기존 패턴: `app/core/agents/enpkg/tool_target.py` (ChEMBL) / `tool_smiles.py` (GNPS) —
Pydantic `args_schema` + `requests.get(timeout)` + `RequestException` → 에러 JSON 반환.

신규 (모두 `app/core/agents/enpkg/`에 추가 후 `agent.py`·`agents_factory` 등록):

| 파일 | API | 핵심 기능 |
|---|---|---|
| `tool_pubchem.py` | PubChem PUG-REST (`pubchem.ncbi.nlm.nih.gov`) | 이름/InChIKey→CID, 화합물 속성·동의어·동정 교차검증 |
| `tool_chembl_activity.py` | ChEMBL REST `/activity` | 표적별 IC50/억제율 목록 조회 (기존 target 툴 보완) |
| `tool_kegg.py` | KEGG REST (`rest.kegg.jp`) | 화합물→경로(pathway) 매핑, 대사 경로 조회 |
| `tool_uniprot.py` | UniProt REST (`rest.uniprot.org`) | 단백질 검색·표적 정보 보강 |
| `tool_gnps_extended.py` | GNPS (기존 확장) | 대량질 스펙트럼 유사도 조회 (기존 툴 파라미터 확장) |

### 2.2 RAG 지식베이스 v2 (`app/core/kb/` 신규)

- `vector_store.py` — FAISS 컬렉션 관리 (`app/data/kb/` 하위 컬렉션 분리: `papers/`, `analysis_results/`, `ontology/`)
- `ingest.py` — 적재기: (a) 분석 완료 시 동정 결과·보고서 자동 축적, (b) OpenAlex 논문 초록 적재
- `retriever.py` — 보고서 생성 시 컬렉션 통합 검색 인터페이스
- **의존성**: faiss-cpu·langchain_community·langchain_openai 모두 기존 requirements에 존재 — 신규 패키지 불필요
- **임베딩**: OpenAIEmbeddings(기존과 동일, OPENAI_API_KEY 사용)

### 2.3 지식그래프 연합

- `langraph_workflow.py`의 `link_kg_database()` 확장 — 보조 SPARQL 엔드포인트(ChEBI·Wikidata) 목록 주입
- `sparql/tool_sparql.py`에 폴백 조회: ENPKG 0건 시 ChEBI→Wikidata 순차 폴백

## 3. 통합 지점 (정찰 결과 기반)

1. **툴 등록**: `enpkg/agent.py` create_agent의 tools 리스트 + `agents_factory.create_all_agents()`
2. **RAG 검색 주입**: `sparql/tool_sparql.py:403` search_nodes → 공용 `kb/retriever` 위임
3. **축적 훅**: `langraph_workflow.py:259` report_generator_node 완료 시 `kb/ingest` 호출
4. **데이터 경로**: `app/data/kb/` (기존 faiss_db는 유지·공존)

## 4. 단계별 작업 및 검증 기준

| 단계 | 작업 | 검증 |
|---|---|---|
| 3 | 바이오 API 툴 5종 구현 | 신규 단위테스트 (mock HTTP) + 실호출 smoke test |
| 4 | KB v2 (store/ingest/retriever) | 축적→검색 round-trip 테스트 |
| 5 | 연합 SPARQL 폴백 | 폴백 시나리오 테스트 |
| 6 | 파이프라인·웹앱 통합 | `pytest app/core/tests` 전량 통과 + 스트림릿 기동 확인 |
| 7 | 문서 갱신 | README·AUTOMATION_ARCHITECTURE·버전 히스토리 |

## 5. 제약·주의사항

- 임베딩은 OpenAI 키 필요 (DeepSeek 키 불가) — 키 미설정 환경에서는 KB 축적/검색 graceful skip
- 동기 requests 호출이 workflow.stream 안에서 블로킹 — 타임아웃 10~30s 상한 유지
- faiss index.pkl unpickle 호환 — KB v2는 **새 디렉토리**에 구축하여 기존 faiss_db 무손상 유지
- queries.json 데이터 주도 노드 구성 — 에이전트 추가 시 JSON 설정 확인 필요

## 6. 진행 결과 (2026-12-27)

### 6.1 구현 완료 내역

1. **바이오 API 툴 8종** (`app/core/agents/enpkg/`)
   `tool_pubchem.py`(PubChemLookupTool·PubChemCompoundInfoTool),
   `tool_chembl_activity.py`(ChEMBLActivitySearchTool — IC50/억제율 `/activity` REST),
   `tool_kegg.py`(KEGLinkTool·KEGGPathwayListTool — 대사경로),
   `tool_uniprot.py`(UniProtSearchTool — 단백질),
   `tool_gnps_extended.py`(SMILESResolverTool·MassSpectrumSearchTool).
   전부 `enpkg/agent.py`에 등록 완료. 테스트 `tests_bio_tools/` 37건 통과.

2. **연합 SPARQL 폴백** (`app/core/agents/sparql/tool_sparql.py`)
   `FALLBACK_ENDPOINTS`(ChEBI `https://rdf.ebi.ac.uk/sparql/chebi` → Wikidata),
   ENPKG 0건 시 순차 폴백, 결과에 `fallback_used`/`fallback_endpoint` 마킹,
   엔드포인트별 전용 쿼리 템플릿, 공개 헬퍼 `run_federated_fallback`.
   테스트 `app/core/tests/test_federated_sparql.py` 9건 통과.

3. **RAG 지식베이스 v2** (`app/core/kb/`)
   `KnowledgeBaseStore`(FAISS, `app/data/kb/{papers,analysis_results,ontology}`,
   `KB_ROOT` env 오버라이드, 임베딩 키 없으면 graceful degrade),
   적재기(`ingest_analysis_result`·`ingest_papers`·`ingest_ontology_terms`),
   `KnowledgeBaseRetriever`(3컬렉션 통합검색·`format_context` 출처표기).
   기존 `app/data/faiss_db` 무손상 공존. 테스트 `tests_kb/` 25건 통과.

4. **파이프라인 통합** (`app/core/workflow/langraph_workflow.py`)
   `report_generator_node`에 (a) KB 검색 컨텍스트 프롬프트 주입(사전),
   (b) 분석 완료 후 `ingest_analysis_result` 자동 축적 훅 — 모두 try/except graceful,
   KB unavailable 시 워크플로 영향 0. 신규 `report_generator/tool_kb_search.py`
   (`KBSearchTool`/`kb_search_tool`), `prompt.py`에 KB 근거 활용 규칙 보강.
   임베딩은 `OPENAI_API_KEY` 필요(DeepSeek 불가).

### 6.2 전체 테스트 결과

```
venv/bin/python -m pytest app/core/agents/enpkg/tests_bio_tools \
  app/core/kb/tests_kb app/core/tests
→ 97 passed / 1 failed
```

- 1건 실패: `test_search_nodes_falls_back_to_env_openai_key` — **v2 이전부터 존재한 기존 실패**
  (`OPENAI_API_KEY` 미설정 문제, v2 변경사항과 무관)

### 6.3 남은 과제

- ChEBI/Wikidata **실 엔드포인트 스모크 테스트** (현재 폴백 테스트는 mock 기반)
- `MassSpectrumSearchTool` **실호출 검증** (단위테스트는 mock HTTP)
- `OPENAI_API_KEY` 설정 환경에서 **KB 활성화 확인** (축적→검색 round-trip 실데이터 검증)

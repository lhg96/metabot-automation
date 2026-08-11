# MetaboT-Automation — 대사체 분석 자동화 확장 아키텍처

> 오픈소스 [MetaboT](https://github.com/HolobiomicsLab/MetaboT) (HolobiomicsLab, Apache-2.0)의
> LangGraph 멀티에이전트 파이프라인을 기반으로, 실무자용 **자동화 파이프라인**
> (의뢰서/데이터 수신 → 자동 처리 → 최종 보고서)으로 확장한 설계.
> 메인 LLM: **DeepSeek** (`DEEPSEEK_API_KEY`), 지식 그래프: **ENPKG** (공개 SPARQL 엔드포인트, 1.5억 트리플).

---

## 1. 전체 파이프라인

```
[입력] 분석 의뢰서(PDF/TXT/MD) + LC-MS 피크 데이터(CSV)
   │
   ▼
┌─────────────────────┐   의뢰서 텍스트 + CSV 통계 요약을 읽고
│  FileParser_agent   │   "연구 목적·시료 유형·검출 물질·요청 분석 항목"을
│  (신규, 최전방)      │   정형화 JSON으로 파싱 → state.parsed_request
└─────────┬───────────┘
          ▼
┌─────────────────────┐
│     Entry_Agent     │  질문 분류 (신규 지식 질문 / 파일 분석)
└─────────┬───────────┘
          ▼
┌─────────────────────┐
│     Validator       │  질문 유효성 검증
└─────────┬───────────┘
          ▼
┌─────────────────────┐
│     supervisor      │  라우팅 (ENPKG_agent ↔ Sparql_query_runner 반복)
└──────┬──────────────┘
       │
       ├──▶ [조회] ENPKG_agent (Entity Resolution)
       │        └─ KOREAN_ENTITY_MAPPER(신규): 한국어 → 영어/온톨로지 ID
       │        └─ TAXON / CHEMICAL / TARGET / SMILES RESOLVER
       ├──▶ [조회] Sparql_query_runner
       │        └─ schema-aware SPARQL 생성·실행 → 결과 CSV
       │
       └──▶ FINISH ──▶ ┌──────────────────────────────┐
                       │  ReportGenerator_agent (신규) │
                       │  KG 결과 + LITERATURE_SEARCH  │
                       │  (OpenAlex 논문 RAG) → 한국어  │
                       │  학술/의학 보고서 .md          │
                       └──────────────┬───────────────┘
                                      ▼
                          final_report.md (세션 디렉터리)
                          + Streamlit 대시보드 미리보기/다운로드
```

## 2. LangGraph State 정의 (`app/core/workflow/langraph_workflow.py`)

```python
class AgentState(TypedDict):
    # --- 기존 ---
    messages: Annotated[Sequence[BaseMessage], operator.add]
    next: str
    # --- MetaboT-Automation 확장 ---
    parsed_request: dict   # FileParser가 추출한 정형화 의뢰 JSON
    korean_mappings: list  # 한국어→영어/온톨로지 엔티티 매핑 결과
    report: str            # ReportGenerator가 생성한 최종 마크다운 보고서
```

- `parsed_request` 키: `research_objective, sample_types, detected_metabolites, taxa,
  ionization_mode, requested_analyses, dataset_summary, files_empty`
- FileParser 노드는 출력에서 `PARSED_REQUEST_JSON: {...}` 블록을 정규식 추출해
  `state["parsed_request"]`에 저장, ReportGenerator 노드는 산출물을
  `<session_dir>/final_report.md`로 저장하고 `state["report"]`에 기록.

## 3. 노드 배선 (`app/config/langgraph.json`)

| 항목 | 값 |
| --- | --- |
| `entry_point` | `FileParser_agent` (기존 `Entry_Agent`에서 변경) |
| 정적 엣지 | `FileParser_agent → Entry_Agent`, `ReportGenerator → __end__` |
| supervisor 조건부 | `ENPKG_agent` / `Sparql_query_runner` / `FINISH → ReportGenerator` |
| 에이전트 수 | 7 (기존 5 + FileParser_agent, ReportGenerator) |

`langraph_workflow.py`의 `create_workflow()`는 `FileParser_agent`/`ReportGenerator`
노드에 대해 구조화 래퍼(`file_parser_node` / `report_generator_node`)를 적용.

## 4. 신규/수정 에이전트 구조

### 4.1 FileParserAgent — `app/core/agents/file_parser/` (신규)

- **툴**: `FILE_PARSER` (`tool_file_parser.py`)
  - PDF는 `pypdf`로 텍스트 추출, TXT/MD는 직접 읽기
  - CSV/TSV/XLSX는 pandas로 행 수·컬럼·m/z·RT 범위·상위 피처 요약
  - 세션 입력 디렉터리(`input_files/`)의 업로드 파일 자동 탐색
- **프롬프트**: 한국어 의뢰서에서 연구 목적·시료 유형·검출 물질(수치 포함)·
  taxa·이온화 모드·요청 분석 항목을 추출, 마지막 줄에 `PARSED_REQUEST_JSON: {...}` 출력
- **생성**: `create_openai_tools_agent` (DeepSeek 호환 tools 방식)

### 4.2 한국어-영어 매핑 — `app/core/agents/enpkg/tool_korean_mapper.py` (신규)

`KOREAN_ENTITY_MAPPER` 툴, 2계층 전략:

1. **딕셔너리 계층** (70여 개 용어): 혈청→serum(Q488104), 포도당→glucose
   (CHEBI:17634/HMDB0000122/Q924289), 알칼로이드→alkaloid, 테르페노이드→terpenoid,
   양이온/음이온 모드, 리슈마니아→Leishmania 등 — ChEBI/HMDB/Wikidata ID 포함
2. **Wikidata 검색 폴백** (무료 API, `wbsearchentities&language=ko`):
   사전에 없는 용어는 한국어 검색 → 영어 라벨/QID 반환

`enpkg/prompt.py`에 "한국어 생물학 용어가 질문에 있으면 먼저 KOREAN_ENTITY_MAPPER 호출"
지시 추가. ENPKG_agent 툴 목록에 자동 등록(기존 툴 4개 + 신규 1개 = 5개).

### 4.3 ReportGeneratorAgent — `app/core/agents/report_generator/` (신규)

- **툴**: `LITERATURE_SEARCH` (`tool_literature_search.py`)
  - OpenAlex API(무료, 키 불필요)로 관련 논문 5~10건 검색
  - 제목·연도·저널·DOI·피인용수·초록(역색인 복원) 반환 → RAG 근거 자료
- **프롬프트**: KG 조회 결과 + 논문 근거를 결합해 **한국어 학술/의학 보고서 양식
  마크다운** 생성 (연구 목적 / 시료 및 분석 방법 / 분석 결과 표 / 고찰(인용) /
  참고문헌 / 한계 및 권고사항). 수치를 지어내지 않고 결과 부재 시 명시.
- **노드 래퍼**: 산출물을 `<session_dir>/final_report.md`로 저장 + `state.report`

### 4.4 수정 사항 요약

| 파일 | 수정 |
| --- | --- |
| `app/config/params.ini` | OpenAI 섹션 제거, `deepseek_deepseek-chat`(v4-flash)만 유지 |
| `app/config/langgraph.json` | 7개 에이전트, entry_point 변경, FINISH→ReportGenerator |
| `app/core/workflow/langraph_workflow.py` | AgentState 확장, 구조화 노드 래퍼, entry_point 동적화 |
| `app/core/agents/{entry,enpkg,sparql,validator,supervisor}/prompt.py` + `tool_sparql.py` | `llm_o` 하드코딩 → `deepseek_deepseek-chat` |
| `app/core/agents/supervisor/agent.py` | `bind_functions`(OpenAI 전용) → JSON 텍스트 출력 파싱 (DeepSeek 호환) |
| `app/core/agents/enpkg/prompt.py` | 한국어 매핑 우선 호출 지시 추가 |
| `requirements.txt` | `scipy==1.13.1`(numpy 1.26 ABI 고정), `pypdf` 추가 |
| `streamlit_webapp/streamlit_app.py` | 챗봇 UI → 파일 업로드 대시보드 (전면 재작성) |

## 5. Streamlit 대시보드 (`streamlit_webapp/streamlit_app.py`)

```
┌────────────────────────────────────────────────────────┐
│  🧬 대사체 분석 자동화 시스템 (MetaboT-Automation)      │
├────────────────────────────────────────────────────────┤
│ ① 파일 업로드 섹션                                     │
│   [ 의뢰서 PDF 업로드 ] [ 질량분석 CSV 업로드 ]        │
│   [추가 지시사항 입력]  ▶️ [분석 시작]                  │
├────────────────────────────────────────────────────────┤
│ ② 실시간 AI 에이전트 처리 현황 (6단계 체크리스트)       │
│   ✓ 의뢰서 파싱 → ✓ 질문 분류 → ✓ 검증 →                │
│   ✓ 한국어 엔티티 매핑+지식그래프 조회 →                │
│   ✓ RAG 논문 검증 → ✓ 보고서 생성                      │
├────────────────────────────────────────────────────────┤
│ ③ 최종 결과 뷰어                                       │
│   ■ 동정 대사체 리스트 (dataframe)                     │
│   ■ AI 생성 보고서 초안 (markdown 미리보기)            │
│   📥 [최종 보고서 다운로드 (.md)]                      │
└────────────────────────────────────────────────────────┘
```

실행: `env -u PYTHONPATH .venv/bin/streamlit run streamlit_webapp/streamlit_app.py`

## 6. 환경 구성 (macOS 실측)

- Python 3.11 venv (`.venv/`) — Hermes 셸의 `PYTHONPATH` 오염을 피하려면
  **모든 실행에 `env -u PYTHONPATH` 필수**
- `.env`: `DEEPSEEK_API_KEY`(keychain), `OPENAI_API_KEY`(keychain — NPC Classifier
  임베딩용), `KG_ENDPOINT_URL=https://enpkg.commons-lab.org/graphdb/repositories/ENPKG`
- 샘플 데이터: `samples/의뢰서_T_coffeoides.md` + `samples/LCMS_T_coffeoides.csv`

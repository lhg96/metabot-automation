# 🧬 MetaboT-Automation — 바이오 대사체 분석 자동화 시스템 (제안서)

> **"분석 의뢰서를 올리면, AI 에이전트가 조회·검증·논문 교차검증을 거쳐 최종 보고서를 자동 생성합니다."**
>
> **프로젝트 저장소**: https://github.com/lhg96/metabot-automation (private)
> **데모**: https://metabot.okkorea.net — **제안용 데모 모드** (샘플 5종 선택 → 파이프라인 재현, 실제 API 미호출)
> **소개 자료**: [`docs/브리핑_보고서.md`](docs/브리핑_보고서.md) · [`assets/poster.png`](assets/poster.png) (소개 포스터)
> **데모 소스**: 루트의 `index.html`/`design/`/`src/`/`demo_data/` (정적 사이트) · [`serve_demo.py`](serve_demo.py) (정적 서버)
>
> 오픈소스 [MetaboT](https://github.com/HolobiomicsLab/MetaboT)(HolobiomicsLab, Apache-2.0)의
> LangGraph 멀티에이전트 아키텍처를 기반으로, 연구소·임상·식품 실무자가 바로 쓸 수 있도록
> **'의뢰서/데이터 수신 → 자동 처리 → 최종 보고서'** 파이프라인으로 확장한 시스템입니다.

---

## 1. 제안 배경

- 질량분석(LC-MS) 대사체 데이터는 규모가 크고(ENPKG 지식그래프 약 **1.5억 트리플**),
  SPARQL·온톨로지 지식이 없으면 실무자가 직접 조회하기 어렵습니다.
- 기존 대사체 분석 워크플로우는 **숙련자의 수작업**(툴 사용 + 문헌 검색 + 보고서 작성)에
  의존해 건당 수 시간~수 일이 소요됩니다.
- 챗봇형 질의응답(Q&A)은 "결과 문서"가 필요한 실무 프로세스와 맞지 않습니다.

## 2. 솔루션 개요 — 의뢰 → 보고서 자동화

```
[입력] 분석 의뢰서(PDF/TXT) + LC-MS 피크 데이터(CSV)
   │
   ▼
① FileParserAgent ── 의뢰서를 정형 JSON으로 파싱 (연구 목적·시료·검출 물질·요청 항목)
② Entry/Validator ── 질문 분류·유효성 검증
③ ENPKG_agent ───── 한국어 → HMDB/ChEBI/Wikidata 영어 온톨로지 매핑 + 엔티티 해석
④ Sparql_query_runner ─ 스키마 기반 SPARQL 생성·실행·자가수정(ReAct) → 결과 CSV
⑤ ReportGenerator ── OpenAlex 논문 RAG 교차검증 → 한국어 학술/의학 보고서(.md)
   │
   ▼
[출력] 최종 분석 보고서 + 동정 대사체 테이블 + Volcano Plot 대시보드
```

**Q&A가 아니라 "도구"입니다.** 실무자는 대화 없이 파일을 올리고 **▶ 분석 시작** 버튼만
누르면 파이프라인이 돌고 결과 보고서가 다운로드됩니다.

## 3. 핵심 기능

| 구분 | 기능 | 상세 |
|---|---|---|
| 입력 | 비정형 의뢰서 파싱 | PDF/TXT/MD에서 연구 목적·시료 유형·검출 물질·수치를 정형 JSON으로 추출 |
| 입력 | MS 데이터 요약 | CSV/TSV/XLSX → 행 수·컬럼·m/z·RT 범위·상위 피처 통계 |
| 조회 | **한국어-영어 엔티티 매핑** | 혈청→serum, 포도당→glucose(CHEBI:17634) 등 딕셔너리 70+ 용어 + Wikidata 검색 폴백 — 한국어 키워드로 지식그래프 조회 가능 |
| 조회 | 지식그래프 마이닝 | ENPKG(1,600종 식물 추출물) 대상 SPARQL 자동 생성·실행, 쿼리 오류 시 ReAct 자가수정 |
| 조회 | 생물활성 연계 | ChEMBL 표적(리슈마니아·파동편모충 등) IC50/억제율 조회 |
| 출력 | **RAG 보고서 생성** | KG 결과 + OpenAlex 논문 근거 결합 → 한국어 학술/의학 보고서(.md) 자동 작성 |
| 출력 | 대시보드 | 파이프라인 실시간 상태(6단계) + 동정 테이블 + **Volcano Plot**(log₂FC × -log₁₀p) + 보고서 미리보기/다운로드 |

## 4. 시스템 아키텍처

- **오케스트레이션**: LangGraph StateGraph — 7개 에이전트 노드
  (`FileParser_agent → Entry_Agent → Validator → supervisor → {ENPKG_agent, Sparql_query_runner} → ReportGenerator`)
- **LangGraph State 확장**: `parsed_request`(정형 의뢰 JSON) · `korean_mappings`(한국어→온톨로지 매핑) · `report`(최종 마크다운)
- **LLM**: DeepSeek (`deepseek-v4-flash`) — OpenAI 호환 tools 방식, 레거시 function-calling 의존 제거
- **지식 그래프**: ENPKG 공개 SPARQL 엔드포인트 (`enpkg.commons-lab.org`)
- **엔티티 해석**: Wikidata · ChEMBL · NPC Classifier · GNPS + 자체 한국어 매핑 레이어
- **문헌 RAG**: OpenAlex API(무료·키 불필요) — 관련 논문 제목·DOI·초록 수집 후 보고서에 인용
- **프론트엔드**: AI Automation Studio 스타일 라이트모드 대시보드(정적 HTML/CSS/JS + Plotly 로컬 벤더링, 외부 요청 0건)
- **백엔드**: FastAPI (`POST /api/analyze`, `GET /api/jobs/{id}` 폴링) — 비동기 잡 실행

상세 설계: [`docs/AUTOMATION_ARCHITECTURE.md`](docs/AUTOMATION_ARCHITECTURE.md)

## 5. 샘플 데이터 및 실행

`generate_mock_data.py`로 화면 테스트용 가상 데이터(30개 대사체)를 즉시 생성할 수 있고,
`samples/`에 실제 데모용 파일이 포함되어 있습니다.

| 파일 | 설명 |
|---|---|
| `samples/의뢰서_T_coffeoides.md` | 한국어 분석 의뢰서 예시 (Tabernaemontana coffeoides 종자 추출물, 알칼로이드 동정 + 리슈마니아 생물활성) |
| `samples/LCMS_T_coffeoides.csv` | LC-MS 피처 테이블 예시 (15개 피처: m/z, RT, 강도, 주석) |
| `samples/mock_metabolomics_data.csv` | Volcano Plot용 가상 통계 데이터 (30행, log₂FC/p-value) |
| `samples/leishmania_ic50_molecules.csv` | ENPKG 실조회 결과 (ChEMBL IC50 < 500nM 리슈마니아 표적 화합물 InChIKey) |
| `samples/final_report.md` | **파이프라인 최종 산출물** — 한국어 학술 보고서 자동 생성 예시 (T. coffeoides, 2026-08-11 실행) |
| `samples/pipeline_result_*.csv` | 파이프라인 SPARQL 조회 결과 CSV (SIRIUS 구조 주석 700+건) |

```bash
# 1) 가상 데이터 생성
python generate_mock_data.py

# 2) 백엔드(대시보드 + API) 기동
pip install -r requirements.txt        # Python 3.11 venv 권장
python -m uvicorn backend_app:app --host 127.0.0.1 --port 8502
# → http://localhost:8502 (대시보드)

# 3) CLI 파이프라인 직접 실행
python -m app.core.main \
  -c "업로드된 분석 의뢰서와 질량분석 데이터를 분석하여 최종 분석 보고서를 생성하십시오." \
  -f samples/의뢰서_T_coffeoides.md samples/LCMS_T_coffeoides.csv
# → 세션 디렉터리에 final_report.md 생성
```

> **실측 결과 예시**: "음이온 모드 LCMS 피처 수" = **364,967개** / "리슈마니아 IC50 < 500nM
> 화합물" = InChIKey 목록 CSV (실제 ENPKG 조회 결과, 2026-08-11)

## 6. 활용 시나리오

- **연구소**: 식물·미생물 추출물의 화합물 동정·생물활성 스크리닝 의뢰 자동화
- **임상·의료**: 혈청 대사체(포도당·콜레스테롤·아미노산 등) 표적 물질 조회 보고서
- **식품·건기식**: 기능성 원료의 대사체 프로파일·문헌 근거 보고서
- **CRO/분석 대행**: 의뢰 접수 → 결과 보고서 자동 초안 → 전문가 검토로 전환

## 7. 기대 효과

- 분석 의뢰 처리 시간: **수 시간~수 일 → 수 분 단위** (파이프라인 자동화)
- 한국어 의뢰서 직접 처리 → **도메인 전문 용어 온톨로지 매핑 자동화**
- 보고서 초안 자동화 → 전문가가 **검토·확정**에만 집중 (품질 게이트)
- 모든 조회 결과에 **문헌 근거(DOI) 인용** → 재현성·신뢰성 확보

## 8. 로드맵 (제안)

| 단계 | 내용 |
|---|---|
| 1단계 (현재) | ENPKG 대상 데모 완성 — 의뢰서 파싱→한국어 매핑→조회→보고서 |
| 2단계 | 커스텀 지식그래프 연동(사내 데이터), PDF 보고서(.docx) 출력 |
| 3단계 | 통계 분석(볼케이노·PCA) 내장, 배치/스케줄 자동화, 다중 의뢰 관리 |

## 9. 출처 및 라이선스

- **MetaboT** (기반 오픈소스): HolobiomicsLab, Apache-2.0 — https://github.com/HolobiomicsLab/MetaboT
- **ENPKG 데이터**: Experimental Natural Products Knowledge Graph (1,600 식물 추출물, CC-BY 계열)
- **본 저장소**: 제안·데모 목적의 확장 구현 — 메인 LLM DeepSeek, 한국어 매핑·보고서 생성 레이어 추가

## 배포 (맥미니1, metabot.okkorea.net)

```bash
# 1) 소스 (GitHub에서 클론)
git clone https://github.com/lhg96/metabot-automation.git ~/workspace/metabot-automation

# 2) Python 환경
python3 -m venv venv && venv/bin/pip install fastapi uvicorn

# 3) 정적 서버 기동 (데모 모드 — 클라이언트 시뮬레이션, 실API 없음)
venv/bin/python -m uvicorn serve_demo:app --host 127.0.0.1 --port 8502
# launchd: com.aionlab.metabot (RunAtLoad + KeepAlive)
# 터널: mini1-news-tunnel config.yml ingress + cloudflared tunnel route dns -f <tunnel-id> metabot.okkorea.net

# 4) 검증
curl -s https://metabot.okkorea.net/ | grep -c "MetaboT-Automation"
```

> 실제 파이프라인(DeepSeek/SPARQL) 연동은 `metabot-sample/`(로컬 개발)의 `backend_app.py` 참고.

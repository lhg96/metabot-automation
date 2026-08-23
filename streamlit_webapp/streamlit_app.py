"""MetaboT-Automation — 실무자용 대사체 분석 자동화 대시보드

분석 의뢰서(의뢰 문서)와 질량분석(LC-MS) 데이터를 업로드하면 LangGraph 에이전트
파이프라인(FileParser → Entry → Validator → ENPKG → SPARQL → ReportGenerator)이
자동 분석 후 최종 보고서(.md)를 생성합니다. 결과 화면은 탭 구성:
  · 📋 분석 결과    — 동정 대사체/조회 결과 테이블
  · 📊 통계 시각화  — 업로드 CSV의 Volcano Plot (log2FC × -log10(p))
  · 📝 AI 보고서    — 생성된 최종 보고서 미리보기 + 다운로드

실행: env -u PYTHONPATH .venv/bin/streamlit run streamlit_webapp/streamlit_app.py
"""
import os
import sys
from pathlib import Path
from uuid import uuid4

import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st
from langchain_core.messages import HumanMessage

STREAMLIT_APP_DIR = Path(__file__).resolve().parent
REPO_ROOT = STREAMLIT_APP_DIR.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.core.session import create_user_session, initialize_session_context  # noqa: E402
from app.core.workflow.langraph_workflow import create_workflow  # noqa: E402
from app.core.main import llm_creation  # noqa: E402

ENDPOINT = os.environ.get(
    "KG_ENDPOINT_URL", "https://enpkg.commons-lab.org/graphdb/repositories/ENPKG"
)

STEP_LABELS = [
    ("FileParser_agent", "① 의뢰서/데이터 파싱 (연구 목적·시료·검출 물질 → JSON)"),
    ("Entry_Agent", "② 질문 분류"),
    ("Validator", "③ 질문 검증"),
    ("ENPKG_agent", "④ 한국어 엔티티 매핑 + 엔티티 해석 (HMDB/ChEBI/Wikidata)"),
    ("Sparql_query_runner", "⑤ 지식 그래프(ENPKG) SPARQL 조회"),
    ("ReportGenerator", "⑥ RAG 논문 교차 검증 + 최종 보고서 생성"),
]
STEP_ORDER = [k for k, _ in STEP_LABELS]

VOLCANO_COLUMNS = {"Metabolite_Name", "log2_Fold_Change", "p_value"}

# ----------------------------------------------------------------------------
# 세션 초기화
# ----------------------------------------------------------------------------
if "session_id" not in st.session_state:
    st.session_state.session_id = create_user_session()
initialize_session_context(st.session_state.session_id)

if "input_dir" not in st.session_state:
    st.session_state.input_dir = create_user_session(st.session_state.session_id, input_dir=True)
if "session_dir" not in st.session_state:
    st.session_state.session_dir = create_user_session(st.session_state.session_id, user_session_dir=True)
if "thread_id" not in st.session_state:
    st.session_state.thread_id = None
if "app" not in st.session_state:
    st.session_state.app = None
if "processing" not in st.session_state:
    st.session_state.processing = False
if "steps_done" not in st.session_state:
    st.session_state.steps_done = []
if "run_error" not in st.session_state:
    st.session_state.run_error = None
if "extra" not in st.session_state:
    st.session_state.extra = ""

st.set_page_config(
    page_title="🧬 대사체 분석 자동화 시스템 (MetaboT-Automation)",
    page_icon="🧬",
    layout="wide",
)

st.title("🧬 대사체 분석 자동화 시스템")
st.caption(
    "**MetaboT-Automation** — 분석 의뢰서와 질량분석 데이터를 업로드하면 AI 에이전트 "
    "파이프라인이 자동 처리하여 최종 분석 보고서를 생성합니다. "
    "(DeepSeek LLM + ENPKG 지식 그래프)"
)

with st.sidebar:
    st.subheader("🖥️ 시스템 상태")
    has_key = bool(os.environ.get("DEEPSEEK_API_KEY") or os.environ.get("OPENAI_API_KEY"))
    st.markdown(f"- **LLM**: {'✅ DeepSeek 키 설정됨' if has_key else '❌ API 키 없음 (`.env` 확인)'}")
    st.markdown(f"- **지식 그래프**: `ENPKG` (150M 트리플)")
    st.markdown(f"- **세션 ID**: `{st.session_state.session_id[:8]}…`")
    st.divider()
    if st.button("🗑️ 새 세션 시작 (데이터 초기화)"):
        for k in list(st.session_state.keys()):
            del st.session_state[k]
        st.rerun()

# ----------------------------------------------------------------------------
# ① 파일 업로드 섹션 (상단)
# ----------------------------------------------------------------------------
st.subheader("① 파일 업로드")
up_col1, up_col2 = st.columns(2)
with up_col1:
    req_file = st.file_uploader(
        "📄 분석 의뢰서 (PDF / TXT / MD)", type=["pdf", "txt", "md", "markdown"], key="req_upload"
    )
with up_col2:
    data_file = st.file_uploader(
        "📊 질량분석/통계 데이터 (CSV / TSV)", type=["csv", "tsv"], key="data_upload"
    )
ctrl_col1, ctrl_col2 = st.columns([3, 1])
with ctrl_col1:
    st.session_state.extra = st.text_area(
        "💬 추가 분석 지시사항 (선택)",
        placeholder="예: aspidosperma 계열 알칼로이드 동정, 리슈마니아 생물활성 IC50 정보",
        height=70,
    )
with ctrl_col2:
    st.write("")
    st.write("")
    can_start = (req_file is not None or data_file is not None) and not st.session_state.processing
    start = st.button("▶️ 분석 시작", type="primary", use_container_width=True, disabled=not can_start)

if start:
    for up in (req_file, data_file):
        if up is not None:
            dest = Path(st.session_state.input_dir) / Path(up.name).name
            dest.write_bytes(up.getbuffer())
    st.session_state.thread_id = str(uuid4().hex)
    st.session_state.steps_done = []
    st.session_state.run_error = None
    st.session_state.processing = True

# ----------------------------------------------------------------------------
# ② 처리 현황
# ----------------------------------------------------------------------------
st.subheader("② AI 에이전트 처리 현황")
status_box = st.container()

# ----------------------------------------------------------------------------
# 파이프라인 실행
# ----------------------------------------------------------------------------
if st.session_state.processing:
    if st.session_state.app is None:
        with st.spinner("⚙️ LangGraph 파이프라인 초기화 중..."):
            try:
                models = llm_creation()
                st.session_state.app = create_workflow(
                    models=models,
                    session_id=st.session_state.session_id,
                    endpoint_url=ENDPOINT,
                    evaluation=False,
                )
            except Exception as exc:
                st.session_state.run_error = f"파이프라인 초기화 실패: {exc}"
                st.session_state.processing = False

    if st.session_state.processing:
        instruction = (
            "업로드된 분석 의뢰서와 질량분석 데이터를 분석하여 최종 분석 보고서를 생성하십시오."
            + (f"\n추가 지시사항: {st.session_state.extra}" if st.session_state.extra else "")
        )
        try:
            for event in st.session_state.app.stream(
                {"messages": [HumanMessage(content=instruction)]},
                {"configurable": {"thread_id": st.session_state.thread_id}},
            ):
                for node in event.keys():
                    if node not in st.session_state.steps_done:
                        st.session_state.steps_done.append(node)
        except Exception as exc:
            st.session_state.run_error = f"분석 중 오류 발생: {exc}"
        finally:
            st.session_state.processing = False

with status_box:
    if st.session_state.run_error:
        st.error(st.session_state.run_error)
    done = set(st.session_state.steps_done)
    active = None
    if st.session_state.processing:
        active = STEP_ORDER[len(done)] if len(done) < len(STEP_ORDER) else STEP_ORDER[-1]
    for key, label in STEP_LABELS:
        if key in done:
            st.markdown(f"- ✅ **{label}**")
        elif key == active:
            st.markdown(f"- 🔄 **{label}** (진행 중)")
        else:
            st.markdown(f"- ⬜ {label}")
    if st.session_state.processing:
        st.info("🔍 분석이 진행 중입니다. 완료되면 탭에 결과가 표시됩니다...")

# ----------------------------------------------------------------------------
# ③ 최종 결과 (탭 구성)
# ----------------------------------------------------------------------------
st.subheader("③ 최종 결과")
report_path = Path(st.session_state.session_dir) / "final_report.md"
csvs = sorted(Path(st.session_state.session_dir).glob("tmp*.csv"))

tab_result, tab_stat, tab_report = st.tabs(["📋 분석 결과", "📊 통계 시각화", "📝 AI 보고서"])

# --- 📋 분석 결과: 동정 대사체/조회 결과 테이블 -------------------------------
with tab_result:
    if csvs:
        for csv_path in csvs:
            try:
                df = pd.read_csv(csv_path)
                st.markdown(f"**`{csv_path.name}`** — {len(df)}행 × {len(df.columns)}열")
                st.dataframe(df.head(100), use_container_width=True, hide_index=True)
            except Exception as exc:
                st.caption(f"`{csv_path.name}` 읽기 실패: {exc}")
    elif not st.session_state.processing:
        st.caption("아직 조회 결과가 없습니다. '분석 시작' 후 파이프라인이 완료되면 표시됩니다.")

# --- 📊 통계 시각화: Volcano Plot ----------------------------------------------
with tab_stat:
    volcano_df = None
    volcano_source = None

    # 1) 위젯에 현재 업로드된 데이터 파일 우선
    if data_file is not None:
        try:
            df_tmp = pd.read_csv(data_file)
            if VOLCANO_COLUMNS.issubset(set(df_tmp.columns)):
                volcano_df, volcano_source = df_tmp, f"업로드 파일 `{data_file.name}`"
        except Exception:
            pass

    # 2) 세션 입력 디렉터리의 파일 (분석 시작으로 저장된 것)
    if volcano_df is None:
        for p in sorted(Path(st.session_state.input_dir).iterdir()) if Path(st.session_state.input_dir).exists() else []:
            if p.suffix.lower() in (".csv", ".tsv"):
                try:
                    df_tmp = pd.read_csv(p)
                    if VOLCANO_COLUMNS.issubset(set(df_tmp.columns)):
                        volcano_df, volcano_source = df_tmp, f"업로드 파일 `{p.name}`"
                        break
                except Exception:
                    continue

    # 3) 샘플 mock 데이터
    if volcano_df is None:
        mock_path = REPO_ROOT / "samples" / "mock_metabolomics_data.csv"
        if mock_path.exists():
            st.info(
                "📊 Volcano Plot용 데이터가 없습니다. "
                "`Metabolite_Name / log2_Fold_Change / p_value` 컬럼의 CSV를 업로드하거나 "
                "아래 버튼으로 샘플 mock 데이터를 불러오세요."
            )
            if st.button("🎲 샘플 mock 데이터 사용 (mock_metabolomics_data.csv)"):
                volcano_df, volcano_source = pd.read_csv(mock_path), "샘플 `mock_metabolomics_data.csv`"
        else:
            st.info("Volcano Plot용 데이터가 없습니다. `python generate_mock_data.py`로 mock 데이터를 생성 후 업로드하세요.")

    if volcano_df is not None:
        st.markdown(f"**출처**: {volcano_source} — {len(volcano_df)}개 대사체")
        df_v = volcano_df.copy()
        df_v["neg_log10_p"] = -np.log10(df_v["p_value"].clip(lower=1e-300))
        sig = df_v["p_value"] < 0.05
        df_v["regulation"] = "Non-significant"
        df_v.loc[sig & (df_v["log2_Fold_Change"] > 1), "regulation"] = "Up"
        df_v.loc[sig & (df_v["log2_Fold_Change"] < -1), "regulation"] = "Down"

        color_map = {"Up": "#e63946", "Down": "#457b9d", "Non-significant": "#a8a8a8"}
        fig = px.scatter(
            df_v,
            x="log2_Fold_Change",
            y="neg_log10_p",
            color="regulation",
            color_discrete_map=color_map,
            hover_name="Metabolite_Name",
            hover_data={"log2_Fold_Change": ":.3f", "p_value": ":.4e", "neg_log10_p": ":.3f", "regulation": True},
            category_orders={"regulation": ["Up", "Down", "Non-significant"]},
            labels={
                "log2_Fold_Change": "log₂(Fold Change)",
                "neg_log10_p": "-log₁₀(p-value)",
                "regulation": "조절 상태",
            },
            title="Volcano Plot — 대사체 차등 발현",
        )
        fig.add_hline(y=-np.log10(0.05), line_dash="dash", line_color="#444444", line_width=1,
                      annotation_text="p = 0.05", annotation_position="top right")
        fig.add_vline(x=1, line_dash="dot", line_color="#888888", line_width=1)
        fig.add_vline(x=-1, line_dash="dot", line_color="#888888", line_width=1)
        fig.update_layout(
            height=560,
            legend_title_text="조절 상태",
            title_x=0.5,
        )
        st.plotly_chart(fig, use_container_width=True)

        n_up = int(((df_v["regulation"] == "Up")).sum())
        n_down = int(((df_v["regulation"] == "Down")).sum())
        n_ns = int(((df_v["regulation"] == "Non-significant")).sum())
        c1, c2, c3 = st.columns(3)
        c1.metric("🔺 Up (log2FC > 1, p < 0.05)", n_up)
        c2.metric("🔻 Down (log2FC < -1, p < 0.05)", n_down)
        c3.metric("⚪ Non-significant", n_ns)

# --- 📝 AI 보고서 --------------------------------------------------------------
with tab_report:
    if report_path.exists():
        report_text = report_path.read_text(encoding="utf-8")
        st.markdown(report_text)
        st.download_button(
            "📥 최종 보고서 다운로드 (.md)",
            data=report_text.encode("utf-8"),
            file_name="대사체_분석_보고서.md",
            mime="text/markdown",
            type="primary",
            use_container_width=True,
        )
    elif not st.session_state.processing:
        st.caption("보고서가 아직 생성되지 않았습니다. '분석 시작' 후 파이프라인이 완료되면 표시됩니다.")

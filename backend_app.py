"""MetaboT-Automation 백엔드 API (FastAPI) — aiauto 스타일 대시보드용.

LangGraph 파이프라인을 비동기 잡(job)으로 실행하고 상태/결과를 폴링 API로 제공한다.
정적 프론트(대시보드)도 함께 서빙한다.

실행: env -u PYTHONPATH .venv/bin/python -m uvicorn backend_app:app --host 127.0.0.1 --port 8502
"""
import os
import sys
import threading
import uuid
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from fastapi import FastAPI, File, Form, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from langchain_core.messages import HumanMessage
from pydantic import BaseModel

from app.core.main import llm_creation
from app.core.session import create_user_session, initialize_session_context
from app.core.workflow.langraph_workflow import create_workflow

ENDPOINT = os.environ.get(
    "KG_ENDPOINT_URL", "https://enpkg.commons-lab.org/graphdb/repositories/ENPKG"
)

STEP_LABELS = {
    "FileParser_agent": "① 의뢰서/데이터 파싱",
    "Entry_Agent": "② 질문 분류",
    "Validator": "③ 질문 검증",
    "ENPKG_agent": "④ 한국어 엔티티 매핑 + 엔티티 해석",
    "Sparql_query_runner": "⑤ 지식 그래프(ENPKG) SPARQL 조회",
    "ReportGenerator": "⑥ RAG 논문 교차 검증 + 최종 보고서 생성",
}
STEP_ORDER = list(STEP_LABELS.keys())

app = FastAPI(title="MetaboT-Automation API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------------------
# 잡 관리 (스레드 기반, 단일 동시 실행)
# ---------------------------------------------------------------------------
JOBS: dict = {}
_lock = threading.Lock()


def _run_job(job_id: str, session_id: str, files: list, instruction: str) -> None:
    try:
        initialize_session_context(session_id)
        models = llm_creation()
        workflow = create_workflow(
            models=models,
            session_id=session_id,
            endpoint_url=ENDPOINT,
            evaluation=False,
        )
        prompt = (
            "업로드된 분석 의뢰서와 질량분석 데이터를 분석하여 최종 분석 보고서를 생성하십시오."
            + (f"\n추가 지시사항: {instruction}" if instruction else "")
        )
        for event in workflow.stream(
            {"messages": [HumanMessage(content=prompt)]},
            {"configurable": {"thread_id": job_id}},
        ):
            for node in event.keys():
                with _lock:
                    if node not in JOBS[job_id]["steps"]:
                        JOBS[job_id]["steps"].append(node)

        session_dir = create_user_session(session_id, user_session_dir=True)
        report_path = Path(session_dir) / "final_report.md"
        with _lock:
            JOBS[job_id]["status"] = "done"
            if report_path.exists():
                JOBS[job_id]["report"] = report_path.read_text(encoding="utf-8")
            JOBS[job_id]["csvs"] = _collect_csvs(session_dir)
    except Exception as exc:  # noqa: BLE001
        with _lock:
            JOBS[job_id]["status"] = "error"
            JOBS[job_id]["error"] = str(exc)


def _collect_csvs(session_dir: Path) -> list:
    out = []
    for csv_path in sorted(Path(session_dir).glob("tmp*.csv")):
        try:
            import csv as _csv

            with csv_path.open(newline="", encoding="utf-8", errors="replace") as f:
                reader = _csv.DictReader(f)
                rows = [dict(r) for r in list(reader)[:100]]
            out.append(
                {
                    "name": csv_path.name,
                    "n_rows": len(rows),
                    "columns": list(rows[0].keys()) if rows else [],
                    "rows": rows,
                }
            )
        except Exception:
            continue
    return out


class JobOut(BaseModel):
    job_id: str
    status: str = "running"
    steps: list = []
    step_labels: list = []
    error: str | None = None
    report: str | None = None
    csvs: list = []


@app.post("/api/analyze", response_model=JobOut)
async def analyze(
    request_file: UploadFile | None = File(default=None),
    data_file: UploadFile | None = File(default=None),
    instruction: str = Form(default=""),
):
    job_id = uuid.uuid4().hex[:12]
    session_id = create_user_session()
    initialize_session_context(session_id)
    input_dir = create_user_session(session_id, input_dir=True)

    files_staged = []
    for up in (request_file, data_file):
        if up is not None:
            dest = Path(input_dir) / Path(up.filename).name
            dest.write_bytes(await up.read())
            files_staged.append(dest.name)

    with _lock:
        JOBS[job_id] = {
            "status": "running",
            "steps": [],
            "error": None,
            "report": None,
            "csvs": [],
        }

    threading.Thread(
        target=_run_job,
        args=(job_id, session_id, files_staged, instruction),
        daemon=True,
    ).start()

    return JobOut(job_id=job_id, status="running", steps=[], step_labels=[])


@app.get("/api/jobs/{job_id}", response_model=JobOut)
def job_status(job_id: str):
    with _lock:
        job = JOBS.get(job_id)
        if job is None:
            return JobOut(job_id=job_id, status="error", error="job not found")
        return JobOut(
            job_id=job_id,
            status=job["status"],
            steps=job["steps"],
            step_labels=[STEP_LABELS.get(s, s) for s in job["steps"]],
            error=job["error"],
            report=job["report"],
            csvs=job["csvs"],
        )


# ---------------------------------------------------------------------------
# 정적 프론트 서빙 (ai-automation-demo repo — 루트 index.html이 배포본)
# ---------------------------------------------------------------------------
STATIC_DIR = Path(os.environ.get("AIAUTO_DIR", "/Users/hyun/workspace/ai-automation-demo"))


@app.get("/", include_in_schema=False)
def index():
    # 루트 index.html(배포본)만 별도 라우트 — design/이 아니라 루트를 서빙
    return FileResponse(STATIC_DIR / "index.html")


# 루트 repo 전체를 마운트 → /design/styles.css, /src/*.js 커버
# (API 라우트가 먼저 등록되어 있어 /api/* 는 마운트에 가로채이지 않음)
app.mount("/", StaticFiles(directory=STATIC_DIR), name="static")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8502)

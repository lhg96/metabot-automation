"""MetaboT-Automation 백엔드 API (FastAPI) — aiauto 스타일 대시보드용.

LangGraph 파이프라인을 비동기 잡(job)으로 실행하고 상태/결과를 폴링 API로 제공한다.
정적 프론트(대시보드)도 함께 서빙한다.

실행: env -u PYTHONPATH .venv/bin/python -m uvicorn backend_app:app --host 127.0.0.1 --port 8502
"""
import hashlib
import json
import logging
import os
import secrets
import subprocess
import sys
import threading
import uuid
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from itsdangerous import BadSignature, SignatureExpired, TimestampSigner
from langchain_core.messages import HumanMessage
from pydantic import BaseModel

from app.core.main import llm_creation
from app.core.session import create_user_session, initialize_session_context
from app.core.workflow.langraph_workflow import create_workflow

logger = logging.getLogger("metabot.auth")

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

# ===========================================================================
# 인증 (auth) — admin 1 + 허가 사용자 화이트리스트, httpOnly 서명 쿠키 세션
#
# 비밀번호는 절대 코드에 하드코딩하지 않는다 (PUBLIC repo):
#   · admin  : macOS 키체인 `security find-generic-password -s metabot-admin -w`
#              (실패 시 환경변수 APP_ADMIN_PASSWORD 폴백)
#   · user   : config/users.json (비추적, sha256 해시 저장)
#              + 환경변수 APP_USERS_OVERRIDE (JSON, users.json보다 우선)
# 세션 토큰: itsdangerous TimestampSigner (max_age 12시간)
#   secret = APP_SECRET 환경변수 → 키체인 metabot-app-secret →
#   없으면 기동 시 랜덤 생성(+경고 로그; 서버 재시작 시 기존 세션 전부 만료됨)
# 쿠키가 없거나 유효하지 않으면 role=guest — guest는 실제 LLM/API 호출 차단,
# 데모(프론트 DEMO_MODE=true 샘플 재생)만 가능.
# ===========================================================================
COOKIE_NAME = "metabot_session"
SESSION_MAX_AGE = 12 * 60 * 60  # 12시간
USERS_FILE = Path(os.environ.get("APP_USERS_FILE", REPO_ROOT / "config" / "users.json"))


def _keychain(service: str) -> str | None:
    """macOS 키체인에서 secret 조회. 실패/부재 시 None (테스트는 monkeypatch로 격리)."""
    try:
        out = subprocess.run(
            ["security", "find-generic-password", "-s", service, "-w"],
            capture_output=True, text=True, timeout=5,
        )
    except Exception:
        return None
    if out.returncode != 0:
        return None
    value = out.stdout.strip()
    return value or None


class _ObjTimestampSigner(TimestampSigner):
    """sign_object/unsign_object 헬퍼 (TimestampSigner has no native object methods)."""

    def sign_object(self, obj) -> bytes:
        import json as _json

        return self.sign(_json.dumps(obj, separators=(",", ":")).encode("utf-8"))

    def unsign_object(self, signed: str, max_age: int | None = None):
        import json as _json

        return _json.loads(self.unsign(signed, max_age=max_age).decode("utf-8"))


_signer: TimestampSigner | None = None


def _get_signer() -> TimestampSigner:
    global _signer
    if _signer is None:
        secret = os.environ.get("APP_SECRET") or _keychain("metabot-app-secret")
        if not secret:
            secret = secrets.token_hex(32)
            logger.warning(
                "APP_SECRET/키체인(metabot-app-secret) 미설정 — 임의 시크릿 생성. "
                "서버 재시작 시 기존 로그인 세션이 모두 만료됩니다."
            )
        _signer = _ObjTimestampSigner(secret)
    return _signer


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _load_users() -> dict:
    """허가 사용자 목록. {username: {"password_sha256": ..., "role": "user"}} 형태.
    우선순위: APP_USERS_OVERRIDE(JSON) > config/users.json."""
    override = os.environ.get("APP_USERS_OVERRIDE")
    if override:
        try:
            return json.loads(override)
        except json.JSONDecodeError:
            logger.error("APP_USERS_OVERRIDE 파싱 실패 — users.json으로 폴백")
    if USERS_FILE.exists():
        try:
            return json.loads(USERS_FILE.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            logger.error("users.json 파싱 실패: %s", USERS_FILE)
    return {}


def _save_users(users: dict) -> None:
    USERS_FILE.parent.mkdir(parents=True, exist_ok=True)
    USERS_FILE.write_text(json.dumps(users, ensure_ascii=False, indent=2), encoding="utf-8")


def _verify_admin_password(password: str) -> bool:
    expected = os.environ.get("APP_ADMIN_PASSWORD") or _keychain("metabot-admin")
    return bool(expected) and secrets.compare_digest(password, expected)


def _make_session(username: str, role: str) -> str:
    return _get_signer().sign_object({"u": username, "r": role}).decode("utf-8")


def _read_session(request: Request) -> dict:
    """쿠키 세션 복원. 유효 세션 없으면 guest."""
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        return {"username": None, "role": "guest"}
    try:
        payload = _get_signer().unsign_object(token, max_age=SESSION_MAX_AGE)
        role = payload.get("r")
        if role not in ("admin", "user"):
            return {"username": None, "role": "guest"}
        return {"username": payload.get("u"), "role": role}
    except (BadSignature, SignatureExpired):
        return {"username": None, "role": "guest"}


def _guest_401() -> HTTPException:
    return HTTPException(
        status_code=401,
        detail="로그인이 필요합니다. guest는 데모만 가능합니다 (실제 분석은 로그인 후 이용).",
    )


def require_auth(request: Request) -> dict:
    """POST /api/analyze 등 실분석 경로 보호 — admin|user만 통과."""
    session = _read_session(request)
    if session["role"] not in ("admin", "user"):
        raise _guest_401()
    return session


def require_admin(request: Request) -> dict:
    session = require_auth(request)
    if session["role"] != "admin":
        raise HTTPException(status_code=403, detail="admin 권한이 필요합니다.")
    return session


class LoginIn(BaseModel):
    username: str
    password: str


@app.post("/api/auth/login")
def auth_login(body: LoginIn, response: Response):
    username, password = body.username.strip(), body.password
    if username == "admin":
        if not _verify_admin_password(password):
            raise HTTPException(status_code=401, detail="아이디 또는 비밀번호가 올바르지 않습니다.")
        role = "admin"
    else:
        entry = _load_users().get(username)
        if not entry or not secrets.compare_digest(
            _sha256(password), entry.get("password_sha256", "")
        ):
            raise HTTPException(status_code=401, detail="아이디 또는 비밀번호가 올바르지 않습니다.")
        role = entry.get("role", "user")
    token = _make_session(username, role)
    response.set_cookie(
        COOKIE_NAME, token,
        max_age=SESSION_MAX_AGE, httponly=True, samesite="lax",
        secure=bool(os.environ.get("APP_COOKIE_SECURE")),
    )
    return {"ok": True, "username": username, "role": role}


@app.post("/api/auth/logout")
def auth_logout(response: Response):
    response.delete_cookie(COOKIE_NAME)
    return {"ok": True}


@app.get("/api/auth/me")
def auth_me(request: Request):
    session = _read_session(request)
    return {
        "username": session["username"],
        "role": session["role"],
        "demo_only": session["role"] == "guest",
    }


# ---- admin 사용자 관리 (화이트리스트 users.json) ----
class UserIn(BaseModel):
    username: str
    password: str
    role: str = "user"


@app.get("/api/admin/users", dependencies=[Depends(require_admin)])
def admin_list_users():
    users = _load_users()
    return {
        "users": [
            {"username": u, "role": v.get("role", "user")}
            for u, v in sorted(users.items())
        ]
    }


@app.post("/api/admin/users", dependencies=[Depends(require_admin)])
def admin_add_user(body: UserIn):
    username = body.username.strip()
    if not username or username == "admin":
        raise HTTPException(status_code=400, detail="사용할 수 없는 아이디입니다.")
    if body.role not in ("user", "admin"):
        raise HTTPException(status_code=400, detail="role은 user 또는 admin이어야 합니다.")
    users = _load_users()
    if username in users:
        raise HTTPException(status_code=409, detail="이미 존재하는 아이디입니다.")
    users[username] = {"password_sha256": _sha256(body.password), "role": body.role}
    if os.environ.get("APP_USERS_OVERRIDE"):
        raise HTTPException(
            status_code=409,
            detail="APP_USERS_OVERRIDE 환경변수가 설정돼 있어 users.json에 저장할 수 없습니다.",
        )
    _save_users(users)
    return {"ok": True, "username": username, "role": body.role}


@app.delete("/api/admin/users/{username}", dependencies=[Depends(require_admin)])
def admin_delete_user(username: str):
    users = _load_users()
    if username not in users:
        raise HTTPException(status_code=404, detail="존재하지 않는 사용자입니다.")
    del users[username]
    if os.environ.get("APP_USERS_OVERRIDE"):
        raise HTTPException(
            status_code=409,
            detail="APP_USERS_OVERRIDE 환경변수가 설정돼 있어 users.json에 저장할 수 없습니다.",
        )
    _save_users(users)
    return {"ok": True, "deleted": username}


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
    request: Request,
    request_file: UploadFile | None = File(default=None),
    data_file: UploadFile | None = File(default=None),
    instruction: str = Form(default=""),
):
    session = require_auth(request)  # guest는 401 — 실제 LLM/API 호출 차단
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
            "owner": session["username"],   # job_id → 사용자 매핑 (본인만 조회)
        }

    threading.Thread(
        target=_run_job,
        args=(job_id, session_id, files_staged, instruction),
        daemon=True,
    ).start()

    return JobOut(job_id=job_id, status="running", steps=[], step_labels=[])


@app.get("/api/jobs/{job_id}", response_model=JobOut)
def job_status(job_id: str, session: dict = Depends(require_auth)):
    with _lock:
        job = JOBS.get(job_id)
        if job is None:
            return JobOut(job_id=job_id, status="error", error="job not found")
        if session["role"] != "admin" and job.get("owner") != session["username"]:
            raise HTTPException(status_code=403, detail="본인의 job만 조회할 수 있습니다.")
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
STATIC_DIR = Path(os.environ.get("AIAUTO_DIR", REPO_ROOT))


@app.get("/", include_in_schema=False)
def index():
    # 루트 index.html(배포본)만 별도 라우트 — design/이 아니라 루트를 서빙
    # 브라우저 휴리스틱 캐시로 구버전(로그인 UI 없는) index.html이 남지 않도록 no-cache 강제
    return FileResponse(STATIC_DIR / "index.html", headers={"Cache-Control": "no-cache"})


# 루트 repo 전체를 마운트 → /design/styles.css, /src/*.js 커버
# (API 라우트가 먼저 등록되어 있어 /api/* 는 마운트에 가로채이지 않음)
app.mount("/", StaticFiles(directory=STATIC_DIR), name="static")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8502)

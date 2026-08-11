#!/usr/bin/env python3
"""
MetaboT-Automation 데모 정적 서버 (배포용)

제안용 데모 모드는 클라이언트 사이드 시뮬레이션(DEMO_MODE)으로 동작하므로
백엔드 파이프라인(DeepSeek/SPARQL) 없이 정적 파일만 서빙한다.

실행:
    venv/bin/python -m uvicorn serve_demo:app --host 127.0.0.1 --port 8502

실제 파이프라인 연동이 필요해지면 metabot-sample/backend_app.py (실백엔드) 참고.
"""
import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware

ROOT = Path(os.environ.get("DEMO_ROOT", Path(__file__).resolve().parent))


class NoCacheMiddleware(BaseHTTPMiddleware):
    """CSS/JS 캐시버스터(?v=)와 조합해 항상 최신 파일을 서빙."""

    async def dispatch(self, request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-cache, max-age=0, must-revalidate"
        return response


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
app.add_middleware(NoCacheMiddleware)


@app.get("/", include_in_schema=False)
async def index():
    return FileResponse(ROOT / "index.html")


app.mount("/", StaticFiles(directory=ROOT, html=True), name="static")

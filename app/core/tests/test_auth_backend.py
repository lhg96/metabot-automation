"""인증/세션 백엔드 테스트 — TestClient 기반.

키체인 subprocess는 monkeypatch로 격리(실제 키체인 호출 금지).
admin 비밀번호는 APP_ADMIN_PASSWORD 환경변수로 주입한다.

실행: env -u PYTHONPATH venv/bin/python -m pytest app/core/tests/test_auth_backend.py -q
"""
import hashlib
import importlib
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

backend_app = importlib.import_module("backend_app")


@pytest.fixture
def client(tmp_path, monkeypatch):
    """키체인/사용자파일 격리 + 세션 시크릿 고정 후 TestClient 반환."""
    # 1) 실제 키체인 호출 차단 — 어떤 service든 None 반환
    monkeypatch.setattr(backend_app, "_keychain", lambda service: None)
    # 2) admin 비밀번호는 환경변수로 주입 (테스트 전용 값)
    monkeypatch.setenv("APP_ADMIN_PASSWORD", "test-admin-pw")
    monkeypatch.setenv("APP_SECRET", "test-secret-for-pytest")
    # 3) users.json은 임시 경로로 격리
    monkeypatch.setattr(backend_app, "USERS_FILE", tmp_path / "users.json")
    # 4) signer 캐시 리셋 (APP_SECRET 재반영)
    monkeypatch.setattr(backend_app, "_signer", None)
    return TestClient(backend_app.app)


def _sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def test_me_without_cookie_is_guest(client):
    r = client.get("/api/auth/me")
    assert r.status_code == 200
    data = r.json()
    assert data["role"] == "guest"
    assert data["demo_only"] is True
    assert data["username"] is None


def test_admin_login_success_sets_httponly_cookie(client):
    r = client.post("/api/auth/login", json={"username": "admin", "password": "test-admin-pw"})
    assert r.status_code == 200
    assert r.json()["role"] == "admin"
    set_cookie = r.headers["set-cookie"]
    assert "metabot_session=" in set_cookie
    assert "httponly" in set_cookie.lower()


def test_admin_login_failure(client):
    r = client.post("/api/auth/login", json={"username": "admin", "password": "wrong"})
    assert r.status_code == 401


def test_guest_cannot_analyze(client):
    r = client.post("/api/analyze", data={"instruction": "분석"})
    assert r.status_code == 401
    assert "guest" in r.json()["detail"]


def test_analyze_requires_auth_even_with_files(client):
    r = client.post(
        "/api/analyze",
        data={"instruction": ""},
        files={"data_file": ("x.csv", "a,b\n1,2", "text/csv")},
    )
    assert r.status_code == 401


def test_jobs_without_cookie_returns_401(client):
    r = client.get("/api/jobs/nonexistent")
    assert r.status_code == 401


def test_tampered_cookie_is_guest(client):
    bad = client.post("/api/auth/login", json={"username": "admin", "password": "test-admin-pw"})
    assert bad.status_code == 200
    client.cookies.clear()
    client.cookies.set("metabot_session", "tampered-value")
    r = client.get("/api/auth/me")
    assert r.json()["role"] == "guest"
    # 변조 쿠키로는 실분석 호출도 차단
    assert client.post("/api/analyze", data={"instruction": "x"}).status_code == 401


def test_whitelist_user_login_flow(client):
    import json

    backend_app.USERS_FILE.write_text(
        json.dumps({"alice": {"password_sha256": _sha("alice-pw"), "role": "user"}}),
        encoding="utf-8",
    )
    r = client.post("/api/auth/login", json={"username": "alice", "password": "alice-pw"})
    assert r.status_code == 200
    assert r.json()["role"] == "user"
    me = client.get("/api/auth/me")
    assert me.json() == {"username": "alice", "role": "user", "demo_only": False}
    # 로그아웃 → guest 복귀
    lo = client.post("/api/auth/logout")
    assert lo.status_code == 200
    assert client.get("/api/auth/me").json()["role"] == "guest"


def test_whitelist_wrong_password(client):
    import json

    backend_app.USERS_FILE.write_text(
        json.dumps({"bob": {"password_sha256": _sha("bob-pw"), "role": "user"}}),
        encoding="utf-8",
    )
    r = client.post("/api/auth/login", json={"username": "bob", "password": "nope"})
    assert r.status_code == 401


def test_admin_user_crud(client):
    # 미인증 접근 차단
    assert client.get("/api/admin/users").status_code == 401
    # guest로는 사용자 추가 불가
    assert client.post(
        "/api/admin/users", json={"username": "carol", "password": "pw"}
    ).status_code == 401
    # admin 로그인
    client.post("/api/auth/login", json={"username": "admin", "password": "test-admin-pw"})
    # 추가
    r = client.post(
        "/api/admin/users", json={"username": "carol", "password": "carol-pw", "role": "user"}
    )
    assert r.status_code == 200
    # 목록
    users = client.get("/api/admin/users").json()["users"]
    assert {"username": "carol", "role": "user"} in users
    # carol로 로그인 가능한지 (세션 교체)
    client.post("/api/auth/login", json={"username": "carol", "password": "carol-pw"})
    assert client.get("/api/auth/me").json()["role"] == "user"
    # 일반 user는 admin API 403
    assert client.post(
        "/api/admin/users", json={"username": "dave", "password": "pw"}
    ).status_code == 403
    # 다시 admin 로그인 후 삭제
    client.post("/api/auth/login", json={"username": "admin", "password": "test-admin-pw"})
    r = client.delete("/api/admin/users/carol")
    assert r.status_code == 200
    assert client.get("/api/admin/users").json()["users"] == []
    # 삭제 후 로그인 불가
    client.cookies.clear()
    assert client.post(
        "/api/auth/login", json={"username": "carol", "password": "carol-pw"}
    ).status_code == 401


def test_admin_cannot_add_duplicate_or_admin_name(client):
    client.post("/api/auth/login", json={"username": "admin", "password": "test-admin-pw"})
    assert client.post(
        "/api/admin/users", json={"username": "admin", "password": "x"}
    ).status_code == 400
    client.post("/api/admin/users", json={"username": "erin", "password": "pw"})
    assert client.post(
        "/api/admin/users", json={"username": "erin", "password": "x"}
    ).status_code == 409


def test_users_override_env_wins(client, monkeypatch):
    import json

    monkeypatch.setenv(
        "APP_USERS_OVERRIDE",
        json.dumps({"frank": {"password_sha256": _sha("frank-pw"), "role": "user"}}),
    )
    r = client.post("/api/auth/login", json={"username": "frank", "password": "frank-pw"})
    assert r.status_code == 200
    # override 활성 시 admin API 쓰기는 409 (파일과 불일치 방지)
    client.post("/api/auth/login", json={"username": "admin", "password": "test-admin-pw"})
    assert client.post(
        "/api/admin/users", json={"username": "gina", "password": "pw"}
    ).status_code == 409


def test_job_not_found_returns_error_shape_for_logged_in(client):
    """로그인 사용자의 존재하지 않는 job 조회 — 기존 JobOut 응답 형식 유지 확인."""
    client.post("/api/auth/login", json={"username": "admin", "password": "test-admin-pw"})
    r = client.get("/api/jobs/deadbeef")
    assert r.status_code == 200
    body = r.json()
    assert body["job_id"] == "deadbeef"
    assert body["status"] == "error"
    assert body["error"] == "job not found"

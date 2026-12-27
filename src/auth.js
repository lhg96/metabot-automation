/* =========================================================================
 * auth.js — MetaboT-Automation 로그인 / 사용자 관리 (바닐라JS)
 *
 * 백엔드: POST /api/auth/login · POST /api/auth/logout · GET /api/auth/me
 *         GET/POST/DELETE /api/admin/users (admin 전용)
 * 세션:   httpOnly 서명 쿠키 → fetch에 credentials: 'same-origin' 필수.
 *
 * 역할(role)에 따른 프론트 모드:
 *   guest          → DEMO_MODE=true 유지 (데모 샘플 재생만 가능)
 *   admin | user   → DEMO_MODE=false 전환 + REAL BACKEND 경로 사용
 *
 * i18n: src/i18n.js의 MetabotI18n.t 사용 (키 없으면 한국어 폴백).
 * ======================================================================= */
(function (global) {
  'use strict';

  function T(key, fallback) {
    var i18n = global.MetabotI18n;
    if (i18n && typeof i18n.t === 'function') {
      var v = i18n.t(key);
      if (v && v !== key) return v;
    }
    return fallback || key;
  }

  function $(id) { return document.getElementById(id); }

  function apiFetch(url, opts) {
    opts = opts || {};
    opts.credentials = 'same-origin';   // httpOnly 세션 쿠키 전송
    if (opts.body && !(opts.body instanceof FormData)) {
      opts.headers = { 'Content-Type': 'application/json' };
    }
    return fetch(url, opts);
  }

  /* ------------------------------ 상태 ------------------------------ */
  var session = { username: null, role: 'guest' };

  function isLoggedIn() { return session.role === 'admin' || session.role === 'user'; }

  function setDemoMode(demo) {
    var M = global.AIStudio && global.AIStudio.Metabot;
    if (M && typeof M.setDemoMode === 'function') M.setDemoMode(demo);
  }

  /* ------------------------------ 헤더 UI ------------------------------ */
  function renderHeader() {
    var loginBtn = $('auth-login-btn');
    var badge = $('auth-badge');
    var adminBtn = $('auth-admin-btn');
    var logoutBtn = $('auth-logout-btn');
    if (!loginBtn || !badge) return;

    if (isLoggedIn()) {
      loginBtn.hidden = true;
      badge.hidden = false;
      var roleLabel = session.role === 'admin' ? T('auth_badge_admin', '관리자') : T('auth_badge_user', '사용자');
      badge.textContent = '@' + session.username + ' (' + roleLabel + ')';
      logoutBtn.hidden = false;
      adminBtn.hidden = session.role !== 'admin';
    } else {
      loginBtn.hidden = false;
      badge.hidden = true;
      badge.textContent = '';
      logoutBtn.hidden = true;
      adminBtn.hidden = true;
    }
  }

  /* ------------------------------ 로그인 모달 ------------------------------ */
  function openLoginModal() {
    var ov = $('modal-login');
    if (!ov) return;
    $('login-error').hidden = true;
    $('login-username').value = '';
    $('login-password').value = '';
    ov.hidden = false;
    document.body.classList.add('modal-open');
    $('login-username').focus();
  }

  function closeOverlay(ov) {
    if (!ov) return;
    ov.hidden = true;
    if (!document.querySelector('.modal-overlay:not([hidden])')) {
      document.body.classList.remove('modal-open');
    }
  }

  async function handleLoginSubmit(e) {
    e.preventDefault();
    var errBox = $('login-error');
    errBox.hidden = true;
    var username = $('login-username').value.trim();
    var password = $('login-password').value;
    if (!username || !password) return;
    try {
      var res = await apiFetch('/api/auth/login', {
        method: 'POST',
        body: JSON.stringify({ username: username, password: password }),
      });
      if (!res.ok) {
        // 401: 서버 detail 우선, 없으면 공통 메시지
        var detail = '';
        try {
          var j = await res.json();
          detail = j && j.detail ? String(j.detail) : '';
        } catch (err) { /* body 없음 */ }
        errBox.textContent = detail || T('auth_login_failed', '아이디 또는 비밀번호가 올바르지 않습니다.');
        errBox.hidden = false;
        return;
      }
      var data = await res.json();
      session = { username: data.username, role: data.role };
      closeOverlay($('modal-login'));
      applySession();
    } catch (err) {
      errBox.textContent = T('auth_network_error', '서버에 연결할 수 없습니다.');
      errBox.hidden = false;
    }
  }

  async function handleLogout() {
    try { await apiFetch('/api/auth/logout', { method: 'POST' }); } catch (err) { /* 쿠키 만료 무시 */ }
    session = { username: null, role: 'guest' };
    applySession();
  }

  /* 세션 반영: 헤더 + DEMO_MODE 전환 */
  function applySession() {
    renderHeader();
    setDemoMode(!isLoggedIn());   // admin|user → 실분석 경로, guest → 데모
    if (isLoggedIn()) {
      $('auth-admin-btn').addEventListener('click', openUsersModal);
    }
  }

  /* ------------------------------ 사용자 관리 모달 (admin) ------------------------------ */
  function openUsersModal() {
    var ov = $('modal-users');
    if (!ov) return;
    $('user-add-error').hidden = true;
    ov.hidden = false;
    document.body.classList.add('modal-open');
    loadUsers();
  }

  async function loadUsers() {
    var list = $('user-list');
    if (!list) return;
    try {
      var res = await apiFetch('/api/admin/users');
      if (!res.ok) {
        list.innerHTML = '<div class="user-list__msg">HTTP ' + res.status + '</div>';
        return;
      }
      var data = await res.json();
      var users = data.users || [];
      if (!users.length) {
        list.innerHTML = '<div class="user-list__empty">' + T('auth_users_empty', '등록된 허가 사용자가 없습니다.') + '</div>';
        return;
      }
      var html = '';
      users.forEach(function (u) {
        var role = u.role === 'admin' ? T('auth_badge_admin', '관리자') : T('auth_badge_user', '사용자');
        html += '<div class="user-list__row">' +
          '<span class="user-list__name">' + esc(u.username) + '</span>' +
          '<span class="user-list__role">' + esc(role) + '</span>' +
          '<button class="user-list__del" type="button" data-del-user="' + esc(u.username) + '">' +
          T('auth_user_delete', '삭제') + '</button></div>';
      });
      list.innerHTML = html;
    } catch (err) {
      list.innerHTML = '<div class="user-list__msg">' + T('auth_network_error', '서버에 연결할 수 없습니다.') + '</div>';
    }
  }

  async function handleUserAdd(e) {
    e.preventDefault();
    var errBox = $('user-add-error');
    errBox.hidden = true;
    var username = $('user-add-username').value.trim();
    var password = $('user-add-password').value;
    if (!username || !password) return;
    try {
      var res = await apiFetch('/api/admin/users', {
        method: 'POST',
        body: JSON.stringify({ username: username, password: password, role: 'user' }),
      });
      if (!res.ok) {
        var detail = '';
        try {
          var j = await res.json();
          detail = j && j.detail ? String(j.detail) : '';
        } catch (err2) { /* ignore */ }
        errBox.textContent = detail || ('HTTP ' + res.status);
        errBox.hidden = false;
        return;
      }
      $('user-add-username').value = '';
      $('user-add-password').value = '';
      loadUsers();
    } catch (err) {
      errBox.textContent = T('auth_network_error', '서버에 연결할 수 없습니다.');
      errBox.hidden = false;
    }
  }

  async function handleUserDelete(e) {
    var btn = e.target.closest('[data-del-user]');
    if (!btn) return;
    var username = btn.getAttribute('data-del-user');
    if (!global.confirm(username + ' 사용자를 삭제할까요?')) return;
    var errBox = $('user-add-error');
    errBox.hidden = true;
    try {
      var res = await apiFetch('/api/admin/users/' + encodeURIComponent(username), { method: 'DELETE' });
      if (!res.ok) {
        var detail = '';
        try {
          var j = await res.json();
          detail = j && j.detail ? String(j.detail) : '';
        } catch (err2) { /* ignore */ }
        errBox.textContent = detail || ('HTTP ' + res.status);
        errBox.hidden = false;
        return;
      }
      loadUsers();
    } catch (err) {
      errBox.textContent = T('auth_network_error', '서버에 연결할 수 없습니다.');
      errBox.hidden = false;
    }
  }

  function esc(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  /* ------------------------------ 초기화 ------------------------------ */
  function init() {
    // 헤더 버튼
    var loginBtn = $('auth-login-btn');
    var logoutBtn = $('auth-logout-btn');
    if (loginBtn) loginBtn.addEventListener('click', openLoginModal);
    if (logoutBtn) logoutBtn.addEventListener('click', handleLogout);

    // 로그인 폼
    var loginForm = $('login-form');
    if (loginForm) loginForm.addEventListener('submit', handleLoginSubmit);

    // 사용자 추가 폼 + 목록 삭제 (위임)
    var addForm = $('user-add-form');
    if (addForm) addForm.addEventListener('submit', handleUserAdd);
    var userList = $('user-list');
    if (userList) userList.addEventListener('click', handleUserDelete);

    // 현재 세션 조회 → UI 반영 (쿠키 없으면 role=guest → 데모 모드 유지)
    apiFetch('/api/auth/me')
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (data) {
        if (data && data.username) {
          session = { username: data.username, role: data.role };
        } else {
          session = { username: null, role: 'guest' };
        }
        applySession();
      })
      .catch(function () {
        // 백엔드 꺼짐/정적 배포 → guest(데모) 유지
        session = { username: null, role: 'guest' };
        renderHeader();
      });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else { init(); }

  global.MetabotAuth = {
    getSession: function () { return session; },
    isLoggedIn: isLoggedIn,
  };
})(window);

/* =========================================================================
 * view.js — 왼쪽 네비게이션 + 뷰 전환 (라운드2)
 *
 * 구조:
 *   .shell
 *     nav.side-nav > .side-nav__item[data-view="run|result|admin"]
 *     main.view[data-view-panel="run|result|admin"]  (hidden 토글)
 *
 * 동작:
 *   - .side-nav__item 클릭 → 해당 뷰 표시 + hash 동기화 (#/run #/result #/admin)
 *   - 페이지 로드 시 hash 없으면 #/run (실행 뷰 기본)
 *   - hashchange 이벤트도 처리 (뒤로가기/직접 URL 입력 대응)
 *   - [data-view] 버튼 일반 위임 (결과 뷰 안내 배너 / 관리자 자리표시 버튼)
 *   - 뷰 전환은 display만 토글 → 시뮬레이션/샘플 상태는 그대로 유지
 *   - 샘플 선택 시 결과 뷰로 자동 전환하지 않음 (실행 뷰 유지)
 *   - ▶️ 분석 시작 클릭 시 실행 뷰 유지 + 파이프라인/로그가 보이도록 스크롤
 *
 * orchestrator.js / metabot.js 이후(맨 마지막)에 로드한다.
 * ======================================================================= */
(function (global) {
  'use strict';

  var VIEWS = ['run', 'result', 'admin'];

  function $(s, r) { return (r || document).querySelector(s); }
  function $$(s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); }

  /* 현재 hash → 뷰 이름 (없거나 알 수 없으면 'run') */
  function currentView() {
    var m = (global.location.hash || '').match(/^#\/(run|result|admin)(?:[?#]|$)/);
    return m ? m[1] : 'run';
  }

  /* 결과 뷰 안내 배너: 샘플 미선택 상태일 때만 표시 */
  function refreshResultHint() {
    var hint = $('#result-empty-hint');
    if (!hint) return;
    var detail = $('[data-slot="sample-detail"]');
    hint.hidden = !!(detail && !detail.hidden);
  }

  function goToView(name) {
    if (VIEWS.indexOf(name) === -1) name = 'run';

    $$('.side-nav__item').forEach(function (btn) {
      var on = btn.getAttribute('data-view') === name;
      btn.classList.toggle('is-active', on);
      btn.setAttribute('aria-current', on ? 'page' : 'false');
    });
    $$('[data-view-panel]').forEach(function (panel) {
      panel.hidden = panel.getAttribute('data-view-panel') !== name;
    });

    if (global.location.hash !== '#/' + name) {
      try { global.location.hash = '#/' + name; } catch (e) { /* noop */ }
    }
    refreshResultHint();

    // 숨김 → 표시 전환 후 Plotly 차트 크기 재계산 (hidden 상태에서 렌더된 경우 대비)
    if (name === 'result' && global.Plotly) {
      setTimeout(function () {
        $$('.plotly-graph').forEach(function (g) {
          try { global.Plotly.Plots.resize(g); } catch (e) { /* noop */ }
        });
      }, 60);
    }
  }

  function onReady(fn) {
    if (document.readyState !== 'loading') { fn(); } else {
      document.addEventListener('DOMContentLoaded', fn);
    }
  }

  onReady(function () {
    // 사이드바 네비게이션 클릭
    $$('.side-nav__item').forEach(function (btn) {
      btn.addEventListener('click', function () { goToView(btn.getAttribute('data-view')); });
    });

    // 일반 [data-view] 버튼 위임 (결과 안내 배너 / 관리자 자리표시)
    document.addEventListener('click', function (e) {
      var btn = e.target.closest('[data-view]');
      if (!btn || btn.classList.contains('side-nav__item')) return;
      goToView(btn.getAttribute('data-view'));
    });

    // hash 직접 변경 (뒤로가기 · URL 입력) 대응
    global.addEventListener('hashchange', function () { goToView(currentView()); });

    // 샘플 선택 시 결과 안내 배너 갱신 — 실행 뷰 유지 (자동 전환 금지)
    document.addEventListener('click', function (e) {
      if (e.target.closest('.sample-row')) refreshResultHint();
    });

    // 샘플 상세 패널 hidden 토글(비동기 로드 완료) 시 배너 갱신
    var detailEl = $('[data-slot="sample-detail"]');
    if (detailEl && global.MutationObserver) {
      var mo = new MutationObserver(function () { refreshResultHint(); });
      mo.observe(detailEl, { attributes: true, attributeFilter: ['hidden'] });
    }

    // ▶️ 분석 시작: 실행 뷰 유지 + 파이프라인 스트립/로그가 보이도록 스크롤
    var runBtn = $('#run-btn');
    if (runBtn) {
      runBtn.addEventListener('click', function () {
        goToView('run');
        var main = $('.run-main');
        if (main && main.scrollTo) main.scrollTo({ top: 0, behavior: 'smooth' });
      });
    }

    // 초기 뷰: hash 없으면 #/run
    if (!global.location.hash) {
      try { global.location.hash = '#/run'; } catch (e) { /* noop */ }
    }
    goToView(currentView());
  });
})(window);

/* =========================================================================
 * orchestrator.js — UI 결합 레이어
 * 디자인(HTML/CSS)은 변경하지 않고, 마운트 포인트만 조작한다.
 * ======================================================================= */
(function (global) {
  'use strict';

  var NS = global.AIStudio;
  var Orchestrator = NS.agents.Orchestrator;
  var memory = new NS.RunContext('');

  var $  = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };

  var els = {};
  var running = false;
  var runStart = 0;
  var doneCount = 0;
  var timer = null;
  var totalNodes = 5;

  function esc(s) {
    return String(s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  function stamp() {
    var ms = runStart ? (performance.now() - runStart) : 0;
    var s = Math.floor(ms / 1000);
    return '[' + String(Math.floor(s / 60)).padStart(2, '0') + ':' +
           String(s % 60).padStart(2, '0') + '.' + Math.floor((ms % 1000) / 100) + ']';
  }

  /* ------------------------------ 노드 상태 ------------------------------ */
  function node(agent) { return $('.node[data-agent="' + agent + '"]', els.pipeline); }

  function setNode(agent, state, meta) {
    var n = node(agent);
    if (!n) return;
    n.setAttribute('data-state', state);
    if (meta !== undefined) {
      var slot = $('[data-slot="meta"]', n);
      if (slot) slot.textContent = meta;
    }
  }

  function resetNodes() {
    $$('.node', els.pipeline).forEach(function (n) {
      n.setAttribute('data-state', 'idle');
      var s = $('[data-slot="meta"]', n);
      if (s) s.textContent = '';
    });
    doneCount = 0;
    totalNodes = 5;
    setSummary(0, totalNodes, 0);
  }

  function setSummary(done, total, ms) {
    if (els.sumDone)  els.sumDone.textContent = done;
    if (els.sumTotal) els.sumTotal.textContent = total;
    if (els.sumDur)   els.sumDur.textContent = (ms / 1000).toFixed(1) + 's';
  }

  /* -------------------------------- 로그 -------------------------------- */
  function log(agent, state, text) {
    if (els.logEmpty) els.logEmpty.hidden = true;
    var entry = document.createElement('div');
    entry.className = 'log-entry';
    entry.setAttribute('data-state', state === 'retry' ? 'running' : state);
    entry.innerHTML =
      '<div class="log-entry__head">' +
        '<span class="log-entry__agent">' + esc(agent) + '</span>' +
        '<span class="log-entry__state log-entry__state--' +
          (state === 'failed' ? 'failed' : state === 'done' ? 'done' : 'running') + '">' +
          esc(state) + '</span>' +
        '<span class="log-entry__time">' + stamp() + '</span>' +
      '</div>' +
      '<div class="log-entry__body">' + text + '</div>';
    els.logList.appendChild(entry);
    els.logList.scrollTop = els.logList.scrollHeight;
  }

  /* ------------------------------ 결과 렌더 ------------------------------ */
  function mdToHtml(md) {
    var html = esc(md)
      .replace(/^### (.*)$/gm, '<h3>$1</h3>')
      .replace(/^## (.*)$/gm, '<h2>$1</h2>')
      .replace(/^# (.*)$/gm, '<h1>$1</h1>')
      .replace(/^- (.*)$/gm, '<li>$1</li>');
    html = html.replace(/(<li>[\s\S]*?<\/li>)(?!\s*<li>)/g, '<ul>$1</ul>');
    return html.split(/\n{2,}/).map(function (block) {
      return /^<(h\d|ul)/.test(block.trim()) ? block : '<p>' + block.replace(/\n/g, '<br>') + '</p>';
    }).join('');
  }

  function renderDoc(a) {
    els.doc.innerHTML = '<div class="doc-body">' + mdToHtml(a.content) +
      '</div><p class="code-meta">' + a.meta.charCount + '자 · 섹션 ' + a.meta.sections + '개</p>';
  }

  function renderCode(a) {
    var c = a.content;
    els.code.innerHTML =
      '<pre class="code-block">' + esc(c.code) + '</pre>' +
      '<p class="code-meta">' + esc(c.filename) + ' · ' + esc(c.language) + ' · ' + a.meta.lines + ' lines</p>' +
      '<pre class="code-block" style="margin-top:8px">' + esc(c.usage) + '</pre>' +
      '<ul class="review__list">' + c.notes.map(function (n) {
        return '<li class="review__item"><span class="review__sev review__sev--low">note</span><span>' + esc(n) + '</span></li>';
      }).join('') + '</ul>';
  }

  function renderReview(a) {
    var r = a.content;
    els.review.innerHTML =
      '<div class="review__score" data-verdict="' + r.verdict + '">' + r.score + '<span style="font-size:14px"> / 100</span></div>' +
      '<p class="code-meta">판정: ' + (r.verdict === 'approved' ? '승인 (approved)' : '수정 필요 (needs_revision)') + '</p>' +
      '<ul class="review__list">' +
        r.issues.map(function (i) {
          return '<li class="review__item"><span class="review__sev review__sev--' + i.severity + '">' +
                 i.severity + '</span><span>' + esc(i.message) + '</span></li>';
        }).join('') +
        r.strengths.map(function (s) {
          return '<li class="review__item"><span class="review__sev review__sev--low">good</span><span>' + esc(s) + '</span></li>';
        }).join('') +
      '</ul>';

    els.badge.hidden = false;
    els.badge.setAttribute('data-score', r.score);
    els.badge.setAttribute('data-verdict', r.verdict);
    $('[data-slot="score-value"]', els.badge).textContent = r.score;
    $('[data-slot="score-label"]', els.badge).textContent = r.verdict === 'approved' ? '승인' : '수정필요';
  }

  function clearResults() {
    els.doc.innerHTML = '<div class="result__placeholder">분석 보고서(최종 보고서)가 여기에 표시됩니다.</div>';
    els.code.innerHTML = '<div class="result__placeholder">SPARQL 조회 결과(동정 테이블)가 여기에 표시됩니다.</div>';
    els.review.innerHTML = '<div class="result__placeholder">RAG 논문 검증 결과 · 파이프라인 요약이 여기에 표시됩니다.</div>';
    els.badge.hidden = true;
  }

  function activateTab(name) {
    $$('.tab').forEach(function (t) {
      var on = t.getAttribute('data-tab') === name;
      t.classList.toggle('is-active', on);
      t.setAttribute('aria-selected', on ? 'true' : 'false');
    });
    $$('.tab-panel').forEach(function (p) {
      var on = p.getAttribute('data-tabpanel') === name;
      p.classList.toggle('is-active', on);
      p.hidden = !on;
    });
  }

  /* ------------------------------ 스테이지 훅 ---------------------------- */
  function onStage(agent, state, payload) {
    payload = payload || {};
    var label = agent.charAt(0).toUpperCase() + agent.slice(1);

    if (agent === 'orchestrator') {
      if (state === 'running') { setNode('orchestrator', 'running', '분류 중'); log(label, 'running', esc(payload.message)); }
      else if (state === 'plan') {
        setNode('orchestrator', 'done', 'intent=' + payload.intent);
        totalNodes = payload.tasks.length + 1;
        doneCount++; setSummary(doneCount, totalNodes, performance.now() - runStart);
        log(label, 'done', esc(payload.message));
        // 사용하지 않는 노드는 idle 유지 표시
        var used = payload.tasks.map(function (t) { return t.agent; });
        ['researcher', 'writer', 'coder', 'reviewer'].forEach(function (a) {
          if (used.indexOf(a) === -1) setNode(a, 'idle', 'skip (intent=' + payload.intent + ')');
        });
      } else if (state === 'done') {
        log(label, 'done', esc(payload.message));
        setSummary(doneCount, totalNodes, payload.durationMs);
      } else if (state === 'failed') {
        setNode('orchestrator', 'failed', '중단');
        log(label, 'failed', esc(payload.message));
      }
      return;
    }

    if (state === 'running') {
      setNode(agent, 'running', '실행중…');
      log(label, 'running', '입력 수신 ← <code>' + esc((payload.task && payload.task.title) || '') + '</code>');
    } else if (state === 'retry') {
      log(label, 'running', '1회 재시도 — ' + esc(payload.error));
    } else if (state === 'failed') {
      setNode(agent, 'failed', payload.error);
      log(label, 'failed', '실패: <code>' + esc(payload.error) + '</code>');
    } else if (state === 'done') {
      var a = payload.artifact;
      var summary = '';
      if (a.type === 'notes')    { summary = 'notes(findings ' + a.meta.findings + ', outline ' + a.meta.outline + ')'; }
      if (a.type === 'document') { summary = 'document(' + a.meta.charCount + '자, 섹션 ' + a.meta.sections + ')'; renderDoc(a); activateTab('doc'); }
      if (a.type === 'code')     { summary = 'code(' + a.meta.filename + ', ' + a.meta.lines + ' lines)'; renderCode(a); activateTab('code'); }
      if (a.type === 'review')   { summary = 'review(score ' + a.content.score + ', ' + a.content.verdict + ')'; renderReview(a); activateTab('review'); }
      setNode(agent, 'done', payload.durationMs + 'ms');
      doneCount++;
      setSummary(doneCount, totalNodes, performance.now() - runStart);
      log(label, 'done', '산출 → <code>' + esc(summary) + '</code>');
    }
  }

  /* --------------------------------- 실행 -------------------------------- */
  async function runPipeline() {
    if (running) return;
    var intent = (NS.ui && NS.ui.intent) || '';
    var isMetabot = intent === 'metabot';
    var input = (els.input.value || '').trim();
    if (!input && !isMetabot) {
      els.input.focus();
      log('System', 'failed', '입력이 비어 있습니다. 작업을 한 줄로 입력해 주세요.');
      return;
    }
    running = true;
    els.runBtn.disabled = true;
    runStart = performance.now();
    els.logList.querySelectorAll('.log-entry').forEach(function (n) { n.remove(); });
    resetNodes();
    clearResults();

    if (!isMetabot) {
      timer = setInterval(function () {
        setSummary(doneCount, totalNodes, performance.now() - runStart);
      }, 100);
    }

    try {
      if (isMetabot) {
        // MetaboT-Automation: 기존 시뮬레이션 대신 metabot.js 러너 호출
        var metabotRunner = (global.AIStudio && global.AIStudio.Metabot && global.AIStudio.Metabot.run) || null;
        if (!metabotRunner) throw new Error('metabot_runner_missing — src/metabot.js 로드 필요');
        await metabotRunner({ input: input, memory: memory, startedAt: runStart });
      } else {
        await Orchestrator.run(input, memory, { onStage: onStage, intent: intent });
      }
    } catch (err) {
      // metabot 러너는 실패 상황을 자체 로그로 이미 표시한다 (중복 방지).
      if (!(err && err._metabotHandled)) {
        log('System', 'failed', esc(String(err && err.message || err)));
      }
    } finally {
      if (timer) { clearInterval(timer); timer = null; }
      if (!isMetabot) setSummary(doneCount, totalNodes, performance.now() - runStart);
      running = false;
      els.runBtn.disabled = false;
      global.AIStudio.lastRun = memory.toJSON();
    }
  }

  /* --------------------------------- 초기화 ------------------------------ */
  function init() {
    els.input    = $('#prompt-input');
    els.runBtn   = $('#run-btn');
    els.chips    = $('#preset-chips');
    els.pipeline = $('#pipeline-col');
    els.logList  = $('[data-slot="log-list"]', $('#log-timeline'));
    els.logEmpty = $('[data-slot="log-empty"]');
    els.doc      = $('[data-slot="doc-content"]');
    els.code     = $('[data-slot="code-content"]');
    els.review   = $('[data-slot="review-content"]');
    els.badge    = $('#score-badge');
    els.sumDone  = $('[data-slot="summary-done"]');
    els.sumTotal = $('[data-slot="summary-total"]');
    els.sumDur   = $('[data-slot="summary-duration"]');

    if (!els.input || !els.runBtn) return;

    els.runBtn.addEventListener('click', runPipeline);
    els.input.addEventListener('keydown', function (e) {
      if (e.key === 'Enter') { e.preventDefault(); runPipeline(); }
    });

    if (els.chips) {
      els.chips.addEventListener('click', function (e) {
        var chip = e.target.closest('.chip');
        if (!chip) return;
        els.input.value = chip.getAttribute('data-preset') || '';
        NS.ui.intent = chip.getAttribute('data-intent') || '';
        els.input.focus();
      });
    }

    $$('.tab').forEach(function (t) {
      t.addEventListener('click', function () { activateTab(t.getAttribute('data-tab')); });
    });

    setSummary(0, totalNodes, 0);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else { init(); }

  NS.ui = {
    run: runPipeline,
    memory: memory,
    intent: 'metabot',   // 기본 진입: 대사체 분석 (MetaboT-Automation)
    // metabot.js 등 확장 모듈이 재사용하는 내부 헬퍼
    helpers: {
      els: els,
      esc: esc,
      stamp: stamp,
      setNode: setNode,
      log: log,
      setSummary: setSummary,
      resetNodes: resetNodes,
      clearResults: clearResults,
      activateTab: activateTab
    }
  };
})(window);

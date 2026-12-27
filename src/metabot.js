/* =========================================================================
 * metabot.js — MetaboT-Automation 데모 (대사체 분석 자동화)
 * intent === "metabot" 전용 러너. IIFE + window.AIStudio 스타일 준수.
 *
 * DEMO_MODE=true  → 제안용 데모: demo_data/*.json 샘플 5종을 선택해
 *                   5단계 파이프라인(파싱→검증→엔티티→SPARQL→보고서)을
 *                   로그와 함께 순차 재생하고 결과 4탭에 렌더한다.
 *                   실제 API 호출 없음 (DeepSeek/SPARQL/OpenAlex 미호출).
 * DEMO_MODE=false → 아래 "=== REAL BACKEND ===" 구획이 활성화된다:
 *   1) POST /api/analyze (multipart: request_file/data_file/instruction)
 *   2) GET  /api/jobs/{job_id} 2초 간격 폴링
 *   3) 백엔드 6단계 → 파이프라인 5개 슬롯 매핑
 *      FileParser_agent → orchestrator
 *      Entry_Agent      → researcher
 *      Validator        → researcher
 *      ENPKG_agent      → writer
 *      Sparql_query_runner → coder
 *      ReportGenerator  → reviewer
 *   4) 결과 탭 4개: 문서(report md) / 코드(동정 결과 테이블) /
 *      📊 통계 시각화(Volcano Plot — 업로드 CSV 브라우저 직접 파싱, Plotly 로컬 벤더) /
 *      리뷰(파이프라인 요약)
 *
 * 외부 네트워크 요청 0 유지: Plotly는 src/vendor/plotly.min.js, API는 same-origin.
 * ======================================================================= */
(function (global) {
  'use strict';

  var NS = global.AIStudio = global.AIStudio || {};

  /* ------------------------------------------------------------------
   * DEMO MODE — 제안용 데모 모드 플래그
   * true  : demo_data/*.json 샘플 재생 (아래 DEMO MODE 엔진 사용)
   * false : 실제 백엔드 호출 ("=== REAL BACKEND ===" 구획)
   * ------------------------------------------------------------------ */
  var DEMO_MODE = true;                // auth.js가 세션 역할에 따라 동적 전환 (guest=데모, 로그인=실분석)
  var DEMO_TOTAL = 5;                  // 데모 파이프라인 총 단계 (진행 n/5)

  var API_BASE = global.location.origin;   // 같은 origin의 /api (어디에 배포돼도 동작)
  var POLL_INTERVAL = 2000;                // 2초 간격 폴링
  var MAX_POLLS = 300;                     // 안전장치: 최대 10분

  /* 백엔드 6단계 → 프론트 5개 슬롯 매핑 (순서 보존) */
  var STEPS = [
    { id: 'FileParser_agent',    slot: 'orchestrator', label: '파일 파싱 · 의뢰서/CSV 정규화' },
    { id: 'Entry_Agent',         slot: 'researcher',   label: '엔트리 생성 · 대사체/효소 추출' },
    { id: 'Validator',           slot: 'researcher',   label: '엔트리 검증 · 식별자 정합성' },
    { id: 'ENPKG_agent',         slot: 'writer',       label: 'ENPKG 생성 · 지식그래프 패키지' },
    { id: 'Sparql_query_runner', slot: 'coder',        label: 'SPARQL 질의 · 지식그래프 조회' },
    { id: 'ReportGenerator',     slot: 'reviewer',     label: '보고서 생성 · 한국어 리포트' }
  ];
  var SLOT_ORDER = ['orchestrator', 'researcher', 'writer', 'coder', 'reviewer'];
  var TOTAL_STEPS = STEPS.length;

  var els = {};
  var h = null;   // orchestrator.js가 export한 UI 헬퍼 (NS.ui.helpers)

  function $(s, r) { return (r || document).querySelector(s); }
  function $$(s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); }

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  function sleep(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }

  function fmtBytes(n) {
    if (!n && n !== 0) return '';
    if (n < 1024) return n + ' B';
    if (n < 1048576) return (n / 1024).toFixed(1) + ' KB';
    return (n / 1048576).toFixed(1) + ' MB';
  }

  /* i18n 헬퍼 — src/i18n.js (window.MetabotI18n) 사용, 없으면 원문 폴백 */
  function T(key) {
    return (global.MetabotI18n && typeof global.MetabotI18n.t === 'function')
      ? global.MetabotI18n.t(key) : key;
  }
  function isEn() {
    return !!(global.MetabotI18n && global.MetabotI18n.lang === 'en');
  }
  /* 샘플 메타데이터 영문화: EN 모드에서 <field>_en 사용, 없으면 원문 폴백 */
  function i18nPick(obj, field) {
    if (!obj) return '';
    if (isEn()) {
      var en = obj[field + '_en'];
      if (en) return en;
    }
    return obj[field];
  }

  function readFileText(file) {
    return new Promise(function (resolve, reject) {
      var fr = new FileReader();
      fr.onload = function () { resolve(String(fr.result || '')); };
      fr.onerror = function () { reject(fr.error); };
      fr.readAsText(file);
    });
  }

  /* 실패를 이미 UI에 표시했음을 알리는 오류 (orchestrator의 중복 로그 방지) */
  function handledError(msg) {
    var e = new Error(msg);
    e._metabotHandled = true;
    return e;
  }

  /* ------------------------- DOM 캐시 / 바인딩 ------------------------- */
  function cacheEls() {
    els.panel       = $('#upload-panel');
    // 파일 업로드 필드는 데모 모드에서 HTML에서 제거됨 → null 허용 (실API 복귀 시 복원)
    els.requestFile = $('#request-file');
    els.dataFile    = $('#data-file');
    els.instruction = $('#instruction-input');
    els.reqName     = $('[data-slot="request-file-name"]');
    els.dataName    = $('[data-slot="data-file-name"]');
    els.viz         = $('[data-slot="viz-content"]');
    els.request     = $('[data-slot="request-content"]');
    els.data        = $('[data-slot="data-content"]');
    els.sampleList  = $('[data-slot="sample-list"]');
    els.sampleDetail = $('[data-slot="sample-detail"]');
  }

  function toggleUploadPanel(show) {
    if (!els.panel) return;
    els.panel.hidden = !show;
    $$('.chip', $('#preset-chips')).forEach(function (c) {
      c.classList.toggle('is-active', show && c.getAttribute('data-intent') === 'metabot');
    });
  }

  function bindUploadUI() {
    var chips = $('#preset-chips');
    if (chips) {
      // orchestrator.js의 칩 핸들러와 공존: intent 추적은 그쪽, 패널 표시는 여기
      chips.addEventListener('click', function (e) {
        var chip = e.target.closest('.chip');
        if (!chip) return;
        toggleUploadPanel(chip.getAttribute('data-intent') === 'metabot');
      });
    }
    if (els.requestFile) {
      els.requestFile.addEventListener('change', function () {
        var f = els.requestFile.files && els.requestFile.files[0];
        if (els.reqName) els.reqName.textContent = f ? f.name + ' (' + fmtBytes(f.size) + ')' : T('file_none');
      });
    }
    if (els.dataFile) {
      els.dataFile.addEventListener('change', function () {
        var f = els.dataFile.files && els.dataFile.files[0];
        if (els.dataName) els.dataName.textContent = f ? f.name + ' (' + fmtBytes(f.size) + ')' : T('file_none');
        // 파일 선택 즉시 Volcano Plot 렌더 (파이프라인 완료 대기 불필요)
        if (f && els.viz) renderVolcano(f);
      });
    }
  }

  /* ------------------------ 파이프라인 진행 반영 ------------------------ */
  function stepLabel(id) {
    for (var i = 0; i < STEPS.length; i++) {
      if (STEPS[i].id === id) return STEPS[i].label;
    }
    return id;
  }

  function slotMeta(slot, completed, current) {
    return STEPS
      .filter(function (x) { return x.slot === slot; })
      .map(function (x) {
        return (completed[x.id] || (current && current.id === x.id)) ? x.label : null;
      })
      .filter(Boolean)
      .join(' → ');
  }

  function applyProgress(data, startedAt, prevCount, memory) {
    if (!h) return prevCount;
    var done = data.steps || [];
    var completed = {};
    done.forEach(function (s) { completed[s] = 1; });

    var current = null;
    for (var i = 0; i < STEPS.length; i++) {
      if (!completed[STEPS[i].id]) { current = STEPS[i]; break; }
    }

    SLOT_ORDER.forEach(function (slot) {
      var slotSteps = STEPS.filter(function (x) { return x.slot === slot; });
      var allDone = slotSteps.every(function (x) { return completed[x.id]; });
      var someDone = slotSteps.some(function (x) { return completed[x.id]; });
      var meta = slotMeta(slot, completed, current);
      if (allDone)       h.setNode(slot, 'done', meta);
      else if (someDone || (current && current.slot === slot)) h.setNode(slot, 'running', meta);
      else               h.setNode(slot, 'idle', meta);
    });

    // 새로 완료된 스텝 → 로그 타임라인 추가 (한국어 + 타임스탬프)
    if (done.length > prevCount) {
      for (var j = prevCount; j < done.length; j++) {
        var id = done[j];
        h.log('MetaboT', 'done', '✔ <code>' + esc(id) + '</code> — ' + esc(stepLabel(id)) + ' 완료');
        if (memory) memory.addTrace({
          agent: id, startedAt: new Date().toISOString(), durationMs: 0,
          inputSummary: '', outputSummary: 'done', status: 'done'
        });
      }
      h.setSummary(done.length, TOTAL_STEPS, performance.now() - startedAt);
    }
    // 첫 폴링에서 아직 아무 스텝도 없으면 대기 로그
    if (done.length === 0 && prevCount === 0 && current && current.id === STEPS[0].id) {
      h.log('MetaboT', 'running', '백엔드 처리 대기 중 — <code>' + esc(STEPS[0].id) + '</code> 실행 예정…');
    }
    return done.length;
  }

  function fail(memory, startedAt, msg) {
    memory.status = 'failed';
    memory.durationMs = Math.round(performance.now() - startedAt);
    if (h) {
      h.setNode('orchestrator', 'failed', '중단');
      h.log('MetaboT', 'failed', esc(msg));
      h.setSummary(0, TOTAL_STEPS, memory.durationMs);
    }
  }

  /* ------------------------- 결과 렌더 (4개 탭) ------------------------- */
  /* 마크다운 렌더러 (metabot 리포트 전용 — 표/굵게/링크 지원) */
  function inlineMd(s) {
    return esc(s)
      .replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>')
      .replace(/\*([^*]+)\*/g, '<i>$1</i>')
      .replace(/`([^`]+)`/g, '<code>$1</code>')
      .replace(/\[([^\]]+)\]\(([^)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
  }

  function renderTable(rows) {
    var sep = rows[1] && /^\|?[\s:|-]+\|?$/.test(rows[1].trim());
    var header = rows[0];
    var body = sep ? rows.slice(2) : rows.slice(1);
    function cells(r) {
      return r.replace(/^\||\|$/g, '').split('|').map(function (c) { return inlineMd(c.trim()); });
    }
    var hc = cells(header);
    var html = '<div class="data-table-wrap"><table class="data-table"><thead><tr>' +
      hc.map(function (c) { return '<th>' + c + '</th>'; }).join('') +
      '</tr></thead><tbody>';
    body.forEach(function (r) {
      html += '<tr>' + cells(r).map(function (c) { return '<td>' + c + '</td>'; }).join('') + '</tr>';
    });
    return html + '</tbody></table></div>';
  }

  function mdToHtml(md) {
    var lines = String(md || '').split(/\r?\n/);
    var out = [];
    var ul = 0, ol = 0, table = null;
    function closeLists() {
      if (ul) { out.push('</ul>'); ul = 0; }
      if (ol) { out.push('</ol>'); ol = 0; }
    }
    for (var i = 0; i < lines.length; i++) {
      var t = lines[i].trim();
      var isTableLine = /^\|.*\|$/.test(t);
      if (table !== null && !isTableLine) { out.push(renderTable(table)); table = null; }
      if (!t) { closeLists(); continue; }
      var m;
      if (isTableLine) {
        if (table === null) table = [];
        table.push(t);
      } else if ((m = t.match(/^(#{1,4})\s+(.*)$/))) {
        closeLists();
        out.push('<h' + m[1].length + '>' + inlineMd(m[2]) + '</h' + m[1].length + '>');
      } else if (/^[-*]\s+/.test(t)) {
        if (ol) { out.push('</ol>'); ol = 0; }
        if (!ul) { out.push('<ul>'); ul = 1; }
        out.push('<li>' + inlineMd(t.replace(/^[-*]\s+/, '')) + '</li>');
      } else if (/^\d+[.)]\s+/.test(t)) {
        if (ul) { out.push('</ul>'); ul = 0; }
        if (!ol) { out.push('<ol>'); ol = 1; }
        out.push('<li>' + inlineMd(t.replace(/^\d+[.)]\s+/, '')) + '</li>');
      } else {
        closeLists();
        out.push('<p>' + inlineMd(t) + '</p>');
      }
    }
    if (table !== null) out.push(renderTable(table));
    closeLists();
    return out.join('\n');
  }

  function downloadReport(md, name) {
    var blob = new Blob([md], { type: 'text/markdown;charset=utf-8' });
    var url = URL.createObjectURL(blob);
    var a = document.createElement('a');
    a.href = url;
    a.download = name || 'metabot_report.md';
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
  }

  /* 문서 탭: report 마크다운 + .md 다운로드 버튼 */
  function renderDoc(report) {
    if (!h) return;
    h.els.doc.innerHTML =
      '<div class="doc-body">' + (report ? mdToHtml(report) : '<p>' + T('doc_empty') + '</p>') + '</div>' +
      '<div class="result__toolbar">' +
        '<button class="btn-download" type="button" data-slot="report-download">' + T('doc_download') + '</button>' +
      '</div>' +
      '<p class="code-meta">' + (report ? report.length + T('doc_meta_suffix') : '') + '</p>';
    var dl = $('[data-slot="report-download"]', h.els.doc);
    if (dl) dl.addEventListener('click', function () { downloadReport(report || ''); });
  }

  /* 의뢰서 탭: request 마크다운 + .md 다운로드 버튼 (데모/실API 공용) */
  function renderRequest(requestMd, name) {
    if (!els.request) return;
    els.request.innerHTML =
      '<div class="doc-body">' + (requestMd ? mdToHtml(requestMd) : '<p>' + T('request_empty') + '</p>') + '</div>' +
      '<div class="result__toolbar">' +
        '<button class="btn-download" type="button" data-slot="request-download">' + T('request_download') + '</button>' +
      '</div>' +
      '<p class="code-meta">' + (requestMd ? requestMd.length + T('req_meta_suffix') : '') + '</p>';
    var dl = $('[data-slot="request-download"]', els.request);
    if (dl) dl.addEventListener('click', function () {
      downloadReport(requestMd || '', name || 'metabot_request.md');
    });
  }

  /* 데이터 탭: 원본 테이블 전체 렌더 (행 많으면 최대 높이 + 스크롤) */
  function renderDataTab(data) {
    if (!els.data) return;
    if (!data || !data.columns || !data.columns.length) {
      els.data.innerHTML = '<div class="result__placeholder">' + T('data_tab_empty') + '</div>';
      return;
    }
    var cols = data.columns;
    var rows = data.rows || [];
    var head = '<thead><tr>' + cols.map(function (c) { return '<th>' + esc(c) + '</th>'; }).join('') + '</tr></thead>';
    var body = '<tbody>' + rows.map(function (r) {
      return '<tr>' + cols.map(function (_, ci) {
        var v = r[ci];
        return '<td>' + esc(v !== undefined && v !== null ? v : '') + '</td>';
      }).join('') + '</tr>';
    }).join('') + '</tbody>';
    els.data.innerHTML =
      '<div class="data-table-wrap data-table-wrap--scroll">' +
        '<div class="data-table__head"><span>' + T('data_tab_head') + '</span>' +
        '<span class="code-meta">' + rows.length + ' rows × ' + cols.length + ' cols</span></div>' +
        '<table class="data-table">' + head + body + '</table>' +
      '</div>';
  }

  /* 코드 탭: 동정 결과 테이블 (backend csvs) */
  function csvTable(csv) {
    var cols = (csv.columns || []).slice(0, 8);
    var rows = (csv.rows || []).slice(0, 50);
    var more = (csv.rows || []).length - rows.length;
    var head = '<thead><tr>' + cols.map(function (c) { return '<th>' + esc(c) + '</th>'; }).join('') + '</tr></thead>';
    var body = '<tbody>' + rows.map(function (r) {
      return '<tr>' + cols.map(function (c) {
        var v = r[c];
        return '<td>' + esc(v !== undefined && v !== null ? v : '') + '</td>';
      }).join('') + '</tr>';
    }).join('') + '</tbody>';
    return '<div class="data-table-wrap">' +
      '<div class="data-table__head"><span>' + esc(csv.name || 'query_result') + '</span>' +
      '<span class="code-meta">' + (csv.n_rows !== undefined ? csv.n_rows : rows.length) + ' rows</span></div>' +
      '<table class="data-table">' + head + body + '</table>' +
      (more > 0 ? '<p class="code-meta">' + T('rows_omitted') + more + T('rows_unit') + '</p>' : '') +
      '</div>';
  }

  function renderCode(csvs) {
    if (!h) return;
    h.els.code.innerHTML = (csvs && csvs.length)
      ? csvs.map(csvTable).join('')
      : '<div class="result__placeholder">' + T('code_empty_backend') + '</div>';
  }

  /* 시각화 탭: Volcano Plot — 업로드 CSV를 브라우저에서 직접 파싱 */
  function detectDelimiter(line) {
    var counts = { ',': 0, '\t': 0, ';': 0 };
    var q = false;
    for (var i = 0; i < line.length; i++) {
      var ch = line[i];
      if (ch === '"') q = !q;
      else if (!q && counts[ch] !== undefined) counts[ch]++;
    }
    if (counts['\t'] > counts[','] && counts['\t'] >= counts[';']) return '\t';
    if (counts[';'] > counts[',']) return ';';
    return ',';
  }

  function parseCSV(text) {
    var lines = String(text || '').replace(/\r\n?/g, '\n').split('\n')
      .filter(function (l) { return l.trim().length > 0; });
    if (!lines.length) return { headers: [], rows: [], error: '빈 파일입니다.' };
    var delim = detectDelimiter(lines[0]);
    function splitLine(l) {
      var out = [], cur = '', q = false;
      for (var i = 0; i < l.length; i++) {
        var ch = l[i];
        if (ch === '"') { q = !q; }
        else if (ch === delim && !q) { out.push(cur); cur = ''; }
        else cur += ch;
      }
      out.push(cur);
      return out.map(function (c) { return c.trim(); });
    }
    var headers = splitLine(lines[0]).map(function (x) {
      return String(x).replace(/^["']|["']$/g, '').trim().toLowerCase().replace(/[\s\-./]+/g, '_');
    });
    var rows = [];
    for (var i = 1; i < lines.length; i++) {
      var cells = splitLine(lines[i]);
      var row = {};
      headers.forEach(function (hd, idx) { row[hd] = cells[idx] !== undefined ? cells[idx] : ''; });
      rows.push(row);
    }
    return { headers: headers, rows: rows, error: null };
  }

  function extractVolcano(parsed) {
    var hd = parsed.headers;
    var nameIdx = -1, fcIdx = -1, pIdx = -1;
    if (hd.indexOf('metabolite_name') !== -1) nameIdx = hd.indexOf('metabolite_name');
    if (hd.indexOf('log2_fold_change') !== -1) fcIdx = hd.indexOf('log2_fold_change');
    if (hd.indexOf('p_value') !== -1) pIdx = hd.indexOf('p_value');
    if (nameIdx === -1 || fcIdx === -1 || pIdx === -1) {
      hd.forEach(function (x, i) {
        if (nameIdx === -1 && /metabolite/.test(x)) nameIdx = i;
        if (fcIdx === -1 && /log2/.test(x) && /fold|fc|change/.test(x)) fcIdx = i;
        if (pIdx === -1 && /^p[_.\- ]?value$|^p$/.test(x)) pIdx = i;
      });
    }
    if (nameIdx === -1 || fcIdx === -1 || pIdx === -1) return [];
    var out = [];
    parsed.rows.forEach(function (r) {
      var name = String(r[hd[nameIdx]] || '').trim();
      var fc = parseFloat(String(r[hd[fcIdx]]).replace(/,/g, ''));
      var p = parseFloat(String(r[hd[pIdx]]).replace(/,/g, ''));
      if (!isFinite(fc) || !isFinite(p) || p < 0) return;
      if (p > 1) p = 1;
      out.push({ name: name || ('metabolite_' + out.length), fc: fc, p: p });
    });
    return out;
  }

  function volcanoTraces(items) {
    var up = [], down = [], ns = [];
    items.forEach(function (it) {
      if (it.p < 0.05 && it.fc > 1) up.push(it);
      else if (it.p < 0.05 && it.fc < -1) down.push(it);
      else ns.push(it);
    });
    function trace(list, color, label) {
      return {
        type: 'scatter',
        mode: 'markers',
        name: label + ' (' + list.length + ')',
        x: list.map(function (d) { return d.fc; }),
        y: list.map(function (d) { return -Math.log10(Math.max(d.p, 1e-300)); }),
        customdata: list.map(function (d) { return [d.name, d.p]; }),
        text: list.map(function (d) { return d.name; }),
        hovertemplate: '<b>%{text}</b><br>log2FC = %{x:.3f}<br>p-value = %{customdata[1]:.3e}<extra></extra>',
        marker: { color: color, size: 7, opacity: 0.85, line: { color: '#ffffff', width: 0.5 } }
      };
    }
    return [
      trace(up,   '#E5484D', 'Up · p<0.05, log2FC>1'),
      trace(down, '#3B6EF5', 'Down · p<0.05, log2FC<-1'),
      trace(ns,   '#9AA3AF', 'Non-significant')
    ];
  }

  function volcanoLayout() {
    var pLine = -Math.log10(0.05); // ≈ 1.301 — p=0.05 수평 점선
    return {
      title: { text: T('volcano_title'), font: { size: 14 } },
      xaxis: {
        title: 'log2(Fold Change)', zeroline: true,
        zerolinecolor: '#D2D7DD', gridcolor: '#EEF0F3'
      },
      yaxis: { title: '-log10(p-value)', gridcolor: '#EEF0F3' },
      shapes: [
        { type: 'line', xref: 'paper', x0: 0, x1: 1, yref: 'y',
          y0: pLine, y1: pLine,
          line: { color: '#E0A100', width: 1.5, dash: 'dash' } },
        { type: 'line', xref: 'x', x0: 1, x1: 1, yref: 'paper', y0: 0, y1: 1,
          line: { color: '#D2D7DD', width: 1, dash: 'dot' } },
        { type: 'line', xref: 'x', x0: -1, x1: -1, yref: 'paper', y0: 0, y1: 1,
          line: { color: '#D2D7DD', width: 1, dash: 'dot' } }
      ],
      margin: { l: 52, r: 16, t: 44, b: 48 },
      legend: { orientation: 'h', y: 1.08, x: 0, font: { size: 11 } },
      paper_bgcolor: 'rgba(0,0,0,0)',
      plot_bgcolor: 'rgba(0,0,0,0)'
    };
  }

  function renderVolcano(file) {
    // h(UI helpers) 없이도 직접 렌더 가능 — 파일 선택 즉시 호출 경로를 위해 가드 제거
    if (!file) {
      els.viz.innerHTML = '<div class="result__placeholder">' + T('viz_no_data') + '</div>';
      return;
    }
    readFileText(file).then(function (text) {
      var parsed = parseCSV(text);
      if (!parsed.rows.length) {
        els.viz.innerHTML = '<div class="result__placeholder">' + T('viz_parse_fail') + esc(parsed.error || '빈 파일') + '</div>';
        return;
      }
      var items = extractVolcano(parsed);
      if (!items.length) {
        els.viz.innerHTML = '<div class="result__placeholder">' + T('viz_no_cols') + '</div>';
        return;
      }
      els.viz.innerHTML = '<div class="plotly-graph" id="volcano-plot"></div>';
      if (global.Plotly) {
        global.Plotly.newPlot('volcano-plot', volcanoTraces(items), volcanoLayout(), {
          displayModeBar: false, responsive: true
        });
      } else {
        els.viz.innerHTML = '<div class="result__placeholder">' + T('viz_no_plotly') + '</div>';
      }
    }).catch(function () {
      els.viz.innerHTML = '<div class="result__placeholder">' + T('viz_read_fail') + '</div>';
    });
  }

  /* 리뷰 탭: 파이프라인 요약 */
  function renderSummary(data, ctx) {
    var steps = data.steps || [];
    var dur = ((performance.now() - ctx.startedAt) / 1000).toFixed(1);
    var grid = [
      ['Job ID', data.job_id || '-'],
      [T('sum_status'), data.status === 'done' ? T('sum_status_done_real') : String(data.status || '-')],
      [T('sum_done_steps'), steps.length + ' / ' + TOTAL_STEPS],
      [T('sum_duration'), dur + 's'],
      [T('sum_request_file'), ctx.reqName || T('sum_none')],
      [T('sum_data_csv'), ctx.dataName || T('sum_none')]
    ].map(function (kv) {
      return '<div class="meta-summary__item"><b>' + esc(kv[0]) + '</b><span>' + esc(kv[1]) + '</span></div>';
    }).join('');
    var stepList = STEPS.map(function (s) {
      var on = steps.indexOf(s.id) !== -1;
      return '<li class="' + (on ? 'is-done' : '') + '">' + (on ? '✓ ' : '· ') + esc(s.label) + '</li>';
    }).join('');
    return '<div class="meta-summary">' +
      '<h4>' + T('summary_head') + '</h4><div class="meta-summary__grid">' + grid + '</div>' +
      '<h4>' + T('summary_steps_head') + '</h4><ul class="meta-summary__steps">' + stepList + '</ul>' +
      '</div>';
  }

  function renderResults(data, ctx) {
    if (!h) return;
    renderDoc(data.report || '');
    renderCode(data.csvs || []);
    renderVolcano(ctx.dataFileObj);
    h.els.review.innerHTML = renderSummary(data, ctx);
    h.els.badge.hidden = true;   // metabot은 스코어 게이트 대신 파이프라인 요약 사용
    h.activateTab('doc');
  }

  function finalize(memory, data, startedAt) {
    memory.status = 'done';
    memory.durationMs = Math.round(performance.now() - startedAt);
    var steps = data.steps || [];
    memory.tasks = STEPS.map(function (s, i) {
      return {
        taskId: 't' + (i + 1), agent: s.slot, title: s.label,
        status: steps.indexOf(s.id) !== -1 ? 'done' : 'pending'
      };
    });
    if (data.report) {
      memory.push({ agent: 'writer', type: 'document', content: data.report,
        meta: { charCount: data.report.length, lang: 'ko' } });
    }
    if (data.csvs && data.csvs.length) {
      memory.push({ agent: 'coder', type: 'code', content: { csvs: data.csvs },
        meta: { tables: data.csvs.length } });
    }
    memory.push({
      agent: 'reviewer', type: 'review',
      content: {
        score: steps.length === TOTAL_STEPS ? 100 : Math.round(steps.length / TOTAL_STEPS * 100),
        verdict: steps.length === TOTAL_STEPS ? 'approved' : 'needs_revision',
        issues: [], strengths: []
      },
      meta: { checked: steps.length }
    });
    if (h) {
      h.log('MetaboT', 'done', '파이프라인 완료 — ' + steps.length + '/' + TOTAL_STEPS +
        ' 단계 성공 (' + (memory.durationMs / 1000).toFixed(1) + 's)');
      h.setSummary(steps.length, TOTAL_STEPS, memory.durationMs);
    }
  }

  /* =====================================================================
   * DEMO MODE 엔진 — 제안용 데모 시뮬레이션 (DEMO_MODE=true)
   * demo_data/index.json (목록) + demo_data/<id>.json (샘플 팩)을 로드해
   * 실제 API 없이 5단계 파이프라인을 로그 스트리밍과 함께 재생한다.
   * ===================================================================== */
  var currentSample = null;   // 현재 선택된 샘플 팩
  var sampleSeq = 0;          // 연속 클릭 시 stale fetch 무시용 시퀀스

  /* 페이지 위치에 따라 demo_data 경로 계산:
   *   /            → demo_data/          (루트 index.html)
   *   /src/...     → ../demo_data/       (src/index.html)
   *   /design/...  → ../demo_data/       (design/index.html) */
  function demoBasePath() {
    var p = global.location.pathname;
    if (/\/src($|\/)/.test(p) || /\/design($|\/)/.test(p)) return '../demo_data/';
    return 'demo_data/';
  }

  /* 샘플 목록(index.json) 로드 → 카드 렌더 */
  async function loadSampleIndex() {
    if (!els.sampleList) return;
    els.sampleList.innerHTML = '<div class="demo-samples__empty">' + T('samples_loading') + '</div>';
    try {
      var res = await fetch(demoBasePath() + 'index.json', { cache: 'no-store' });
      if (!res.ok) throw new Error('HTTP ' + res.status);
      var idx = await res.json();
      var samples = (idx && idx.samples) || [];
      if (!samples.length) throw new Error('samples 비어 있음');
      renderSampleCards(els.sampleList, samples);
    } catch (err) {
      els.sampleList.innerHTML = '<div class="demo-samples__empty">' + T('samples_load_failed') +
        esc(err && err.message || err) + ')</div>';
    }
  }

  /* 샘플 목록 렌더 — 컴팩트 리스트 행 (클릭 시 상세 패널 + 미리보기) */
  function renderSampleCards(listEl, samples) {
    listEl.innerHTML = '';
    samples.forEach(function (s, i) {
      var row = document.createElement('button');
      row.type = 'button';
      row.className = 'sample-row';
      row.setAttribute('data-sample-id', s.id);
      row.innerHTML =
        '<span class="sample-row__num">' + (i + 1) + '</span>' +
        '<span class="sample-row__body">' +
        '<span class="sample-row__title">' + esc(i18nPick(s, 'title') || s.id) + '</span>' +
        '<span class="sample-row__short">' + esc(i18nPick(s, 'short') || '') + '</span>' +
        '</span>' +
        '<span class="sample-row__state">' + T('sample_row_state') + '</span>';
      row.addEventListener('click', function () { selectSample(s.id, row); });
      listEl.appendChild(row);
    });
  }

  /* 선택된 샘플의 상세 내용 패널 (제목/요약/통계/분석 요청) */
  function renderSampleDetail(sample) {
    if (!els.sampleDetail) return;
    var up = 0, down = 0;
    ((sample.volcano && sample.volcano.points) || []).forEach(function (p) {
      if (p.sig === 'up') up++;
      else if (p.sig === 'down') down++;
    });
    var feats = (sample.table && sample.table.rows) ? sample.table.rows.length : 0;
    els.sampleDetail.hidden = false;
    els.sampleDetail.innerHTML =
      '<div class="sample-detail__title">' + esc(i18nPick(sample, 'title') || '') + '</div>' +
      '<div class="sample-detail__short">' + esc(i18nPick(sample, 'short') || '') + '</div>' +
      '<div class="sample-detail__meta">' +
      '<span>' + T('detail_features') + ' <b>' + feats + T('count_unit') + '</b></span>' +
      '<span>' + T('detail_sig_meta') + ' <b>↑' + up + ' ↓' + down + '</b></span>' +
      '<span>' + T('detail_preview') + '</span>' +
      '</div>' +
      '<div class="sample-detail__prompt">📌 ' + esc(i18nPick(sample, 'prompt') || '') + '</div>';
  }

  /* 개별 샘플 팩 로드 → 선택 상태 반영 + 즉시 미리보기(Volcano/보고서) */
  async function selectSample(id, card) {
    var seq = ++sampleSeq;
    if (card) {
      $$('.sample-row', els.panel).forEach(function (c) { c.classList.remove('is-active'); });
      card.classList.add('is-active');
      var stateEl = card.querySelector('.sample-row__state');
      if (stateEl) stateEl.textContent = T('loading');
    }
    try {
      var res = await fetch(demoBasePath() + encodeURIComponent(id) + '.json', { cache: 'no-store' });
      if (!res.ok) throw new Error('HTTP ' + res.status);
      var sample = await res.json();
      if (seq !== sampleSeq) return;                    // 더 최신 클릭이 있으면 무시
      if (!sample || !sample.steps || !sample.steps.length) throw new Error('steps 누락');
      currentSample = sample;
      if (card) {
        var st = card.querySelector('.sample-row__state');
        if (st) st.textContent = T('selected');
      }
      renderSampleDetail(sample);                       // 상세 내용 패널
      var pin = $('#prompt-input');
      if (pin && sample.prompt) pin.value = i18nPick(sample, 'prompt');   // 프롬프트 입력창 채움
      renderSamplePreview(sample);                            // 즉시 미리보기
    } catch (err) {
      if (seq !== sampleSeq) return;
      currentSample = null;
      if (els.sampleDetail) els.sampleDetail.hidden = true;
      if (card) {
        card.classList.remove('is-active');
        card.setAttribute('data-load-failed', 'true');
        var st2 = card.querySelector('.sample-row__state');
        if (st2) st2.textContent = T('load_failed');
      }
      if (h) h.log('MetaboT', 'failed', '샘플 로드 실패 — <code>' + esc(id) + '</code> (' +
        esc(err && err.message || err) + ')');
    }
  }

  /* 샘플 선택 즉시: Volcano 탭 + 보고서/의뢰서/데이터 탭 미리보기 (파이프라인 대기 불필요) */
  function renderSamplePreview(sample) {
    if (!h) return;
    renderDoc(sample.report || '');
    renderRequest(sample.request || '', (sample.id || 'metabot') + '_의뢰서.md');
    renderDataTab(sample.data || null);
    renderViz(sample);
    h.els.review.innerHTML = '<div class="result__placeholder">' + T('review_empty_run') + '</div>';
  }

  /* 데모 샘플 volcano.points → Plotly traces
   * points: [{name, x, y, sig:'up'|'down'|'ns'}] — Up 빨강 / Down 파랑 / NS 회색 */
  function volcanoTracesFromPoints(points) {
    var up = [], down = [], ns = [];
    points.forEach(function (p) {
      if (p.sig === 'up') up.push(p);
      else if (p.sig === 'down') down.push(p);
      else ns.push(p);
    });
    function trace(list, color, label) {
      return {
        type: 'scatter',
        mode: 'markers',
        name: label + ' (' + list.length + ')',
        x: list.map(function (d) { return d.x; }),
        y: list.map(function (d) { return d.y; }),
        customdata: list.map(function (d) { return [d.name]; }),
        text: list.map(function (d) { return d.name; }),
        hovertemplate: '<b>%{text}</b><br>x = %{x:.3f}<br>y = %{y:.3f}<extra></extra>',
        marker: { color: color, size: 7, opacity: 0.85, line: { color: '#ffffff', width: 0.5 } }
      };
    }
    return [
      trace(up,   '#E5484D', 'Up'),
      trace(down, '#3B6EF5', 'Down'),
      trace(ns,   '#9AA3AF', 'Non-significant')
    ];
  }

  /* 데모 샘플 Volcano 렌더 (local points — 즉시 가능) */
  function renderVolcanoPoints(points) {
    if (!els.viz) return;
    if (!points || !points.length) {
      els.viz.innerHTML = '<div class="result__placeholder">' + T('viz_points_empty') + '</div>';
      return;
    }
    els.viz.innerHTML = '<div class="plotly-graph" id="volcano-plot"></div>';
    if (global.Plotly) {
      global.Plotly.newPlot('volcano-plot', volcanoTracesFromPoints(points), volcanoLayout(), {
        displayModeBar: false, responsive: true
      });
    } else {
      els.viz.innerHTML = '<div class="result__placeholder">' + T('viz_no_plotly') + '</div>';
    }
  }

  /* ------------------------------------------------------------------
   * 📊 통계 시각화 — 4종 차트 동시 렌더(2×2 그리드) + 통계 수치 테이블
   * 샘플 JSON의 volcano/pca/heatmap/boxplot 필드 사용 (대사체명 일관성 유지).
   * ------------------------------------------------------------------ */

  /* PCA score plot — pc1/pc2 배열의 앞 절반=groups[0], 뒤 절반=groups[1] */
  function pcaTraces(pca) {
    var groups = (pca && pca.groups) || [T('grp_control'), T('grp_treated')];
    var pc1 = (pca && pca.pc1) || [];
    var pc2 = (pca && pca.pc2) || [];
    var colors = ['#3B6EF5', '#E5484D'];
    var half = Math.ceil(pc1.length / 2);
    function trace(gi) {
      var from = gi === 0 ? 0 : half;
      var to = gi === 0 ? half : pc1.length;
      var xs = pc1.slice(from, to), ys = pc2.slice(from, to);
      return {
        type: 'scatter', mode: 'markers',
        name: groups[gi] + ' (n=' + xs.length + ')',
        x: xs, y: ys,
        text: xs.map(function (_, i) { return groups[gi] + ' ' + (i + 1); }),
        hovertemplate: '<b>%{text}</b><br>PC1 = %{x:.2f}<br>PC2 = %{y:.2f}<extra></extra>',
        marker: { color: colors[gi], size: 8, opacity: 0.8, line: { color: '#ffffff', width: 0.6 } }
      };
    }
    return [trace(0), trace(1)];
  }

  function pcaLayout(pca) {
    pca = pca || {};
    return {
      title: { text: T('pca_title'), font: { size: 14 } },
      xaxis: { title: 'PC1 (' + (pca.var1 || 0) + '%)', zeroline: true,
               zerolinecolor: '#D2D7DD', gridcolor: '#EEF0F3' },
      yaxis: { title: 'PC2 (' + (pca.var2 || 0) + '%)', gridcolor: '#EEF0F3' },
      margin: { l: 52, r: 16, t: 44, b: 48 },
      legend: { orientation: 'h', y: 1.08, x: 0, font: { size: 11 } },
      paper_bgcolor: 'rgba(0,0,0,0)',
      plot_bgcolor: 'rgba(0,0,0,0)'
    };
  }

  /* Heatmap — matrix[m][s]: 대사체(행) × 샘플(열), 0~3 z-score 느낌 (RdBu, zmid=1.5) */
  function heatmapTraces(hm) {
    return [{
      type: 'heatmap',
      z: (hm && hm.matrix) || [],
      x: (hm && hm.samples) || [],
      y: (hm && hm.metabolites) || [],
      colorscale: 'RdBu',
      zmid: 1.5,
      colorbar: { title: { text: 'z-score', font: { size: 10 } }, thickness: 14, outlinewidth: 0 },
      hovertemplate: '%{y} · %{x}<br>z-score = %{z:.2f}<extra></extra>'
    }];
  }

  function heatmapLayout() {
    return {
      title: { text: T('heatmap_title'), font: { size: 14 } },
      margin: { l: 150, r: 16, t: 44, b: 56 },
      xaxis: { tickangle: -30, gridcolor: 'rgba(0,0,0,0)' },
      yaxis: { autorange: 'reversed', gridcolor: 'rgba(0,0,0,0)' },
      paper_bgcolor: 'rgba(0,0,0,0)',
      plot_bgcolor: 'rgba(0,0,0,0)'
    };
  }

  /* Box Plot — 대사체별 control/treated 두 그룹 박스 (boxmode: group) */
  function boxTraces(bp) {
    var groups = (bp && bp.groups) || [T('grp_control'), T('grp_treated')];
    var mets = (bp && bp.metabolites) || [];
    var colors = ['#3B6EF5', '#E5484D'];
    var keys = ['control', 'treated'];
    return keys.map(function (key, gi) {
      var xs = [], ys = [];
      mets.forEach(function (m, i) {
        var vals = ((bp && bp[key]) || [])[i] || [];
        vals.forEach(function (v) { xs.push(m); ys.push(v); });
      });
      return {
        type: 'box', name: groups[gi] || key, x: xs, y: ys,
        marker: { color: colors[gi] },
        line: { color: colors[gi], width: 1.4 },
        boxpoints: 'outliers', pointpos: 0,
        hovertemplate: '%{x}<br>' + (groups[gi] || key) + ': %{y:.2f}<extra></extra>'
      };
    });
  }

  function boxLayout() {
    return {
      title: { text: T('box_title'), font: { size: 14 } },
      yaxis: { title: T('box_yaxis'), gridcolor: '#EEF0F3' },
      margin: { l: 52, r: 16, t: 44, b: 92 },
      legend: { orientation: 'h', y: 1.08, x: 0, font: { size: 11 } },
      boxmode: 'group',
      paper_bgcolor: 'rgba(0,0,0,0)',
      plot_bgcolor: 'rgba(0,0,0,0)'
    };
  }

  /* ------------------------------------------------------------------
   * 🔍 EDA — 상관 히트맵 / 분포 히스토그램 (기존 샘플 데이터에서 계산)
   * ------------------------------------------------------------------ */
  function pearson(a, b) {
    var n = a.length, i, ma = 0, mb = 0;
    for (i = 0; i < n; i++) { ma += a[i]; mb += b[i]; }
    ma /= n; mb /= n;
    var num = 0, da = 0, db = 0;
    for (i = 0; i < n; i++) {
      var x = a[i] - ma, y = b[i] - mb;
      num += x * y; da += x * x; db += y * y;
    }
    var den = Math.sqrt(da * db);
    return den === 0 ? 0 : num / den;
  }

  /* heatmap.matrix(대사체×샘플) → 대사체 간 Pearson 상관 행렬 */
  function edaCorr(sample) {
    var hm = (sample && sample.heatmap) || null;
    var m = (hm && hm.matrix) || [];
    var names = (hm && hm.metabolites) || [];
    if (!m.length || !m[0] || m[0].length < 2 || !names.length) return null;
    var z = m.map(function (rowA) {
      return m.map(function (rowB) { return pearson(rowA, rowB); });
    });
    return { z: z, names: names };
  }

  function edaCorrTraces(c) {
    return [{
      type: 'heatmap',
      z: c.z, x: c.names, y: c.names,
      colorscale: 'RdBu', zmid: 0, zmin: -1, zmax: 1,
      colorbar: { title: { text: 'r', font: { size: 10 } }, thickness: 14, outlinewidth: 0 },
      hovertemplate: '%{y} ↔ %{x}<br>r = %{z:.2f}<extra></extra>'
    }];
  }

  function edaCorrLayout(c) {
    return {
      title: { text: T('chart_corr') + ' (Pearson, n=' + (c.names.length) + ')', font: { size: 14 } },
      margin: { l: 140, r: 16, t: 44, b: 100 },
      xaxis: { tickangle: -45, gridcolor: 'rgba(0,0,0,0)' },
      yaxis: { autorange: 'reversed', gridcolor: 'rgba(0,0,0,0)' },
      paper_bgcolor: 'rgba(0,0,0,0)',
      plot_bgcolor: 'rgba(0,0,0,0)'
    };
  }

  function histTraces(values, color) {
    return [{
      type: 'histogram',
      x: values,
      nbinsx: 14,
      marker: { color: color || '#3B6EF5', line: { color: '#ffffff', width: 0.6 } },
      hovertemplate: T('hist_hover') + '<extra></extra>'
    }];
  }

  function histLayout(title, xlabel, vline) {
    var layout = {
      title: { text: title, font: { size: 14 } },
      xaxis: { title: xlabel, gridcolor: '#EEF0F3' },
      yaxis: { title: T('hist_freq'), gridcolor: '#EEF0F3' },
      margin: { l: 52, r: 16, t: 44, b: 48 },
      bargap: 0.06,
      paper_bgcolor: 'rgba(0,0,0,0)',
      plot_bgcolor: 'rgba(0,0,0,0)'
    };
    if (vline) {
      layout.shapes = [{
        type: 'line', x0: vline, x1: vline, yref: 'paper', y0: 0, y1: 1,
        line: { color: '#E5484D', width: 1.4, dash: 'dash' }
      }];
    }
    return layout;
  }

  /* data.rows에서 intensity 계열 수치 추출 (컬럼명 부분일치) */
  function edaIntensityValues(sample) {
    var dt = (sample && sample.data) || null;
    if (!dt || !dt.columns || !dt.rows || !dt.rows.length) return null;
    var ci = -1;
    dt.columns.forEach(function (c, i) {
      if (/intensity|peak[_\s]?area|abundance|area/i.test(String(c))) ci = i;
    });
    if (ci < 0) return null;
    var vals = [];
    dt.rows.forEach(function (r) {
      var v = parseFloat(r[ci]);
      if (isFinite(v)) vals.push(v);
    });
    if (!vals.length) return null;
    return vals;
  }

  /* EDA 요약 수치 (log2FC 기준) */
  function edaStatsHtml(sample) {
    var xs = ((sample && sample.volcano && sample.volcano.points) || []).map(function (p) { return p.x; });
    if (!xs.length) return '';
    xs.sort(function (a, b) { return a - b; });
    var mean = xs.reduce(function (s, v) { return s + v; }, 0) / xs.length;
    var med = xs.length % 2 ? xs[(xs.length - 1) / 2] : (xs[xs.length / 2 - 1] + xs[xs.length / 2]) / 2;
    var q1 = xs[Math.floor(xs.length * 0.25)], q3 = xs[Math.floor(xs.length * 0.75)];
    var outliers = xs.filter(function (v) { return Math.abs(v) >= 2; }).length;
    function f2(v) { return Number(v).toFixed(2); }
    return '<div class="viz-stats__head"><span>' + T('eda_head') + '</span>' +
      '<span class="code-meta">log₂FC ' + T('stat_mean') + ' ' + f2(mean) + ' · ' + T('stat_median') + ' ' + f2(med) +
      ' · IQR ' + f2(q3 - q1) + ' · |log₂FC|≥2 ' + T('stat_outliers') + ' ' + outliers + T('count_unit') + '</span></div>';
  }

  /* 통계 수치 요약 테이블 — volcano.points 기반 (log2FC/p-value/유의성, 상위 20) */
  function vizStatsHtml(sample) {
    var points = ((sample && sample.volcano && sample.volcano.points) || []);
    if (!points.length) return '';
    var rows = points.slice().sort(function (a, b) { return Math.abs(b.x) - Math.abs(a.x); }).slice(0, 20);
    var up = 0, down = 0, ns = 0;
    points.forEach(function (p) {
      if (p.sig === 'up') up++; else if (p.sig === 'down') down++; else ns++;
    });
    function fmtP(y) {
      var pv = Math.pow(10, -y);
      return pv >= 0.001 ? pv.toFixed(4) : pv.toExponential(2);
    }
    var body = rows.map(function (r) {
      var label = r.sig === 'up' ? '<b class="stat-up">' + T('stat_up') + '</b>'
        : r.sig === 'down' ? '<b class="stat-down">' + T('stat_down') + '</b>'
        : '<span class="stat-ns">–</span>';
      return '<tr><td>' + esc(r.name || '') + '</td><td>' + (r.x >= 0 ? '+' : '') + Number(r.x).toFixed(2) +
        '</td><td>' + fmtP(r.y) + '</td><td>' + label + '</td></tr>';
    }).join('');
    return '<div class="viz-stats">' +
      '<div class="viz-stats__head"><span>' + T('stats_head') + '</span>' +
      '<span class="code-meta">' + T('stats_total') + ' ' + points.length + T('cnt_item') + ' · ' + T('stats_sig') +
      ' ↑' + up + ' ↓' + down + ' · ' + T('stats_ns') + ' ' + ns + '</span></div>' +
      '<div class="data-table-wrap viz-stats__table"><table class="data-table">' +
      '<thead><tr><th>' + T('th_metabolite') + '</th><th>' + T('th_log2fc') + '</th><th>' + T('th_pvalue') +
      '</th><th>' + T('th_sig') + '</th></tr></thead>' +
      '<tbody>' + body + '</tbody></table></div>' +
      '</div>';
  }

  function vizCard(id, title) {
    return '<div class="viz-card"><div class="viz-card__title">' + title + '</div>' +
      '<div class="plotly-graph" id="' + id + '"></div></div>';
  }

  /* 4개 차트 전부 동시 렌더 (데이터 없으면 자리표시) */
  function drawAllCharts(sample) {
    if (!els.viz || !global.Plotly) return;
    var items = [
      { id: 'viz-volcano', fn: function () {
        var pts = (sample && sample.volcano && sample.volcano.points) || [];
        return pts.length ? { data: volcanoTracesFromPoints(pts), layout: volcanoLayout() } : null;
      } },
      { id: 'viz-pca', fn: function () {
        var pca = (sample && sample.pca) || null;
        return (pca && pca.pc1 && pca.pc1.length) ? { data: pcaTraces(pca), layout: pcaLayout(pca) } : null;
      } },
      { id: 'viz-heatmap', fn: function () {
        var hm = (sample && sample.heatmap) || null;
        return (hm && hm.matrix && hm.matrix.length) ? { data: heatmapTraces(hm), layout: heatmapLayout() } : null;
      } },
      { id: 'viz-box', fn: function () {
        var bp = (sample && sample.boxplot) || null;
        return (bp && bp.metabolites && bp.metabolites.length) ? { data: boxTraces(bp), layout: boxLayout() } : null;
      } },
      /* 🔍 EDA */
      { id: 'eda-corr', fn: function () {
        var c = edaCorr(sample);
        return c ? { data: edaCorrTraces(c), layout: edaCorrLayout(c) } : null;
      } },
      { id: 'eda-histfc', fn: function () {
        var xs = ((sample && sample.volcano && sample.volcano.points) || []).map(function (p) { return p.x; });
        return xs.length ? { data: histTraces(xs, '#3B6EF5'), layout: histLayout(T('hist_title_fc'), 'log₂ Fold Change', 0) } : null;
      } },
      { id: 'eda-histp', fn: function () {
        var ys = ((sample && sample.volcano && sample.volcano.points) || []).map(function (p) { return p.y; });
        return ys.length ? { data: histTraces(ys, '#8B5CF6'), layout: histLayout(T('hist_title_p'), '-log₁₀(p-value)', 1.301) } : null;
      } },
      { id: 'eda-intensity', fn: function () {
        var vals = edaIntensityValues(sample);
        if (!vals) return null;
        var maxV = Math.max.apply(null, vals);
        var data, layout;
        if (maxV > 10000) {
          data = histTraces(vals.map(function (v) { return Math.log10(v + 1); }), '#10B981');
          layout = histLayout(T('hist_title_int_log'), 'log₁₀(Intensity)');
        } else {
          data = histTraces(vals, '#10B981');
          layout = histLayout(T('hist_title_int'), 'Intensity');
        }
        return { data: data, layout: layout };
      } }
    ];
    items.forEach(function (it) {
      var el = document.getElementById(it.id);
      if (!el) return;
      var chart = it.fn();
      if (!chart) { el.innerHTML = '<div class="result__placeholder">' + T('no_data') + '</div>'; return; }
      global.Plotly.newPlot(el, chart.data, chart.layout, { displayModeBar: false, responsive: true });
    });
  }

  /* 📊 통계 시각화 탭: 통계 수치 테이블 + 4개 차트(2×2 그리드) 동시 렌더 */
  function renderViz(sample) {
    if (!els.viz) return;
    if (!global.Plotly) {
      els.viz.innerHTML = '<div class="result__placeholder">' + T('viz_no_plotly') + '</div>';
      return;
    }
    els.viz.innerHTML =
      vizStatsHtml(sample) +
      '<div class="viz-grid">' +
      vizCard('viz-volcano', T('chart_volcano')) +
      vizCard('viz-pca', T('chart_pca')) +
      vizCard('viz-heatmap', T('chart_heatmap')) +
      vizCard('viz-box', T('chart_box')) +
      '</div>' +
      edaStatsHtml(sample) +
      '<div class="viz-grid">' +
      vizCard('eda-corr', T('chart_corr')) +
      vizCard('eda-histfc', T('chart_histfc')) +
      vizCard('eda-histp', T('chart_histp')) +
      vizCard('eda-intensity', T('chart_intensity')) +
      '</div>';
    drawAllCharts(sample);
  }

  /* 숨김 탭/뷰에서 렌더된 차트가 비어 있을 수 있어, 표시 시점에 재렌더 */
  function refreshVizPlots() {
    if (!currentSample || !global.Plotly) return;
    setTimeout(function () { drawAllCharts(currentSample); }, 80);
  }

  /* 코드 탭: 데모 샘플 table (columns:[], rows:[[]]) 렌더 */
  function demoTable(table) {
    var cols = (table && table.columns) || [];
    var rows = (table && table.rows) || [];
    if (!cols.length) return '<div class="result__placeholder">' + T('code_empty') + '</div>';
    var head = '<thead><tr>' + cols.map(function (c) { return '<th>' + esc(c) + '</th>'; }).join('') + '</tr></thead>';
    var body = '<tbody>' + rows.slice(0, 50).map(function (r) {
      return '<tr>' + cols.map(function (_, ci) {
        var v = r[ci];
        return '<td>' + esc(v !== undefined && v !== null ? v : '') + '</td>';
      }).join('') + '</tr>';
    }).join('') + '</tbody>';
    var more = rows.length - 50;
    return '<div class="data-table-wrap">' +
      '<div class="data-table__head"><span>' + T('code_head') + '</span>' +
      '<span class="code-meta">' + rows.length + ' rows</span></div>' +
      '<table class="data-table">' + head + body + '</table>' +
      (more > 0 ? '<p class="code-meta">' + T('rows_omitted') + more + T('rows_unit') + '</p>' : '') +
      '</div>';
  }

  /* 리뷰 탭: 데모 파이프라인 요약 + 샘플 summary */
  function demoSummary(sample, startedAt) {
    var dur = ((performance.now() - startedAt) / 1000).toFixed(1);
    var steps = sample.steps || [];
    var grid = [
      [T('sum_sample'), i18nPick(sample, 'title') || sample.id || '-'],
      [T('sum_status'), T('sum_status_done')],
      [T('sum_done_steps'), steps.length + ' / ' + DEMO_TOTAL],
      [T('sum_duration'), dur + 's'],
      [T('sum_request_file'), T('sum_demo_sample')],
      [T('sum_data_csv'), T('sum_demo_sample')]
    ].map(function (kv) {
      return '<div class="meta-summary__item"><b>' + esc(kv[0]) + '</b><span>' + esc(kv[1]) + '</span></div>';
    }).join('');
    var stepList = steps.map(function (s, i) {
      return '<li class="is-done">✓ ' + esc((i + 1) + '. ' + (s.name || s.slot)) + '</li>';
    }).join('');
    return '<div class="meta-summary">' +
      '<h4>' + T('summary_head') + '</h4><div class="meta-summary__grid">' + grid + '</div>' +
      '<h4>' + T('summary_steps_head') + '</h4><ul class="meta-summary__steps">' + stepList + '</ul>' +
      '<h4>' + T('summary_result_head') + '</h4><p class="code-meta">' + esc(sample.summary || T('sum_no_summary')) + '</p>' +
      '</div>';
  }

  /* 데모 5단계 순차 재생: 노드 상태 + 로그 스트리밍(400~900ms) + duration 대기 */
  async function runDemo(sample, memory, startedAt) {
    var steps = sample.steps || [];
    if (h) {
      if (els.viz) els.viz.innerHTML = '<div class="result__placeholder">' + T('viz_pending') + '</div>';
      h.setSummary(0, DEMO_TOTAL, 0);
      h.log('MetaboT', 'running', 'MetaboT-Automation 데모 시작 — 샘플: <b>' +
        esc(i18nPick(sample, 'title') || sample.id) + '</b>');
    }

    var prevCount = 0;
    // 소요 시간 실시간 갱신 (진행 n/5 · 0.0s)
    var sumTimer = setInterval(function () {
      if (h) h.setSummary(prevCount, DEMO_TOTAL, performance.now() - startedAt);
    }, 200);

    for (var i = 0; i < steps.length; i++) {
      var step = steps[i];
      var slot = SLOT_ORDER.indexOf(step.slot) !== -1 ? step.slot : (SLOT_ORDER[i] || 'orchestrator');
      var stepName = step.name || slot;
      var logs = step.logs || [];
      var dur = Math.max(Number(step.duration) || 800, 500);

      if (h) {
        h.setNode(slot, 'running', stepName);
        h.log('MetaboT', 'running', '[' + (i + 1) + '/' + steps.length + '] <code>' + esc(stepName) +
          '</code> 시작 — ' + esc(slot));
      }

      // 단계별 로그 스트리밍 (로그 1줄당 400~900ms 간격)
      var perLog = logs.length ? Math.max(400, Math.min(900, Math.floor(dur / logs.length))) : 500;
      for (var li = 0; li < logs.length; li++) {
        if (h) h.log('MetaboT', 'running', esc(logs[li]));
        await sleep(perLog);
      }
      // duration(ms)만큼 대기 후 다음 단계 (로그 스트리밍 시간 포함)
      await sleep(Math.max(0, dur - perLog * logs.length));

      prevCount++;
      if (h) {
        h.setNode(slot, 'done', stepName);
        h.setSummary(prevCount, DEMO_TOTAL, performance.now() - startedAt);
        h.log('MetaboT', 'done', '✔ <code>' + esc(stepName) + '</code> 완료 (' + prevCount + '/' + DEMO_TOTAL + ')');
      }
      if (memory) memory.addTrace({
        agent: slot, startedAt: new Date().toISOString(), durationMs: Math.round(dur),
        inputSummary: stepName, outputSummary: 'done', status: 'done'
      });
    }

    clearInterval(sumTimer);
    renderDemoResults(sample, memory, startedAt);
  }

  /* 데모 완료: 결과 6탭 렌더 + 메모리 마무리 */
  function renderDemoResults(sample, memory, startedAt) {
    if (!h) return;
    renderDoc(sample.report || '');
    renderRequest(sample.request || '', (sample.id || 'metabot') + '_의뢰서.md');
    renderDataTab(sample.data || null);
    h.els.code.innerHTML = demoTable(sample.table);
    renderViz(sample);                        // 현재 선택된 차트 타입으로 렌더
    h.els.review.innerHTML = demoSummary(sample, startedAt);
    h.els.badge.hidden = true;
    h.activateTab('doc');

    memory.status = 'done';
    memory.durationMs = Math.round(performance.now() - startedAt);
    if (sample.report) {
      memory.push({ agent: 'writer', type: 'document', content: sample.report,
        meta: { charCount: sample.report.length, lang: 'ko' } });
    }
    if (sample.table && sample.table.columns && sample.table.columns.length) {
      memory.push({ agent: 'coder', type: 'code', content: { csvs: [sample.table] },
        meta: { tables: 1 } });
    }
    memory.push({
      agent: 'reviewer', type: 'review',
      content: { score: 100, verdict: 'approved', issues: [], strengths: ['데모 샘플 재생 완료'] },
      meta: { checked: (sample.steps || []).length }
    });
    if (h) {
      h.log('MetaboT', 'done', '파이프라인 완료 — ' + (sample.steps || []).length + '/' + DEMO_TOTAL +
        ' 단계 성공 (' + (memory.durationMs / 1000).toFixed(1) + 's)');
      h.setSummary((sample.steps || []).length, DEMO_TOTAL, memory.durationMs);
    }
  }

  /* ------------------------------ 메인 러너 ------------------------------ */
  async function run(opts) {
    opts = opts || {};
    var memory = opts.memory || new NS.RunContext('');
    var startedAt = opts.startedAt || performance.now();
    h = (NS.ui && NS.ui.helpers) || null;
    cacheEls();

    // 0) 초기화
    memory.reset(opts.input || '');
    memory.intent = 'metabot';
    memory.status = 'running';

    var input = String(opts.input || '').trim();

    /* =====================================================================
     * DEMO MODE — 제안용 데모 시뮬레이션 (DEMO_MODE=true)
     * 실제 API 없이 선택된 샘플을 5단계 파이프라인으로 재생한다.
     * ===================================================================== */
    if (DEMO_MODE) {
      if (!currentSample) {
        fail(memory, startedAt, '데모 샘플을 먼저 선택해 주세요. (업로드 패널의 🧪 데모 샘플 선택)');
        throw handledError('metabot_no_sample');
      }
      await runDemo(currentSample, memory, startedAt);
      return memory;
    }

    /* =====================================================================
     * === REAL BACKEND (추후 활성화 시 DEMO_MODE=false) ===
     * POST /api/analyze (multipart) + GET /api/jobs/{id} 폴링 + 실제 렌더.
     * 파일 업로드 필드(request-file/data-file)는 index.html의
     * upload-panel에 다시 추가하면 이 경로가 그대로 동작한다.
     * ===================================================================== */
    var reqFile = els.requestFile && els.requestFile.files && els.requestFile.files[0];
    var dataFile = els.dataFile && els.dataFile.files && els.dataFile.files[0];
    var instruction = (els.instruction ? els.instruction.value : '').trim() || input ||
                      '업로드한 대사체 데이터의 차등 발현 분석과 지식그래프 기반 동정을 수행해 주세요.';

    if (!reqFile && !dataFile && !input) {
      fail(memory, startedAt, '분석할 파일(의뢰서/CSV)을 업로드하거나 지시사항을 입력해 주세요.');
      throw handledError('metabot_no_input');
    }

    if (h) {
      if (els.viz) els.viz.innerHTML = '<div class="result__placeholder">' + T('viz_pending') + '</div>';
      h.setSummary(0, TOTAL_STEPS, 0);
      h.log('MetaboT', 'running', 'MetaboT-Automation 시작 — 업로드: ' +
        esc([reqFile && reqFile.name, dataFile && dataFile.name].filter(Boolean).join(', ') || '없음'));
    }

    // 1) POST /api/analyze (multipart)
    var job = null;
    try {
      var fd = new FormData();
      if (reqFile) fd.append('request_file', reqFile);
      if (dataFile) fd.append('data_file', dataFile);
      fd.append('instruction', instruction);
      var res = await fetch(API_BASE + '/api/analyze', { method: 'POST', body: fd, credentials: 'same-origin' });
      if (!res.ok) throw new Error('HTTP ' + res.status);
      job = await res.json();
    } catch (err) {
      fail(memory, startedAt, 'API 호출 실패 — FastAPI 백엔드(/api/analyze) 실행 여부를 확인해 주세요. (' +
        (err && err.message || err) + ')');
      throw handledError('metabot_api_error');
    }
    if (!job || !job.job_id) {
      fail(memory, startedAt, 'job_id를 받지 못했습니다. 백엔드 응답을 확인해 주세요.');
      throw handledError('metabot_no_job_id');
    }
    var jobId = job.job_id;
    if (h) h.log('MetaboT', 'running', 'job 접수 → <code>' + esc(jobId) + '</code> (' + POLL_INTERVAL / 1000 + '초 간격 폴링 시작)');

    // 2) GET /api/jobs/{id} 폴링
    var prevCount = 0;
    var data = null;
    for (var poll = 1; poll <= MAX_POLLS; poll++) {
      await sleep(POLL_INTERVAL);
      var json = null;
      try {
        var r = await fetch(API_BASE + '/api/jobs/' + encodeURIComponent(jobId), { credentials: 'same-origin' });
        if (!r.ok) throw new Error('HTTP ' + r.status);
        json = await r.json();
      } catch (err) {
        if (poll === MAX_POLLS) {
          fail(memory, startedAt, '폴링 타임아웃 — 백엔드 응답 없음. (' + (err && err.message || err) + ')');
          throw handledError('metabot_poll_timeout');
        }
        continue; // 일시적 오류는 다음 폴링에서 재시도
      }
      data = json;
      prevCount = applyProgress(data, startedAt, prevCount, memory);
      if (data.status === 'done') break;
      if (data.status === 'error') {
        fail(memory, startedAt, '백엔드 오류: ' + (data.error || '알 수 없는 오류'));
        throw handledError('metabot_backend_error');
      }
    }
    if (!data) {
      fail(memory, startedAt, '백엔드 응답을 받지 못했습니다.');
      throw handledError('metabot_no_response');
    }

    // 3) 결과 렌더 + 마무리
    renderResults(data, {
      startedAt: startedAt,
      reqName: reqFile && reqFile.name,
      dataName: dataFile && dataFile.name,
      dataFileObj: dataFile || null
    });
    finalize(memory, data, startedAt);
    return memory;
  }

  /* ------------------------------ 초기화 ------------------------------ */
  function init() {
    cacheEls();
    h = (NS.ui && NS.ui.helpers) || null;   // orchestrator.js가 먼저 로드됨
    bindUploadUI();
    if (DEMO_MODE) loadSampleIndex();       // 데모 샘플 카드 로드
    // viz 탭 클릭 / 결과 뷰 진입 시 숨김 상태에서 빈 채로 렌더된 차트 재렌더
    document.addEventListener('click', function (e) {
      if (e.target.closest && e.target.closest('.tab[data-tab="viz"]')) refreshVizPlots();
    });
    window.addEventListener('hashchange', function () {
      if (location.hash.indexOf('result') !== -1) refreshVizPlots();
    });
  }

  /* auth.js에서 호출 — 로그인 상태에 따라 데모/실분석 경로 전환 */
  function setDemoMode(demo) {
    if (DEMO_MODE === demo) return;
    DEMO_MODE = demo;
    if (!demo) {
      // 데모 → 실분석 전환: 데모 샘플 UI 숨김, 업로드 필드 안내 로그만 (파일 필드는 HTML 복원 시 동작)
      if (typeof loadSampleIndex === 'function' && els.sampleList) {
        els.sampleList.innerHTML = '';
      }
    } else if (typeof loadSampleIndex === 'function') {
      loadSampleIndex();   // 실분석 → 데모 복귀 시 샘플 카드 재로드
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else { init(); }

  NS.Metabot = {
    name: 'metabot',
    label: 'MetaboT-Automation',
    run: run,
    STEPS: STEPS,
    setDemoMode: setDemoMode,             // auth.js — 로그인 시 실분석 전환
    _util: { parseCSV: parseCSV, extractVolcano: extractVolcano, mdToHtml: mdToHtml }
  };
})(window);

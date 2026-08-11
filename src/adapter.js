/* =========================================================================
 * adapter.js — 모델 어댑터 계층
 * generate(prompt, role) -> string  (동기, 룰 기반)
 * 외부 네트워크 요청 0. 실제 LLM 호출 없음.
 * ======================================================================= */
(function (global) {
  'use strict';

  var DOMAIN_DICT = {
    ai: ['LLM', '에이전틱 워크플로우', '툴 콜링', '멀티에이전트'],
    automation: ['RPA', '워크플로우 오케스트레이션', '이벤트 트리거', 'No-code 빌더'],
    market: ['시장규모', '성장률', '경쟁구도', '도입장벽'],
    code: ['fetch', '에러 핸들링', '타임아웃', '재시도'],
    content: ['핵심 메시지', '타깃 독자', '톤앤매너', '배포 채널']
  };

  function tokens(text) {
    return String(text || '')
      .replace(/[^\wㄱ-ㅎ가-힣0-9\s]/g, ' ')
      .split(/\s+/)
      .filter(function (t) { return t.length > 1; });
  }

  function pickKeywords(prompt, role) {
    var t = tokens(prompt).slice(0, 6);
    var extra = [];
    if (/AI|인공지능|자동화|에이전트/i.test(prompt)) extra = extra.concat(DOMAIN_DICT.ai);
    if (/자동화|워크플로|파이프라인/i.test(prompt)) extra = extra.concat(DOMAIN_DICT.automation);
    if (/시장|동향|트렌드|조사|비교|분석/.test(prompt)) extra = extra.concat(DOMAIN_DICT.market);
    if (role === 'coder' || /코드|함수|API|구현|버그/i.test(prompt)) extra = extra.concat(DOMAIN_DICT.code);
    if (role === 'writer') extra = extra.concat(DOMAIN_DICT.content);
    var out = [], seen = {};
    t.concat(extra).forEach(function (k) {
      if (!seen[k]) { seen[k] = 1; out.push(k); }
    });
    return out.slice(0, 6);
  }

  /**
   * SimulatedAdapter — 룰 기반 템플릿 응답 생성기.
   * 모든 에이전트는 이 어댑터를 통해서만 "모델"에 접근한다.
   */
  function SimulatedAdapter() {}

  SimulatedAdapter.prototype.name = 'SimulatedAdapter';

  SimulatedAdapter.prototype.generate = function (prompt, role) {
    var p = String(prompt || '').trim();
    switch (role) {
      case 'researcher': return this._research(p);
      case 'writer':     return this._write(p);
      case 'coder':      return this._code(p);
      case 'reviewer':   return this._review(p);
      default:           return '[' + role + '] ' + p;
    }
  };

  SimulatedAdapter.prototype.keywords = function (prompt, role) {
    return pickKeywords(prompt, role);
  };

  SimulatedAdapter.prototype._research = function (p) {
    var kws = pickKeywords(p, 'researcher');
    var findings = [
      { point: '문제 정의', detail: '"' + p + '" 요청을 실행 가능한 단위로 분해하면 수집 → 정리 → 검증 3단계로 나뉜다.' },
      { point: '핵심 동인', detail: kws.slice(0, 3).join(' · ') + ' 이(가) 결과 품질을 좌우하는 주요 변수로 확인된다.' },
      { point: '현재 한계', detail: '규칙 기반 처리만으로는 예외 입력 커버리지가 낮아 폴백 경로가 필요하다.' },
      { point: '권장 접근', detail: '역할이 분리된 에이전트가 산출물을 순차 전달하는 파이프라인 구조가 가장 안정적이다.' }
    ];
    return JSON.stringify({
      topic: p,
      keywords: kws,
      findings: findings,
      outline: ['배경과 문제 정의', '핵심 발견', '실행 권고안']
    });
  };

  SimulatedAdapter.prototype._write = function (p) {
    return p; // Writer는 notes를 구조화해 직접 조립 (agents.js)
  };

  SimulatedAdapter.prototype._code = function (p) {
    var isApi = /API|호출|fetch|http|요청/i.test(p);
    var isClass = /클래스|class/i.test(p);
    if (isApi) {
      return JSON.stringify({
        language: 'javascript',
        filename: 'apiClient.js',
        template: 'api',
        code: [
          '// REST API 호출 유틸 — 타임아웃 + 재시도 포함',
          'async function callApi(url, { method = "GET", body = null, timeoutMs = 5000, retries = 2 } = {}) {',
          '  for (let attempt = 0; attempt <= retries; attempt++) {',
          '    const controller = new AbortController();',
          '    const timer = setTimeout(() => controller.abort(), timeoutMs);',
          '    try {',
          '      // 실제 네트워크 호출 지점',
          '      const res = await fetch(url, {',
          '        method,',
          '        headers: { "Content-Type": "application/json" },',
          '        body: body ? JSON.stringify(body) : undefined,',
          '        signal: controller.signal',
          '      });',
          '      if (!res.ok) throw new Error("HTTP " + res.status);',
          '      return await res.json();',
          '    } catch (err) {',
          '      // 마지막 시도까지 실패하면 상위로 전파',
          '      if (attempt === retries) throw err;',
          '    } finally {',
          '      clearTimeout(timer);',
          '    }',
          '  }',
          '}'
        ].join('\n'),
        usage: 'const data = await callApi("https://example.com/api/items", { timeoutMs: 3000 });',
        notes: ['브라우저/Node 18+ fetch 전제', '인증 헤더는 호출부에서 주입', '재시도는 지수 백오프로 확장 가능']
      });
    }
    if (isClass) {
      return JSON.stringify({
        language: 'javascript',
        filename: 'solution.js',
        template: 'class',
        code: [
          '// 요구사항 기반 서비스 클래스 스켈레톤',
          'class TaskService {',
          '  constructor(store = new Map()) {',
          '    this.store = store; // 단순 인메모리 저장소',
          '  }',
          '  add(id, payload) {',
          '    if (!id) throw new Error("id required");',
          '    this.store.set(id, { ...payload, updatedAt: Date.now() });',
          '    return this.store.get(id);',
          '  }',
          '  get(id) { return this.store.get(id) || null; }',
          '  list() { return Array.from(this.store.values()); }',
          '}'
        ].join('\n'),
        usage: 'const svc = new TaskService();\nsvc.add("t1", { title: "데모" });\nconsole.log(svc.list());',
        notes: ['영속화는 어댑터로 분리 가능', '입력 검증은 최소 수준']
      });
    }
    return JSON.stringify({
      language: 'javascript',
      filename: 'solution.js',
      template: 'function',
      code: [
        '// 요구사항: ' + p,
        'function solve(input) {',
        '  // 1) 입력 정규화',
        '  const items = Array.isArray(input) ? input : [input];',
        '  // 2) 변환 로직',
        '  const result = items',
        '    .filter((v) => v !== null && v !== undefined)',
        '    .map((v, i) => ({ index: i, value: v }));',
        '  // 3) 결과 반환',
        '  return result;',
        '}'
      ].join('\n'),
      usage: 'console.log(solve(["a", "b"]));',
      notes: ['순수 함수로 작성되어 테스트 용이', '에러 처리는 호출부 책임']
    });
  };

  SimulatedAdapter.prototype._review = function (p) { return p; };

  /* -------------------------------------------------------------------------
   * LLMAdapter — 확장 슬롯 (스텁, 기본 비활성)
   * 이 클래스만 교체하면 실제 모델 연동으로 전환된다. UI/에이전트 수정 불필요.
   *
   * function LLMAdapter(opts) {
   *   this.endpoint = opts.endpoint;   // 예: https://api.openai.com/v1/chat/completions
   *   this.apiKey   = opts.apiKey;
   *   this.model    = opts.model || 'gpt-4o-mini';
   * }
   * LLMAdapter.prototype.generate = async function (prompt, role) {
   *   const res = await fetch(this.endpoint, {
   *     method: 'POST',
   *     headers: { 'Content-Type': 'application/json',
   *                'Authorization': 'Bearer ' + this.apiKey },
   *     body: JSON.stringify({
   *       model: this.model,
   *       messages: [ { role: 'system', content: ROLE_PROMPTS[role] },
   *                   { role: 'user',   content: prompt } ]
   *     })
   *   });
   *   const json = await res.json();
   *   return json.choices[0].message.content;
   * };
   * ----------------------------------------------------------------------- */

  global.AIStudio = global.AIStudio || {};
  global.AIStudio.SimulatedAdapter = SimulatedAdapter;
  global.AIStudio.adapter = new SimulatedAdapter();
})(window);

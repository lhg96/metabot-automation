/* =========================================================================
 * agents.js — Orchestrator / Researcher / Writer / Coder / Reviewer
 * 공통 인터페이스: run(task, memory) -> Promise<Artifact>
 * 시뮬레이션 지연: researcher 600~900 / writer 500~800 / coder 700~1000 / reviewer 400~600 ms
 * ======================================================================= */
(function (global) {
  'use strict';

  var NS = global.AIStudio = global.AIStudio || {};
  var adapter = NS.adapter;

  function delay(min, max) {
    var ms = min + Math.random() * (max - min);
    return new Promise(function (r) { setTimeout(r, ms); });
  }
  function rand(min, max) { return Math.round(min + Math.random() * (max - min)); }

  /* ------------------------------ Researcher ------------------------------ */
  var Researcher = {
    name: 'researcher',
    label: 'Researcher',
    async run(task, memory) {
      var query = (task && task.query) || memory.input || '';
      if (String(query).trim().length < 8) {
        var e = new Error('needs_more_input');
        e.code = 'needs_more_input';
        throw e;
      }
      await delay(600, 900);
      var data = JSON.parse(adapter.generate(query, 'researcher'));
      return {
        taskId: task.taskId, agent: 'researcher', type: 'notes',
        content: data,
        meta: { findings: data.findings.length, outline: data.outline.length, lang: 'ko' }
      };
    }
  };

  /* -------------------------------- Writer -------------------------------- */
  var Writer = {
    name: 'writer',
    label: 'Writer',
    async run(task, memory) {
      var notes = memory.get('notes');
      if (!notes) {
        var e = new Error('missing_notes');
        e.code = 'missing_notes';
        throw e;
      }
      await delay(500, 800);
      var n = notes.content;
      var title = '# ' + n.topic;
      var summary = [
        '## 요약',
        '- ' + n.findings[0].detail,
        '- 핵심 키워드: ' + n.keywords.slice(0, 4).join(', '),
        '- ' + n.findings[n.findings.length - 1].detail
      ].join('\n');

      var sections = n.outline.map(function (sec, i) {
        var f = n.findings[i] || n.findings[n.findings.length - 1];
        var extra = n.findings[i + 1];
        var body = f.detail + (extra ? ' 또한 ' + extra.detail : '');
        return '## ' + sec + '\n' + body +
               '\n관련 키워드: ' + n.keywords.slice(i, i + 3).join(' · ') + '.';
      }).join('\n\n');

      var conclusion = '## 결론\n' +
        '요청 "' + n.topic + '" 에 대해 ' + n.findings.length +
        '개의 발견을 도출했으며, 역할 분리형 파이프라인으로 실행할 때 가장 안정적인 결과를 얻을 수 있다. ' +
        '다음 단계로는 어댑터 교체를 통한 실제 모델 연동 검증을 권장한다.';

      var markdown = [title, summary, sections, conclusion].join('\n\n');
      return {
        taskId: task.taskId, agent: 'writer', type: 'document',
        content: markdown,
        meta: { charCount: markdown.length, sections: n.outline.length + 2, lang: 'ko' }
      };
    }
  };

  /* --------------------------------- Coder -------------------------------- */
  var Coder = {
    name: 'coder',
    label: 'Coder',
    async run(task, memory) {
      var notes = memory.get('notes');
      if (!notes) {
        var e = new Error('missing_notes');
        e.code = 'missing_notes';
        throw e;
      }
      await delay(700, 1000);
      var data = JSON.parse(adapter.generate(notes.content.topic, 'coder'));
      return {
        taskId: task.taskId, agent: 'coder', type: 'code',
        content: data,
        meta: { language: data.language, filename: data.filename, lines: data.code.split('\n').length }
      };
    }
  };

  /* ------------------------------- Reviewer ------------------------------- */
  var Reviewer = {
    name: 'reviewer',
    label: 'Reviewer',
    async run(task, memory) {
      await delay(400, 600);
      var artifacts = memory.artifacts();
      var doc = memory.get('document');
      var code = memory.get('code');
      var score = 100;
      var issues = [];
      var strengths = [];

      if (!doc && !code) {
        score -= 40;
        issues.push({ severity: 'high', message: '산출물 누락 — Writer/Coder 결과가 없습니다.' });
      }
      if (doc) {
        if (doc.content.length < 200) {
          score -= 15;
          issues.push({ severity: 'med', message: '문서 길이 200자 미만 — 근거 서술이 부족합니다.' });
        } else {
          strengths.push('문서 분량 ' + doc.content.length + '자로 설명이 충분합니다.');
        }
        var sections = (doc.content.match(/^##\s/gm) || []).length;
        if (sections < 3) {
          score -= 10;
          issues.push({ severity: 'low', message: '섹션 3개 미만 — 구조 분할이 필요합니다.' });
        } else {
          strengths.push('섹션 ' + sections + '개로 구조가 명확합니다.');
        }
      }
      if (code) {
        if (!/\/\/|\/\*/.test(code.content.code)) {
          score -= 10;
          issues.push({ severity: 'low', message: '코드에 주석 없음 — 의도 파악이 어렵습니다.' });
        } else {
          strengths.push('코드에 주석과 사용 예시가 포함되어 있습니다.');
        }
      }
      if (score < 0) score = 0;
      var verdict = score >= 70 ? 'approved' : 'needs_revision';
      if (!issues.length) issues.push({ severity: 'low', message: '치명적 결함 없음 — 그대로 배포 가능합니다.' });

      return {
        taskId: task.taskId, agent: 'reviewer', type: 'review',
        content: { score: score, verdict: verdict, issues: issues, strengths: strengths },
        meta: { checked: artifacts.length }
      };
    }
  };

  /* ----------------------------- Orchestrator ----------------------------- */
  var PIPELINES = {
    research: ['researcher', 'writer', 'reviewer'],
    content:  ['researcher', 'writer', 'reviewer'],
    code:     ['researcher', 'coder', 'reviewer']
  };
  var REGISTRY = {
    researcher: Researcher, writer: Writer, coder: Coder, reviewer: Reviewer
  };
  var TITLES = {
    researcher: '핵심 포인트·키워드 수집',
    writer: '노트를 완성 문서로 작성',
    coder: '요구사항을 코드 스니펫으로 변환',
    reviewer: '품질 검증 및 스코어 산출'
  };

  var Orchestrator = {
    name: 'orchestrator',
    label: 'Orchestrator',

    /** 키워드 규칙 기반 의도 분류 */
    classify: function (input) {
      var s = String(input || '');
      if (/코드|함수|API|api|구현|버그|스크립트|리팩터|클래스/i.test(s)) return 'code';
      if (/조사|비교|시장|트렌드|동향|분석|리서치/.test(s)) return 'research';
      return 'content';
    },

    plan: function (intent) {
      return PIPELINES[intent] || PIPELINES.content;
    },

    buildTasks: function (intent, input) {
      return this.plan(intent).map(function (agent, i) {
        return {
          taskId: 't' + (i + 1),
          agent: agent,
          title: TITLES[agent],
          status: 'pending',
          dependsOn: i === 0 ? [] : ['t' + i],
          query: input
        };
      });
    },

    /**
     * run(input, memory, hooks) -> Promise<Run>
     * hooks: { onStage(agent, state, payload) }
     * 직접 콘텐츠를 생성하지 않고 조율만 수행한다.
     */
    async run(input, memory, hooks) {
      hooks = hooks || {};
      var emit = hooks.onStage || function () {};
      var started = performance.now();

      memory.reset(input);
      memory.status = 'running';
      memory.intent = this.classify(input);
      memory.tasks = this.buildTasks(memory.intent, input);

      emit('orchestrator', 'running', { message: '입력 접수 → 의도 분류 중' });
      await delay(120, 200);
      emit('orchestrator', 'plan', {
        intent: memory.intent,
        tasks: memory.tasks,
        message: 'intent=' + memory.intent + ', ' + memory.tasks.length + ' tasks 생성 → ' +
                 memory.tasks.map(function (t) { return t.agent; }).join(' → ')
      });

      for (var i = 0; i < memory.tasks.length; i++) {
        var task = memory.tasks[i];
        var agent = REGISTRY[task.agent];
        var t0 = performance.now();
        task.status = 'running';
        emit(task.agent, 'running', { task: task });

        var artifact = null, lastErr = null;
        for (var attempt = 0; attempt < 2; attempt++) {   // 실패 시 1회 재시도
          try {
            artifact = await agent.run(task, memory);
            lastErr = null;
            break;
          } catch (err) {
            lastErr = err;
            if (attempt === 0) emit(task.agent, 'retry', { error: err.code || err.message });
          }
        }

        if (lastErr) {
          task.status = 'failed';
          memory.status = 'failed';
          memory.durationMs = Math.round(performance.now() - started);
          memory.addTrace({
            agent: task.agent, startedAt: new Date().toISOString(),
            durationMs: Math.round(performance.now() - t0),
            inputSummary: String(input).slice(0, 40),
            outputSummary: 'error: ' + (lastErr.code || lastErr.message),
            status: 'failed'
          });
          emit(task.agent, 'failed', { error: lastErr.code || lastErr.message });
          emit('orchestrator', 'failed', {
            message: '파이프라인 중단 (' + (memory.durationMs / 1000).toFixed(1) + 's)'
          });
          return memory;
        }

        memory.push(artifact);
        task.status = 'done';
        var dur = Math.round(performance.now() - t0);
        memory.addTrace({
          agent: task.agent, startedAt: new Date().toISOString(), durationMs: dur,
          inputSummary: String(input).slice(0, 40),
          outputSummary: artifact.type + ' ' + JSON.stringify(artifact.meta),
          status: 'done'
        });
        emit(task.agent, 'done', { artifact: artifact, durationMs: dur });
      }

      memory.status = 'done';
      memory.durationMs = Math.round(performance.now() - started);
      emit('orchestrator', 'done', {
        message: 'run done (' + (memory.durationMs / 1000).toFixed(1) + 's, ' +
                 memory.tasks.length + '/' + memory.tasks.length + ' 성공)',
        durationMs: memory.durationMs
      });
      return memory;
    }
  };

  NS.agents = { Orchestrator: Orchestrator, Researcher: Researcher, Writer: Writer, Coder: Coder, Reviewer: Reviewer };
  NS.PIPELINES = PIPELINES;
  NS._util = { delay: delay, rand: rand };
})(window);

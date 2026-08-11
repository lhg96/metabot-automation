/* =========================================================================
 * memory.js — RunContext(단기 상태) + ArtifactStore(산출물 누적)
 * ======================================================================= */
(function (global) {
  'use strict';

  function ArtifactStore() {
    this.items = [];
    this._seq = 0;
  }
  ArtifactStore.prototype.push = function (artifact) {
    this._seq += 1;
    artifact.artifactId = artifact.artifactId || ('a' + this._seq);
    this.items.push(artifact);
    return artifact;
  };
  /** get(): 전체 / get(type): 해당 타입의 마지막 산출물 */
  ArtifactStore.prototype.get = function (type) {
    if (!type) return this.items.slice();
    for (var i = this.items.length - 1; i >= 0; i--) {
      if (this.items[i].type === type) return this.items[i];
    }
    return null;
  };
  ArtifactStore.prototype.all = function (type) {
    if (!type) return this.items.slice();
    return this.items.filter(function (a) { return a.type === type; });
  };
  ArtifactStore.prototype.reset = function () {
    this.items = [];
    this._seq = 0;
  };

  /** RunContext — 실행 1회분 단기 상태 */
  function RunContext(input) {
    this.reset(input);
  }
  RunContext.prototype.reset = function (input) {
    RunContext._n = (RunContext._n || 0) + 1;
    this.runId = 'run_' + String(RunContext._n).padStart(3, '0');
    this.input = input || '';
    this.intent = null;
    this.status = 'pending';
    this.tasks = [];
    this.trace = [];
    this.createdAt = new Date().toISOString();
    this.durationMs = 0;
    this.store = this.store || new ArtifactStore();
    this.store.reset();
    return this;
  };
  RunContext.prototype.push = function (artifact) { return this.store.push(artifact); };
  RunContext.prototype.get = function (type) { return this.store.get(type); };
  RunContext.prototype.artifacts = function () { return this.store.all(); };
  RunContext.prototype.addTrace = function (entry) {
    entry.step = this.trace.length + 1;
    this.trace.push(entry);
    return entry;
  };
  RunContext.prototype.toJSON = function () {
    return {
      runId: this.runId, input: this.input, intent: this.intent,
      status: this.status, tasks: this.tasks,
      artifacts: this.store.all(), trace: this.trace,
      createdAt: this.createdAt, durationMs: this.durationMs
    };
  };

  global.AIStudio = global.AIStudio || {};
  global.AIStudio.ArtifactStore = ArtifactStore;
  global.AIStudio.RunContext = RunContext;
})(window);

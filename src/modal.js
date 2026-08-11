/* =========================================================================
 * modal.js — MetaboT-Automation 소개 모달 (포스터/브리핑 보고서)
 * [data-open="<overlay-id>"] 버튼으로 오버레이를 열고,
 * 오버레이의 [data-close] 버튼 · 배경 클릭 · Esc 로 닫는다.
 * [data-fetch] 오버레이는 내용을 fetch로 채운다 (same-origin 텍스트).
 * 외부 네트워크 요청 0. 라이트모드 디자인 토큰 준수.
 * ======================================================================= */
(function (global) {
  'use strict';

  function onReady(fn) {
    if (document.readyState !== 'loading') { fn(); } else {
      document.addEventListener('DOMContentLoaded', fn);
    }
  }

  // 마크다운 → HTML 렌더 (metabot.js의 mdToHtml 재사용, 실패 시 이스케이프 폴백)
  function escapeHtml(s) {
    return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  }
  function renderMd(md) {
    var root = window.AIStudio || window.NS || {};
    var fn = root.Metabot && root.Metabot._util && root.Metabot._util.mdToHtml;
    if (typeof fn === 'function') {
      try { return fn(md); } catch (e) { /* fallthrough */ }
    }
    return md.split('\n').map(escapeHtml).join('<br>');
  }
  // 브리핑/문서 슬롯 (pre → 렌더된 doc-body div로 1회 교체, 이후 재사용)
  function getDocSlot(ov) {
    return ov._docSlot || ov.querySelector('[data-slot="modal-text"]');
  }

  onReady(function () {
    var overlays = Array.prototype.slice.call(document.querySelectorAll('.modal-overlay'));

    function openModal(id) {
      var ov = document.getElementById(id);
      if (!ov) return;
      // fetch 기반 콘텐츠 (브리핑 보고서 — 마크다운 렌더)
      var fetchUrl = ov.getAttribute('data-fetch');
      var slot = getDocSlot(ov);
      if (fetchUrl && slot) {
        slot.textContent = '불러오는 중...';
        fetch(fetchUrl, { cache: 'no-store' })
          .then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.text(); })
          .then(function (t) {
            var html = '<div class="doc-body">' + renderMd(t) + '</div>';
            if (slot.tagName === 'PRE') {
              var div = document.createElement('div');
              div.className = 'doc-body';
              div.innerHTML = renderMd(t);
              slot.replaceWith(div);
              ov._docSlot = div;
            } else {
              slot.innerHTML = html;
            }
          })
          .catch(function () { slot.textContent = '(보고서를 불러오지 못했습니다.)'; });
      }
      ov.hidden = false;
      document.body.classList.add('modal-open');
    }

    function closeModal(ov) {
      ov.hidden = true;
      if (!document.querySelector('.modal-overlay:not([hidden])')) {
        document.body.classList.remove('modal-open');
      }
    }

    // [data-open] 트리거
    document.addEventListener('click', function (e) {
      var btn = e.target.closest('[data-open]');
      if (btn) { e.preventDefault(); openModal(btn.getAttribute('data-open')); return; }
      var close = e.target.closest('[data-close]');
      if (close) { e.preventDefault(); closeModal(close.closest('.modal-overlay')); return; }
      if (e.target.classList && e.target.classList.contains('modal-overlay')) {
        closeModal(e.target);
      }
    });

    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') {
        overlays.forEach(function (ov) { if (!ov.hidden) closeModal(ov); });
      }
    });
  });
})(window);

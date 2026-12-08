"""Two-pane draggable tab workspace tests for recruiter and candidate views, synthetic only."""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

from test_shared_comparison import comparison_client  # noqa: F401


def test_workspace_markup_present_for_both_recruiter_and_candidate(comparison_client):  # noqa: F811
    client, _, _ = comparison_client
    recruiter = client.get("/candidates/shared-view")
    client.get("/logout")
    candidate = client.get("/applications/shared-view/comparison?token=own-token")

    for page in (recruiter, candidate):
        assert page.status_code == 200
        html = page.text
        assert "data-comparison-workspace" in html
        assert 'data-pane-tablist="left"' in html
        assert 'data-pane-tablist="right"' in html
        assert 'data-pane-backdrop="left"' in html
        assert 'data-pane-backdrop="right"' in html
        assert 'data-pane-empty="left"' in html
        assert 'data-pane-empty="right"' in html
        assert 'data-compare-splitter' in html
        assert 'role="separator"' in html
        assert 'id="compare-reset-layout-btn"' in html
        assert 'id="compare-reset-guide"' in html
        assert "Khôi phục bố cục mặc định" in html
        assert "Cách chỉnh bố cục hai khung" in html
        assert "Chuyển sang khung bên phải" not in html
        assert "Chuyển sang khung bên trái" not in html
        assert 'draggable="true"' in html
        assert 'data-pane="left"' in html
        assert 'data-pane="right"' in html
        # Verify no duplicate IDs inside the comparison workspace.
        ids = re.findall(r'\bid="([^"]+)"', html)
        assert len(ids) == len(set(ids)), f"Duplicate IDs found: {ids}"


@pytest.mark.skipif(not shutil.which("node"), reason="Node required for workspace JavaScript")
def test_workspace_drag_reorder_empty_resize_reset_and_pdf_preservation():
    script = r"""
const fs = require('fs');
const vm = require('vm');

const source = fs.readFileSync(process.argv[1], 'utf8');
const start = source.indexOf('function getComparisonLocaleText(');
const end = source.indexOf("document.querySelectorAll('[data-comparison-workspace]')", start);

function makeElement(tag, id, attrs = {}) {
  const listeners = {};
  const classes = new Set((attrs.className || '').split(/\s+/).filter(Boolean));
  const attributes = { ...(attrs.attributes || {}) };
  const dataset = { ...(attrs.dataset || {}) };
  const styleMap = {};
  let parentNode = null;
  const children = [];
  let textContent = attrs.text || '';

  const el = {
    tagName: tag.toUpperCase(),
    id: id || '',
    dataset,
    hidden: Boolean(attrs.hidden),
    disabled: Boolean(attrs.disabled),
    tabIndex: attrs.tabIndex ?? 0,
    scrollTop: 0,
    scrollLeft: 0,
    _rect: attrs.rect || { left: 0, width: 100, top: 0, height: 32 },
    _focusCount: 0,
    _domMoveCount: 0,
    get textContent() { return textContent; },
    set textContent(v) { textContent = String(v); },
    get parentNode() { return parentNode; },
    get parentElement() { return parentNode; },
    get children() { return children; },
    style: {
      setProperty(k, v) { styleMap[k] = v; },
      removeProperty(k) { delete styleMap[k]; },
      getPropertyValue(k) { return styleMap[k] || ''; },
      set display(v) { styleMap.display = v; },
      get display() { return styleMap.display || ''; },
    },
    classList: {
      add(...xs) { xs.forEach(x => classes.add(x)); },
      remove(...xs) { xs.forEach(x => classes.delete(x)); },
      toggle(x, force) {
        if (force === undefined) {
          if (classes.has(x)) classes.delete(x); else classes.add(x);
          return classes.has(x);
        }
        if (force) classes.add(x); else classes.delete(x);
        return Boolean(force);
      },
      contains(x) { return classes.has(x); },
    },
    setAttribute(k, v) { attributes[k] = String(v); },
    getAttribute(k) { return attributes[k] ?? null; },
    addEventListener(name, fn) {
      if (!listeners[name]) listeners[name] = [];
      listeners[name].push(fn);
    },
    dispatch(name, event = {}) {
      event.preventDefault = event.preventDefault || (() => { event._prevented = true; });
      event.target = event.target || el;
      (listeners[name] || []).forEach(fn => fn(event));
      return event;
    },
    focus() { el._focusCount += 1; el.ownerDocument.activeElement = el; },
    getBoundingClientRect() { return el._rect; },
    appendChild(child) {
      return el.insertBefore(child, null);
    },
    insertBefore(child, ref) {
      if (child.parentNode) {
        const prev = child.parentNode.children;
        const idx = prev.indexOf(child);
        if (idx >= 0) prev.splice(idx, 1);
        child._domMoveCount += 1;
      }
      child._setParent(el);
      const refIdx = ref ? children.indexOf(ref) : -1;
      if (refIdx >= 0) children.splice(refIdx, 0, child);
      else children.push(child);
      return child;
    },
    _setParent(p) { parentNode = p; },
    contains(other) {
      for (let cur = other; cur; cur = cur.parentNode) {
        if (cur === el) return true;
      }
      return false;
    },
    matches(selector) {
      if (selector === '[data-drop-pane]') return Boolean(dataset.dropPane);
      if (selector === '[data-tab-target]') return Boolean(dataset.tabTarget);
      if (selector === '[data-pane-tablist]') return Boolean(dataset.paneTablist);
      if (selector === '[role="tabpanel"]') return attributes.role === 'tabpanel';
      if (selector.startsWith('#')) return el.id === selector.slice(1);
      if (selector.includes('.jd-source-content')) {
        return classes.has('jd-source-content') || classes.has('json-box') || Boolean(dataset.preserveScroll);
      }
      return false;
    },
    closest(selector) {
      for (let cur = el; cur; cur = cur.parentNode) {
        if (cur.matches && cur.matches(selector)) return cur;
      }
      return null;
    },
    querySelectorAll(selector) {
      const results = [];
      const walk = (node) => {
        for (const ch of node.children) {
          if (ch.matches && ch.matches(selector)) results.push(ch);
          walk(ch);
        }
      };
      walk(el);
      return results;
    },
    querySelector(selector) {
      const matchData = selector.match(/^\[data-([a-z-]+)(?:="([^"]+)")?\]$/);
      if (matchData) {
        const key = matchData[1].replace(/-([a-z])/g, (_, c) => c.toUpperCase());
        const val = matchData[2];
        const stack = [...el.children];
        while (stack.length) {
          const cur = stack.shift();
          if (cur.dataset && key in cur.dataset && (val === undefined || cur.dataset[key] === val)) {
            return cur;
          }
          stack.push(...cur.children);
        }
        return null;
      }
      return el.querySelectorAll(selector)[0] || null;
    },
  };
  return el;
}

const winListeners = {};
const win = {
  localStorage: { getItem: () => 'vi' },
  addEventListener(name, fn) { (winListeners[name] = winListeners[name] || []).push(fn); },
};
const doc = {
  defaultView: win,
  documentElement: { lang: 'vi' },
  activeElement: null,
  getElementById(id) { return allNodes.find(n => n.id === id) || null; },
};

const root = makeElement('section', 'workspace-root');
const liveRegion = makeElement('div', '', { dataset: { compareLiveRegion: '' } });
const resetBtn = makeElement('button', 'compare-reset-layout-btn', { dataset: { compareResetLayout: '' }, disabled: true });
const grid = makeElement('div', '', { dataset: { compareGrid: '' }, rect: { left: 0, width: 1216, top: 0, height: 800 } });

const backdropLeft = makeElement('div', 'ho-so-trich-xuat', { dataset: { paneBackdrop: 'left', dropPane: 'left' } });
const backdropRight = makeElement('div', '', { dataset: { paneBackdrop: 'right', dropPane: 'right' } });
const titleLeft = makeElement('span', '', { dataset: { paneTitle: 'left' }, text: 'Thông tin CV' });
const titleRight = makeElement('span', '', { dataset: { paneTitle: 'right' }, text: 'Thông tin JD' });
const moveLeft = makeElement('button', '', { dataset: { moveActiveTab: 'left', targetPane: 'right' } });
const moveRight = makeElement('button', '', { dataset: { moveActiveTab: 'right', targetPane: 'left' } });
const tablistLeft = makeElement('div', '', { dataset: { paneTablist: 'left', dropPane: 'left' } });
const tablistRight = makeElement('div', '', { dataset: { paneTablist: 'right', dropPane: 'right' } });
const emptyLeft = makeElement('div', '', { dataset: { paneEmpty: 'left', dropPane: 'left' }, hidden: true });
const emptyRight = makeElement('div', '', { dataset: { paneEmpty: 'right', dropPane: 'right' }, hidden: true });
const splitter = makeElement('div', '', { dataset: { compareSplitter: '' }, attributes: { role: 'separator', 'aria-valuenow': '50' } });

const tCvExt = makeElement('button', 'extracted-profile-tab', {
  className: 'profile-content-tab is-active', text: 'Hồ sơ trích xuất',
  dataset: { tabTarget: 'extracted-profile-panel', contentKind: 'cv' },
  attributes: { role: 'tab', 'aria-selected': 'true' },
  rect: { left: 0, width: 120, top: 0, height: 32 },
});
const tCvPdf = makeElement('button', 'anonymized-cv-tab', {
  className: 'profile-content-tab', text: 'CV đã khử nhận dạng',
  dataset: { tabTarget: 'anonymized-cv-panel', contentKind: 'cv' },
  attributes: { role: 'tab', 'aria-selected': 'false' },
  rect: { left: 128, width: 140, top: 0, height: 32 },
});
const tJdExt = makeElement('button', 'jd-extracted-tab', {
  className: 'profile-content-tab is-active', text: 'Thông tin trích xuất',
  dataset: { tabTarget: 'jd-extracted-panel', contentKind: 'jd' },
  attributes: { role: 'tab', 'aria-selected': 'true' },
  rect: { left: 620, width: 130, top: 0, height: 32 },
});
const tJdOrig = makeElement('button', 'jd-original-tab', {
  className: 'profile-content-tab', text: 'JD gốc',
  dataset: { tabTarget: 'jd-original-panel', contentKind: 'jd' },
  attributes: { role: 'tab', 'aria-selected': 'false' },
  rect: { left: 760, width: 80, top: 0, height: 32 },
});

const pCvExt = makeElement('div', 'extracted-profile-panel', {
  dataset: { pane: 'left', dropPane: 'left' },
  attributes: { role: 'tabpanel', 'aria-labelledby': 'extracted-profile-tab' },
});
const cvEvidenceNode = makeElement('span', 'cv-ev-node');
pCvExt.appendChild(cvEvidenceNode);

const pCvPdf = makeElement('section', 'anonymized-cv-panel', {
  dataset: { pane: 'left', dropPane: 'left' }, hidden: true,
  attributes: { role: 'tabpanel', 'aria-labelledby': 'anonymized-cv-tab' },
});
const pdfIframe = makeElement('iframe', 'pdf-frame');
pCvPdf.appendChild(pdfIframe);

const pJdExt = makeElement('div', 'jd-extracted-panel', {
  dataset: { pane: 'right', dropPane: 'right' },
  attributes: { role: 'tabpanel', 'aria-labelledby': 'jd-extracted-tab' },
});
const pJdOrig = makeElement('section', 'jd-original-panel', {
  dataset: { pane: 'right', dropPane: 'right' }, hidden: true,
  attributes: { role: 'tabpanel', 'aria-labelledby': 'jd-original-tab' },
});
const jdSourcePre = makeElement('pre', 'jd-pre', { className: 'jd-source-content' });
pJdOrig.appendChild(jdSourcePre);

tablistLeft.appendChild(tCvExt);
tablistLeft.appendChild(tCvPdf);
tablistRight.appendChild(tJdExt);
tablistRight.appendChild(tJdOrig);

[backdropLeft, backdropRight, titleLeft, titleRight, moveLeft, moveRight, tablistLeft, tablistRight,
 emptyLeft, emptyRight, splitter, pCvExt, pCvPdf, pJdExt, pJdOrig].forEach(n => grid.appendChild(n));
[liveRegion, resetBtn, grid].forEach(n => root.appendChild(n));

const allNodes = [root, liveRegion, resetBtn, grid, backdropLeft, backdropRight, titleLeft, titleRight,
  moveLeft, moveRight, tablistLeft, tablistRight, emptyLeft, emptyRight, splitter,
  tCvExt, tCvPdf, tJdExt, tJdOrig, pCvExt, cvEvidenceNode, pCvPdf, pdfIframe, pJdExt, pJdOrig, jdSourcePre];
allNodes.forEach(n => { n.ownerDocument = doc; });

// Reset move counters after initial DOM setup.
allNodes.forEach(n => { n._domMoveCount = 0; });

let fetchCalls = 0;
const ctx = {
  window: win,
  CustomEvent: function(name) { this.type = name; },
  fetch: () => { fetchCalls += 1; throw Error('fetch must not be called'); },
};
vm.createContext(ctx);
vm.runInContext(source.slice(start, end), ctx);

const ws = ctx.initializeComparisonWorkspace(root);
function assert(cond, msg) { if (!cond) throw new Error(msg); }

// 1. Default layout check
assert(ws.isDefaultLayout() === true, 'Initial layout must be default');
assert(resetBtn.disabled === true, 'Reset button starts disabled');
assert(titleLeft.textContent === 'Thông tin CV', 'Left default title');
assert(titleRight.textContent === 'Thông tin JD', 'Right default title');
assert(!pCvExt.hidden && pCvPdf.hidden && !pJdExt.hidden && pJdOrig.hidden, 'Default panel visibility');

// 2. Drag "Hồ sơ trích xuất" from left to right -> PDF opens on left, Extracted Profile opens on right
const dt = { setData() {}, effectAllowed: '', dropEffect: '' };
tCvExt.dispatch('dragstart', { dataTransfer: dt });
assert(tCvExt.classList.contains('is-dragging'), 'Dragging class applied');
assert(grid.classList.contains('is-tab-dragging'), 'Grid dragging class applied');
grid.dispatch('dragover', { target: backdropRight, dataTransfer: dt, clientX: 900 });
assert(backdropRight.classList.contains('is-drop-target'), 'Right pane highlighted as drop target');
grid.dispatch('drop', { target: backdropRight, dataTransfer: dt, clientX: 900 });
tCvExt.dispatch('dragend', {});

assert(ws.state.panes.left.join(',') === 'anonymized-cv-tab', 'Left keeps remaining PDF tab');
assert(ws.state.panes.right.join(',') === 'jd-extracted-tab,jd-original-tab,extracted-profile-tab', 'Right receives moved tab');
assert(!pCvPdf.hidden && pCvPdf.dataset.pane === 'left', 'PDF CV visible on left');
assert(!pCvExt.hidden && pCvExt.dataset.pane === 'right', 'Extracted profile visible on right simultaneously');
assert(titleLeft.textContent === 'Thông tin CV', 'Left title matches CV PDF');
assert(titleRight.textContent === 'Thông tin CV', 'Right title updates to CV when viewing CV profile');
assert(resetBtn.disabled === false, 'Reset button enabled after move');

// 3. Move active PDF tab from left to right via Alt+ArrowRight -> PDF stays visible, NEVER detached/reloaded, left becomes empty
pCvPdf._domMoveCount = 0;
pdfIframe._domMoveCount = 0;
tCvPdf.dispatch('keydown', { key: 'ArrowRight', altKey: true });
assert(ws.state.panes.left.length === 0, 'Left pane now empty');
assert(emptyLeft.hidden === false, 'Empty dropzone shown on left');
assert(titleLeft.textContent === 'Khung trống', 'Empty pane title shown');
assert(!pCvPdf.hidden && pCvPdf.dataset.pane === 'right', 'PDF now displayed in right pane');
assert(pCvPdf._domMoveCount === 0 && pdfIframe._domMoveCount === 0, 'PDF panel and iframe were NEVER detached or moved in DOM');
assert(pdfIframe.parentNode === pCvPdf && pCvPdf.parentNode === grid, 'PDF DOM ancestry unchanged');

// 4. Invalid drop onto splitter must not lose any tab
tCvPdf.dispatch('dragstart', { dataTransfer: dt });
grid.dispatch('drop', { target: splitter, dataTransfer: dt, clientX: 608 });
tCvPdf.dispatch('dragend', {});
assert(ws.state.panes.left.length === 0 && ws.state.panes.right.length === 4, 'Invalid drop keeps all 4 tabs intact');

// 5. Drop from right onto empty left pane -> left pane populates again
tJdOrig.dispatch('dragstart', { dataTransfer: dt });
grid.dispatch('drop', { target: emptyLeft, dataTransfer: dt, clientX: 200 });
tJdOrig.dispatch('dragend', {});
assert(ws.state.panes.left.join(',') === 'jd-original-tab', 'Dropped into empty left pane');
assert(emptyLeft.hidden === true, 'Empty state hidden once populated');
assert(titleLeft.textContent === 'Thông tin JD', 'Left title updates to JD for JD gốc');

// 6. Scroll preservation when hiding and re-showing a tab
jdSourcePre.scrollTop = 240;
// Move jd-extracted-tab into left pane so jd-original-panel becomes hidden
tJdExt.dispatch('dragstart', { dataTransfer: dt });
grid.dispatch('drop', { target: tablistLeft, dataTransfer: dt, clientX: 10 });
tJdExt.dispatch('dragend', {});
assert(pJdOrig.hidden === true, 'JD original hidden after another tab activated');
jdSourcePre.scrollTop = 0; // simulate browser resetting scroll on display:none
tJdOrig.dispatch('click', {});
assert(!pJdOrig.hidden && jdSourcePre.scrollTop === 240, 'Scroll position restored when reopening tab');

// 7. Same-pane reorder via Shift+ArrowLeft and keyboard ArrowRight navigation
tJdOrig.dispatch('keydown', { key: 'ArrowLeft', shiftKey: true });
assert(ws.state.panes.left.join(',') === 'jd-original-tab,jd-extracted-tab', 'Shift+ArrowLeft reordered tab');
tJdOrig.dispatch('keydown', { key: 'ArrowRight', shiftKey: false });
assert(ws.state.active.left === 'jd-extracted-tab', 'ArrowRight switched active tab in pane');
assert(tJdExt.tabIndex === 0 && tJdOrig.tabIndex === -1, 'Roving tabindex maintained');

// 8. Evidence reveal activates hidden panel
assert(pCvExt.hidden === true, 'CV extracted panel currently hidden in right pane');
const revealed = ctx.revealComparisonPanelForNode(root, cvEvidenceNode);
assert(revealed === true && !pCvExt.hidden, 'revealComparisonPanelForNode activates hidden tab');

// 9. Splitter resize enforces minimum pane width (300px on 1200px available => >= 25%)
splitter.dispatch('pointerdown', { button: 0, pointerId: 7 });
splitter.dispatch('pointermove', { clientX: 50 }); // extreme left
splitter.dispatch('pointerup', { pointerId: 7 });
assert(ws.state.splitRatio >= 0.25 && ws.state.splitRatio <= 0.26, 'Minimum left width enforced');
assert(grid.style.getPropertyValue('--compare-left-fr') === '25fr', 'CSS grid left track updated');
splitter.dispatch('keydown', { key: 'ArrowRight' });
assert(ws.state.splitRatio > 0.29, 'Keyboard ArrowRight widens left pane');
splitter.dispatch('dblclick', {});
assert(ws.state.splitRatio === null, 'Double-click resets split ratio');

// 10. Reset layout restores exact default positions, order, active tabs, and split ratio
splitter.dispatch('keydown', { key: 'End' });
assert(ws.state.splitRatio !== null, 'Split customized before reset');
resetBtn.dispatch('click', {});
assert(ws.isDefaultLayout() === true, 'Layout restored to default');
assert(ws.state.panes.left.join(',') === 'extracted-profile-tab,anonymized-cv-tab', 'Default left order');
assert(ws.state.panes.right.join(',') === 'jd-extracted-tab,jd-original-tab', 'Default right order');
assert(ws.state.active.left === 'extracted-profile-tab' && ws.state.active.right === 'jd-extracted-tab', 'Default active tabs');
assert(titleLeft.textContent === 'Thông tin CV' && titleRight.textContent === 'Thông tin JD', 'Default titles');
assert(resetBtn.disabled === true, 'Reset button disabled once back to default');
assert(pCvPdf._domMoveCount === 0 && pdfIframe._domMoveCount === 0, 'PDF iframe never detached across entire session');
assert(fetchCalls === 0, 'Zero network requests triggered');
"""
    source = Path(__file__).resolve().parents[1] / "static/comparison.js"
    result = subprocess.run(
        [shutil.which("node"), "-e", script, str(source)],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, f"Node test failed:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"

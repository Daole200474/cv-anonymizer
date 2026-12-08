"use strict";

function getComparisonLocaleText(key, isEn) {
  const dict = typeof I18N_CACHE !== 'undefined' && I18N_CACHE[isEn ? 'en' : 'vi'];
  if (dict && dict[key]) return dict[key];
  const fallback = isEn ? {
    cand_col_cv_info: 'CV Information',
    cand_col_jd_info: 'JD Information',
    compare_pane_empty_title: 'Empty pane',
    compare_splitter_label: 'Resize comparison panes',
    compare_tablist_left: 'Tabs in left pane',
    compare_tablist_right: 'Tabs in right pane',
  } : {
    cand_col_cv_info: 'Thông tin CV',
    cand_col_jd_info: 'Thông tin JD',
    compare_pane_empty_title: 'Khung trống',
    compare_splitter_label: 'Điều chỉnh độ rộng hai khung đối chiếu',
    compare_tablist_left: 'Các tab trong khung bên trái',
    compare_tablist_right: 'Các tab trong khung bên phải',
  };
  return fallback[key] || '';
}

function getComparisonLang(doc) {
  try {
    const win = doc && doc.defaultView ? doc.defaultView : window;
    if (win.localStorage) return win.localStorage.getItem('cv_anonymizer_lang') || 'vi';
  } catch (_) { /* Fallback to document language */ }
  return (doc && doc.documentElement && doc.documentElement.lang) || 'vi';
}

function initializeComparisonWorkspace(root) {
  const grid = root.querySelector('[data-compare-grid]');
  const tablists = {
    left: root.querySelector('[data-pane-tablist="left"]'),
    right: root.querySelector('[data-pane-tablist="right"]'),
  };
  if (!grid || !tablists.left || !tablists.right) return null;

  const PANES = ['left', 'right'];
  const SPLITTER_PX = 16;
  const MIN_PANE_PX = 300;
  const MIN_RATIO_FLOOR = 0.25;
  const SCROLL_SELECTOR = '.jd-source-content, .json-box, [data-preserve-scroll]';

  const backdrops = {
    left: root.querySelector('[data-pane-backdrop="left"]'),
    right: root.querySelector('[data-pane-backdrop="right"]'),
  };
  const titles = {
    left: root.querySelector('[data-pane-title="left"]'),
    right: root.querySelector('[data-pane-title="right"]'),
  };
  const emptyZones = {
    left: root.querySelector('[data-pane-empty="left"]'),
    right: root.querySelector('[data-pane-empty="right"]'),
  };
  const splitter = root.querySelector('[data-compare-splitter]');
  const resetBtn = root.querySelector('[data-compare-reset-layout]');
  const liveRegion = root.querySelector('[data-compare-live-region]');

  const tabMap = new Map();
  const scrollPositions = new WeakMap();
  const defaultPanes = { left: [], right: [] };
  const defaultActive = { left: null, right: null };

  PANES.forEach((paneId) => {
    const tabs = [...tablists[paneId].querySelectorAll('[data-tab-target]')];
    tabs.forEach((tab) => {
      const panelId = tab.dataset.tabTarget;
      const panel = root.querySelector(`#${panelId}`) || (root.ownerDocument && root.ownerDocument.getElementById(panelId));
      if (!panel) return;
      tabMap.set(tab.id, {
        tab,
        panel,
        contentKind: tab.dataset.contentKind || (paneId === 'left' ? 'cv' : 'jd'),
      });
      defaultPanes[paneId].push(tab.id);
      if (tab.classList.contains('is-active') || tab.getAttribute('aria-selected') === 'true') {
        defaultActive[paneId] = tab.id;
      }
    });
    if (!defaultActive[paneId] && defaultPanes[paneId].length) {
      defaultActive[paneId] = defaultPanes[paneId][0];
    }
  });

  const state = {
    panes: {
      left: [...defaultPanes.left],
      right: [...defaultPanes.right],
    },
    active: {
      left: defaultActive.left,
      right: defaultActive.right,
    },
    splitRatio: null,
  };

  let draggedTabId = null;
  let currentDrop = null;
  let activePointerId = null;

  const isEn = () => getComparisonLang(root.ownerDocument) === 'en';

  function announce(message) {
    if (!liveRegion || !message) return;
    liveRegion.textContent = '';
    liveRegion.textContent = message;
  }

  function savePanelScroll(panel) {
    if (!panel) return;
    const saved = [];
    if (panel.scrollTop || panel.scrollLeft) {
      saved.push({ el: panel, top: panel.scrollTop, left: panel.scrollLeft });
    }
    if (typeof panel.querySelectorAll === 'function') {
      panel.querySelectorAll(SCROLL_SELECTOR).forEach((child) => {
        if (child.scrollTop || child.scrollLeft) {
          saved.push({ el: child, top: child.scrollTop, left: child.scrollLeft });
        }
      });
    }
    scrollPositions.set(panel, saved);
  }

  function restorePanelScroll(panel) {
    if (!panel) return;
    const saved = scrollPositions.get(panel);
    if (!saved || !saved.length) return;
    saved.forEach(({ el, top, left }) => {
      el.scrollTop = top;
      el.scrollLeft = left;
    });
  }

  function findTabPane(tabId) {
    for (const paneId of PANES) {
      if (state.panes[paneId].includes(tabId)) return paneId;
    }
    return null;
  }

  function isDefaultLayout() {
    if (state.splitRatio !== null) return false;
    return PANES.every((paneId) => {
      const current = state.panes[paneId];
      const expected = defaultPanes[paneId];
      if (current.length !== expected.length) return false;
      if (state.active[paneId] !== defaultActive[paneId]) return false;
      return current.every((id, index) => id === expected[index]);
    });
  }

  function updatePaneTexts() {
    const english = isEn();
    tablists.left.setAttribute('aria-label', getComparisonLocaleText('compare_tablist_left', english));
    tablists.right.setAttribute('aria-label', getComparisonLocaleText('compare_tablist_right', english));
    if (splitter) {
      splitter.setAttribute('aria-label', getComparisonLocaleText('compare_splitter_label', english));
    }

    PANES.forEach((paneId) => {
      const activeId = state.active[paneId];
      const entry = activeId ? tabMap.get(activeId) : null;
      const titleEl = titles[paneId];
      if (titleEl) {
        const key = !entry
          ? 'compare_pane_empty_title'
          : (entry.contentKind === 'cv' ? 'cand_col_cv_info' : 'cand_col_jd_info');
        titleEl.setAttribute('data-i18n', key);
        titleEl.textContent = getComparisonLocaleText(key, english);
      }
    });
  }

  function sync() {
    PANES.forEach((paneId) => {
      const tabIds = state.panes[paneId];
      if (tabIds.length === 0) {
        state.active[paneId] = null;
      } else if (!tabIds.includes(state.active[paneId])) {
        state.active[paneId] = tabIds[0];
      }

      const tablist = tablists[paneId];
      tabIds.forEach((tabId, index) => {
        const entry = tabMap.get(tabId);
        if (!entry) return;
        const { tab, panel } = entry;
        const currentAtIndex = tablist.children ? tablist.children[index] : null;
        if (currentAtIndex !== tab) {
          tablist.insertBefore(tab, currentAtIndex || null);
        }
        const selected = state.active[paneId] === tabId;
        tab.classList.toggle('is-active', selected);
        tab.setAttribute('aria-selected', String(selected));
        tab.tabIndex = selected ? 0 : -1;
        tab.dataset.tabGroup = paneId === 'left' ? 'compare-pane-left' : 'compare-pane-right';

        // Update CSS grid placement on the panel without ever detaching/moving the DOM node.
        panel.dataset.pane = paneId;
        panel.dataset.dropPane = paneId;
        const wasHidden = Boolean(panel.hidden);
        if (selected && wasHidden) {
          panel.hidden = false;
          if (panel.style && typeof panel.style.removeProperty === 'function') {
            panel.style.removeProperty('display');
          }
          restorePanelScroll(panel);
        } else if (!selected && !wasHidden) {
          savePanelScroll(panel);
          panel.hidden = true;
          if (panel.style) panel.style.display = 'none';
        }
      });

      if (emptyZones[paneId]) {
        emptyZones[paneId].hidden = tabIds.length > 0;
      }
    });

    updatePaneTexts();
    if (resetBtn) {
      resetBtn.disabled = isDefaultLayout();
    }
    if (typeof root.dispatchEvent === 'function' && typeof CustomEvent === 'function') {
      root.dispatchEvent(new CustomEvent('comparisonlayoutchange'));
    }
  }

  function activateTab(tabId, options) {
    const opts = options || {};
    const paneId = findTabPane(tabId);
    if (!paneId) return false;
    state.active[paneId] = tabId;
    sync();
    if (opts.focusTab) {
      const entry = tabMap.get(tabId);
      if (entry && entry.tab && typeof entry.tab.focus === 'function') {
        entry.tab.focus();
      }
    }
    return true;
  }

  function moveTab(tabId, targetPane, targetIndex, options) {
    const opts = options || {};
    if (!tabMap.has(tabId) || !PANES.includes(targetPane)) return false;
    const sourcePane = findTabPane(tabId);
    if (!sourcePane) return false;

    const sourceList = state.panes[sourcePane];
    const sourceIndex = sourceList.indexOf(tabId);
    const wasActiveInSource = state.active[sourcePane] === tabId;

    const targetList = state.panes[targetPane];
    let insertIndex = typeof targetIndex === 'number' && Number.isFinite(targetIndex)
      ? Math.max(0, Math.min(targetIndex, targetList.length))
      : targetList.length;

    if (sourcePane === targetPane) {
      if (sourceIndex < insertIndex) insertIndex -= 1;
      sourceList.splice(sourceIndex, 1);
      sourceList.splice(Math.max(0, Math.min(insertIndex, sourceList.length)), 0, tabId);
      state.active[targetPane] = tabId;
    } else {
      sourceList.splice(sourceIndex, 1);
      targetList.splice(insertIndex, 0, tabId);
      state.active[targetPane] = tabId;
      if (wasActiveInSource) {
        if (sourceList.length > 0) {
          state.active[sourcePane] = sourceList[Math.min(sourceIndex, sourceList.length - 1)];
        } else {
          state.active[sourcePane] = null;
        }
      }
    }

    sync();

    const entry = tabMap.get(tabId);
    if (opts.focusTab && entry && entry.tab && typeof entry.tab.focus === 'function') {
      entry.tab.focus();
    }
    if (entry && !opts.silent) {
      const label = (entry.tab.textContent || '').replace(/\s+/g, ' ').trim();
      const english = isEn();
      if (sourcePane !== targetPane) {
        announce(english
          ? `Moved "${label}" to the ${targetPane} pane.`
          : `Đã chuyển "${label}" sang khung bên ${targetPane === 'left' ? 'trái' : 'phải'}.`);
      } else {
        announce(english
          ? `Reordered "${label}".`
          : `Đã cập nhật thứ tự tab "${label}".`);
      }
    }
    return true;
  }

  function getSplitBounds() {
    const width = typeof grid.getBoundingClientRect === 'function' ? grid.getBoundingClientRect().width : 0;
    if (!width || width <= SPLITTER_PX) {
      return { min: MIN_RATIO_FLOOR, max: 1 - MIN_RATIO_FLOOR };
    }
    const available = width - SPLITTER_PX;
    const minPx = Math.min(MIN_PANE_PX, available * 0.35);
    const min = Math.max(MIN_RATIO_FLOOR, Math.min(0.45, minPx / available));
    return { min, max: 1 - min };
  }

  function applySplitRatio(ratio) {
    if (ratio === null || ratio === undefined || !Number.isFinite(ratio)) {
      state.splitRatio = null;
      if (grid.style && typeof grid.style.removeProperty === 'function') {
        grid.style.removeProperty('--compare-left-fr');
        grid.style.removeProperty('--compare-right-fr');
      }
      if (splitter) {
        splitter.setAttribute('aria-valuenow', '50');
      }
    } else {
      const bounds = getSplitBounds();
      const clamped = Math.max(bounds.min, Math.min(bounds.max, ratio));
      state.splitRatio = clamped;
      const leftPct = Math.round(clamped * 1000) / 10;
      const rightPct = Math.round((100 - leftPct) * 10) / 10;
      if (grid.style && typeof grid.style.setProperty === 'function') {
        grid.style.setProperty('--compare-left-fr', `${leftPct}fr`);
        grid.style.setProperty('--compare-right-fr', `${rightPct}fr`);
      }
      if (splitter) {
        splitter.setAttribute('aria-valuenow', String(Math.round(leftPct)));
        splitter.setAttribute('aria-valuemin', String(Math.round(bounds.min * 100)));
        splitter.setAttribute('aria-valuemax', String(Math.round(bounds.max * 100)));
      }
    }
    if (resetBtn) {
      resetBtn.disabled = isDefaultLayout();
    }
  }

  function resetLayout(options) {
    const opts = options || {};
    state.panes.left = [...defaultPanes.left];
    state.panes.right = [...defaultPanes.right];
    state.active.left = defaultActive.left;
    state.active.right = defaultActive.right;
    applySplitRatio(null);
    sync();
    if (!opts.silent) {
      announce(isEn() ? 'Default layout restored.' : 'Đã khôi phục bố cục mặc định.');
    }
    return true;
  }

  function clearDropIndicators() {
    currentDrop = null;
    PANES.forEach((paneId) => {
      if (backdrops[paneId]) backdrops[paneId].classList.remove('is-drop-target');
      if (tablists[paneId]) tablists[paneId].classList.remove('is-drop-target');
      if (emptyZones[paneId]) emptyZones[paneId].classList.remove('is-drop-target');
    });
    tabMap.forEach(({ tab }) => {
      tab.classList.remove('is-drop-before', 'is-drop-after');
    });
  }

  function clearDragState() {
    if (draggedTabId && tabMap.has(draggedTabId)) {
      tabMap.get(draggedTabId).tab.classList.remove('is-dragging');
    }
    draggedTabId = null;
    grid.classList.remove('is-tab-dragging');
    clearDropIndicators();
  }

  function resolveDropPosition(event, dropZone) {
    const targetPane = dropZone.dataset.dropPane;
    if (!PANES.includes(targetPane)) return null;

    const targetTab = event.target && typeof event.target.closest === 'function'
      ? event.target.closest('[data-tab-target]')
      : null;
    const paneTabIds = state.panes[targetPane];

    if (targetTab && paneTabIds.includes(targetTab.id)) {
      const rect = typeof targetTab.getBoundingClientRect === 'function' ? targetTab.getBoundingClientRect() : { left: 0, width: 0 };
      const after = typeof event.clientX === 'number' && event.clientX > rect.left + rect.width / 2;
      const baseIndex = paneTabIds.indexOf(targetTab.id);
      return {
        pane: targetPane,
        index: after ? baseIndex + 1 : baseIndex,
        refTabId: targetTab.id,
        position: after ? 'after' : 'before',
      };
    }

    const inTablist = event.target && typeof event.target.closest === 'function'
      ? event.target.closest('[data-pane-tablist]')
      : null;
    if (inTablist && inTablist === tablists[targetPane] && paneTabIds.length > 0 && typeof event.clientX === 'number') {
      for (let i = 0; i < paneTabIds.length; i += 1) {
        const candidate = tabMap.get(paneTabIds[i]).tab;
        const rect = typeof candidate.getBoundingClientRect === 'function' ? candidate.getBoundingClientRect() : null;
        if (rect && event.clientX < rect.left + rect.width / 2) {
          return { pane: targetPane, index: i, refTabId: paneTabIds[i], position: 'before' };
        }
      }
      const lastId = paneTabIds[paneTabIds.length - 1];
      return { pane: targetPane, index: paneTabIds.length, refTabId: lastId, position: 'after' };
    }

    return {
      pane: targetPane,
      index: paneTabIds.length,
      refTabId: null,
      position: null,
    };
  }

  tabMap.forEach(({ tab }, tabId) => {
    tab.addEventListener('click', () => {
      activateTab(tabId);
    });

    tab.addEventListener('keydown', (event) => {
      const paneId = findTabPane(tabId);
      if (!paneId) return;
      const paneTabs = state.panes[paneId];
      const currentIndex = paneTabs.indexOf(tabId);
      if (currentIndex < 0) return;

      if (event.altKey && (event.key === 'ArrowLeft' || event.key === 'ArrowRight')) {
        const targetPane = event.key === 'ArrowRight' ? 'right' : 'left';
        if (targetPane !== paneId) {
          event.preventDefault();
          moveTab(tabId, targetPane, state.panes[targetPane].length, { focusTab: true });
        }
        return;
      }

      if (event.shiftKey && (event.key === 'ArrowLeft' || event.key === 'ArrowRight')) {
        event.preventDefault();
        const delta = event.key === 'ArrowRight' ? 1 : -1;
        const targetIndex = currentIndex + delta;
        if (targetIndex >= 0 && targetIndex < paneTabs.length) {
          const insertAt = delta > 0 ? currentIndex + 2 : currentIndex - 1;
          moveTab(tabId, paneId, insertAt, { focusTab: true });
        }
        return;
      }

      if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
      event.preventDefault();
      if (paneTabs.length <= 1) return;
      const nextIndex = event.key === 'Home'
        ? 0
        : event.key === 'End'
          ? paneTabs.length - 1
          : (currentIndex + (event.key === 'ArrowRight' ? 1 : -1) + paneTabs.length) % paneTabs.length;
      activateTab(paneTabs[nextIndex], { focusTab: true });
    });

    tab.addEventListener('dragstart', (event) => {
      draggedTabId = tabId;
      tab.classList.add('is-dragging');
      grid.classList.add('is-tab-dragging');
      if (event.dataTransfer) {
        event.dataTransfer.effectAllowed = 'move';
        event.dataTransfer.setData('text/plain', tabId);
      }
    });

    tab.addEventListener('dragend', () => {
      clearDragState();
    });
  });

  grid.addEventListener('dragover', (event) => {
    if (!draggedTabId || !tabMap.has(draggedTabId)) return;
    const dropZone = event.target && typeof event.target.closest === 'function'
      ? event.target.closest('[data-drop-pane]')
      : null;
    if (!dropZone) {
      clearDropIndicators();
      return;
    }
    event.preventDefault();
    if (event.dataTransfer) event.dataTransfer.dropEffect = 'move';
    const nextDrop = resolveDropPosition(event, dropZone);
    clearDropIndicators();
    if (!nextDrop) return;
    currentDrop = nextDrop;
    if (backdrops[nextDrop.pane]) backdrops[nextDrop.pane].classList.add('is-drop-target');
    if (tablists[nextDrop.pane]) tablists[nextDrop.pane].classList.add('is-drop-target');
    if (emptyZones[nextDrop.pane] && !emptyZones[nextDrop.pane].hidden) {
      emptyZones[nextDrop.pane].classList.add('is-drop-target');
    }
    if (nextDrop.refTabId && nextDrop.refTabId !== draggedTabId && tabMap.has(nextDrop.refTabId)) {
      const refTab = tabMap.get(nextDrop.refTabId).tab;
      refTab.classList.add(nextDrop.position === 'after' ? 'is-drop-after' : 'is-drop-before');
    }
  });

  grid.addEventListener('dragleave', (event) => {
    if (!draggedTabId) return;
    if (!event.relatedTarget || (typeof grid.contains === 'function' && !grid.contains(event.relatedTarget))) {
      clearDropIndicators();
    }
  });

  grid.addEventListener('drop', (event) => {
    if (!draggedTabId || !tabMap.has(draggedTabId)) return;
    const dropZone = event.target && typeof event.target.closest === 'function'
      ? event.target.closest('[data-drop-pane]')
      : null;
    if (!dropZone) {
      clearDragState();
      return;
    }
    event.preventDefault();
    const resolved = resolveDropPosition(event, dropZone) || currentDrop;
    const movingId = draggedTabId;
    clearDragState();
    if (resolved) {
      moveTab(movingId, resolved.pane, resolved.index, { focusTab: true });
    }
  });

  if (resetBtn) {
    resetBtn.addEventListener('click', () => {
      resetLayout();
    });
  }

  if (splitter) {
    const stopResize = (event) => {
      if (activePointerId === null) return;
      if (event && event.pointerId !== undefined && event.pointerId !== activePointerId) return;
      if (typeof splitter.releasePointerCapture === 'function' && activePointerId !== null) {
        try { splitter.releasePointerCapture(activePointerId); } catch (_) { /* ignore */ }
      }
      activePointerId = null;
      grid.classList.remove('is-resizing');
    };

    splitter.addEventListener('pointerdown', (event) => {
      if (event.button !== undefined && event.button !== 0) return;
      event.preventDefault();
      activePointerId = event.pointerId !== undefined ? event.pointerId : 1;
      if (typeof splitter.setPointerCapture === 'function' && event.pointerId !== undefined) {
        try { splitter.setPointerCapture(event.pointerId); } catch (_) { /* ignore */ }
      }
      grid.classList.add('is-resizing');
    });

    splitter.addEventListener('pointermove', (event) => {
      if (activePointerId === null) return;
      const rect = typeof grid.getBoundingClientRect === 'function' ? grid.getBoundingClientRect() : null;
      if (!rect || rect.width <= SPLITTER_PX) return;
      const ratio = (event.clientX - rect.left - SPLITTER_PX / 2) / (rect.width - SPLITTER_PX);
      applySplitRatio(ratio);
    });

    splitter.addEventListener('pointerup', stopResize);
    splitter.addEventListener('pointercancel', stopResize);

    splitter.addEventListener('dblclick', () => {
      applySplitRatio(null);
    });

    splitter.addEventListener('keydown', (event) => {
      const bounds = getSplitBounds();
      const current = state.splitRatio === null ? 0.5 : state.splitRatio;
      if (event.key === 'ArrowLeft') {
        event.preventDefault();
        applySplitRatio(current - 0.05);
      } else if (event.key === 'ArrowRight') {
        event.preventDefault();
        applySplitRatio(current + 0.05);
      } else if (event.key === 'Home') {
        event.preventDefault();
        applySplitRatio(bounds.min);
      } else if (event.key === 'End') {
        event.preventDefault();
        applySplitRatio(bounds.max);
      } else if (event.key === 'Enter') {
        event.preventDefault();
        applySplitRatio(null);
      }
    });
  }

  const win = root.ownerDocument && root.ownerDocument.defaultView;
  if (win && typeof win.addEventListener === 'function') {
    win.addEventListener('resize', () => {
      if (state.splitRatio !== null) applySplitRatio(state.splitRatio);
    });
    win.addEventListener('languagechange', updatePaneTexts);
  }

  sync();

  const api = {
    state,
    activateTab,
    moveTab,
    resetLayout,
    applySplitRatio,
    isDefaultLayout,
    revealPanelForNode(node) {
      if (!node || typeof node.closest !== 'function') return false;
      const panel = node.closest('[role="tabpanel"]');
      if (!panel || !panel.hidden) return false;
      const tabId = panel.getAttribute('aria-labelledby');
      return tabId ? activateTab(tabId) : false;
    },
  };
  root._comparisonWorkspace = api;
  return api;
}

function revealComparisonPanelForNode(root, node) {
  if (root && root._comparisonWorkspace) {
    return root._comparisonWorkspace.revealPanelForNode(node);
  }
  return false;
}

document.querySelectorAll('[data-comparison-workspace]').forEach(initializeComparisonWorkspace);

    function highlightMatchedJdChips() {
      const panel = document.getElementById('jd-extracted-panel');
      if (!panel || !panel.dataset.matchedJdValues) return;

      let matchedValues = [];
      let unmatchedValues = [];
      let matchedReqIds = new Set();
      let unmatchedReqIds = new Set();
      let notEvidencedReqIds = new Set();
      let unmatchedReqReasons = {};
      let notEvidencedReqReasons = {};
      try {
        matchedValues = JSON.parse(panel.dataset.matchedJdValues);
        unmatchedValues = JSON.parse(panel.dataset.unmatchedJdValues || '[]');
        matchedReqIds = new Set(JSON.parse(panel.dataset.matchedReqIds || '[]'));
        unmatchedReqIds = new Set(JSON.parse(panel.dataset.unmatchedReqIds || '[]'));
        notEvidencedReqIds = new Set(JSON.parse(panel.dataset.notEvidencedReqIds || '[]'));
        const parsedReasons = JSON.parse(panel.dataset.unmatchedReqReasons || '{}');
        if (parsedReasons && typeof parsedReasons === 'object' && !Array.isArray(parsedReasons)) {
          unmatchedReqReasons = parsedReasons;
        }
        const parsedNotEvidenced = JSON.parse(panel.dataset.notEvidencedReqReasons || '{}');
        if (parsedNotEvidenced && typeof parsedNotEvidenced === 'object' && !Array.isArray(parsedNotEvidenced)) {
          notEvidencedReqReasons = parsedNotEvidenced;
        }
      } catch (_) {
        return;
      }

      const normalize = (value) => String(value || '').trim().toLocaleLowerCase('vi');
      const matched = matchedValues.map(normalize).filter(Boolean);
      const unmatched = unmatchedValues.map(normalize).filter(Boolean);
      const hasScoredRequirements = matched.length > 0 || unmatched.length > 0 || matchedReqIds.size > 0 || unmatchedReqIds.size > 0;
      const defaultUnmatchedReason = 'Bằng chứng trong CV chưa đạt ngưỡng yêu cầu của tiêu chí này.';

      const setUnmatchedReason = (node, reason) => {
        const text = String(reason || '').trim() || defaultUnmatchedReason;
        node.title = text;
        if (node.dataset) node.dataset.unmatchedReason = text;
        if (typeof node.setAttribute === 'function') {
          node.setAttribute('aria-description', text);
        }
        node.tabIndex = 0;
      };
      const setNotEvidencedReason = (node, reason, label) => {
        const cleanLabel = String(label || '').trim();
        const text = String(reason || '').trim()
          || (cleanLabel ? `Không thấy bằng chứng trong CV cho: ${cleanLabel}` : 'Chưa thấy bằng chứng rõ ràng trong CV cho tiêu chí này.');
        node.title = text;
        if (node.dataset) node.dataset.notEvidencedReason = text;
        if (typeof node.setAttribute === 'function') {
          node.setAttribute('aria-description', text);
        }
        node.tabIndex = 0;
      };
      const clearReason = (node) => {
        if (node.dataset) {
          delete node.dataset.unmatchedReason;
          delete node.dataset.notEvidencedReason;
        }
        if (typeof node.removeAttribute === 'function') {
          node.removeAttribute('aria-description');
        }
      };

      if (hasScoredRequirements) {
        panel.querySelectorAll('.jd-requirement-tags > span, .experience-summary-values > [data-req-id]').forEach((chip) => {
          chip.classList.remove('is-jd-matched', 'is-jd-unmatched', 'is-jd-not-evidenced');
          clearReason(chip);
          const reqId = chip.dataset.reqId || '';
          const chipValue = normalize(chip.textContent);
          if (reqId && matchedReqIds.has(reqId)) {
            chip.classList.add('is-jd-matched');
            chip.title = 'Có bằng chứng phù hợp trong CV';
            return;
          }
          if (reqId && notEvidencedReqIds.has(reqId)) {
            setNotEvidencedReason(chip, notEvidencedReqReasons[reqId], chip.textContent);
            return;
          }
          if (reqId && unmatchedReqIds.has(reqId)) {
            chip.classList.add('is-jd-unmatched');
            setUnmatchedReason(chip, unmatchedReqReasons[reqId] || unmatchedReqReasons[chipValue]);
            return;
          }
          // Known score IDs must never be substituted with a label from another requirement.
          if (reqId && (matchedReqIds.size > 0 || unmatchedReqIds.size > 0)) return;
          const isMatched = matched.includes(chipValue);
          const isUnmatched = unmatched.includes(chipValue);
          if (isMatched && !isUnmatched) {
            chip.classList.add('is-jd-matched');
          } else if (isUnmatched && !isMatched) {
            chip.classList.add('is-jd-unmatched');
            setUnmatchedReason(chip, unmatchedReqReasons[chipValue]);
          }
        });
      }

      if (typeof panel.querySelector === 'function') {
        const unmatchedRole = panel.querySelector('[data-comparison-role="jd"].is-jd-unmatched');
        if (unmatchedRole) {
          setUnmatchedReason(unmatchedRole, 'Vị trí mục tiêu trên CV chưa khớp trực tiếp với vị trí tuyển dụng của JD.');
        }
      }
    }

highlightMatchedJdChips();

function initializeComparisonHover(root) {
  let links;
  try { links = JSON.parse(root.dataset.comparisonLinks || '[]'); }
  catch (_) { return; }
  if (!Array.isArray(links)) return;

  const cvNodes = [...root.querySelectorAll('#extracted-profile-panel [data-evidence-path]')];
  const jdNodes = [...root.querySelectorAll('#jd-extracted-panel [data-req-id]')];
  const groupsByNode = new Map();
  const register = (cv, jd) => {
    if (!cv.length || !jd.length) return;
    const group = new Set([...cv, ...jd]);
    group.forEach(node => {
      if (!groupsByNode.has(node)) groupsByNode.set(node, new Set());
      groupsByNode.get(node).add(group);
    });
  };
  links.forEach(link => {
    if (!link || !Array.isArray(link.paths)) return;
    const cv = new Set();
    link.paths.forEach(proofPath => {
      if (typeof proofPath !== 'string') return;
      // Choose the most specific rendered ancestor, not an entire work record
      // when the saved proof points to one responsibility or degree field.
      const candidates = cvNodes.filter(node => {
        const path = node.dataset.evidencePath;
        return path && (proofPath === path || proofPath.startsWith(path + '.') || proofPath.startsWith(path + '['));
      });
      const depth = Math.max(0, ...candidates.map(node => node.dataset.evidencePath.length));
      candidates.filter(node => node.dataset.evidencePath.length === depth).forEach(node => cv.add(node));
    });
    if (link.criterion === 'experience') {
      const summary = root.querySelector('[data-experience-summary].is-jd-matched');
      if (summary) cv.add(summary);
    }
    register([...cv], jdNodes.filter(node => node.dataset.reqId === link.id));
  });
  // Role cards already use a separate deterministic presentation decision.
  register([...root.querySelectorAll('[data-comparison-role="cv"].is-jd-matched')],
           [...root.querySelectorAll('[data-comparison-role="jd"].is-jd-matched')]);

  let hovered = null;
  let focused = null;
  let emphasized = new Set();
  let closeTimer;
  const preview = root.ownerDocument ? createComparisonPreview(root, node => {
    hovered = null;
    focused = node;
    if (typeof revealComparisonPanelForNode === 'function') revealComparisonPanelForNode(root, node);
    node.focus({preventScroll:true});
    scrollComparisonTarget(node, preview.host);
    render();
  }, () => { hovered = null; focused = null; render(); }) : null;
  const findLinked = target => {
    for (let node = target; node && node !== root; node = node.parentElement) {
      if (groupsByNode.has(node)) return node;
    }
    return null;
  };
  const render = () => {
    const active = hovered || focused;
    const next = new Set();
    (groupsByNode.get(active) || []).forEach(group => group.forEach(node => next.add(node)));
    emphasized.forEach(node => { if (!next.has(node)) node.classList.remove('is-match-emphasized'); });
    next.forEach(node => node.classList.add('is-match-emphasized'));
    emphasized = next;
    if (preview) preview.update(active, next);
  };
  groupsByNode.forEach((_, node) => {
    node.classList.add('is-match-linked');
    node.tabIndex = 0;
  });
  const clearSoon = () => {
    clearTimeout(closeTimer);
    if (preview && !preview.element.hidden && !hovered && !focused) closeTimer = setTimeout(render, 250);
    else render();
  };
  root.addEventListener('pointerover', event => { clearTimeout(closeTimer); hovered = findLinked(event.target); render(); });
  root.addEventListener('pointerout', event => {
    if (preview && preview.element.contains(event.relatedTarget)) return;
    hovered = findLinked(event.relatedTarget); clearSoon();
  });
  root.addEventListener('focusin', event => { focused = findLinked(event.target); render(); });
  root.addEventListener('focusout', event => {
    if (preview && preview.element.contains(event.relatedTarget)) return;
    focused = findLinked(event.relatedTarget); clearSoon();
  });
  root.addEventListener('keydown', event => {
    if (event.key === 'Escape') { hovered = null; focused = null; render(); }
  });
  if (preview) {
    preview.element.addEventListener('pointerenter', () => { clearTimeout(closeTimer); hovered = preview.source; });
    preview.element.addEventListener('pointerleave', event => {
      hovered = findLinked(event.relatedTarget);
      if (!preview.element.contains(preview.host.document.activeElement)) clearSoon();
    });
    preview.element.addEventListener('focusout', event => {
      if (!preview.element.contains(event.relatedTarget)) { focused = findLinked(event.relatedTarget); clearSoon(); }
    });
    preview.element.addEventListener('keydown', event => {
      if (event.key === 'Escape') { hovered = null; focused = null; render(); }
    });
    root.addEventListener('comparisonlayoutchange', render);
    // The candidate comparison is a tall same-origin iframe: the parent viewport
    // and sticky navigation determine what the user can actually see.
    preview.host.addEventListener('scroll', render, {passive:true, capture:true});
    preview.host.addEventListener('resize', render);
    if (preview.host !== root.ownerDocument.defaultView) root.ownerDocument.defaultView.addEventListener('scroll', render, {passive:true, capture:true});
    preview.host.addEventListener('languagechange', render);
    root.ownerDocument.defaultView.addEventListener('pagehide', () => {
      clearTimeout(closeTimer);
      preview.element.remove();
      root.removeEventListener('comparisonlayoutchange', render);
      preview.host.removeEventListener('scroll', render, true);
      preview.host.removeEventListener('resize', render);
      preview.host.removeEventListener('languagechange', render);
      root.ownerDocument.defaultView.removeEventListener('scroll', render, true);
    }, {once:true});
  }
}

function comparisonScreenRect(node, host) {
  const rect = node.getBoundingClientRect();
  const view = node.ownerDocument.defaultView;
  const frame = view !== host ? view.frameElement?.getBoundingClientRect() : null;
  return {top:rect.top + (frame?.top || 0), bottom:rect.bottom + (frame?.top || 0),
          left:rect.left + (frame?.left || 0), right:rect.right + (frame?.left || 0)};
}

function scrollComparisonTarget(node, host) {
  const rect = comparisonScreenRect(node, host);
  const nav = host.document.querySelector('.nav')?.getBoundingClientRect();
  const top = nav && nav.top <= 0 ? nav.bottom + 16 : 16;
  const targetTop = Math.max(top, (host.innerHeight - (rect.bottom - rect.top)) / 2);
  host.scrollBy({top:rect.top - targetTop,
    behavior:host.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth'});
}

function createComparisonPreview(root, navigate, close) {
  const view = root.ownerDocument.defaultView;
  let host = view;
  try { if (view.parent !== view && view.parent.location.origin === view.location.origin) host = view.parent; }
  catch (_) { /* A standalone document still supports the same preview. */ }
  const doc = host.document;
  const panel = doc.createElement('aside');
  panel.className = 'comparison-link-preview';
  panel.hidden = true;
  panel.setAttribute('aria-label', 'CV / JD');
  doc.body.appendChild(panel);
  const cvPanel = root.querySelector('#extracted-profile-panel');
  let lastSource = null;
  let lastHidden = [];
  let lastLanguage = '';
  const api = {element:panel, host, source:null, update(active, nodes) {
    api.source = active;
    if (!active) { panel.hidden = true; lastSource = null; return; }
    const nav = doc.querySelector('.nav');
    const navRect = nav?.getBoundingClientRect();
    const top = navRect && navRect.top <= 0 ? Math.max(12, navRect.bottom + 8) : 12;
    const outside = [...nodes].filter(node => {
      if (node === active) return false;
      const rect = comparisonScreenRect(node, host);
      return rect.top < top || rect.bottom > host.innerHeight - 12 || rect.left < 0 || rect.right > host.innerWidth;
    });
    if (!outside.length) { panel.hidden = true; lastSource = null; return; }
    const lang = host.localStorage.getItem('cv_anonymizer_lang') || 'vi';
    const isEn = lang === 'en';
    if (lastSource !== active || lastLanguage !== lang || outside.length !== lastHidden.length || outside.some((node, i) => node !== lastHidden[i])) {
      lastSource = active; lastHidden = outside; lastLanguage = lang;
      panel.replaceChildren();
      const header = doc.createElement('div');
      header.className = 'comparison-preview-header';
      const title = doc.createElement('strong');
      title.textContent = isEn ? 'Linked information' : 'Thông tin đang liên kết';
      const dismiss = doc.createElement('button');
      dismiss.type = 'button'; dismiss.textContent = isEn ? 'Close' : 'Đóng';
      dismiss.addEventListener('click', close);
      header.append(title, dismiss); panel.appendChild(header);
      const hint = doc.createElement('p');
      hint.className = 'comparison-preview-hint';
      hint.textContent = isEn ? 'Some linked items are outside the visible area.' : 'Có thông tin liên kết nằm ngoài vùng nhìn.';
      panel.appendChild(hint);
      const columns = doc.createElement('div'); columns.className = 'comparison-preview-columns';
      const all = [...nodes];
      for (const [label, items] of [['CV', all.filter(node => cvPanel?.contains(node))], ['JD', all.filter(node => !cvPanel?.contains(node))]]) {
        const column = doc.createElement('section');
        const heading = doc.createElement('strong'); heading.textContent = label; column.appendChild(heading);
        const list = doc.createElement('div'); list.className = 'comparison-preview-list';
        items.forEach(node => {
          const item = doc.createElement('div'); item.className = 'comparison-preview-item';
          const text = doc.createElement('p'); text.textContent = node.textContent.replace(/\s+/g, ' ').trim(); item.appendChild(text);
          if (outside.includes(node)) {
            const button = doc.createElement('button'); button.type = 'button';
            button.textContent = isEn ? 'Show location' : 'Xem vị trí';
            button.addEventListener('click', () => navigate(node)); item.appendChild(button);
          }
          list.appendChild(item);
        });
        column.appendChild(list); columns.appendChild(column);
      }
      panel.appendChild(columns);
    }
    const rect = comparisonScreenRect(active, host);
    panel.style.top = rect.bottom > host.innerHeight * 0.65 ? `${top}px` : 'auto';
    panel.style.bottom = rect.bottom > host.innerHeight * 0.65 ? 'auto' : '16px';
    panel.style.left = rect.left > host.innerWidth / 2 ? '16px' : 'auto';
    panel.style.right = rect.left > host.innerWidth / 2 ? 'auto' : '16px';
    panel.hidden = false;
  }};
  return api;
}

document.querySelectorAll('[data-comparison-links]').forEach(initializeComparisonHover);

function initializeUnmatchedReasonTooltip(root) {
  const jdPanel = root.querySelector('#jd-extracted-panel');
  const doc = root.ownerDocument;
  if (!jdPanel || !doc || !doc.body) return;

  const tooltip = doc.createElement('div');
  tooltip.className = 'jd-unmatched-tooltip';
  tooltip.setAttribute('role', 'tooltip');
  tooltip.hidden = true;
  const heading = doc.createElement('strong');
  heading.className = 'jd-unmatched-tooltip-title';
  const body = doc.createElement('p');
  body.className = 'jd-unmatched-tooltip-body';
  tooltip.append(heading, body);
  doc.body.appendChild(tooltip);

  let activeTarget = null;

  const findReasonTarget = (target) => {
    for (let node = target; node && node !== jdPanel; node = node.parentElement) {
      if (node.classList && node.classList.contains('is-jd-unmatched') && node.dataset && node.dataset.unmatchedReason) {
        return { node, kind: 'unmatched', reason: node.dataset.unmatchedReason };
      }
      if (node.dataset && node.dataset.notEvidencedReason) {
        return { node, kind: 'not_evidenced', reason: node.dataset.notEvidencedReason };
      }
    }
    return null;
  };

  const hide = () => {
    activeTarget = null;
    tooltip.hidden = true;
  };

  const positionAndShow = (hit) => {
    if (!hit || !hit.node || !hit.reason) {
      hide();
      return;
    }
    const { node: target, kind } = hit;
    activeTarget = target;
    const isEn = getComparisonLang(doc) === 'en';
    const isNeutral = kind === 'not_evidenced';
    tooltip.classList.toggle('is-neutral', isNeutral);
    heading.textContent = isNeutral
      ? (getComparisonLocaleText('cand_not_evidenced_reason_heading', isEn) || (isEn ? 'Not evidenced' : 'Chưa có bằng chứng'))
      : (getComparisonLocaleText('cand_unmatched_reason_heading', isEn) || (isEn ? 'Reason below threshold' : 'Lý do chưa đạt ngưỡng'));
    let reasonText = hit.reason;
    if (!isNeutral && isEn && target.dataset.comparisonRole === 'jd') {
      reasonText = getComparisonLocaleText('cand_unmatched_role_reason', true)
        || 'Target role in the CV does not directly match the JD role.';
    }
    body.textContent = reasonText;

    tooltip.hidden = false;
    tooltip.style.visibility = 'hidden';
    tooltip.style.top = '0px';
    tooltip.style.left = '0px';

    const rect = target.getBoundingClientRect();
    const tipRect = tooltip.getBoundingClientRect();
    const win = doc.defaultView || window;
    const vw = win.innerWidth || 1024;
    const vh = win.innerHeight || 768;
    const margin = 10;

    let left = rect.left;
    if (left + tipRect.width > vw - margin) {
      left = Math.max(margin, vw - tipRect.width - margin);
    }
    left = Math.max(margin, left);

    let top = rect.bottom + 8;
    if (top + tipRect.height > vh - margin && rect.top - tipRect.height - 8 >= margin) {
      top = rect.top - tipRect.height - 8;
    }

    tooltip.style.left = `${Math.round(left)}px`;
    tooltip.style.top = `${Math.round(top)}px`;
    tooltip.style.visibility = 'visible';
  };

  jdPanel.addEventListener('pointerover', (event) => {
    const hit = findReasonTarget(event.target);
    if (hit) positionAndShow(hit);
  });
  jdPanel.addEventListener('pointerout', (event) => {
    if (!activeTarget) return;
    const next = findReasonTarget(event.relatedTarget);
    if (!next) hide();
    else if (next.node !== activeTarget) positionAndShow(next);
  });
  jdPanel.addEventListener('focusin', (event) => {
    const hit = findReasonTarget(event.target);
    if (hit) positionAndShow(hit);
  });
  jdPanel.addEventListener('focusout', (event) => {
    if (!activeTarget) return;
    const next = findReasonTarget(event.relatedTarget);
    if (!next) hide();
  });
  jdPanel.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') hide();
  });

  const win = doc.defaultView || window;
  win.addEventListener('scroll', hide, { passive: true, capture: true });
  win.addEventListener('resize', hide);
  win.addEventListener('pagehide', () => {
    tooltip.remove();
    win.removeEventListener('scroll', hide, true);
    win.removeEventListener('resize', hide);
  }, { once: true });
}

document.querySelectorAll('[data-comparison-workspace]').forEach(initializeUnmatchedReasonTooltip);

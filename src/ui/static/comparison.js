"use strict";
    document.querySelectorAll('[data-tab-target]').forEach((tab) => {
      tab.addEventListener('click', () => {
        const group = tab.dataset.tabGroup;
        document.querySelectorAll(`[data-tab-group="${group}"]`).forEach((item) => {
          const selected = item === tab;
          item.classList.toggle('is-active', selected);
          item.setAttribute('aria-selected', String(selected));
          const panel = document.getElementById(item.dataset.tabTarget);
          if (panel) {
            panel.hidden = !selected;
            if (!selected) {
              panel.style.display = 'none';
            } else {
              panel.style.removeProperty('display');
            }
          }
        });
      });
      tab.addEventListener('keydown', (event) => {
        if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
        event.preventDefault();
        const tabs = [...document.querySelectorAll(`[data-tab-group="${tab.dataset.tabGroup}"]`)];
        const currentIndex = tabs.indexOf(tab);
        const nextIndex = event.key === 'Home' ? 0 : event.key === 'End' ? tabs.length - 1 : (currentIndex + (event.key === 'ArrowRight' ? 1 : -1) + tabs.length) % tabs.length;
        tabs[nextIndex].focus();
        tabs[nextIndex].click();
      });
    });

    function highlightMatchedJdChips() {
      const panel = document.getElementById('jd-extracted-panel');
      if (!panel || !panel.dataset.matchedJdValues) return;

      let matchedValues = [];
      let unmatchedValues = [];
      let matchedReqIds = new Set();
      let unmatchedReqIds = new Set();
      let notEvidencedReqIds = new Set();
      try {
        matchedValues = JSON.parse(panel.dataset.matchedJdValues);
        unmatchedValues = JSON.parse(panel.dataset.unmatchedJdValues || '[]');
        matchedReqIds = new Set(JSON.parse(panel.dataset.matchedReqIds || '[]'));
        unmatchedReqIds = new Set(JSON.parse(panel.dataset.unmatchedReqIds || '[]'));
        notEvidencedReqIds = new Set(JSON.parse(panel.dataset.notEvidencedReqIds || '[]'));
      } catch (_) {
        return;
      }

      const normalize = (value) => String(value || '').trim().toLocaleLowerCase('vi');
      const matched = matchedValues.map(normalize).filter(Boolean);
      const unmatched = unmatchedValues.map(normalize).filter(Boolean);
      const hasScoredRequirements = matched.length > 0 || unmatched.length > 0 || matchedReqIds.size > 0 || unmatchedReqIds.size > 0;
      if (!hasScoredRequirements) return;

      panel.querySelectorAll('.jd-requirement-tags > span, .experience-summary-values > [data-req-id]').forEach((chip) => {
        chip.classList.remove('is-jd-matched', 'is-jd-unmatched', 'is-jd-not-evidenced');
        const reqId = chip.dataset.reqId || '';
        if (reqId && matchedReqIds.has(reqId)) {
          chip.classList.add('is-jd-matched');
          chip.title = 'Có bằng chứng phù hợp trong CV';
          return;
        }
        if (reqId && notEvidencedReqIds.has(reqId)) {
          chip.title = '';
          return;
        }
        if (reqId && unmatchedReqIds.has(reqId)) {
          chip.classList.add('is-jd-unmatched');
          chip.title = 'Bằng chứng chưa đạt yêu cầu';
          return;
        }
        // Known score IDs must never be substituted with a label from another requirement.
        if (reqId && (matchedReqIds.size > 0 || unmatchedReqIds.size > 0)) return;
        const chipValue = normalize(chip.textContent);
        const isMatched = matched.includes(chipValue);
        const isUnmatched = unmatched.includes(chipValue);
        if (isMatched && !isUnmatched) {
          chip.classList.add('is-jd-matched');
        } else if (isUnmatched && !isMatched) {
          chip.classList.add('is-jd-unmatched');
        }

      });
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
    // The candidate comparison is a tall same-origin iframe: the parent viewport
    // and sticky navigation determine what the user can actually see.
    preview.host.addEventListener('scroll', render, {passive:true, capture:true});
    preview.host.addEventListener('resize', render);
    if (preview.host !== root.ownerDocument.defaultView) root.ownerDocument.defaultView.addEventListener('scroll', render, {passive:true, capture:true});
    preview.host.addEventListener('languagechange', render);
    root.ownerDocument.defaultView.addEventListener('pagehide', () => {
      clearTimeout(closeTimer);
      preview.element.remove();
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

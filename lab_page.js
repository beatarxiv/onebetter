// @ts-check
(() => {
  const LAB_KEY = 'onebetter-lab-handle';
  const pinBtn = document.getElementById('pin-lab-btn');

  if (pinBtn instanceof HTMLButtonElement) {
    const slug = (pinBtn.dataset.slug || '').toLowerCase();
    const handle = pinBtn.dataset.handle || slug;
    const labelEl = pinBtn.querySelector('.pin-lab-label');

    const syncPin = () => {
      let saved = '';
      try {
        saved = (localStorage.getItem(LAB_KEY) || '').trim().toLowerCase();
      } catch (_) {}
      const pinned = Boolean(slug && saved === slug);
      pinBtn.setAttribute('aria-pressed', String(pinned));
      if (labelEl) {
        labelEl.textContent = pinned ? 'Pinned as your Lab ✓' : 'Pin as my Lab';
      }
    };

    pinBtn.addEventListener('click', () => {
      let saved = '';
      try {
        saved = (localStorage.getItem(LAB_KEY) || '').trim().toLowerCase();
        if (saved === slug) {
          localStorage.removeItem(LAB_KEY);
        } else {
          localStorage.setItem(LAB_KEY, handle);
        }
      } catch (_) {}
      syncPin();
    });

    window.addEventListener('storage', evt => {
      if (evt.key === LAB_KEY) syncPin();
    });
    syncPin();
  }

  // History filter pills + search + progressive reveal for long logs.
  const controls = document.getElementById('history-controls');
  const list = document.getElementById('contrib-history-list');
  if (!(controls && list)) return;

  const items = Array.from(list.querySelectorAll(':scope > li.entry'));
  const pills = Array.from(controls.querySelectorAll('.history-pill'));
  const input = document.getElementById('history-filter-input');
  const countNote = document.getElementById('history-count-note');
  const showMoreBtn = document.getElementById('history-show-more');
  const PAGE_LIMIT = 40;
  let activeKind = 'all';
  let expanded = items.length <= PAGE_LIMIT;

  const applyFilter = () => {
    const q = input instanceof HTMLInputElement ? input.value.trim().toLowerCase() : '';
    let matched = 0;
    let shown = 0;
    for (const li of items) {
      const kind = li.getAttribute('data-kind') || 'other';
      const kindOk = activeKind === 'all' || kind === activeKind;
      const textOk = !q || (li.textContent || '').toLowerCase().includes(q);
      const isMatch = kindOk && textOk;
      if (isMatch) {
        matched += 1;
        const visible = expanded || q.length > 0 || shown < PAGE_LIMIT;
        li.hidden = !visible;
        if (visible) shown += 1;
      } else {
        li.hidden = true;
      }
    }
    if (countNote) {
      countNote.textContent =
        matched === items.length && shown === matched
          ? `Showing all ${matched} contributions`
          : `Showing ${shown} of ${matched} matching contributions`;
    }
    if (showMoreBtn instanceof HTMLButtonElement) {
      const remaining = matched - shown;
      showMoreBtn.hidden = remaining <= 0;
      if (remaining > 0) {
        showMoreBtn.textContent = `Show remaining ${remaining} entries`;
      }
    }
  };

  for (const pill of pills) {
    pill.addEventListener('click', () => {
      activeKind = pill.getAttribute('data-filter') || 'all';
      for (const p of pills) {
        const isActive = p === pill;
        p.classList.toggle('active', isActive);
        p.setAttribute('aria-pressed', String(isActive));
      }
      applyFilter();
    });
  }
  if (input instanceof HTMLInputElement) {
    input.addEventListener('input', applyFilter);
  }
  if (showMoreBtn instanceof HTMLButtonElement) {
    showMoreBtn.addEventListener('click', () => {
      expanded = true;
      applyFilter();
    });
  }
  applyFilter();
})();

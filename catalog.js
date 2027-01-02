// @ts-check
// Keep the board's own filtering and bookmark handlers. The small-screen
// selects and shareable URLs drive those same buttons, including new categories.
(() => {
  const catalog = document.getElementById('catalog');
  const search = document.getElementById('search');
  const compact = document.getElementById('compact-view');
  const clear = document.getElementById('clear-filters');
  const empty = document.getElementById('no-matches');
  const tools = document.querySelector('.catalog-tools');
  if (!(catalog instanceof HTMLDetailsElement && search instanceof HTMLInputElement &&
        compact instanceof HTMLInputElement && clear instanceof HTMLButtonElement &&
        empty && tools instanceof HTMLElement)) return;

  let activeHolder = '';
  const holderChip = document.createElement('button');
  holderChip.type = 'button';
  holderChip.className = 'action-link holder-filter-chip';
  holderChip.hidden = true;
  tools.append(holderChip);

  const applyHolderFilter = () => {
    const cards = catalog.querySelectorAll('article.card');
    for (const card of cards) {
      if (!activeHolder) {
        card.classList.remove('holder-hidden');
      } else {
        const holder = (card.getAttribute('data-holder') || '').toLowerCase();
        card.classList.toggle('holder-hidden', holder !== activeHolder);
      }
    }
    holderChip.hidden = !activeHolder;
    if (activeHolder) {
      holderChip.textContent = `Lab records: @${activeHolder} ×`;
    }
  };

  holderChip.addEventListener('click', () => {
    activeHolder = '';
    applyHolderFilter();
    render();
  });

  window.addEventListener('onebetter:filter-holder', event => {
    const detail = /** @type {CustomEvent<{holder?: string}>} */ (event).detail;
    activeHolder = (detail?.holder || '').trim().toLowerCase();
    applyHolderFilter();
    catalog.open = true;
    render();
    catalog.scrollIntoView({ behavior: 'smooth', block: 'start' });
  });

  const groups = Array.from(catalog.querySelectorAll('.filters'), container => {
    const buttons = Array.from(container.querySelectorAll('button'));
    const name = buttons[0]?.dataset.filterGroup;
    const label = container.querySelector('.filter-label')?.textContent;
    if (!name || !label) throw new Error('Missing board filter group');
    const select = document.createElement('select');
    select.name = name;
    select.className = 'theme-select';
    select.setAttribute('aria-label', label);
    for (const button of buttons) {
      select.add(new Option(button.textContent, button.dataset.value));
    }
    select.addEventListener('change', () => buttons[select.selectedIndex].click());
    container.append(select);
    return { buttons, select };
  });

  // Reading the controls also reflects resets made by the board when a user
  // follows a link to a paper hidden by their current filters.
  const render = () => {
    const params = new URLSearchParams();
    for (const { buttons, select } of groups) {
      for (const [index, button] of buttons.entries()) {
        const active = button.classList.contains('active');
        button.setAttribute('aria-pressed', String(active));
        if (active) select.selectedIndex = index;
      }
      if (select.value !== 'all') params.set(select.name, select.value);
    }
    if (search.value) params.set('q', search.value);
    applyHolderFilter();
    clear.disabled = !params.size && !activeHolder;
    empty.hidden = !!catalog.querySelector('article.card:not(.hidden):not(.holder-hidden)');
    catalog.classList.toggle('compact', compact.checked);
    if (compact.checked) params.set('view', 'compact');
    return params;
  };

  let restoring = false;
  const update = () => {
    if (restoring) return;
    catalog.querySelector('.highlight')?.classList.remove('highlight');
    const url = new URL(location.href);
    for (const { select } of groups) url.searchParams.delete(select.name);
    url.searchParams.delete('q');
    url.searchParams.delete('view');
    render().forEach((value, key) => url.searchParams.set(key, value));
    url.hash = 'catalog';
    history.replaceState(history.state, '', url);
  };

  /** @param {URLSearchParams} params */
  const restore = params => {
    restoring = true;
    for (const { buttons, select } of groups) {
      const selected = buttons.find(b => b.dataset.value === params.get(select.name))
        ?? buttons.find(b => b.dataset.value === 'all');
      if (selected && !selected.classList.contains('active')) selected.click();
    }
    search.value = params.get('q') || '';
    search.dispatchEvent(new Event('input'));
    compact.checked = params.get('view') === 'compact';
    restoring = false;
  };

  const clearFilters = () => {
    activeHolder = '';
    restore(new URLSearchParams(compact.checked ? { view: 'compact' } : {}));
  };

  const readLocation = () => {
    const id = location.hash.slice(1);
    const target = id.startsWith('paper-') && document.getElementById(id)?.closest('.card');
    if (!target) catalog.querySelector('.highlight')?.classList.remove('highlight');
    restore(new URLSearchParams(location.search));
    // A copied card link should reopen its list, unless later results or
    // a stale search would hide that specific benchmark or historical alias.
    if (target && (target.classList.contains('hidden') || target.classList.contains('holder-hidden'))) {
      clearFilters();
    }
    const params = render();
    if (target || id === 'catalog' || (!id && params.size)) catalog.open = true;
    if (target) target.scrollIntoView({ block: 'nearest' });
  };

  for (const { buttons } of groups) {
    for (const button of buttons) button.addEventListener('click', update);
  }
  search.addEventListener('input', update);
  compact.addEventListener('change', update);
  clear.addEventListener('click', () => {
    clearFilters();
    update();
    search.focus();
  });
  window.addEventListener('hashchange', readLocation);
  readLocation();
  tools.hidden = false;
})();

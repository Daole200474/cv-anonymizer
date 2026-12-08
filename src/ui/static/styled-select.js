/* Native form values with the shared period-dropdown presentation. */
(() => {
  const initialize = () => {
    const controls = [];
    document.querySelectorAll('[data-select-dropdown]').forEach(root => {
      const select = root.querySelector('select');
      const trigger = root.querySelector('[data-select-trigger]');
      const current = root.querySelector('[data-select-current]');
      const menu = root.querySelector('[data-select-menu]');
      const options = Array.from(root.querySelectorAll('[data-select-value]'));
      if (!select || !trigger || !current || !menu || !options.length) return;

      const close = (restoreFocus = false) => {
        root.classList.remove('is-open');
        trigger.setAttribute('aria-expanded', 'false');
        menu.hidden = true;
        if (restoreFocus) trigger.focus();
      };
      const sync = () => {
        const selected = select.selectedOptions[0];
        if (!selected) return;
        current.textContent = selected.textContent;
        if (selected.dataset.i18n) current.dataset.i18n = selected.dataset.i18n;
        if (select.matches('[data-review-state-select]')) root.dataset.reviewState = select.value;
        options.forEach(option => {
          const active = option.dataset.selectValue === select.value;
          option.classList.toggle('is-selected', active);
          option.setAttribute('aria-selected', String(active));
        });
      };
      const open = () => {
        controls.forEach(control => control.close());
        root.classList.add('is-open');
        trigger.setAttribute('aria-expanded', 'true');
        menu.hidden = false;
        const selected = options.find(option => option.dataset.selectValue === select.value) || options[0];
        selected.focus();
      };
      trigger.addEventListener('click', () => root.classList.contains('is-open') ? close() : open());
      trigger.addEventListener('keydown', event => {
        if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
          event.preventDefault();
          open();
        }
      });
      options.forEach((option, index) => {
        option.addEventListener('click', () => {
          const changed = select.value !== option.dataset.selectValue;
          select.value = option.dataset.selectValue;
          sync();
          close(true);
          if (changed) select.dispatchEvent(new Event('change', {bubbles: true}));
        });
        option.addEventListener('keydown', event => {
          const direction = event.key === 'ArrowDown' ? 1 : event.key === 'ArrowUp' ? -1 : 0;
          if (direction) {
            event.preventDefault();
            options[(index + direction + options.length) % options.length].focus();
          } else if (event.key === 'Home' || event.key === 'End') {
            event.preventDefault();
            options[event.key === 'Home' ? 0 : options.length - 1].focus();
          }
        });
      });
      root.addEventListener('keydown', event => {
        if (event.key === 'Escape') {
          event.preventDefault();
          close(true);
        } else if (event.key === 'Tab') close(true);
      });
      document.addEventListener('click', event => { if (!root.contains(event.target)) close(); });
      select.addEventListener('change', () => {
        sync();
        const form = select.form;
        if (select.matches('[data-review-state-select]') && form?.hasAttribute('data-auto-save-review')) {
          if (form.dataset.saving === 'true') return;
          form.dataset.saving = 'true';
          trigger.disabled = true;
          form.setAttribute('aria-busy', 'true');
          form.requestSubmit();
        }
      });
      select.addEventListener('styled-select-sync', sync);
      // Locale changes translate the native options as well as the visible menu.
      new MutationObserver(sync).observe(select, {subtree: true, childList: true, characterData: true});
      controls.push({close});
      sync();
      select.hidden = true;
      trigger.hidden = false;
      const label = document.getElementById(`${select.id}-label`);
      if (label) label.htmlFor = trigger.id;
    });
  };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', initialize);
  else initialize();
})();

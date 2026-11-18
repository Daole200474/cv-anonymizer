(() => {
  document.querySelectorAll('[data-weight-editor]').forEach((editor) => {
    const bar = editor.querySelector('[data-weight-bar]');
    const tooltip = editor.querySelector('[data-weight-tooltip]');
    const total = editor.querySelector('[data-weight-total]');
    const inputs = [...editor.querySelectorAll('[data-weight-input]')];
    if (!bar || inputs.length < 2) return;

    const keys = inputs.map((input) => input.dataset.weightInput);
    const getLabel = (key) => {
      const el = editor.querySelector(`[data-i18n="weight_axis_${key}"]`);
      if (el && el.textContent.trim()) return el.textContent.trim();
      const input = editor.querySelector(`[data-weight-input="${key}"]`);
      return input?.dataset.weightLabel || key;
    };
    const weights = inputs.map((input) => Math.max(0, Math.min(100, Math.round(Number(input.value) || 0))));
    const sum = weights.reduce((value, weight) => value + weight, 0);
    if (sum !== 100) weights[0] = Math.max(0, Math.min(100, weights[0] + (100 - sum)));

    let positions = [];
    let cumulative = 0;
    for (let index = 0; index < keys.length - 1; index += 1) {
      cumulative += weights[index];
      positions.push(cumulative);
    }

    const handles = positions.map((position, index) => {
      const handle = document.createElement('div');
      handle.className = 'weight-bar-handle';
      handle.setAttribute('role', 'slider');
      handle.tabIndex = 0;
      handle.setAttribute('aria-label', `Vạch phân chia giữa ${getLabel(keys[index])} và ${getLabel(keys[index + 1])}`);
      handle.innerHTML = '<span class="weight-handle-grip" aria-hidden="true"></span>';
      bar.appendChild(handle);
      return handle;
    });

    const updateHandlesAria = () => {
      handles.forEach((handle, index) => {
        handle.setAttribute('aria-label', `Vạch phân chia giữa ${getLabel(keys[index])} và ${getLabel(keys[index + 1])}`);
      });
    };

    let activeIndex = null;
    const values = () => {
      const result = [];
      let previous = 0;
      positions.forEach((position) => {
        result.push(position - previous);
        previous = position;
      });
      result.push(100 - previous);
      return result;
    };

    const update = (focusedIndex = null) => {
      const current = values();
      keys.forEach((key, index) => {
        const value = current[index];
        const input = editor.querySelector(`[data-weight-input="${key}"]`);
        const output = editor.querySelector(`[data-weight-output="${key}"]`);
        const segment = bar.querySelector(`[data-weight-segment="${key}"]`);
        const segmentText = segment?.querySelector(`[data-weight-text="${key}"]`);
        if (input) input.value = String(value);
        if (output) output.textContent = `${value}%`;
        if (segment) {
          segment.style.width = `${value}%`;
          segment.title = `${getLabel(key)}: ${value}%`;
        }
        if (segmentText) {
          segmentText.textContent = `${value}%`;
          segmentText.style.display = value >= 6 ? 'inline' : 'none';
        }
      });
      if (total) {
        const totalPrefix = document.querySelector('[data-i18n="weight_total_prefix"]')?.textContent.trim() || 'Tổng tỷ trọng:';
        total.textContent = `${totalPrefix} ${current.reduce((value, weight) => value + weight, 0)}%`;
      }
      handles.forEach((handle, index) => {
        handle.style.left = `${positions[index]}%`;
        handle.setAttribute('aria-valuenow', String(positions[index]));
        handle.setAttribute('aria-valuemin', String(index ? positions[index - 1] : 0));
        handle.setAttribute('aria-valuemax', String(index < positions.length - 1 ? positions[index + 1] : 100));
        handle.setAttribute('aria-valuetext', `${getLabel(keys[index])}: ${current[index]}%, ${getLabel(keys[index + 1])}: ${current[index + 1]}%`);
      });
      if (focusedIndex !== null && tooltip) {
        tooltip.style.left = `${positions[focusedIndex]}%`;
        tooltip.textContent = `${getLabel(keys[focusedIndex])}: ${current[focusedIndex]}% | ${getLabel(keys[focusedIndex + 1])}: ${current[focusedIndex + 1]}%`;
        tooltip.style.display = 'block';
      }
    };

    const getPercent = (event) => {
      const bounds = bar.getBoundingClientRect();
      return Math.max(0, Math.min(100, Math.round(((event.clientX - bounds.left) / bounds.width) * 100)));
    };
    const setPosition = (index, value) => {
      const minimum = index ? positions[index - 1] : 0;
      const maximum = index < positions.length - 1 ? positions[index + 1] : 100;
      positions[index] = Math.max(minimum, Math.min(maximum, value));
      update(index);
    };
    const nearestHandle = (percent) => positions.reduce((best, position, index) => Math.abs(position - percent) < Math.abs(positions[best] - percent) ? index : best, 0);

    handles.forEach((handle, index) => {
      handle.addEventListener('pointerdown', (event) => {
        event.preventDefault();
        activeIndex = index;
        bar.classList.add('is-dragging');
        handle.classList.add('is-active');
        update(index);
      });
      handle.addEventListener('keydown', (event) => {
        const minimum = index ? positions[index - 1] : 0;
        const maximum = index < positions.length - 1 ? positions[index + 1] : 100;
        const step = event.shiftKey ? 5 : 1;
        let next = positions[index];
        if (event.key === 'ArrowRight' || event.key === 'ArrowUp') next = Math.min(maximum, next + step);
        else if (event.key === 'ArrowLeft' || event.key === 'ArrowDown') next = Math.max(minimum, next - step);
        else if (event.key === 'Home') next = minimum;
        else if (event.key === 'End') next = maximum;
        else return;
        event.preventDefault();
        setPosition(index, next);
      });
      handle.addEventListener('focus', () => update(index));
      handle.addEventListener('blur', () => {
        if (activeIndex === null && tooltip) tooltip.style.display = 'none';
        update();
      });
    });

    bar.addEventListener('pointerdown', (event) => {
      if (event.target.closest('.weight-bar-handle')) return;
      event.preventDefault();
      activeIndex = nearestHandle(getPercent(event));
      bar.classList.add('is-dragging');
      handles[activeIndex].classList.add('is-active');
      setPosition(activeIndex, getPercent(event));
    });
    window.addEventListener('pointermove', (event) => {
      if (activeIndex === null) return;
      const target = getPercent(event);
      if (target > positions[activeIndex] && activeIndex < positions.length - 1 && positions[activeIndex] === positions[activeIndex + 1]) {
        handles[activeIndex].classList.remove('is-active');
        activeIndex += 1;
        handles[activeIndex].classList.add('is-active');
      } else if (target < positions[activeIndex] && activeIndex > 0 && positions[activeIndex] === positions[activeIndex - 1]) {
        handles[activeIndex].classList.remove('is-active');
        activeIndex -= 1;
        handles[activeIndex].classList.add('is-active');
      }
      setPosition(activeIndex, target);
    });
    window.addEventListener('pointerup', () => {
      if (activeIndex === null) return;
      handles[activeIndex].classList.remove('is-active');
      activeIndex = null;
      bar.classList.remove('is-dragging');
      if (tooltip) tooltip.style.display = 'none';
      update();
    });
    window.addEventListener('languagechange', () => {
      updateHandlesAria();
      update();
    });
    update();
  });
})();

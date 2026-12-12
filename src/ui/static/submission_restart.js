/* Confirm a paid restart and submit at most once from this page. */
(() => {
  const forms = [...document.querySelectorAll('form.pipeline-step-restart')];
  const dialog = document.getElementById('submission-restart-dialog');
  if (!forms.length || !dialog) return;
  const message = dialog.querySelector('[data-restart-message]');
  const confirm = dialog.querySelector('[data-restart-confirm]');
  const cancel = dialog.querySelector('[data-restart-cancel]');
  const title = dialog.querySelector('[data-restart-title]');
  const status = document.querySelector('[data-restart-status]');
  const buttons = forms.map(form => form.querySelector('button[type="submit"]'));
  let pendingForm = null;
  let submitting = false;

  forms.forEach(form => {
    const stepNode = typeof form.closest === 'function' ? form.closest('.pipeline-step-node.is-clickable') : null;
    if (stepNode && typeof stepNode.addEventListener === 'function') {
      stepNode.addEventListener('click', event => {
        if (event.target && typeof event.target.closest === 'function' && event.target.closest('button, a, input')) return;
        const btn = form.querySelector('button[type="submit"]');
        if (btn && !btn.disabled && typeof btn.click === 'function') btn.click();
      });
    }
    form.addEventListener('submit', event => {
    event.preventDefault();
    if (submitting || pendingForm || form.querySelector('button').disabled) return;
    const stage = form.querySelector('[name="start_at"]').value;
    const en = typeof getCurrentLang === 'function' && getCurrentLang() === 'en';
    const descriptions = en ? {
      ANONYMIZING: 'Restart de-identification, extraction and matching? This calls Gemini and may incur API costs.',
      EXTRACTING: 'Restart extraction and matching? This calls Gemini and may incur API costs.',
      SCORING: 'Restart matching using the saved extraction? This does not call Gemini.'
    } : {
      ANONYMIZING: 'Chạy lại khử nhận dạng, trích xuất và so khớp? Thao tác này gọi Gemini và có thể phát sinh chi phí API.',
      EXTRACTING: 'Chạy lại trích xuất và so khớp? Thao tác này gọi Gemini và có thể phát sinh chi phí API.',
      SCORING: 'Chạy lại so khớp từ dữ liệu đã trích xuất? Thao tác này không gọi Gemini.'
    };
    title.textContent = en ? 'Confirm restart' : 'Xác nhận chạy lại';
    message.textContent = descriptions[stage] + (en
      ? ' The new result will replace the current score. Submit once and wait for completion.'
      : ' Kết quả mới sẽ thay thế điểm hiện tại. Chỉ gửi một lần và chờ xử lý hoàn tất.');
    confirm.textContent = en ? 'Confirm restart' : 'Xác nhận chạy lại';
    cancel.textContent = en ? 'Cancel' : 'Hủy';
    pendingForm = form;
    dialog.showModal();
    });
  });

  cancel.addEventListener('click', () => dialog.close());
  dialog.addEventListener('close', () => { pendingForm = null; });
  dialog.addEventListener('cancel', () => { pendingForm = null; });
  confirm.addEventListener('click', () => {
    if (submitting || !pendingForm) return;
    const form = pendingForm;
    submitting = true;
    confirm.disabled = true;
    buttons.forEach(button => { button.disabled = true; });
    const triggerButton = form.querySelector('button[type="submit"]');
    if (triggerButton && triggerButton.classList) {
      triggerButton.classList.remove('done', 'failed');
      triggerButton.classList.add('current');
    }
    status.hidden = false;
    status.textContent = typeof getCurrentLang === 'function' && getCurrentLang() === 'en'
      ? 'Restart requested. Please wait; do not submit again.'
      : 'Đã gửi yêu cầu chạy lại. Vui lòng chờ, không bấm gửi thêm.';
    dialog.close();
    HTMLFormElement.prototype.submit.call(form);
  });
  window.addEventListener('pageshow', event => {
    if (event.persisted) window.location.reload();
  });
})();

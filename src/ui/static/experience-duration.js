document.addEventListener('DOMContentLoaded', () => {
  document.querySelectorAll('form').forEach((form) => {
    const yearsField = form.querySelector('[data-experience-years]');
    const monthsField = form.querySelector('[data-experience-months]');
    const normalizedField = form.querySelector('[data-experience-value]');
    if (!yearsField || !monthsField || !normalizedField) return;

    const updateNormalizedDuration = () => {
      const years = yearsField.value;
      const months = monthsField.value;
      const totalMonths = Number(years || 0) * 12 + Number(months || 0);
      if ((years === '' && months === '') || totalMonths === 0) {
        normalizedField.value = '';
        return;
      }

      const totalYears = totalMonths / 12;
      normalizedField.value = totalYears.toFixed(6).replace(/0+$/, '').replace(/\.$/, '');
    };

    yearsField.addEventListener('change', updateNormalizedDuration);
    monthsField.addEventListener('change', updateNormalizedDuration);
    form.addEventListener('submit', updateNormalizedDuration);
    updateNormalizedDuration();
  });
});

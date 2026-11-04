/**
 * Internationalization (i18n) Engine for CV Anonymizer UI
 * Dynamically loads translation dictionaries from /static/locales/{lang}.json
 */

const I18N_CACHE = {};

function getCurrentLang() {
  return localStorage.getItem('cv_anonymizer_lang') || 'vi';
}

async function loadLocale(lang) {
  if (I18N_CACHE[lang]) {
    return I18N_CACHE[lang];
  }
  try {
    const res = await fetch(`/static/locales/${lang}.json`);
    if (!res.ok) {
      throw new Error(`Failed to load ${lang}.json: HTTP ${res.status}`);
    }
    const data = await res.json();
    I18N_CACHE[lang] = data;
    return data;
  } catch (err) {
    console.error('i18n error:', err);
    return null;
  }
}

async function setLanguage(lang) {
  if (lang !== 'vi' && lang !== 'en') lang = 'vi';
  localStorage.setItem('cv_anonymizer_lang', lang);
  document.documentElement.lang = lang;

  const dict = await loadLocale(lang);
  if (!dict) return;

  // Cập nhật tất cả các element có data-i18n
  document.querySelectorAll('[data-i18n]').forEach(el => {
    const key = el.getAttribute('data-i18n');
    if (dict[key] !== undefined) {
      el.innerHTML = dict[key];
    }
  });

  // Cập nhật placeholder nếu có data-i18n-placeholder
  document.querySelectorAll('[data-i18n-placeholder]').forEach(el => {
    const key = el.getAttribute('data-i18n-placeholder');
    if (dict[key] !== undefined) {
      el.setAttribute('placeholder', dict[key]);
    }
  });

  // Cập nhật trạng thái active của các nút chọn ngôn ngữ
  document.querySelectorAll('.lang-btn-pill, .lang-btn').forEach(btn => {
    if (btn.getAttribute('data-lang') === lang) {
      btn.classList.add('active');
    } else {
      btn.classList.remove('active');
    }
  });
}

function toggleLanguage() {
  const current = getCurrentLang();
  const next = current === 'vi' ? 'en' : 'vi';
  return setLanguage(next);
}

// Khởi chạy khi tài liệu tải xong
document.addEventListener('DOMContentLoaded', async () => {
  const current = getCurrentLang();

  // Gắn sự kiện click toggle cho toàn bộ thanh widget chuyển ngôn ngữ
  document.querySelectorAll('.floating-lang').forEach(widget => {
    widget.setAttribute('role', 'button');
    widget.setAttribute('tabindex', '0');
    widget.addEventListener('click', (e) => {
      e.preventDefault();
      toggleLanguage();
    });
    widget.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault();
        toggleLanguage();
      }
    });
  });

  // Gắn sự kiện toggle cho bất kỳ nút đơn lẻ nào ngoài .floating-lang (nếu có)
  document.querySelectorAll('.lang-btn-pill, .lang-btn').forEach(btn => {
    if (btn.closest('.floating-lang')) return;
    btn.addEventListener('click', (e) => {
      e.preventDefault();
      toggleLanguage();
    });
  });

  // Tải trước cả 2 file ngôn ngữ vào bộ nhớ đệm
  loadLocale('vi');
  loadLocale('en');

  // Áp dụng ngôn ngữ hiện tại
  if (current !== 'vi') {
    await setLanguage(current);
  } else {
    // Đảm bảo nút active được đánh dấu
    document.querySelectorAll('.lang-btn-pill, .lang-btn').forEach(btn => {
      if (btn.getAttribute('data-lang') === 'vi') btn.classList.add('active');
      else btn.classList.remove('active');
    });
  }
});

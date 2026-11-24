/**
 * Internationalization (i18n) Engine for CV Anonymizer UI
 * Dynamically loads translation dictionaries from /static/locales/{lang}.json
 */

const I18N_CACHE = {};

function getCurrentLang() {
  return localStorage.getItem('cv_anonymizer_lang') || 'vi';
}

function applyDynamicElements(lang) {
  const isEn = lang === 'en';
  const prefix = isEn ? 'Candidate #' : 'Ứng viên #';

  // 1. Cập nhật tất cả các element tiêu đề ứng viên (Candidate #id / Ứng viên #id) và hồ sơ đã nộp
  document.querySelectorAll('[data-i18n-candidate-id], .candidate-header-title, .candidate-name-row strong, .application-card-title').forEach(el => {
    if (el.classList.contains('application-card-title')) {
      const sid = el.getAttribute('data-submission-id') || (el.textContent.match(/#[a-f0-9]{6,8}/i) ? el.textContent.match(/#[a-f0-9]{6,8}/i)[0].replace('#', '') : '');
      if (sid) {
        el.textContent = (isEn ? 'Application #' : 'Hồ sơ #') + sid;
      }
      return;
    }
    const cid = el.getAttribute('data-i18n-candidate-id')
      || (document.body && document.body.dataset && document.body.dataset.submissionId ? document.body.dataset.submissionId.slice(0, 8) : '')
      || (el.textContent.match(/#[a-f0-9]{6,8}/i) ? el.textContent.match(/#[a-f0-9]{6,8}/i)[0].replace('#', '') : '');
    if (cid) {
      el.textContent = prefix + cid;
    }
  });

  // 2. Cập nhật các câu hỏi phỏng vấn động ("Hãy xác minh: ..." / "Verify: ...")
  document.querySelectorAll('.interview-question-item').forEach(el => {
    const raw = el.getAttribute('data-raw-question') || el.textContent;
    if (isEn) {
      el.textContent = raw.replace(/^Hãy xác minh:\s*/i, 'Verify: ');
    } else {
      el.textContent = raw;
    }
  });

  // 3. Cập nhật trạng thái active của các nút chọn ngôn ngữ
  document.querySelectorAll('.lang-btn-pill, .lang-btn').forEach(btn => {
    btn.classList.toggle('active', btn.getAttribute('data-lang') === lang);
  });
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

  // Cập nhật NGAY LẬP TỨC các thành phần động trên giao diện (0ms delay)
  applyDynamicElements(lang);

  // Phát ngay sự kiện bước 1 để mọi listener cập nhật giao diện đồng bộ tức thì
  window.dispatchEvent(new CustomEvent('languagechange', { detail: { lang } }));

  const dict = await loadLocale(lang);
  if (!dict) return;

  // Cập nhật tất cả các element có data-i18n
  document.querySelectorAll('[data-i18n]').forEach(el => {
    const key = el.getAttribute('data-i18n');
    if (dict[key] !== undefined) {
      if (el.tagName === 'TITLE') {
        document.title = dict[key];
      } else {
        el.innerHTML = dict[key];
      }
    }
  });

  // Cập nhật placeholder nếu có data-i18n-placeholder
  document.querySelectorAll('[data-i18n-placeholder]').forEach(el => {
    const key = el.getAttribute('data-i18n-placeholder');
    if (dict[key] !== undefined) {
      el.setAttribute('placeholder', dict[key]);
    }
  });

  // Cập nhật title tooltip nếu có data-i18n-title
  document.querySelectorAll('[data-i18n-title]').forEach(el => {
    const key = el.getAttribute('data-i18n-title');
    if (dict[key] !== undefined) {
      el.setAttribute('title', dict[key]);
    }
  });

  // Cập nhật lại các thành phần động để đồng bộ hoàn toàn
  applyDynamicElements(lang);

  // Phát sự kiện bước 2 kèm dict đầy đủ cho các biểu đồ, slider, dynamic list
  window.dispatchEvent(new CustomEvent('languagechange', { detail: { lang, dict } }));
}

function toggleLanguage() {
  const current = getCurrentLang();
  const next = current === 'vi' ? 'en' : 'vi';
  return setLanguage(next);
}

// Khởi chạy khi tài liệu tải xong
document.addEventListener('DOMContentLoaded', async () => {
  const current = getCurrentLang();

  // Áp dụng ngay lập tức các phần tử động theo ngôn ngữ đã lưu
  applyDynamicElements(current);

  // Gắn sự kiện click toggle cho toàn bộ thanh widget chuyển ngôn ngữ
  document.querySelectorAll('.floating-lang').forEach(widget => {
    widget.setAttribute('role', 'button');
    widget.setAttribute('tabindex', '0');
    widget.addEventListener('click', (e) => {
      e.preventDefault();
      const activeLang = getCurrentLang();
      const targetBtn = e.target.closest('[data-lang]');
      const clickedLang = targetBtn ? targetBtn.getAttribute('data-lang') : null;
      if (clickedLang && clickedLang !== activeLang) {
        setLanguage(clickedLang);
      } else {
        toggleLanguage();
      }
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
      const lang = btn.getAttribute('data-lang');
      if (lang) {
        setLanguage(lang);
      } else {
        toggleLanguage();
      }
    });
  });

  // Tải trước cả 2 file ngôn ngữ vào bộ nhớ đệm
  loadLocale('vi');
  loadLocale('en');

  // Áp dụng ngôn ngữ hiện tại
  if (current !== 'vi') {
    await setLanguage(current);
  } else {
    applyDynamicElements('vi');
  }
});

# Regex rules cho ẩn danh CV

## Mục đích và cách dùng

Các regex này là lớp phát hiện đầu tiên cho CV dạng text PDF. Sau khi match, hệ thống lấy `bbox` của toàn bộ text liên quan và thay bằng placeholder tương ứng. Dùng Python flags `re.IGNORECASE | re.VERBOSE` cho các rule có ghi chú nhiều dòng.

> Không redaction chỉ bằng cách vẽ đè lên text. Phải áp dụng PDF redaction để xóa text gốc khỏi text layer.

## Rule có thể che tự động

```python
REGEX_RULES = {
    # abc@gmail.com
    "EMAIL": r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b",

    # abc [at] gmail [dot] com; abc(at)gmail(dot)com;
    # abc at gmail dot com; abc @ gmail . com
    "EMAIL_OBFUSCATED": r"""
        \b
        [A-Z0-9][A-Z0-9._%+\-]{0,63}
        \s*(?:@|\[\s*AT\s*\]|\(\s*AT\s*\)|\bAT\b)\s*
        [A-Z0-9](?:[A-Z0-9\-]{0,61}[A-Z0-9])?
        (?:
            \s*(?:\.|\[\s*DOT\s*\]|\(\s*DOT\s*\)|\bDOT\b)\s*
            [A-Z]{2,63}
        )+
        \b
    """,

    # 0901234567; 0901 234 567; 0-901-234-567;
    # +84 901 234 567; + 8 4 9 0 1 2 3 4 5 6 7
    "PHONE_VN": r"""
        (?<!\d)
        (?:\+?\s*8\s*4|0)
        [\s.()\-]*[35789]
        (?:[\s.()\-]*\d){8}
        (?!\d)
    """,

    # Chỉ chạy khi text block có Phone/Tel/Mobile/Điện thoại/SĐT.
    "PHONE_INTERNATIONAL": r"""
        (?<!\d)
        \+?\s*\d{1,3}
        (?:[\s.()\-]*\d){7,14}
        (?!\d)
    """,

    # CCCD 12 số, có hoặc không có khoảng trắng/dấu gạch.
    "CCCD_12": r"(?<!\d)(?:\d[\s\-]?){11}\d(?!\d)",

    # CMND cũ 9 số, có hoặc không có khoảng trắng/dấu gạch.
    "CMND_9": r"(?<!\d)(?:\d[\s\-]?){8}\d(?!\d)",

    # Các liên kết mạng xã hội/coding profile phổ biến.
    "LINKEDIN_URL": r"\b(?:HTTPS?://)?(?:WWW\.)?LINKEDIN\.COM/IN/[A-Z0-9._%\-/?=&]+",
    "GITHUB_URL": r"\b(?:HTTPS?://)?(?:WWW\.)?GITHUB\.COM/[A-Z0-9._\-/?=&]+",
    "GITLAB_URL": r"\b(?:HTTPS?://)?(?:WWW\.)?GITLAB\.COM/[A-Z0-9._\-/?=&]+",
    "FACEBOOK_URL": r"\b(?:HTTPS?://)?(?:WWW\.)?(?:FACEBOOK\.COM|FB\.COM)/[A-Z0-9._\-/?=&]+",
    "INSTAGRAM_URL": r"\b(?:HTTPS?://)?(?:WWW\.)?INSTAGRAM\.COM/[A-Z0-9._\-/?=&]+",
    "TIKTOK_URL": r"\b(?:HTTPS?://)?(?:WWW\.)?TIKTOK\.COM/@?[A-Z0-9._\-/?=&]+",
    "X_TWITTER_URL": r"\b(?:HTTPS?://)?(?:WWW\.)?(?:X\.COM|TWITTER\.COM)/[A-Z0-9._\-/?=&]+",
    "ZALO_URL": r"\b(?:HTTPS?://)?(?:WWW\.)?ZALO\.ME/[A-Z0-9._\-/?=&]+",
    "TELEGRAM_URL": r"\b(?:HTTPS?://)?(?:T\.ME|TELEGRAM\.ME)/[A-Z0-9._\-/?=&]+",
    "BEHANCE_URL": r"\b(?:HTTPS?://)?(?:WWW\.)?BEHANCE\.NET/[A-Z0-9._\-/?=&]+",
    "DRIBBBLE_URL": r"\b(?:HTTPS?://)?(?:WWW\.)?DRIBBBLE\.COM/[A-Z0-9._\-/?=&]+",
    "MEDIUM_URL": r"\b(?:HTTPS?://)?(?:WWW\.)?MEDIUM\.COM/@?[A-Z0-9._\-/?=&]+",
    "STACKOVERFLOW_URL": r"\b(?:HTTPS?://)?(?:WWW\.)?STACKOVERFLOW\.COM/USERS/[A-Z0-9._\-/?=&]+",

    # Chỉ dùng để tạo candidate review, không auto-che mọi website.
    "GENERIC_URL": r"\b(?:HTTPS?://)?(?:WWW\.)?[A-Z0-9][A-Z0-9\-]{0,62}(?:\.[A-Z0-9][A-Z0-9\-]{0,62})+(?:/[A-Z0-9._~:/?#\[\]@!$&'()*+,;=%\-]*)?",
}
```

## Rule cần kiểm tra theo ngữ cảnh

| Dữ liệu | Cách xác định | Placeholder | Lý do cần context |
|---|---|---|---|
| Họ tên | Header CV, NER/AI, review | `[FULL_NAME]` | Regex không phân biệt chắc chắn name với title/organization. |
| Địa chỉ | `Address`/`Địa chỉ` và text block cùng dòng/kế tiếp | `[ADDRESS]` | Không có format duy nhất. |
| Ngày sinh | Chỉ match date khi gần `DOB`, `Date of Birth`, `Ngày sinh` | `[DATE_OF_BIRTH]` | Không che date của kinh nghiệm làm việc. |
| Giới tính | Chỉ match value khi gần `Gender`, `Giới tính` | `[GENDER]` | `male`, `female` có thể xuất hiện trong nội dung khác. |
| CCCD/CMND | Match số và kiểm tra label `CCCD`, `CMND`, `Căn cước`, `National ID` gần đó | `[NATIONAL_ID]` | Chuỗi 9/12 số có thể là mã số khác. |
| Generic URL | Review domain và ngữ cảnh | `[PROFILE_URL]` | Có thể là website công ty hoặc link project cần giữ. |
| Social handle không có URL | Tìm label `LinkedIn:`, `GitHub:`, `Facebook:` rồi che value cùng dòng | `[PROFILE_URL]` | Regex URL không bắt được `GitHub: dao-le`. |
| Ảnh chân dung | Image detection + review | `[IMAGE-PERSONAL]` | Không thể tìm bằng regex. |
| QR code | QR detection + review | `[QR_CODE]` | Không thể tìm bằng regex. |

```python
CONTEXT_LABELS = {
    "DOB_LABEL": r"\b(?:DATE\s+OF\s+BIRTH|BIRTH\s+DATE|DOB|NGÀY\s+SINH|NGAY\s+SINH)\b",
    "GENDER_LABEL": r"\b(?:GENDER|GIỚI\s+TÍNH|GIOI\s+TINH|SEX)\b",
    "ADDRESS_LABEL": r"\b(?:ADDRESS|LOCATION|ĐỊA\s+CHỈ|DIA\s+CHI|RESIDENCE)\b",
    "NATIONAL_ID_LABEL": r"\b(?:CCCD|CMND|CĂN\s+CƯỚC(?:\s+CÔNG\s+DÂN)?|CAN\s+CUOC(?:\s+CONG\s+DAN)?|NATIONAL\s+ID)\b",
    "PHONE_LABEL": r"\b(?:PHONE|TEL(?:EPHONE)?|MOBILE|SĐT|SỐ\s+ĐIỆN\s+THOẠI|SO\s+DIEN\s+THOAI)\b",
    "SOCIAL_LABEL": r"\b(?:LINKEDIN|GITHUB|GITLAB|FACEBOOK|INSTAGRAM|TIKTOK|ZALO|TELEGRAM)\b",
}
```

## Quy tắc thay thế

| Rule | Placeholder |
|---|---|
| `EMAIL`, `EMAIL_OBFUSCATED` | `[EMAIL]` |
| `PHONE_VN`, `PHONE_INTERNATIONAL` | `[PHONE]` |
| `CCCD_12`, `CMND_9` | `[NATIONAL_ID]` |
| URL và social handle cá nhân | `[PROFILE_URL]` |
| Date of birth | `[DATE_OF_BIRTH]` |
| Gender | `[GENDER]` |
| Address | `[ADDRESS]` |
| Personal portrait | `[IMAGE-PERSONAL]` |
| QR code | `[QR_CODE]` |

## Thứ tự chạy rule

1. Chạy `EMAIL_OBFUSCATED` trước `EMAIL`.
2. Chạy `PHONE_VN`; chỉ chạy `PHONE_INTERNATIONAL` khi có `PHONE_LABEL` trong cùng text block hoặc vùng lân cận.
3. Với `CCCD_12` và `CMND_9`, auto-che khi có `NATIONAL_ID_LABEL`; nếu không có label thì đưa vào review.
4. Chạy các social URL cụ thể trước `GENERIC_URL`.
5. Dùng `GENERIC_URL` chỉ để tạo candidate cho review, không che tự động.
6. Gộp các match chồng lên nhau trước khi tạo redaction để tránh che lặp.

## Kiểm tra sau redaction

- Extract text từ PDF đầu ra và tìm lại toàn bộ giá trị đã match trước đó.
- Render mỗi trang thành ảnh để kiểm tra các vùng text/ảnh đã che.
- Với email và phone viết cách, kiểm tra thêm bản đã chuẩn hóa: xóa khoảng trắng, dấu chấm, dấu gạch và chuyển `[at]` thành `@`, `[dot]` thành `.` trước khi search.

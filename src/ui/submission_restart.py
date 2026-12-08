"""Prerequisites for recruiter-requested restarts of a submission."""

RESTART_STAGES = ("ANONYMIZING", "EXTRACTING", "SCORING")
IDLE_STATUSES = ("DONE", "ANONYMIZATION_FAILED", "EXTRACT_FAILED", "SCORING_FAILED", "REVIEW_REQUIRED")


def restart_options(row, storage, extracted: object) -> dict[str, dict]:
    """Inspect artifact availability without opening CV contents."""
    idle = row["status"] in IDLE_STATUSES
    consent = bool(row["gemini_consent"])
    reasons = {}
    for stage in RESTART_STAGES:
        if not idle:
            reasons[stage] = "Hồ sơ đang xử lý; hãy chờ hoàn tất."
        elif stage != "SCORING" and not consent:
            reasons[stage] = "Chưa có sự đồng ý xử lý bằng Gemini."
        elif stage == "ANONYMIZING" and not storage.exists(row["path"]):
            reasons[stage] = "CV gốc không còn được lưu; không thể chạy lại khử nhận dạng."
        elif stage == "EXTRACTING" and not storage.exists(row["anonymized_path"]):
            reasons[stage] = "Chưa có CV đã khử nhận dạng để trích xuất."
        elif stage == "SCORING" and (not isinstance(extracted, dict) or not extracted):
            reasons[stage] = "Chưa có dữ liệu trích xuất để so khớp."
        else:
            reasons[stage] = ""
    return {stage: {"enabled": not reason, "reason": reason} for stage, reason in reasons.items()}

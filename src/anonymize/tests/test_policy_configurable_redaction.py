from pathlib import Path
import tempfile
import yaml
from anonymize.models import Detection
from anonymize.policy import Policy, load_policy
from anonymize.redaction import should_redact
from anonymize.pipeline import _analyze_file


def test_policy_yaml_loading_with_custom_flags():
    config_data = {
        "privacy": {
            "policy": "high_privacy",
            "redact_school": False,
            "redact_company": True,
            "redact_city": False,
            "redact_dob": False,
            "redact_gender": True,
        }
    }
    with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False, encoding="utf-8") as tmp:
        yaml.safe_dump(config_data, tmp)
        tmp_path = Path(tmp.name)
    try:
        policy = load_policy(tmp_path)
        assert policy.redact_school is False
        assert policy.redact_company is True
        assert policy.redact_city is False
        assert policy.redact_dob is False
        assert policy.redact_gender is True
    finally:
        tmp_path.unlink(missing_ok=True)


def test_should_redact_mandatory_direct_pii_always_returns_true():
    policy = Policy(
        redact_school=False,
        redact_company=False,
        redact_city=False,
        redact_dob=False,
        redact_gender=False,
    )
    # Direct PII must always be redacted, no matter what
    assert should_redact(Detection(start=0, end=10, entity_type="PERSON_NAME", confidence=0.9, source="test"), policy) is True
    assert should_redact(Detection(start=0, end=10, entity_type="EMAIL", confidence=0.9, source="test"), policy) is True
    assert should_redact(Detection(start=0, end=10, entity_type="PHONE", confidence=0.9, source="test"), policy) is True
    assert should_redact(Detection(start=0, end=10, entity_type="PERSONAL_URL", confidence=0.9, source="test"), policy) is True
    assert should_redact(Detection(start=0, end=10, entity_type="NATIONAL_ID", confidence=0.9, source="test"), policy) is True
    assert should_redact(Detection(start=0, end=10, entity_type="EXACT_ADDRESS", confidence=0.9, source="header_address"), policy) is True


def test_should_redact_configurable_entities():
    policy_open_school = Policy(redact_school=False)
    assert should_redact(Detection(start=0, end=10, entity_type="SCHOOL", confidence=0.9, source="test"), policy_open_school) is False
    assert should_redact(Detection(start=0, end=10, entity_type="EDUCATION_PERIOD", confidence=0.9, source="test"), policy_open_school) is False

    policy_open_company = Policy(redact_company=False)
    assert should_redact(Detection(start=0, end=10, entity_type="ORGANIZATION", confidence=0.9, source="test"), policy_open_company) is False
    assert should_redact(Detection(start=0, end=10, entity_type="CLIENT", confidence=0.9, source="test"), policy_open_company) is False
    assert should_redact(Detection(start=0, end=10, entity_type="PROJECT_CODENAME", confidence=0.9, source="test"), policy_open_company) is False

    policy_open_city = Policy(redact_city=False)
    assert should_redact(Detection(start=0, end=10, entity_type="LOCATION", confidence=0.9, source="test"), policy_open_city) is False
    assert should_redact(Detection(start=0, end=10, entity_type="EXACT_ADDRESS", confidence=0.9, source="city_location"), policy_open_city) is False
    # Standalone city from full_vietnamese_address or header detector is preserved when redact_city=False
    text_city = "Hà Nội"
    det_city = Detection(start=0, end=len(text_city), entity_type="EXACT_ADDRESS", confidence=0.9, source="full_vietnamese_address")
    assert should_redact(det_city, policy_open_city, text=text_city) is False
    # House/street address is still redacted even if city is open
    assert should_redact(Detection(start=0, end=10, entity_type="EXACT_ADDRESS", confidence=0.9, source="header_address"), policy_open_city) is True
    text_street = "Số 123 Đường Cầu Giấy, Quận Cầu Giấy, Hà Nội"
    det_street = Detection(start=0, end=len(text_street), entity_type="EXACT_ADDRESS", confidence=0.9, source="full_vietnamese_address")
    assert should_redact(det_street, policy_open_city, text=text_street) is True

    policy_open_dob = Policy(redact_dob=False)
    assert should_redact(Detection(start=0, end=10, entity_type="DOB", confidence=0.9, source="test"), policy_open_dob) is False
    assert should_redact(Detection(start=0, end=10, entity_type="PRECISE_DATE", confidence=0.9, source="test"), policy_open_dob) is False

    policy_open_gender = Policy(redact_gender=False)
    assert should_redact(Detection(start=0, end=10, entity_type="GENDER", confidence=0.9, source="test"), policy_open_gender) is False


def test_pipeline_preserves_school_when_redact_school_is_false(tmp_path: Path):
    import pymupdf

    pdf_path = tmp_path / "synthetic_education_cv.pdf"
    document = pymupdf.open()
    document.new_page().insert_text(
        (72, 72),
        "Nguyen Van A\nEmail: synthetic@example.test\nPhone: 0912345678\nEducation: HCM-UTE\nSkills: Python",
    )
    document.save(pdf_path)
    document.close()

    # With redact_school=True (default)
    _intake, _blocks, redacted_default, processing_default, _ranges, _detections = _analyze_file(
        pdf_path, Policy(redact_school=True)
    )
    assert "[SCHOOL]" in redacted_default
    assert "HCM-UTE" not in redacted_default
    assert "INDIRECT_EDUCATION_IDENTIFIER" in processing_default.risk_flags

    # With redact_school=False (recruiter wants to know the school)
    _intake, _blocks, redacted_open, processing_open, _ranges, _detections = _analyze_file(
        pdf_path, Policy(redact_school=False)
    )
    assert "HCM-UTE" in redacted_open
    assert "[FULL_NAME]" in redacted_open
    assert "[+84_PHONE]" in redacted_open
    assert "INDIRECT_EDUCATION_IDENTIFIER" not in processing_open.risk_flags

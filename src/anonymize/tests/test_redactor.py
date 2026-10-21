from cv_privacy_processor.detectors import ContextDetector, RegexDetector
from cv_privacy_processor.redactor import redact


def test_redaction_preserves_skills_and_replaces_pii():
    text = "Full name: John Smith\nEmail: john.synthetic@example.test\nSkills: Python, SQL"
    redacted, counts = redact(text, RegexDetector().detect(text) + ContextDetector().detect(text))
    assert "John Smith" not in redacted
    assert "john.synthetic@example.test" not in redacted
    assert "Python, SQL" in redacted
    assert counts["PERSON_NAME"] == 1

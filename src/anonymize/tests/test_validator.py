from cv_privacy_processor.models import ExtractedBlock, Status
from cv_privacy_processor.policy import Policy
from cv_privacy_processor.validator import quality_gate


def test_missing_ner_fails_closed_to_review():
    status, flags = quality_gate("Skills: Python", [ExtractedBlock(page=1, block_type="text", text="Skills: Python", extraction_method="pdf_text", quality=1)], Policy(), False, False)
    assert status == Status.REVIEW_REQUIRED
    assert "LOCAL_NER_UNAVAILABLE" in flags


def test_unreadable_media_cannot_be_approved():
    status, flags = quality_gate("safe", [ExtractedBlock(page=1, block_type="image", text="", extraction_method="unreadable", quality=None)], Policy(require_ner_for_auto_approval=False, require_manual_review_for_indirect_identifiers=False), True, True)
    assert status == Status.REVIEW_REQUIRED
    assert "UNREADABLE_OR_UNCOVERED_MEDIA" in flags

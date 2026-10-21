from cv_privacy_processor.detectors import ContextDetector, RegexDetector, exclude_public_tool_false_positives
from cv_privacy_processor.models import Detection


def test_bilingual_direct_identifiers_are_detected():
    text = "Họ và tên: Nguyễn Thị B\nEmail: synthetic.person@example.test\nMobile: +84 912 345 678\nDOB: 01/02/1999\nCCCD: 012345678901"
    hits = RegexDetector().detect(text) + ContextDetector().detect(text)
    types = {item.entity_type for item in hits}
    assert {"PERSON_NAME", "EMAIL", "PHONE", "DOB", "NATIONAL_ID"} <= types


def test_project_number_is_not_phone():
    hits = RegexDetector().detect("Project ID: 123456789012, Python 3.12")
    assert not any(item.entity_type == "PHONE" for item in hits)


def test_machine_learning_metric_is_not_mistaken_for_an_email():
    hits = RegexDetector().detect("Achieved 0.449 mAP@0.5 on the validation set")
    assert not any(item.entity_type == "EMAIL" for item in hits)


def test_organization_ner_false_positives_do_not_corrupt_tool_list():
    text = (
        "API testing with Postman, Swagger.\n"
        "Task tools: JIRA, Trello, Google Suite, Confuence, Test Plan, User Guide, SRS, User-story.\n"
        "Employer: Acme Tech"
    )
    detections = [
        Detection(start=text.index("Postman"), end=text.index("Postman") + 7, entity_type="ORGANIZATION", confidence=0.7, source="local_ner"),
        Detection(start=text.index("Swagger") + 1, end=text.index("Swagger") + 6, entity_type="ORGANIZATION", confidence=0.7, source="local_ner"),
        Detection(start=text.index("JIRA") + 1, end=text.index("JIRA") + 3, entity_type="ORGANIZATION", confidence=0.7, source="local_ner"),
        Detection(start=text.index("Trello"), end=text.index("Trello") + 6, entity_type="ORGANIZATION", confidence=0.7, source="local_ner"),
        Detection(start=text.index("Google Suite"), end=text.index("Google Suite") + 12, entity_type="ORGANIZATION", confidence=0.7, source="local_ner"),
        Detection(start=text.index("Confuence"), end=text.index("Confuence") + 8, entity_type="ORGANIZATION", confidence=0.7, source="local_ner"),
        Detection(start=text.index("Test Plan"), end=text.index("Test Plan") + 9, entity_type="ORGANIZATION", confidence=0.7, source="local_ner"),
        Detection(start=text.index("User Guide"), end=text.index("User Guide") + 10, entity_type="ORGANIZATION", confidence=0.7, source="local_ner"),
        Detection(start=text.index("SRS"), end=text.index("SRS") + 3, entity_type="ORGANIZATION", confidence=0.7, source="local_ner"),
        Detection(start=text.index("User-story"), end=text.index("User-story") + 10, entity_type="ORGANIZATION", confidence=0.7, source="local_ner"),
        Detection(start=text.index("Acme Tech"), end=len(text), entity_type="ORGANIZATION", confidence=0.9, source="local_ner"),
    ]
    kept = exclude_public_tool_false_positives(text, detections)
    assert len(kept) == 1
    assert text[kept[0].start:kept[0].end] == "Acme Tech"

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from evaluate_synthetic import DEFAULT_FIXTURE, evaluate_fixture


def test_synthetic_direct_pii_benchmark_reports_per_entity_metrics():
    result = evaluate_fixture(DEFAULT_FIXTURE)

    assert result["records"] == 3
    assert result["micro"]["tp"] == 9
    assert result["micro"]["fp"] == 0
    assert result["micro"]["recall"] == 1.0
    for entity_type in {"PERSON_NAME", "EMAIL", "PHONE", "DOB", "GENDER", "MARITAL_STATUS", "NATIONAL_ID"}:
        assert result["per_entity"][entity_type]["recall"] == 1.0

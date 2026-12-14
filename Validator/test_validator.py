import json
from pathlib import Path

from questionnaire_validator import (
    collect_validation_errors,
    validate_questionnaire_json,
)


def test_validator() -> None:
    base_dir = Path(__file__).resolve().parent

    valid_data = json.loads(
        (base_dir / "valid_dummy_questionnaires.json").read_text(encoding="utf-8")
    )
    invalid_data = json.loads(
        (base_dir / "invalid_dummy_questionnaires.json").read_text(encoding="utf-8")
    )

    print("VALID:", validate_questionnaire_json(valid_data))
    print("INVALID:", validate_questionnaire_json(invalid_data))
    for err in collect_validation_errors(invalid_data):
        print(f"  - [{err['pointer']}] {err['message']}")


test_validator()
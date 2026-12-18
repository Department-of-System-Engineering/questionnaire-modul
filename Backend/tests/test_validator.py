import json
from pathlib import Path
from typing import Any
import unittest

from Validator.questionnaire_validator import (
    collect_validation_errors,
    validate_questionnaire_json,
)

TESTS_DIR = Path(__file__).resolve().parent
ITEMS_POINTER = "/questionnaires/0/pages/0/items"


def _load_json(file_name: str) -> dict[str, Any]:
    """Load a dummy questionnaire JSON file from the tests folder."""
    return json.loads((TESTS_DIR / file_name).read_text(encoding="utf-8"))


class TestQuestionnaireValidator(unittest.TestCase):
    valid_data: dict[str, Any]
    invalid_data: dict[str, Any]
    invalid_errors: list[dict[str, str]]

    @classmethod
    def setUpClass(cls) -> None:
        cls.valid_data = _load_json("valid_dummy_questionnaires.json")
        cls.invalid_data = _load_json("invalid_dummy_questionnaires.json")
        cls.invalid_errors = collect_validation_errors(cls.invalid_data)

    def assert_has_error(self, pointer: str, message_part: str) -> None:
        """Assert that an error exists at the pointer with the message part."""
        matching_errors = [
            validation_error
            for validation_error in self.invalid_errors
            if validation_error["pointer"] == pointer
            and message_part in validation_error["message"]
        ]
        self.assertTrue(
            matching_errors,
            f"No error at '{pointer}' containing '{message_part}'. "
            f"Got: {self.invalid_errors}",
        )

    def test_valid_questionnaires_pass(self) -> None:
        """Test that the valid dummy data produces no errors"""
        self.assertTrue(validate_questionnaire_json(self.valid_data))
        self.assertEqual(collect_validation_errors(self.valid_data), [])

    def test_valid_questionnaires_pass_as_json_string(self) -> None:
        """Test that the valid dummy data also passes as a JSON string"""
        self.assertTrue(validate_questionnaire_json(json.dumps(self.valid_data)))

    def test_invalid_questionnaires_fail(self) -> None:
        """Test that the invalid dummy data is rejected"""
        self.assertFalse(validate_questionnaire_json(self.invalid_data))

    def test_invalid_json_syntax_is_reported(self) -> None:
        """Test that malformed JSON text yields a single syntax error"""
        errors = collect_validation_errors("{not valid json")

        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0]["pointer"], "/")
        self.assertIn("Invalid JSON syntax", errors[0]["message"])

    def test_missing_questionnaire_name_translation(self) -> None:
        """Test that a missing questionnaire name translation is reported"""
        self.assert_has_error("/questionnaires/0/name", "hu")

    def test_scale_labels_length_mismatch(self) -> None:
        """Test that labels not matching the scale values are reported"""
        self.assert_has_error(
            "/questionnaires/0/scales/scale3/labels/en",
            "does not match scale values length",
        )

    def test_likert_without_scale_fails_schema(self) -> None:
        """Test that a likert item without a scale violates the schema"""
        self.assert_has_error(
            f"{ITEMS_POINTER}/0", "'scale' is a required property"
        )

    def test_missing_item_text_translation(self) -> None:
        """Test that a missing item text translation is reported"""
        self.assert_has_error(f"{ITEMS_POINTER}/0/text", "hu")

    def test_duplicate_item_id(self) -> None:
        """Test that a duplicate item id is reported"""
        self.assert_has_error(f"{ITEMS_POINTER}/1/id", "Duplicate id 'dup_id'")

    def test_show_if_references_later_item(self) -> None:
        """Test that show_if pointing at a later item is reported"""
        self.assert_has_error(
            f"{ITEMS_POINTER}/1/show_if",
            "'later_q', which is not a previously defined item",
        )
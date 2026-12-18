from typing import Any
import unittest

from Validator.answer_validator import collect_answer_errors

_QUESTIONNAIRE_DEFINITION: dict[str, Any] = {
    "id": "answer_test",
    "version": "1.0",
    "scales": {"agree5": {"values": [1, 2, 3, 4, 5]}},
    "pages": [
        {
            "id": "page_one",
            "items": [
                {"id": "intro", "type": "info"},
                {"id": "likert_item", "type": "likert", "scale": "agree5"},
                {
                    "id": "matrix_item",
                    "type": "matrix",
                    "scale": "agree5",
                    "statements": [{"id": "first"}, {"id": "second"}],
                },
                {"id": "semantic_item", "type": "semantic_differential", "points": 7},
                {"id": "slider_item", "type": "slider", "min": 0, "max": 10, "step": 0.5},
                {"id": "slider_free_item", "type": "slider", "min": 0, "max": 10},
                {"id": "vas_item", "type": "vas"},
            ],
        },
        {
            "id": "page_two",
            "items": [
                {
                    "id": "single_item",
                    "type": "single_choice",
                    "options": [{"code": "a"}, {"code": "b"}, {"code": "c"}],
                },
                {
                    "id": "dropdown_item",
                    "type": "dropdown",
                    "options": [{"code": "low"}, {"code": "high"}],
                },
                {
                    "id": "pictorial_item",
                    "type": "pictorial",
                    "options": [{"code": "happy"}, {"code": "sad"}],
                },
                {
                    "id": "multi_item",
                    "type": "multi_choice",
                    "min_select": 1,
                    "max_select": 2,
                    "options": [{"code": "a"}, {"code": "b"}, {"code": "c"}],
                },
                {
                    "id": "ranking_item",
                    "type": "ranking",
                    "options": [{"code": "a"}, {"code": "b"}, {"code": "c"}],
                },
                {
                    "id": "integer_item",
                    "type": "numeric",
                    "integer": True,
                    "min": 0,
                    "max": 100,
                },
                {"id": "decimal_item", "type": "numeric"},
                {"id": "short_text_item", "type": "text_short", "max_length": 5},
                {"id": "long_text_item", "type": "text_long"},
                {"id": "date_item", "type": "datetime", "mode": "date"},
                {"id": "time_item", "type": "datetime", "mode": "time"},
                {"id": "datetime_item", "type": "datetime", "mode": "datetime"},
                {
                    "id": "pairwise_item",
                    "type": "pairwise",
                    "options": [{"code": "a"}, {"code": "b"}],
                    "pairs": "all",
                },
            ],
        },
    ],
}


def _answer(item_id: str, value: Any) -> dict[str, Any]:
    """Build one answer dict in the shape the endpoint passes to the verifier."""
    return {"item": item_id, "value": value}


def _errors_for(item_id: str, value: Any) -> list[dict[str, str]]:
    """Run the verifier on a single answer."""
    return collect_answer_errors(_QUESTIONNAIRE_DEFINITION, [_answer(item_id, value)])


class TestAnswerIds(unittest.TestCase):
    def test_no_answers_are_valid(self) -> None:
        """Test that an empty answer list produces no errors"""
        self.assertEqual(collect_answer_errors(_QUESTIONNAIRE_DEFINITION, []), [])

    def test_unknown_item_id_is_reported(self) -> None:
        """Test that an item id missing from the questionnaire is reported"""
        errors = _errors_for("does_not_exist", 1)

        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0]["pointer"], "/answers/0/item")
        self.assertIn("Unknown item id 'does_not_exist'", errors[0]["message"])

    def test_item_ids_are_found_on_every_page(self) -> None:
        """Test that items from both pages are accepted"""
        answers = [_answer("likert_item", 3), _answer("single_item", "a")]

        self.assertEqual(collect_answer_errors(_QUESTIONNAIRE_DEFINITION, answers), [])

    def test_duplicate_item_id_is_reported(self) -> None:
        """Test that answering the same item twice is reported at the second answer"""
        answers = [_answer("likert_item", 3), _answer("likert_item", 4)]
        errors = collect_answer_errors(_QUESTIONNAIRE_DEFINITION, answers)

        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0]["pointer"], "/answers/1/item")
        self.assertIn("answered more than once", errors[0]["message"])

    def test_skipped_answer_skips_the_value_check(self) -> None:
        """Test that a skipped answer with no value is accepted"""
        skipped_answer = {"item": "short_text_item", "value": None, "skipped": True}

        self.assertEqual(
            collect_answer_errors(_QUESTIONNAIRE_DEFINITION, [skipped_answer]), []
        )

    def test_skipped_answer_with_unknown_item_is_reported(self) -> None:
        """Test that a skipped answer still has to point at an existing item"""
        skipped_answer = {"item": "ghost", "value": None, "skipped": True}
        errors = collect_answer_errors(_QUESTIONNAIRE_DEFINITION, [skipped_answer])

        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0]["pointer"], "/answers/0/item")

    def test_unskipped_answer_with_no_value_is_rejected(self) -> None:
        """Test that skipped=False does not bypass the value check"""
        answer = {"item": "short_text_item", "value": None, "skipped": False}
        errors = collect_answer_errors(_QUESTIONNAIRE_DEFINITION, [answer])

        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0]["pointer"], "/answers/0/value")

    def test_info_item_cannot_be_answered(self) -> None:
        """Test that an info item rejects any answer"""
        errors = _errors_for("intro", "ok")

        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0]["pointer"], "/answers/0/value")
        self.assertIn("Info items cannot be answered", errors[0]["message"])

    def test_pairwise_is_not_supported_yet(self) -> None:
        """Test that pairwise answers are rejected until a value shape is defined"""
        errors = _errors_for("pairwise_item", [["a", "b"]])

        self.assertEqual(len(errors), 1)
        self.assertIn("not supported yet", errors[0]["message"])

    def test_every_problem_is_collected_with_its_own_pointer(self) -> None:
        """Test that several bad answers each produce an error at their own index"""
        answers = [
            _answer("likert_item", 9),
            _answer("single_item", "a"),
            _answer("ghost", 1),
            _answer("vas_item", 500),
        ]
        errors = collect_answer_errors(_QUESTIONNAIRE_DEFINITION, answers)

        self.assertEqual(
            sorted(validation_error["pointer"] for validation_error in errors),
            ["/answers/0/value", "/answers/2/item", "/answers/3/value"],
        )


class TestAnswerValues(unittest.TestCase):
    def assert_valid(self, item_id: str, value: Any) -> None:
        """Assert that the value is accepted for the item."""
        self.assertEqual(_errors_for(item_id, value), [], f"{item_id}: {value!r}")

    def assert_invalid(self, item_id: str, value: Any, message_part: str = "") -> None:
        """Assert that the value is rejected for the item, with the message part in the error."""
        errors = _errors_for(item_id, value)

        self.assertEqual(len(errors), 1, f"{item_id}: {value!r} -> {errors}")
        self.assertEqual(errors[0]["pointer"], "/answers/0/value")
        self.assertIn(message_part, errors[0]["message"])

    def test_likert(self) -> None:
        """Test that likert accepts only integer scale values"""
        for value in (1, 3, 5):
            with self.subTest(valid=value):
                self.assert_valid("likert_item", value)
        for value in (0, 6, 2.5, "3", True, None):
            with self.subTest(invalid=value):
                self.assert_invalid("likert_item", value, "scale values")

    def test_matrix(self) -> None:
        """Test that matrix accepts known statement ids mapped to scale values"""
        self.assert_valid("matrix_item", {"first": 1, "second": 5})
        self.assert_valid("matrix_item", {"first": 3})
        self.assert_invalid("matrix_item", [1, 2], "object")
        self.assert_invalid("matrix_item", {"third": 1}, "Unknown statement ids: third")
        self.assert_invalid("matrix_item", {"first": 9}, "Statement 'first'")

    def test_semantic_differential(self) -> None:
        """Test that semantic differential accepts integers from 1 to points"""
        for value in (1, 4, 7):
            with self.subTest(valid=value):
                self.assert_valid("semantic_item", value)
        for value in (0, 8, 3.5, "4", True):
            with self.subTest(invalid=value):
                self.assert_invalid("semantic_item", value, "between 1 and 7")

    def test_slider_range_and_step(self) -> None:
        """Test that slider answers stay in range and on the step grid"""
        for value in (0, 2.5, 10, 7):
            with self.subTest(valid=value):
                self.assert_valid("slider_item", value)
        self.assert_invalid("slider_item", 11, "between 0 and 10")
        self.assert_invalid("slider_item", -1, "between 0 and 10")
        self.assert_invalid("slider_item", "5", "between 0 and 10")
        self.assert_invalid("slider_item", 2.3, "multiple of 0.5")

    def test_slider_without_step_accepts_any_value_in_range(self) -> None:
        """Test that a slider without a step has no grid restriction"""
        self.assert_valid("slider_free_item", 2.3)

    def test_vas(self) -> None:
        """Test that VAS accepts numbers from 0 to 100"""
        for value in (0, 37.5, 100):
            with self.subTest(valid=value):
                self.assert_valid("vas_item", value)
        for value in (-1, 100.5, "50", True, float("nan")):
            with self.subTest(invalid=value):
                self.assert_invalid("vas_item", value, "between 0 and 100")

    def test_single_choice_like_items(self) -> None:
        """Test that single choice, dropdown and pictorial accept one option code"""
        self.assert_valid("single_item", "b")
        self.assert_valid("dropdown_item", "high")
        self.assert_valid("pictorial_item", "sad")
        self.assert_invalid("single_item", "z", "option codes")
        self.assert_invalid("single_item", ["a"], "option codes")
        self.assert_invalid("dropdown_item", "a", "low, high")
        self.assert_invalid("pictorial_item", 1, "happy, sad")

    def test_multi_choice(self) -> None:
        """Test that multi choice respects option codes, uniqueness and selection limits"""
        self.assert_valid("multi_item", ["a"])
        self.assert_valid("multi_item", ["a", "c"])
        self.assert_invalid("multi_item", "a", "list of option codes")
        self.assert_invalid("multi_item", [1], "list of option codes")
        self.assert_invalid("multi_item", ["a", "z"], "Unknown option codes: z")
        self.assert_invalid("multi_item", ["a", "a"], "must not repeat")
        self.assert_invalid("multi_item", [], "between 1 and 2")
        self.assert_invalid("multi_item", ["a", "b", "c"], "between 1 and 2")

    def test_ranking(self) -> None:
        """Test that ranking needs every option code exactly once, in any order"""
        self.assert_valid("ranking_item", ["c", "a", "b"])
        self.assert_invalid("ranking_item", ["a", "b"], "every option code")
        self.assert_invalid("ranking_item", ["a", "a", "b"], "every option code")
        self.assert_invalid("ranking_item", ["a", "b", "z"], "every option code")
        self.assert_invalid("ranking_item", "abc", "every option code")

    def test_numeric_integer_with_limits(self) -> None:
        """Test that an integer numeric item enforces whole numbers and min and max"""
        for value in (0, 50, 100, 7.0):
            with self.subTest(valid=value):
                self.assert_valid("integer_item", value)
        self.assert_invalid("integer_item", 1.5, "whole number")
        self.assert_invalid("integer_item", -1, "at least 0")
        self.assert_invalid("integer_item", 101, "at most 100")
        self.assert_invalid("integer_item", "5", "must be a number")
        self.assert_invalid("integer_item", True, "must be a number")

    def test_numeric_without_limits(self) -> None:
        """Test that a numeric item without flags accepts any finite number"""
        self.assert_valid("decimal_item", -1234.5)
        self.assert_invalid("decimal_item", float("inf"), "must be a number")

    def test_text_short_max_length(self) -> None:
        """Test that a short text answer is a string within max_length"""
        self.assert_valid("short_text_item", "")
        self.assert_valid("short_text_item", "12345")
        self.assert_invalid("short_text_item", "123456", "longer than 5")
        self.assert_invalid("short_text_item", 5, "must be a string")

    def test_text_long_has_no_length_limit(self) -> None:
        """Test that a long text answer accepts any string"""
        self.assert_valid("long_text_item", "x" * 10_000)
        self.assert_invalid("long_text_item", None, "must be a string")

    def test_datetime_modes(self) -> None:
        """Test that datetime answers must be ISO 8601 strings matching the mode"""
        self.assert_valid("date_item", "2026-12-18")
        self.assert_valid("time_item", "14:30:00")
        self.assert_valid("datetime_item", "2026-12-18T14:30:00")
        self.assert_invalid("date_item", "18/12/2026", "ISO 8601 date")
        self.assert_invalid("date_item", "2026-13-40", "ISO 8601 date")
        self.assert_invalid("time_item", "25:99", "ISO 8601 time")
        self.assert_invalid("datetime_item", "not a date", "ISO 8601 datetime")
        self.assert_invalid("date_item", 20261218, "ISO 8601 string")

    def test_missing_value_is_rejected(self) -> None:
        """Test that an answer without a value key fails the type check"""
        errors = collect_answer_errors(
            _QUESTIONNAIRE_DEFINITION, [{"item": "likert_item"}]
        )

        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0]["pointer"], "/answers/0/value")


if __name__ == "__main__":
    unittest.main()
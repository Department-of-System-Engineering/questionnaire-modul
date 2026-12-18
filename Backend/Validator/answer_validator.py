import math
from collections.abc import Callable
from datetime import date, datetime, time
from typing import Any

_ValueChecker = Callable[[dict[str, Any], dict[str, Any], Any], str | None]

_DATETIME_PARSERS: dict[str, Callable[[str], object]] = {
    "date": date.fromisoformat,
    "time": time.fromisoformat,
    "datetime": datetime.fromisoformat,
}
_VAS_MINIMUM = 0
_VAS_MAXIMUM = 100


def _is_integer(value: Any) -> bool:
    """Return True for int values, excluding bool."""
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value: Any) -> bool:
    """Return True for finite int and float values, excluding bool."""
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def _option_codes(item: dict[str, Any]) -> list[str]:
    """Return the option codes of an item."""
    return [option["code"] for option in item["options"]]


def _check_scale_member(value: Any, allowed_values: list[int]) -> str | None:
    """Check that a value is one of the integer values of a scale."""
    if not _is_integer(value) or value not in allowed_values:
        return f"Value must be one of the scale values: {allowed_values}"
    return None


def _check_likert(item: dict[str, Any], scales: dict[str, Any], value: Any) -> str | None:
    """Check a likert answer against the item's scale."""
    return _check_scale_member(value, scales[item["scale"]]["values"])


def _check_matrix(item: dict[str, Any], scales: dict[str, Any], value: Any) -> str | None:
    """Check a matrix answer: statement ids mapped to scale values."""
    if not isinstance(value, dict):
        return "Value must be an object mapping statement ids to scale values"
    statement_ids = {statement["id"] for statement in item["statements"]}
    unknown_ids = sorted(set(value) - statement_ids)
    if unknown_ids:
        return f"Unknown statement ids: {', '.join(unknown_ids)}"
    allowed_values = scales[item["scale"]]["values"]
    for statement_id, statement_value in value.items():
        error_message = _check_scale_member(statement_value, allowed_values)
        if error_message:
            return f"Statement '{statement_id}': {error_message}"
    return None


def _check_semantic_differential(
    item: dict[str, Any], scales: dict[str, Any], value: Any
) -> str | None:
    """Check a semantic differential answer: an integer from 1 to points."""
    if not _is_integer(value) or not 1 <= value <= item["points"]:
        return f"Value must be an integer between 1 and {item['points']}"
    return None


def _check_slider(item: dict[str, Any], scales: dict[str, Any], value: Any) -> str | None:
    """Check a slider answer: within min and max, on the step grid."""
    if not _is_number(value) or not item["min"] <= value <= item["max"]:
        return f"Value must be a number between {item['min']} and {item['max']}"
    step = item.get("step")
    if step is None:
        return None
    steps_from_minimum = (value - item["min"]) / step
    if not math.isclose(steps_from_minimum, round(steps_from_minimum), abs_tol=1e-9):
        return f"Value must be a multiple of {step} counted from {item['min']}"
    return None


def _check_vas(item: dict[str, Any], scales: dict[str, Any], value: Any) -> str | None:
    """Check a visual analogue scale answer: a number from 0 to 100."""
    if not _is_number(value) or not _VAS_MINIMUM <= value <= _VAS_MAXIMUM:
        return f"Value must be a number between {_VAS_MINIMUM} and {_VAS_MAXIMUM}"
    return None


def _check_single_choice(item: dict[str, Any], scales: dict[str, Any], value: Any) -> str | None:
    """Check a single choice answer: one option code."""
    codes = _option_codes(item)
    if not isinstance(value, str) or value not in codes:
        return f"Value must be one of the option codes: {', '.join(codes)}"
    return None


def _check_multi_choice(item: dict[str, Any], scales: dict[str, Any], value: Any) -> str | None:
    """Check a multi choice answer: unique option codes within the selection limits."""
    codes = _option_codes(item)
    if not isinstance(value, list) or not all(isinstance(code, str) for code in value):
        return "Value must be a list of option codes"
    unknown_codes = sorted(set(value) - set(codes))
    if unknown_codes:
        return f"Unknown option codes: {', '.join(unknown_codes)}"
    if len(set(value)) != len(value):
        return "Option codes must not repeat"
    minimum = item.get("min_select", 0)
    maximum = item.get("max_select", len(codes))
    if not minimum <= len(value) <= maximum:
        return f"Select between {minimum} and {maximum} options"
    return None


def _check_ranking(item: dict[str, Any], scales: dict[str, Any], value: Any) -> str | None:
    """Check a ranking answer: every option code exactly once."""
    codes = _option_codes(item)
    if (
        not isinstance(value, list)
        or not all(isinstance(code, str) for code in value)
        or sorted(value) != sorted(codes)
    ):
        return f"Value must list every option code exactly once: {', '.join(codes)}"
    return None


def _check_numeric(item: dict[str, Any], scales: dict[str, Any], value: Any) -> str | None:
    """Check a numeric answer against the integer flag and the min and max limits."""
    if not _is_number(value):
        return "Value must be a number"
    if item.get("integer") and not float(value).is_integer():
        return "Value must be a whole number"
    minimum = item.get("min")
    maximum = item.get("max")
    if minimum is not None and value < minimum:
        return f"Value must be at least {minimum}"
    if maximum is not None and value > maximum:
        return f"Value must be at most {maximum}"
    return None


def _check_text(item: dict[str, Any], scales: dict[str, Any], value: Any) -> str | None:
    """Check a text answer: a string within max_length."""
    if not isinstance(value, str):
        return "Value must be a string"
    max_length = item.get("max_length")
    if max_length is not None and len(value) > max_length:
        return f"Value is longer than {max_length} characters"
    return None


def _check_datetime(item: dict[str, Any], scales: dict[str, Any], value: Any) -> str | None:
    """Check a datetime answer: an ISO 8601 string matching the item's mode."""
    if not isinstance(value, str):
        return "Value must be an ISO 8601 string"
    try:
        _DATETIME_PARSERS[item["mode"]](value)
    except ValueError:
        return f"Value must be an ISO 8601 {item['mode']} string"
    return None


_VALUE_CHECKERS: dict[str, _ValueChecker] = {
    "likert": _check_likert,
    "matrix": _check_matrix,
    "semantic_differential": _check_semantic_differential,
    "slider": _check_slider,
    "vas": _check_vas,
    "pictorial": _check_single_choice,
    "single_choice": _check_single_choice,
    "dropdown": _check_single_choice,
    "multi_choice": _check_multi_choice,
    "ranking": _check_ranking,
    "numeric": _check_numeric,
    "text_short": _check_text,
    "text_long": _check_text,
    "datetime": _check_datetime,
}


def _check_value(item: dict[str, Any], scales: dict[str, Any], value: Any) -> str | None:
    """Return an error message if the value does not fit the item type, else None."""
    if item["type"] == "info":
        return "Info items cannot be answered"
    checker = _VALUE_CHECKERS.get(item["type"])
    if checker is None:
        return f"Answers for item type '{item['type']}' are not supported yet"
    return checker(item, scales, value)


def _index_items(definition: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Map every item id of the questionnaire to its item definition."""
    return {
        item["id"]: item
        for page in definition["pages"]
        for item in page["items"]
    }


def _find_duplicate_errors(answers: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Report every answer whose item id was already answered earlier in the list."""
    seen_item_ids: set[str] = set()
    errors: list[dict[str, str]] = []
    for answer_index, answer in enumerate(answers):
        item_id = answer["item"]
        if item_id in seen_item_ids:
            errors.append({
                "pointer": f"/answers/{answer_index}/item",
                "message": f"Item '{item_id}' is answered more than once",
            })
        seen_item_ids.add(item_id)
    return errors


def _check_answer(
    answer: dict[str, Any],
    answer_index: int,
    items_by_id: dict[str, dict[str, Any]],
    scales: dict[str, Any],
) -> list[dict[str, str]]:
    """Check one answer's item id and value."""
    pointer = f"/answers/{answer_index}"
    item = items_by_id.get(answer["item"])
    if item is None:
        return [{
            "pointer": f"{pointer}/item",
            "message": f"Unknown item id '{answer['item']}'",
        }]
    if answer.get("skipped"):
        return []
    error_message = _check_value(item, scales, answer.get("value"))
    if error_message is None:
        return []
    return [{"pointer": f"{pointer}/value", "message": error_message}]


def collect_answer_errors(
    definition: dict[str, Any], answers: list[dict[str, Any]]
) -> list[dict[str, str]]:
    """Check submitted answers against the questionnaire definition they belong to.

    Args:
        definition: The full questionnaire definition stored for the response's version.
        answers: Submitted answers, each a dict with `item` and `value`; the value of a
            skipped answer is not checked.
    Returns:
        Error dicts with `pointer` and `message`; empty if every answer is valid.
    """
    items_by_id = _index_items(definition)
    scales = definition.get("scales", {})
    errors = _find_duplicate_errors(answers)
    for answer_index, answer in enumerate(answers):
        errors.extend(_check_answer(answer, answer_index, items_by_id, scales))
    return errors
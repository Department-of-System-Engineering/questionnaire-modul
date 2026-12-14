import json
from pathlib import Path
import re
from typing import Any
from dataclasses import dataclass, field


from jsonschema import Draft202012Validator


_SCHEMA_PATH = Path(__file__).resolve().parent / "schema.json"


def _load_schema(schema_path: Path) -> dict[str, Any]:
    """Load the questionnaire JSON Schema definition from disk."""
    with schema_path.open(encoding="utf-8") as schema_file:
        return json.load(schema_file)


QUESTIONNAIRE_SCHEMA: dict[str, Any] = _load_schema(_SCHEMA_PATH)

_VALIDATOR = Draft202012Validator(QUESTIONNAIRE_SCHEMA)
_IDENTIFIER_TOKEN_PATTERN = re.compile(r"\b[a-z][a-z0-9_]*\b")


def _format_pointer(parts: list[str | int]) -> str:
    """Convert path segments into a RFC 6901 JSON Pointer string."""
    if not parts:
        return "/"
    escaped_parts = [
        str(part).replace("~", "~0").replace("/", "~1")
        for part in parts
    ]
    return "/" + "/".join(escaped_parts)


def _validate_localized_text(
    text_obj: Any,
    languages: set[str],
    pointer_parts: list[str | int],
    errors: list[dict[str, str]],
) -> None:
    """Check that a localized text mapping covers all required questionnaire languages."""
    if not isinstance(text_obj, dict):
        return
    missing_langs = sorted(languages - set(text_obj.keys()))
    if missing_langs:
        errors.append({
            "pointer": _format_pointer(pointer_parts),
            "message": f"Missing translations for languages: {', '.join(missing_langs)}",
        })


def _extract_referenced_item_ids(condition: str) -> list[str]:
    """Extract candidate item identifiers referenced inside a show_if expression."""
    tokens = _IDENTIFIER_TOKEN_PATTERN.findall(condition)
    # Exclude common logical keywords if present in expressions
    keywords = {"and", "or", "not", "true", "false", "null"}
    return [token for token in tokens if token not in keywords]


@dataclass
class _QuestionnaireContext:
    """Mutable state shared by the semantic checks of one questionnaire."""

    languages: set[str]
    scale_names: set[str]
    errors: list[dict[str, str]]
    seen_ids: set[str] = field(default_factory=set)
    seen_item_ids_before: set[str] = field(default_factory=set)


def _parse_payload(payload: dict[str, Any] | str) -> Any:
    """Return the payload as parsed data, decoding it first if it is a JSON string."""
    if isinstance(payload, str):
        return json.loads(payload)
    return payload


def _collect_schema_errors(data: Any) -> list[dict[str, str]]:
    """Validate the data against the JSON Schema (draft 2020-12)."""
    schema_errors = sorted(
        _VALIDATOR.iter_errors(data),
        key=lambda schema_error: list(schema_error.path),
    )
    return [
        {
            "pointer": _format_pointer(list(schema_error.path)),
            "message": schema_error.message,
        }
        for schema_error in schema_errors
    ]


def _register_id(
    identifier: Any,
    parent_pointer: list[str | int],
    context: _QuestionnaireContext,
) -> None:
    """Record an id and report it if it was already used within the questionnaire."""
    if not isinstance(identifier, str):
        return
    if identifier in context.seen_ids:
        context.errors.append({
            "pointer": _format_pointer([*parent_pointer, "id"]),
            "message": f"Duplicate id '{identifier}' within questionnaire",
        })
    else:
        context.seen_ids.add(identifier)


def _check_scales(
    scales: Any,
    questionnaire_pointer: list[str | int],
    errors: list[dict[str, str]],
) -> set[str]:
    """Check that label lists match the scale values and return the defined scale names."""
    if not isinstance(scales, dict):
        return set()

    for scale_name, scale_definition in scales.items():
        if not isinstance(scale_definition, dict):
            continue
        values = scale_definition.get("values")
        labels = scale_definition.get("labels")
        if not isinstance(values, list) or not isinstance(labels, dict):
            continue

        scale_pointer = [*questionnaire_pointer, "scales", scale_name]
        for language_code, language_labels in labels.items():
            if isinstance(language_labels, list) and len(language_labels) != len(values):
                errors.append({
                    "pointer": _format_pointer([*scale_pointer, "labels", language_code]),
                    "message": (
                        f"Labels length ({len(language_labels)}) does not match "
                        f"scale values length ({len(values)})"
                    ),
                })
    return set(scales.keys())


def _check_item_translations(
    item: dict[str, Any],
    item_pointer: list[str | int],
    context: _QuestionnaireContext,
) -> None:
    """Check translations of the item text, sides, anchors and options."""
    if not context.languages:
        return

    for key in ("text", "left", "right"):
        if key in item:
            _validate_localized_text(
                item[key], context.languages, [*item_pointer, key], context.errors
            )

    anchors = item.get("anchors")
    if isinstance(anchors, list):
        for anchor_index, anchor_text in enumerate(anchors):
            _validate_localized_text(
                anchor_text,
                context.languages,
                [*item_pointer, "anchors", anchor_index],
                context.errors,
            )

    options = item.get("options")
    if isinstance(options, list):
        for option_index, option in enumerate(options):
            if isinstance(option, dict) and "text" in option:
                _validate_localized_text(
                    option["text"],
                    context.languages,
                    [*item_pointer, "options", option_index, "text"],
                    context.errors,
                )


def _check_statements(
    item: dict[str, Any],
    item_pointer: list[str | int],
    context: _QuestionnaireContext,
) -> None:
    """Check id uniqueness and translations of the statements of an item."""
    statements = item.get("statements")
    if not isinstance(statements, list):
        return

    for statement_index, statement in enumerate(statements):
        if not isinstance(statement, dict):
            continue
        statement_pointer = [*item_pointer, "statements", statement_index]
        _register_id(statement.get("id"), statement_pointer, context)
        if "text" in statement and context.languages:
            _validate_localized_text(
                statement["text"],
                context.languages,
                [*statement_pointer, "text"],
                context.errors,
            )


def _check_scale_reference(
    item: dict[str, Any],
    item_pointer: list[str | int],
    context: _QuestionnaireContext,
) -> None:
    """Check that the scale referenced by an item exists in the questionnaire."""
    scale_reference = item.get("scale")
    if isinstance(scale_reference, str) and scale_reference not in context.scale_names:
        context.errors.append({
            "pointer": _format_pointer([*item_pointer, "scale"]),
            "message": f"Referenced scale '{scale_reference}' does not exist in questionnaire scales",
        })


def _check_show_if(
    item: dict[str, Any],
    item_pointer: list[str | int],
    context: _QuestionnaireContext,
) -> None:
    """Check that show_if only references items defined earlier in the questionnaire."""
    show_if = item.get("show_if")
    if not isinstance(show_if, str):
        return

    for referenced_id in _extract_referenced_item_ids(show_if):
        if referenced_id not in context.seen_item_ids_before:
            context.errors.append({
                "pointer": _format_pointer([*item_pointer, "show_if"]),
                "message": (
                    f"show_if references '{referenced_id}', which is not a previously defined item"
                ),
            })


def _check_item(
    item: dict[str, Any],
    item_pointer: list[str | int],
    context: _QuestionnaireContext,
) -> None:
    """Run all semantic checks on a single item."""
    item_id = item.get("id")
    _register_id(item_id, item_pointer, context)
    _check_item_translations(item, item_pointer, context)
    _check_statements(item, item_pointer, context)
    _check_scale_reference(item, item_pointer, context)
    _check_show_if(item, item_pointer, context)

    # Mark the item as seen only after its own show_if was checked (no self-reference)
    if isinstance(item_id, str):
        context.seen_item_ids_before.add(item_id)


def _check_page(
    page: dict[str, Any],
    page_pointer: list[str | int],
    context: _QuestionnaireContext,
) -> None:
    """Check the page id and all items of a page."""
    _register_id(page.get("id"), page_pointer, context)

    items = page.get("items")
    if not isinstance(items, list):
        return

    for item_index, item in enumerate(items):
        if isinstance(item, dict):
            _check_item(item, [*page_pointer, "items", item_index], context)


def _collect_questionnaire_errors(
    questionnaire: dict[str, Any],
    questionnaire_pointer: list[str | int],
) -> list[dict[str, str]]:
    """Run the post-schema semantic checks on one questionnaire."""
    errors: list[dict[str, str]] = []

    raw_languages = questionnaire.get("languages")
    languages = set(raw_languages) if isinstance(raw_languages, list) else set()

    if "name" in questionnaire and languages:
        _validate_localized_text(
            questionnaire["name"],
            languages,
            [*questionnaire_pointer, "name"],
            errors,
        )

    scale_names = _check_scales(questionnaire.get("scales"), questionnaire_pointer, errors)
    context = _QuestionnaireContext(
        languages=languages,
        scale_names=scale_names,
        errors=errors,
    )

    pages = questionnaire.get("pages")
    if isinstance(pages, list):
        for page_index, page in enumerate(pages):
            if isinstance(page, dict):
                _check_page(page, [*questionnaire_pointer, "pages", page_index], context)

    return errors


def collect_validation_errors(payload: dict[str, Any] | str) -> list[dict[str, str]]:
    """Run JSON Schema (draft 2020-12) and post-schema semantic checks.
    Returns a list of error dicts containing `pointer` (JSON Pointer) and `message`.
    """
    try:
        data = _parse_payload(payload)
    except json.JSONDecodeError as decode_error:
        return [{
            "pointer": "/",
            "message": f"Invalid JSON syntax: {decode_error.msg}",
        }]

    errors = _collect_schema_errors(data)

    # Without a valid questionnaires list there is nothing to walk semantically
    if not isinstance(data, dict) or not isinstance(data.get("questionnaires"), list):
        return errors

    for questionnaire_index, questionnaire in enumerate(data["questionnaires"]):
        if isinstance(questionnaire, dict):
            errors.extend(
                _collect_questionnaire_errors(
                    questionnaire, ["questionnaires", questionnaire_index]
                )
            )

    return errors


def validate_questionnaire_json(payload: dict[str, Any] | str) -> bool:
    """Validate a questionnaire JSON/dict structure and return True if valid."""
    return len(collect_validation_errors(payload)) == 0
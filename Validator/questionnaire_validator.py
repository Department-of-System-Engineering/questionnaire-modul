import json
from pathlib import Path
import re
from typing import Any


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


def collect_validation_errors(payload: dict[str, Any] | str) -> list[dict[str, str]]:
    """Run JSON Schema (draft 2020-12) and post-schema semantic checks.

    Returns a list of error dicts containing `pointer` (JSON Pointer) and `message`.
    """
    errors: list[dict[str, str]] = []

    if isinstance(payload, str):
        try:
            data = json.loads(payload)
        except json.JSONDecodeError as exc:
            return [{
                "pointer": "/",
                "message": f"Invalid JSON syntax: {exc.msg}",
            }]
    else:
        data = payload

    # 1. JSON Schema (draft 2020-12) validation
    schema_errors = sorted(_VALIDATOR.iter_errors(data), key=lambda err: list(err.path))
    for err in schema_errors:
        errors.append({
            "pointer": _format_pointer(list(err.path)),
            "message": err.message,
        })

    # If top-level questionnaires list is not a valid list, stop before semantic walk
    if not isinstance(data, dict) or not isinstance(data.get("questionnaires"), list):
        return errors

    # 2. Post-schema semantic rules per questionnaire
    for q_idx, questionnaire in enumerate(data["questionnaires"]):
        if not isinstance(questionnaire, dict):
            continue

        q_pointer: list[str | int] = ["questionnaires", q_idx]
        raw_languages = questionnaire.get("languages")
        languages = set(raw_languages) if isinstance(raw_languages, list) else set()

        # Check questionnaire name translations
        if "name" in questionnaire and languages:
            _validate_localized_text(
                questionnaire["name"],
                languages,
                [*q_pointer, "name"],
                errors,
            )

        # Check scales and label lengths
        scales = questionnaire.get("scales")
        scale_names: set[str] = set()
        if isinstance(scales, dict):
            scale_names = set(scales.keys())
            for scale_name, scale_def in scales.items():
                if not isinstance(scale_def, dict):
                    continue
                scale_pointer = [*q_pointer, "scales", scale_name]
                values = scale_def.get("values")
                labels = scale_def.get("labels")
                if isinstance(values, list) and isinstance(labels, dict):
                    expected_len = len(values)
                    for lang_code, lang_labels in labels.items():
                        if isinstance(lang_labels, list) and len(lang_labels) != expected_len:
                            errors.append({
                                "pointer": _format_pointer([*scale_pointer, "labels", lang_code]),
                                "message": (
                                    f"Labels length ({len(lang_labels)}) does not match "
                                    f"scale values length ({expected_len})"
                                ),
                            })

        # Track unique IDs and previously seen item IDs within this questionnaire
        seen_ids: set[str] = set()
        seen_item_ids_before: set[str] = set()

        pages = questionnaire.get("pages")
        if not isinstance(pages, list):
            continue

        for p_idx, page in enumerate(pages):
            if not isinstance(page, dict):
                continue

            page_pointer = [*q_pointer, "pages", p_idx]
            page_id = page.get("id")
            if isinstance(page_id, str):
                if page_id in seen_ids:
                    errors.append({
                        "pointer": _format_pointer([*page_pointer, "id"]),
                        "message": f"Duplicate id '{page_id}' within questionnaire",
                    })
                else:
                    seen_ids.add(page_id)

            items = page.get("items")
            if not isinstance(items, list):
                continue

            for i_idx, item in enumerate(items):
                if not isinstance(item, dict):
                    continue

                item_pointer = [*page_pointer, "items", i_idx]
                item_id = item.get("id")

                if isinstance(item_id, str):
                    if item_id in seen_ids:
                        errors.append({
                            "pointer": _format_pointer([*item_pointer, "id"]),
                            "message": f"Duplicate id '{item_id}' within questionnaire",
                        })
                    else:
                        seen_ids.add(item_id)

                # Item text translations
                if "text" in item and languages:
                    _validate_localized_text(
                        item["text"],
                        languages,
                        [*item_pointer, "text"],
                        errors,
                    )

                # Left / right translations (semantic_differential)
                for side in ("left", "right"):
                    if side in item and languages:
                        _validate_localized_text(
                            item[side],
                            languages,
                            [*item_pointer, side],
                            errors,
                        )

                # Anchors translations (slider / vas)
                anchors = item.get("anchors")
                if isinstance(anchors, list) and languages:
                    for a_idx, anchor_text in enumerate(anchors):
                        _validate_localized_text(
                            anchor_text,
                            languages,
                            [*item_pointer, "anchors", a_idx],
                            errors,
                        )

                # Options translations and statement IDs/translations
                options = item.get("options")
                if isinstance(options, list) and languages:
                    for o_idx, option in enumerate(options):
                        if isinstance(option, dict) and "text" in option:
                            _validate_localized_text(
                                option["text"],
                                languages,
                                [*item_pointer, "options", o_idx, "text"],
                                errors,
                            )

                statements = item.get("statements")
                if isinstance(statements, list):
                    for s_idx, statement in enumerate(statements):
                        if not isinstance(statement, dict):
                            continue
                        stmt_pointer = [*item_pointer, "statements", s_idx]
                        stmt_id = statement.get("id")
                        if isinstance(stmt_id, str):
                            if stmt_id in seen_ids:
                                errors.append({
                                    "pointer": _format_pointer([*stmt_pointer, "id"]),
                                    "message": f"Duplicate id '{stmt_id}' within questionnaire",
                                })
                            else:
                                seen_ids.add(stmt_id)
                        if "text" in statement and languages:
                            _validate_localized_text(
                                statement["text"],
                                languages,
                                [*stmt_pointer, "text"],
                                errors,
                            )

                # Scale reference check
                scale_ref = item.get("scale")
                if isinstance(scale_ref, str) and scale_ref not in scale_names:
                    errors.append({
                        "pointer": _format_pointer([*item_pointer, "scale"]),
                        "message": f"Referenced scale '{scale_ref}' does not exist in questionnaire scales",
                    })

                # show_if check: must reference an existing, earlier item
                show_if = item.get("show_if")
                if isinstance(show_if, str):
                    referenced_ids = _extract_referenced_item_ids(show_if)
                    for ref_id in referenced_ids:
                        if ref_id not in seen_item_ids_before:
                            errors.append({
                                "pointer": _format_pointer([*item_pointer, "show_if"]),
                                "message": (
                                    f"show_if references '{ref_id}', which is not a previously defined item"
                                ),
                            })

                # Mark item as seen AFTER checking its own show_if (cannot self-reference)
                if isinstance(item_id, str):
                    seen_item_ids_before.add(item_id)

    return errors


def validate_questionnaire_json(payload: dict[str, Any] | str) -> bool:
    """Validate a questionnaire JSON/dict structure and return True if valid."""
    return len(collect_validation_errors(payload)) == 0
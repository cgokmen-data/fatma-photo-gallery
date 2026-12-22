"""Load tag rules and merge tags from metadata, paths, and local rules."""

from __future__ import annotations

import json
import unicodedata
from pathlib import Path
from typing import TypedDict


DEFAULT_TAGS_PATH = Path(__file__).resolve().with_name("tags.json")
EMPTY_TAG_RULES = {"by_folder": {}, "by_file": {}}
TURKISH_ALPHABET = "abcçdefgğhıijklmnoöprsştuüvyz"
TURKISH_RANK = {character: index for index, character in enumerate(TURKISH_ALPHABET)}


class TagRules(TypedDict):
    by_folder: dict[str, list[str]]
    by_file: dict[str, list[str]]


def _identity(value: str) -> str:
    normalized = unicodedata.normalize("NFC", value.strip())
    normalized = normalized.translate(str.maketrans({"I": "ı", "İ": "i"}))
    return unicodedata.normalize("NFC", normalized.casefold())


def _path_key(value: str) -> str:
    path = value.strip().replace("\\", "/").strip("/")
    parts = path.split("/")
    if not path or any(part in {"", ".", ".."} for part in parts):
        raise ValueError(f"Invalid relative path in tag rules: {value!r}")
    return "/".join(_identity(part) for part in parts)


def _normalize_mapping(value: object, name: str) -> dict[str, list[str]]:
    if not isinstance(value, dict):
        raise ValueError(f"Tag rule {name!r} must be a JSON object.")

    normalized: dict[str, list[str]] = {}
    for key, raw_tags in value.items():
        if not isinstance(key, str):
            raise ValueError(f"Keys in tag rule {name!r} must be strings.")
        match_key = _path_key(key)
        if isinstance(raw_tags, str):
            raw_tags = [raw_tags]
        if not isinstance(raw_tags, list) or not all(
            isinstance(tag, str) for tag in raw_tags
        ):
            raise ValueError(
                f"Tag values for {name!r} key {key!r} must be strings or a list of strings."
            )
        normalized.setdefault(match_key, []).extend(
            tag.strip() for tag in raw_tags if tag.strip()
        )
    return normalized


def load_tag_rules(path: Path | None = None) -> TagRules:
    """Load tag rules, creating an empty example file when none exists."""
    config_path = path or DEFAULT_TAGS_PATH
    if not config_path.exists():
        config_path.write_text(
            json.dumps(EMPTY_TAG_RULES, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    try:
        raw_rules = json.loads(config_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"Invalid JSON in tag rules file {config_path}: {error}") from error
    if not isinstance(raw_rules, dict):
        raise ValueError(f"Tag rules file must contain a JSON object: {config_path}")

    return {
        "by_folder": _normalize_mapping(raw_rules.get("by_folder", {}), "by_folder"),
        "by_file": _normalize_mapping(raw_rules.get("by_file", {}), "by_file"),
    }


def _turkish_sort_key(value: str) -> tuple[int, ...]:
    return tuple(
        TURKISH_RANK.get(character, len(TURKISH_ALPHABET) + ord(character))
        for character in _identity(value)
    )


def sort_unique_tags(values: list[str] | tuple[str, ...]) -> list[str]:
    """Deduplicate tags by Turkish case-folded identity and sort them."""
    unique: dict[str, str] = {}
    for value in values:
        if not isinstance(value, str):
            raise ValueError("Photo tags must be strings.")
        tag = unicodedata.normalize("NFC", value.strip())
        if tag:
            unique.setdefault(_identity(tag), tag)
    return sorted(unique.values(), key=_turkish_sort_key)


def tags_for_photo(
    exif_keywords: list[str],
    relative_path: Path,
    rules: TagRules,
) -> list[str]:
    """Combine image keywords, each source folder, and matching custom rules."""
    folder_parts = relative_path.parts[:-1]
    tags = [*exif_keywords, *folder_parts]
    folder_keys: list[str] = []
    for index, part in enumerate(folder_parts, start=1):
        folder_keys.append("/".join(folder_parts[:index]))
        folder_keys.append(part)
    for key in folder_keys:
        tags.extend(rules["by_folder"].get(_path_key(key), []))

    file_keys = (relative_path.as_posix(), relative_path.name)
    for key in file_keys:
        tags.extend(rules["by_file"].get(_path_key(key), []))

    return sort_unique_tags(tags)

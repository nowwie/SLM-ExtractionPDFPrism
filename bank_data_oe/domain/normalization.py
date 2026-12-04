import re
import unicodedata
from typing import Any

DESCRIPTION_FIELDS = ("description", "uraian", "nama_item", "nama_komponen", "item_name")
UNIT_FIELDS = ("unit", "satuan", "unit_of_measure")


def _first_value(item: dict[str, Any], fields: tuple[str, ...]) -> Any:
    for field in fields:
        value = item.get(field)
        if value is not None and str(value).strip():
            return value
    return None


def normalize_text(value: Any) -> str:
    """Normalize text without removing meaningful numbers or technical terms."""
    if value is None:
        return ""
    text = unicodedata.normalize("NFKC", str(value)).lower()
    text = text.replace("\u00a0", " ")
    text = re.sub(r"[\r\n\t]+", " ", text)
    text = re.sub(r"[^\w\s./%-]", " ", text, flags=re.UNICODE)
    return re.sub(r"\s+", " ", text).strip()


_UNIT_ALIASES = {
    "buah": "unit", "bh": "unit", "pcs": "unit", "piece": "unit",
    "meter": "m", "mtr": "m", "m'": "m",
    "m2": "m2", "m²": "m2", "meter persegi": "m2",
    "m3": "m3", "m³": "m3", "meter kubik": "m3",
    "kilogram": "kg", "kilo gram": "kg",
    "liter": "l", "ltr": "l",
    "set": "set", "ls": "ls", "lot": "lot",
}


def normalize_unit(value: Any) -> str:
    if value is None:
        return ""
    unit = normalize_text(value).replace(" ", "")
    # Check aliases with spaces separately before compact fallback.
    spaced = normalize_text(value)
    if spaced in _UNIT_ALIASES:
        return _UNIT_ALIASES[spaced]
    return _UNIT_ALIASES.get(unit, unit)


def normalize_item(item: dict[str, Any]) -> dict[str, Any]:
    """Return a copy; original source fields are retained unchanged."""
    result = dict(item)
    description = _first_value(item, DESCRIPTION_FIELDS)
    unit = _first_value(item, UNIT_FIELDS)
    result["normalized_description"] = normalize_text(description)
    result["normalized_unit"] = normalize_unit(unit)
    return result

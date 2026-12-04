from typing import Any

DESCRIPTION_FIELDS = ("description", "uraian", "nama_item", "nama_komponen", "item_name")
UNIT_FIELDS = ("unit", "satuan", "unit_of_measure")
PRICE_FIELDS = (
    "unit_price", "harga_satuan", "oe_per_unit", "material_price",
    "services_price", "total_price", "harga"
)


def _has_value(item: dict[str, Any], fields: tuple[str, ...]) -> bool:
    return any(item.get(key) is not None and str(item.get(key)).strip() for key in fields)


def _numeric_value(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    # Do not guess Indonesian/English separators; ambiguous strings need review.
    try:
        return float(str(value).strip().replace(",", "."))
    except (TypeError, ValueError):
        return None


def assess_quality(item: dict[str, Any]) -> dict[str, Any]:
    issues: list[str] = []
    warnings: list[str] = []

    if not _has_value(item, DESCRIPTION_FIELDS):
        issues.append("missing_description")
    if not _has_value(item, UNIT_FIELDS):
        issues.append("missing_unit")

    for field in PRICE_FIELDS:
        if field not in item or item[field] is None or str(item[field]).strip() == "":
            continue
        parsed = _numeric_value(item[field])
        if parsed is None:
            warnings.append(f"non_numeric_price:{field}")
        elif parsed < 0:
            warnings.append(f"negative_price:{field}")

    if issues:
        status = "INCOMPLETE"
    elif warnings:
        status = "NEEDS_REVIEW"
    else:
        status = "COMPLETE"

    result = dict(item)
    result["quality_status"] = status
    result["quality_issues"] = issues
    result["quality_warnings"] = warnings
    return result


def assess_many(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [assess_quality(item) for item in items]

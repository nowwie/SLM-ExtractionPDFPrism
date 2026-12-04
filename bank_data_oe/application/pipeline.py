from typing import Any

from bank_data_oe.domain.normalization import normalize_item
from bank_data_oe.domain.quality import assess_quality


def process_historical_oe(items: list[dict[str, Any]]) -> dict[str, Any]:
    """Normalize and validate historical OE rows without mutating source records."""
    processed = [assess_quality(normalize_item(item)) for item in items]
    counts = {"COMPLETE": 0, "INCOMPLETE": 0, "NEEDS_REVIEW": 0}
    for item in processed:
        counts[item["quality_status"]] += 1

    return {
        "total_items": len(processed),
        "quality_summary": counts,
        "items": processed,
    }

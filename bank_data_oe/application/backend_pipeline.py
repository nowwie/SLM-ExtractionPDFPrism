"""Menjalankan pipeline AI terhadap data historis yang diambil dari backend."""
from typing import Any

from bank_data_oe.application.pipeline import process_historical_oe, process_items
from bank_data_oe.infrastructure.backend_client import BackendBankDataOEClient


async def process_backend_historical_oe() -> dict[str, Any]:
    client = BackendBankDataOEClient()
    source_items = await client.fetch_published_items()

    # Pertahankan metadata sumber untuk traceability.
    pipeline_input = [
        {
            "id": item["id"],
            "description": item["description"],
            "unit": item["unit"],
            "material": item.get("material"),
            "services": item.get("services"),
            "function_name": item.get("function_name"),
            "period": item.get("period"),
            "document_name": item.get("document_name"),
            "location": item.get("location"),
            "source": "HISTORICAL_OE",
        }
        for item in source_items
    ]
    processed = process_historical_oe(pipeline_input)
    return {"source_count": len(source_items), "results": processed}

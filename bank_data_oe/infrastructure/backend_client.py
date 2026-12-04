"""Client untuk mengambil OE Historis PUBLISHED dari PRISM backend."""
import os
from typing import Any

import httpx


class BackendBankDataOEClient:
    def __init__(self) -> None:
        self.base_url = os.getenv("PRISM_BACKEND_URL", "").rstrip("/")
        self.api_key = os.getenv("PRISM_BANK_DATA_API_KEY", "")
        if not self.base_url or not self.api_key:
            raise RuntimeError("PRISM_BACKEND_URL dan PRISM_BANK_DATA_API_KEY wajib diatur")

    async def fetch_published_items(self) -> list[dict[str, Any]]:
        headers = {"X-PRISM-AI-KEY": self.api_key}
        async with httpx.AsyncClient(
            base_url=self.base_url, headers=headers, timeout=60.0
        ) as client:
            response = await client.get("/api/ai/bank-data-oe/historical-items")
            response.raise_for_status()
            payload = response.json()
        return payload["items"]

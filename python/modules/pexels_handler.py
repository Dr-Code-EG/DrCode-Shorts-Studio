"""Optional Pexels stock photos. Without a key returns [] and the
video maker falls back to generated gradient backgrounds."""
from __future__ import annotations

from pathlib import Path

from .config_manager import ConfigManager
from .net import http_client

PEXELS_API_URL = "https://api.pexels.com/v1"


class PexelsHandler:
    def __init__(self, config: ConfigManager):
        self.config = config
        self.api_key = config.get("pexels_api_key", "")
        self.temp_dir = config.get_temp_dir()

    def is_configured(self) -> bool:
        return bool(self.api_key)

    def search_and_download(self, queries: list[str], count: int = 4) -> list[str]:
        if not self.api_key:
            return []
        downloaded: list[str] = []
        seen: set[int] = set()
        try:
            with http_client(timeout=60) as client:
                for query in queries or ["abstract technology"]:
                    if len(downloaded) >= count:
                        break
                    r = client.get(
                        f"{PEXELS_API_URL}/search",
                        headers={"Authorization": self.api_key},
                        params={"query": query, "per_page": 8,
                                "orientation": "portrait", "size": "large"})
                    if r.status_code != 200:
                        print(f"⚠️  Pexels {r.status_code}")
                        continue
                    for photo in r.json().get("photos", []):
                        if len(downloaded) >= count or photo.get("id") in seen:
                            continue
                        seen.add(photo.get("id"))
                        src = photo.get("src", {})
                        url = src.get("portrait") or src.get("large2x") or src.get("large")
                        if not url:
                            continue
                        out = self.temp_dir / f"pexels_{photo['id']}.jpg"
                        if not (out.exists() and out.stat().st_size > 1000):
                            img = client.get(url)
                            if img.status_code != 200 or len(img.content) < 1000:
                                continue
                            out.write_bytes(img.content)
                        downloaded.append(str(out))
        except Exception as e:  # noqa: BLE001
            print(f"⚠️  Pexels: {e}")
        return downloaded

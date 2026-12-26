"""Configuration: environment variables first, then local config.json.

Secrets are never required for the core flow and never committed:
config.json and .env are gitignored. Every key is optional:
  GEMINI_API_KEY   -> AI script generation (manual script always works)
  PEXELS_API_KEY   -> stock photos (gradient backgrounds otherwise)
  MASRYVOX_API_KEY -> MasryVox TTS (free Edge TTS otherwise)
  N8N_WEBHOOK_URL  -> n8n script generation instead of Gemini
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Optional

ROOT = Path(__file__).resolve().parents[2]
CONFIG_FILE = ROOT / "config.json"

DEFAULT_CONFIG: dict[str, Any] = {
    "gemini_api_keys": [],
    "n8n_webhook_url": "",
    "use_n8n": False,
    "pexels_api_key": "",
    "tts_engine": "edge",            # edge (free, no key) | masryvox
    "tts_api_key": "",
    "tts_voice": "ar-EG-SalmaNeural",
    "masryvox_voice": "Puck",
    "masryvox_style": "balanced",
    "masryvox_url": "https://masry-vox-drcode.vercel.app/api/tts",
    "youtube_credentials_path": "credentials.json",
    "youtube_token_path": "youtube_token.json",
    "video_quality": "1080p",
    "script_language": "ar",
    "theme": "midnight",
    "output_dir": "output/",
    "temp_dir": "temp/",
    "version": "2.1.0",
}

_ENV_MAP = {
    "GEMINI_API_KEY": "gemini_api_keys",
    "PEXELS_API_KEY": "pexels_api_key",
    "MASRYVOX_API_KEY": "tts_api_key",
    "N8N_WEBHOOK_URL": "n8n_webhook_url",
}


class ConfigManager:
    def __init__(self, config_file: str | Path = CONFIG_FILE):
        self.config_file = Path(config_file)
        self._config = dict(DEFAULT_CONFIG)
        if self.config_file.exists():
            try:
                data = json.loads(self.config_file.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    self._config.update(data)
            except (json.JSONDecodeError, OSError):
                pass
        for env, key in _ENV_MAP.items():
            val = os.environ.get(env, "").strip()
            if val:
                self._config[key] = [val] if key == "gemini_api_keys" else val
        if os.environ.get("N8N_WEBHOOK_URL"):
            self._config["use_n8n"] = True

    def get(self, key: str, default: Any = None) -> Any:
        return self._config.get(key, default)

    def set(self, key: str, value: Any) -> None:
        self._config[key] = value
        self.save()

    def save(self) -> None:
        try:
            self.config_file.write_text(
                json.dumps(self._config, ensure_ascii=False, indent=2),
                encoding="utf-8")
        except OSError as e:
            print(f"⚠️  فشل حفظ الإعدادات: {e}")

    # Gemini keys (rotation kept from v1)
    def get_gemini_keys(self) -> list[str]:
        keys = self._config.get("gemini_api_keys") or []
        return [k for k in keys if k]

    def get_current_gemini_key(self) -> Optional[str]:
        keys = self.get_gemini_keys()
        return keys[0] if keys else None

    def rotate_gemini_key(self) -> Optional[str]:
        keys = self.get_gemini_keys()
        if len(keys) <= 1:
            return None
        keys = keys[1:] + keys[:1]
        self._config["gemini_api_keys"] = keys
        return keys[0]

    def add_gemini_key(self, key: str) -> None:
        keys = self.get_gemini_keys()
        if key and key not in keys:
            keys.append(key)
            self._config["gemini_api_keys"] = keys
            self.save()

    def status(self) -> dict:
        """What is configured (never returns secret values)."""
        return {
            "gemini": bool(self.get_gemini_keys()),
            "n8n": bool(self.get("use_n8n") and self.get("n8n_webhook_url")),
            "pexels": bool(self.get("pexels_api_key")),
            "masryvox": bool(self.get("tts_api_key")),
            "tts_engine": self.get("tts_engine"),
        }

    def get_output_dir(self) -> Path:
        path = ROOT / self.get("output_dir", "output/")
        path.mkdir(parents=True, exist_ok=True)
        return path

    def get_temp_dir(self) -> Path:
        path = ROOT / self.get("temp_dir", "temp/")
        path.mkdir(parents=True, exist_ok=True)
        return path

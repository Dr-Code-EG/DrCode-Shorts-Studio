"""Optional AI script generation via the current google-genai SDK
(the old google-generativeai package is deprecated) or an n8n webhook.
Without a key this returns None and the manual script path is used.
"""
from __future__ import annotations

import json
import re
from typing import Any, Optional

from .config_manager import ConfigManager
from .net import http_client

MODEL = "gemini-2.5-flash"


class GeminiHandler:
    def __init__(self, config: ConfigManager):
        self.config = config

    @property
    def available(self) -> bool:
        if self.config.get("use_n8n") and self.config.get("n8n_webhook_url"):
            return True
        return bool(self.config.get_current_gemini_key())

    def _call(self, prompt: str) -> Optional[str]:
        if self.config.get("use_n8n") and self.config.get("n8n_webhook_url"):
            try:
                with http_client(timeout=90) as client:
                    r = client.post(self.config.get("n8n_webhook_url"),
                                    json={"prompt": prompt, "type": "gemini_request"})
                    r.raise_for_status()
                try:
                    data = r.json()
                    return json.dumps(data, ensure_ascii=False) if isinstance(data, (dict, list)) else r.text
                except ValueError:
                    return r.text
            except Exception as e:  # noqa: BLE001
                print(f"❌ n8n: {e}")
                return None
        key = self.config.get_current_gemini_key()
        if not key:
            return None
        try:
            from google import genai
        except ImportError:
            print("❌ ثبّت google-genai: pip install google-genai")
            return None
        for _ in range(3):
            try:
                client = genai.Client(api_key=key)
                response = client.models.generate_content(model=MODEL, contents=prompt)
                return response.text
            except Exception as e:  # noqa: BLE001
                msg = str(e).lower()
                if any(x in msg for x in ("quota", "rate", "429", "resource_exhausted")):
                    nxt = self.config.rotate_gemini_key()
                    if nxt:
                        key = nxt
                        continue
                print(f"❌ Gemini: {e}")
                return None
        return None

    @staticmethod
    def _extract_json(text: str) -> str:
        text = re.sub(r"```(?:json)?", "", text or "")
        match = re.search(r"\{.*\}|\[.*\]", text, re.DOTALL)
        return match.group() if match else text.strip()

    def generate_ideas(self, count: int = 5, category: str | None = None) -> list[dict]:
        lang = "العربية" if self.config.get("script_language", "ar") == "ar" else "English"
        cat = f"في مجال {category}" if category else "في مجالات متنوعة"
        prompt = (f"ولّد {count} أفكار YouTube Shorts {cat} باللغة {lang}. "
                  'أجب بـ JSON فقط: {"ideas":[{"title":"...","type":"..."}]}')
        raw = self._call(prompt)
        if not raw:
            return []
        try:
            data = json.loads(self._extract_json(raw))
            ideas = data if isinstance(data, list) else data.get("ideas", [])
            return [i for i in ideas if isinstance(i, dict) and i.get("title")][:count]
        except (ValueError, AttributeError):
            return []

    def generate_full_script(self, idea: str) -> Optional[dict[str, Any]]:
        lang = "العربية" if self.config.get("script_language", "ar") == "ar" else "English"
        prompt = (
            f"اكتب سكربت YouTube Short (30-45 ثانية نطق) للفكرة: {idea} باللغة {lang}. "
            "أجب بـ JSON فقط بالمفاتيح: title, script, description, "
            "hashtags (قائمة), image_queries (قائمة كلمات بحث إنجليزية للصور).")
        raw = self._call(prompt)
        if not raw:
            return None
        try:
            data = json.loads(self._extract_json(raw))
            if isinstance(data, dict) and data.get("script"):
                data.setdefault("title", idea)
                data.setdefault("hashtags", [])
                data.setdefault("image_queries", [idea])
                return data
        except ValueError:
            pass
        return None

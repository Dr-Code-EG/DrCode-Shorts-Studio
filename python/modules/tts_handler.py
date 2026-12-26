"""Text-to-speech with automatic fallbacks, no API key required.

1. MasryVox API when configured as the engine with a key.
2. Microsoft Edge TTS (free, Arabic voices, word-boundary timings).
3. Piper local voice (downloads a 61MB Arabic model once, then works
   fully offline) — used when Edge is unreachable.
"""
from __future__ import annotations

import asyncio
import hashlib
import os
import ssl
import subprocess
import time
from pathlib import Path
from typing import Optional

from .config_manager import ConfigManager, ROOT
from .net import http_client
from .script_utils import clean_text

EDGE_VOICES = {
    "ar-EG-SalmaNeural": "سلمى — مصرية (أنثى)",
    "ar-EG-ShakirNeural": "شاكر — مصري (ذكر)",
    "ar-SA-ZariyahNeural": "زارية — سعودية (أنثى)",
    "ar-SA-HamedNeural": "حامد — سعودي (ذكر)",
    "ar-AE-FatimaNeural": "فاطمة — إماراتية (أنثى)",
    "ar-AE-HamdanNeural": "حمدان — إماراتي (ذكر)",
}
MASRYVOX_VOICES = {
    "Puck": "صوت ذكوري طبيعي", "Charon": "صوت ذكوري عميق",
    "Kore": "صوت أنثوي ناعم", "Fenrir": "صوت ذكوري قوي",
    "Aoede": "صوت أنثوي جذاب",
}


class TTSHandler:
    def __init__(self, config: ConfigManager):
        self.config = config
        self.temp_dir = config.get_temp_dir()
        self.last_word_boundaries: list[dict] = []

    def convert_to_speech(self, text: str, voice: Optional[str] = None,
                          output_path: Optional[str] = None) -> Optional[str]:
        text = clean_text(text)
        if not text:
            return None
        if not output_path:
            digest = hashlib.md5(text[:80].encode()).hexdigest()[:8]
            output_path = str(self.temp_dir / f"audio_{int(time.time())}_{digest}.mp3")
        engine = self.config.get("tts_engine", "edge")
        if engine == "masryvox" and self.config.get("tts_api_key"):
            result = self._masryvox(text, voice, output_path)
            if result:
                return result
            print("⚠️  MasryVox فشل، الرجوع إلى الصوت المجاني")
        result = self._edge(text, voice, output_path)
        if result:
            return result
        print("⚠️  Edge TTS غير متاح، استخدام صوت Piper المحلي")
        return self._piper(text, output_path)

    def _edge(self, text: str, voice: Optional[str], output_path: str) -> Optional[str]:
        try:
            import edge_tts
        except ImportError:
            print("❌ ثبّت edge-tts: pip install edge-tts")
            return None
        use_voice = voice if voice in EDGE_VOICES else self.config.get(
            "tts_voice", "ar-EG-SalmaNeural")
        if use_voice not in EDGE_VOICES:
            use_voice = "ar-EG-SalmaNeural"
        boundaries: list[dict] = []

        # Environments behind a TLS proxy need its CA + explicit proxy;
        # on a normal connection both are simply absent.
        try:
            import edge_tts.communicate as _comm
            cafile = os.environ.get("SSL_CERT_FILE")
            if cafile and Path(cafile).exists():
                _comm.SSL_CTX = ssl.create_default_context(cafile=cafile)
        except Exception:  # noqa: BLE001
            pass
        proxy = next((os.environ[v] for v in
                      ("HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy")
                      if os.environ.get(v)), None)

        async def run() -> None:
            try:
                # edge-tts >= 7 defaults to SentenceBoundary; karaoke
                # captions need real per-word timings.
                communicate = edge_tts.Communicate(
                    text, use_voice, proxy=proxy, boundary="WordBoundary")
            except TypeError:
                communicate = edge_tts.Communicate(text, use_voice, proxy=proxy)
            with open(output_path, "wb") as f:
                async for chunk in communicate.stream():
                    if chunk["type"] == "audio":
                        f.write(chunk["data"])
                    elif chunk["type"] == "WordBoundary":
                        start = chunk["offset"] / 10_000_000
                        boundaries.append({
                            "text": chunk["text"],
                            "start": start,
                            "end": start + chunk["duration"] / 10_000_000,
                        })

        try:
            asyncio.run(asyncio.wait_for(run(), timeout=45))
        except Exception as e:  # noqa: BLE001
            print(f"❌ Edge TTS: {e}")
            return None
        self.last_word_boundaries = boundaries
        if Path(output_path).exists() and Path(output_path).stat().st_size > 1000:
            return output_path
        return None

    def _piper(self, text: str, output_path: str) -> Optional[str]:
        """Local Piper Arabic voice; downloads the model once."""
        self.last_word_boundaries = []
        voice_dir = ROOT / "assets" / "voices"
        model = voice_dir / "ar_JO-kareem-medium.onnx"
        base = ("https://huggingface.co/rhasspy/piper-voices/resolve/main/"
                "ar/ar_JO/kareem/medium/ar_JO-kareem-medium.onnx")
        try:
            if not model.exists() or model.stat().st_size < 1_000_000:
                voice_dir.mkdir(parents=True, exist_ok=True)
                print("⬇️  تنزيل صوت Piper العربي (61MB، مرة واحدة)...")
                with http_client(timeout=300) as client:
                    for suffix in ("", ".json"):
                        r = client.get(base + suffix)
                        r.raise_for_status()
                        (voice_dir / (model.name + suffix)).write_bytes(r.content)
            wav = str(Path(output_path).with_suffix(".wav"))
            proc = subprocess.run(
                [os.sys.executable, "-m", "piper", "-m", str(model), "-f", wav],
                input=text.encode("utf-8"), capture_output=True, timeout=300)
            if proc.returncode != 0 or not Path(wav).exists():
                print(f"❌ Piper: {proc.stderr.decode(errors='ignore')[:200]}")
                return None
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", wav,
                            "-codec:a", "libmp3lame", "-q:a", "3", output_path],
                           check=True, timeout=120)
            return output_path if Path(output_path).stat().st_size > 1000 else None
        except Exception as e:  # noqa: BLE001
            print(f"❌ Piper: {e}")
            return None

    def _masryvox(self, text: str, voice: Optional[str], output_path: str) -> Optional[str]:
        self.last_word_boundaries = []
        url = self.config.get("masryvox_url")
        key = self.config.get("tts_api_key")
        payload = {
            "text": text[:3000],
            "voice": voice if voice in MASRYVOX_VOICES else self.config.get("masryvox_voice", "Puck"),
            "style": self.config.get("masryvox_style", "balanced"),
            "apiKey": key,
        }
        try:
            with http_client(timeout=90) as client:
                r = client.post(url, json=payload,
                                headers={"X-API-Key": key})
            if r.status_code == 200 and len(r.content) > 1000 and (
                    "audio" in r.headers.get("content-type", "")
                    or r.content[:3] == b"ID3" or r.content[:2] in (b"\xff\xfb", b"\xff\xf3")):
                Path(output_path).write_bytes(r.content)
                return output_path
            print(f"⚠️  MasryVox رد {r.status_code}: {r.text[:160]}")
        except Exception as e:  # noqa: BLE001
            print(f"⚠️  MasryVox: {e}")
        return None

    @staticmethod
    def get_audio_duration(audio_path: str) -> float:
        try:
            out = subprocess.run(
                ["ffprobe", "-v", "error", "-show_entries", "format=duration",
                 "-of", "csv=p=0", audio_path],
                capture_output=True, text=True, timeout=30)
            return float(out.stdout.strip())
        except Exception:  # noqa: BLE001
            return 0.0

"""End-to-end short production: script -> voice -> background -> video.
Works with zero API keys (manual script + Edge TTS + gradient theme);
Gemini/Pexels/MasryVox only enhance it when configured.
"""
from __future__ import annotations

from typing import Callable, Optional

from .config_manager import ConfigManager
from .gemini_handler import GeminiHandler
from .pexels_handler import PexelsHandler
from .script_utils import clean_text
from .tts_handler import TTSHandler
from .video_maker import VideoMaker


def produce_short(config: ConfigManager, title: str, script: str,
                  voice: Optional[str] = None, theme: str = "soft_cream",
                  image_queries: list[str] | None = None,
                  progress: Optional[Callable[[float, str], None]] = None,
                  hook: str = "", watermark: str = "صحتك",
                  watermark_position: str = "top_left",
                  watermark_opacity: float = 0.75,
                  music: bool = True, music_volume: float = 0.12,
                  sfx: bool = True) -> dict:
    def report(pct: float, msg: str) -> None:
        if progress:
            progress(pct, msg)

    script = clean_text(script)
    if len(script) < 10:
        raise ValueError("السكربت قصير جدًا")
    if len(script) > 1500:
        raise ValueError("السكربت طويل جدًا (الحد 1500 حرف، حوالي دقيقة نطق)")

    report(0.08, "تحويل النص إلى صوت...")
    tts = TTSHandler(config)
    audio = tts.convert_to_speech(script, voice=voice)
    if not audio:
        raise RuntimeError("فشل تحويل النص إلى صوت — تحقق من الاتصال بالإنترنت")
    duration = TTSHandler.get_audio_duration(audio)

    images: list[str] = []
    pexels = PexelsHandler(config)
    if pexels.is_configured():
        report(0.42, "البحث عن صور من Pexels...")
        images = pexels.search_and_download(image_queries or [title], count=4)

    maker = VideoMaker(config)
    video = maker.create_shorts_video(
        script=script, audio_path=audio, title=title, images=images,
        theme=theme, word_boundaries=tts.last_word_boundaries,
        progress=progress, hook=hook, watermark=watermark,
        watermark_position=watermark_position,
        watermark_opacity=watermark_opacity, music=music,
        music_volume=music_volume, sfx=sfx)
    if not video:
        raise RuntimeError("فشل تركيب الفيديو")
    return {"video": video, "audio": audio, "duration": duration,
            "title": title, "script": script,
            "background": "pexels" if images else "gradient"}


def script_from_topic(config: ConfigManager, topic: str) -> Optional[dict]:
    return GeminiHandler(config).generate_full_script(topic)

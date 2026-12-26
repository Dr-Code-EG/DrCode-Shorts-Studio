#!/usr/bin/env python3
"""DrCode Shorts Studio — local web dashboard (FastAPI).

Run via the one-click launcher (run.py) or: python -m webapp
from the python/ folder. Binds to 127.0.0.1 by default.
"""
from __future__ import annotations

import os
import sys
import threading
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel, Field

from modules.config_manager import ConfigManager, ROOT
from modules.gemini_handler import GeminiHandler
from modules.pipeline import produce_short
from modules.tts_handler import EDGE_VOICES, MASRYVOX_VOICES
from modules.video_maker import TEMPLATES, public_templates, resolve_template

app = FastAPI(title="DrCode Shorts Studio", version="2.1.0")
config = ConfigManager()
JOBS: dict[str, dict] = {}


class ScriptRequest(BaseModel):
    topic: str = Field(min_length=2, max_length=300)


class ProduceRequest(BaseModel):
    title: str = Field(default="", max_length=100)
    script: str = Field(min_length=10, max_length=1500)
    voice: str = "ar-EG-SalmaNeural"
    theme: str = "soft_cream"
    image_queries: list[str] = []
    hook: str = Field(default="", max_length=120)
    watermark: str = Field(default="صحتك", max_length=40)
    watermark_position: str = "top_left"
    watermark_opacity: float = Field(default=0.75, ge=0.05, le=1.0)
    music: bool = True
    music_volume: float = Field(default=0.12, ge=0.0, le=0.6)
    sfx: bool = True


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return (Path(__file__).parent / "web" / "index.html").read_text(encoding="utf-8")


@app.get("/healthz")
def healthz() -> dict:
    return {"ok": True, "version": "2.1.0"}


@app.get("/api/status")
def status() -> dict:
    return {
        "configured": config.status(),
        "voices": EDGE_VOICES,
        "masryvox_voices": MASRYVOX_VOICES,
        "themes": public_templates(),
    }


@app.post("/api/script")
def make_script(req: ScriptRequest) -> dict:
    handler = GeminiHandler(config)
    if not handler.available:
        raise HTTPException(400, "لا يوجد مفتاح Gemini أو n8n — اكتب السكربت يدويًا "
                                 "أو أضف GEMINI_API_KEY في ملف .env")
    data = handler.generate_full_script(req.topic)
    if not data:
        raise HTTPException(502, "فشل توليد السكربت من Gemini")
    return data


@app.post("/api/produce")
def produce(req: ProduceRequest) -> dict:
    if resolve_template(req.theme) not in TEMPLATES:
        raise HTTPException(422, "قالب غير معروف")
    if req.watermark_position not in ("top_left", "top_center", "top_right",
                                       "bottom_left", "bottom_center",
                                       "bottom_right"):
        raise HTTPException(422, "موضع علامة مائية غير معروف")
    job_id = uuid.uuid4().hex[:12]
    JOBS[job_id] = {"status": "running", "pct": 0.0, "message": "بدء الإنتاج...",
                    "video": None, "error": None}

    def run() -> None:
        try:
            result = produce_short(
                config, title=req.title or "فيديو قصير", script=req.script,
                voice=req.voice, theme=req.theme,
                image_queries=req.image_queries, hook=req.hook,
                watermark=req.watermark,
                watermark_position=req.watermark_position,
                watermark_opacity=req.watermark_opacity,
                music=req.music, music_volume=req.music_volume,
                sfx=req.sfx,
                progress=lambda pct, msg: JOBS[job_id].update(pct=pct, message=msg))
            JOBS[job_id].update(status="done", pct=1.0, message="اكتمل الفيديو 🎉",
                                video=Path(result["video"]).name,
                                duration=result["duration"],
                                background=result["background"])
        except Exception as e:  # noqa: BLE001
            JOBS[job_id].update(status="error", error=str(e), message="حدث خطأ")

    threading.Thread(target=run, daemon=True).start()
    return {"job_id": job_id}


@app.get("/api/jobs/{job_id}")
def job_status(job_id: str) -> dict:
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(404, "مهمة غير موجودة")
    return job


@app.get("/api/videos")
def videos() -> dict:
    out = config.get_output_dir()
    items = sorted(out.glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
    return {"videos": [{"name": p.name, "size_mb": round(p.stat().st_size / 1048576, 1)}
                        for p in items[:30]]}


@app.get("/download/{name}")
def download(name: str) -> FileResponse:
    if Path(name).name != name or not name.endswith(".mp4"):
        raise HTTPException(400, "اسم ملف غير صالح")
    path = config.get_output_dir() / name
    if not path.is_file():
        raise HTTPException(404, "الفيديو غير موجود")
    return FileResponse(path, media_type="video/mp4", filename=name)


def main() -> None:
    import uvicorn
    host = os.environ.get("SHORTS_STUDIO_HOST", "127.0.0.1")
    port = int(os.environ.get("SHORTS_STUDIO_PORT", "8770"))
    uvicorn.run(app, host=host, port=port, log_level="info")


if __name__ == "__main__":
    main()

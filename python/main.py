#!/usr/bin/env python3
"""DrCode Shorts Studio CLI (v2).

  python main.py web                 # local web dashboard
  python main.py make --title "..." --script "..."
  python main.py make --topic "..."  # needs GEMINI_API_KEY
  python main.py ideas --category تقنية
  python main.py status
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from modules.config_manager import ConfigManager
from modules.gemini_handler import GeminiHandler
from modules.pipeline import produce_short
from modules.tts_handler import EDGE_VOICES
from modules.video_maker import TEMPLATES, TEMPLATE_ALIASES


def main() -> int:
    parser = argparse.ArgumentParser(description="DrCode Shorts Studio v2.1")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("web", help="تشغيل لوحة الويب المحلية")
    sub.add_parser("status", help="عرض ما هو مُعدّ من الخدمات الاختيارية")
    mk = sub.add_parser("make", help="إنتاج فيديو قصير")
    mk.add_argument("--title", default="")
    mk.add_argument("--script", default="")
    mk.add_argument("--topic", default="", help="موضوع لتوليد السكربت بـ Gemini")
    mk.add_argument("--voice", default="ar-EG-SalmaNeural", choices=list(EDGE_VOICES))
    mk.add_argument("--theme", default="soft_cream",
                    choices=list(TEMPLATES) + list(TEMPLATE_ALIASES))
    mk.add_argument("--hook", default="", help="عنوان أول ٣ ثوانٍ (افتراضيًا العنوان)")
    mk.add_argument("--watermark", default="صحتك")
    mk.add_argument("--music-volume", type=float, default=0.12)
    mk.add_argument("--no-music", action="store_true")
    mk.add_argument("--no-sfx", action="store_true")
    idp = sub.add_parser("ideas", help="توليد أفكار (يحتاج Gemini)")
    idp.add_argument("--category", default=None)
    idp.add_argument("--count", type=int, default=5)
    args = parser.parse_args()
    config = ConfigManager()

    if args.cmd == "web":
        import webapp
        webapp.main()
        return 0
    if args.cmd == "status":
        for k, v in config.status().items():
            print(f"{k}: {v}")
        return 0
    if args.cmd == "ideas":
        ideas = GeminiHandler(config).generate_ideas(args.count, args.category)
        if not ideas:
            print("❌ لا توجد أفكار — أضف GEMINI_API_KEY أو اكتب السكربت يدويًا")
            return 1
        for i, idea in enumerate(ideas, 1):
            print(f"{i}. {idea['title']}")
        return 0
    # make
    title, script, queries = args.title, args.script, []
    if not script and args.topic:
        data = GeminiHandler(config).generate_full_script(args.topic)
        if not data:
            print("❌ فشل توليد السكربت — تحقق من GEMINI_API_KEY")
            return 1
        title = title or data.get("title", args.topic)
        script = data["script"]
        queries = data.get("image_queries", [])
    if not script:
        print("❌ مرّر --script أو --topic")
        return 1
    result = produce_short(
        config, title=title or "فيديو قصير", script=script,
        voice=args.voice, theme=args.theme, image_queries=queries,
        hook=args.hook, watermark=args.watermark,
        music=not args.no_music, music_volume=args.music_volume,
        sfx=not args.no_sfx,
        progress=lambda pct, msg: print(f"[{int(pct*100):3d}%] {msg}"))
    print(f"✅ الفيديو جاهز: {result['video']} ({result['duration']:.0f} ثانية)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

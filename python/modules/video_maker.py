"""Vertical 9:16 short renderer using ffmpeg + Pillow scenes.

Stage-1 visual system (v2.1): selectable templates (Soft Cream first),
icon cards that light up per section, word-by-word karaoke captions
with the spoken word highlighted, a big hook title for the first
seconds, a progress bar, a configurable watermark, and a generated
music bed mixed low under the voice. Output is always 1080x1920
H.264 + AAC. Scenes are still images cross-faded with xfade (the old
zoompan+fade chain blacked out the second half of the video).
"""
from __future__ import annotations

import math
import random
import re
import subprocess
import time
from pathlib import Path
from typing import Callable, Optional

from .config_manager import ConfigManager, ROOT
from .music import music_bed_path, pop_path
from .script_utils import karaoke_events, section_groups
from .tts_handler import TTSHandler

W, H, FPS = 1080, 1920, 30
FONT_DIR = ROOT / "assets" / "fonts"

# ASS colours are &HAABBGGRR. ``pill`` is the caption box colour.
TEMPLATES = {
    "soft_cream": {
        "label": "Soft Cream — كريمي", "top": (255, 248, 236),
        "bottom": (253, 231, 205), "accent": (234, 108, 16),
        "caption": "&H002B2118", "highlight": "&H00106CEA",
        "pill": "&H00FFFFFF", "card": (255, 255, 255),
        "ink": (43, 33, 24), "muted": (140, 120, 100), "dark": False,
        "css": "linear-gradient(160deg,#fff8ec,#fde7cd)",
    },
    "neon_dark": {
        "label": "نيون داكن", "top": (8, 10, 26), "bottom": (26, 10, 54),
        "accent": (0, 220, 255), "caption": "&H00FFFFFF",
        "highlight": "&H00FFDC00", "pill": "&H30140A2E",
        "card": (24, 28, 58), "ink": (244, 246, 255),
        "muted": (150, 160, 200), "dark": True,
        "css": "linear-gradient(160deg,#080a1a,#1a0a36)",
    },
    "minimal": {
        "label": "بسيط نظيف", "top": (250, 250, 250),
        "bottom": (232, 236, 240), "accent": (37, 99, 235),
        "caption": "&H00111827", "highlight": "&H00EB6325",
        "pill": "&H00FFFFFF", "card": (255, 255, 255),
        "ink": (17, 24, 39), "muted": (110, 120, 135), "dark": False,
        "css": "linear-gradient(160deg,#fafafa,#e8ecf0)",
    },
    "nature": {
        "label": "طبيعة خضراء", "top": (236, 253, 245),
        "bottom": (187, 247, 208), "accent": (5, 150, 105),
        "caption": "&H00052E22", "highlight": "&H00699605",
        "pill": "&H00FFFFFF", "card": (255, 255, 255),
        "ink": (5, 46, 34), "muted": (90, 130, 110), "dark": False,
        "css": "linear-gradient(160deg,#ecfdf5,#bbf7d0)",
    },
    "cinematic": {
        "label": "سينمائي", "top": (12, 12, 16), "bottom": (40, 34, 30),
        "accent": (245, 197, 66), "caption": "&H00FFFFFF",
        "highlight": "&H0042C5F5", "pill": "&H30000000",
        "card": (30, 28, 34), "ink": (245, 240, 230),
        "muted": (170, 160, 145), "dark": True,
        "css": "linear-gradient(160deg,#0c0c10,#28221e)",
    },
}
# v2.0 theme keys keep working.
TEMPLATE_ALIASES = {"midnight": "neon_dark", "sunset": "cinematic",
                    "emerald": "nature", "rose": "neon_dark",
                    "cream": "soft_cream"}
THEMES = TEMPLATES  # backwards-compatible name

WATERMARK_POSITIONS = {
    "top_left": (7, 52, 64), "top_center": (8, 540, 64),
    "top_right": (9, 1028, 64), "bottom_left": (1, 52, 1840),
    "bottom_center": (2, 540, 1840), "bottom_right": (3, 1028, 1840),
}

_ICON_KEYWORDS = [
    ("drop", ("ماء", "مياه", "اشرب", "شرب", "كوب")),
    ("sun", ("شمس", "صباح", "ضوء", "نهار")),
    ("checklist", ("مهام", "اكتب", "قائمة", "خطط", "هدف", "أهداف")),
    ("heart", ("قلب", "صحة", "ضغط", "سكر", "دم")),
    ("clock", ("وقت", "ساعة", "دقيقة", "دقائق", "انتظر")),
    ("moon", ("نوم", "ليل", "استرخ")),
    ("bolt", ("طاقة", "نشاط", "قوة", "تعب", "إرهاق")),
    ("leaf", ("أكل", "غذاء", "طعام", "خضار", "فيتامين")),
    ("book", ("اقرأ", "كتاب", "تعلم", "معلومة")),
    ("shield", ("حماية", "احذر", "خطر", "وقاية", "مناعة")),
    ("phone", ("هاتف", "موبايل", "شاشة", "سوشيال")),
    ("walk", ("مشي", "حركة", "رياضة", "تمرين")),
]
_ICON_COLORS = [(43, 140, 220), (245, 158, 11), (124, 92, 255),
                (225, 70, 90), (5, 150, 105), (90, 90, 200)]


def resolve_template(key: str | None) -> str:
    if key in TEMPLATES:
        return key
    return TEMPLATE_ALIASES.get(key or "", "soft_cream")


def public_templates() -> dict:
    return {k: {"label": v["label"], "css": v["css"],
                "dark": v["dark"]} for k, v in TEMPLATES.items()}


def _ass_time(seconds: float) -> str:
    seconds = max(0.0, seconds)
    h = int(seconds // 3600)
    m = int(seconds % 3600 // 60)
    s = seconds % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def _ass_escape(text: str) -> str:
    return (text.replace("\\", "\\\\").replace("{", "\\{")
            .replace("}", "\\}").replace("\n", "\\N"))


def _ass_color(rgb: tuple, alpha: int = 0) -> str:
    r, g, b = rgb
    return f"&H{alpha:02X}{b:02X}{g:02X}{r:02X}"


def pick_icon(text: str, index: int) -> str:
    for icon, words in _ICON_KEYWORDS:
        if any(w in text for w in words):
            return icon
    return ("star", "heart", "bolt", "leaf")[index % 4]


class VideoMaker:
    def __init__(self, config: ConfigManager):
        self.config = config
        self.temp_dir = config.get_temp_dir()
        self.output_dir = config.get_output_dir()

    # ---------- scene drawing (Pillow) ----------
    def _base_canvas(self, tpl: dict, seed: int = 1,
                     photo: str | None = None):
        from PIL import Image, ImageDraw, ImageEnhance, ImageFilter
        if photo:
            img = Image.open(photo).convert("RGB")
            ratio = W / H
            if img.width / img.height > ratio:
                new_w = int(img.height * ratio)
                left = (img.width - new_w) // 2
                img = img.crop((left, 0, left + new_w, img.height))
            else:
                new_h = int(img.width / ratio)
                top = max(0, (img.height - new_h) // 3)
                img = img.crop((0, top, img.width, top + new_h))
            img = img.resize((W, H), Image.LANCZOS)
            img = ImageEnhance.Brightness(img).enhance(0.62 if tpl["dark"] else 0.9)
            return img
        img = Image.new("RGB", (W, H))
        draw = ImageDraw.Draw(img)
        top, bottom = tpl["top"], tpl["bottom"]
        for y in range(H):
            t = y / H
            draw.line([(0, y), (W, y)],
                      fill=tuple(int(top[i] + (bottom[i] - top[i]) * t)
                                 for i in range(3)))
        # soft confetti dots, like the Soft Cream style
        rng = random.Random(seed)
        dots = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ddraw = ImageDraw.Draw(dots)
        palette = [(147, 197, 253), (253, 186, 116), (134, 239, 172),
                   (252, 165, 165), tpl["accent"]]
        for _ in range(90):
            cx, cy = rng.randint(0, W), rng.randint(0, H)
            r = rng.randint(3, 10)
            c = palette[rng.randrange(len(palette))]
            ddraw.ellipse([cx - r, cy - r, cx + r, cy + r],
                          fill=c + (70 if not tpl["dark"] else 90,))
        img = Image.alpha_composite(img.convert("RGBA"), dots).convert("RGB")
        return img.filter(ImageFilter.GaussianBlur(0.4))

    def _draw_icon(self, draw, icon: str, cx: int, cy: int, size: int,
                   color: tuple) -> None:
        s = size
        if icon == "drop":
            draw.polygon([(cx, cy - s), (cx - int(s * 0.72), cy + int(s * 0.35)),
                          (cx + int(s * 0.72), cy + int(s * 0.35))], fill=color)
            draw.ellipse([cx - int(s * 0.72), cy - int(s * 0.35),
                          cx + int(s * 0.72), cy + s], fill=color)
            draw.ellipse([cx - int(s * 0.38), cy + int(s * 0.25),
                          cx - int(s * 0.05), cy + int(s * 0.62)],
                         fill=(255, 255, 255))
        elif icon == "sun":
            draw.ellipse([cx - s // 2, cy - s // 2, cx + s // 2, cy + s // 2],
                         fill=color)
            draw.ellipse([cx - s // 4, cy - s // 4, cx + s // 4, cy + s // 4],
                         fill=(255, 230, 170))
            for a in range(0, 360, 45):
                rad = math.radians(a)
                x1, y1 = cx + int(math.cos(rad) * s * 0.68), cy + int(math.sin(rad) * s * 0.68)
                x2, y2 = cx + int(math.cos(rad) * s * 0.95), cy + int(math.sin(rad) * s * 0.95)
                draw.line([x1, y1, x2, y2], fill=color, width=max(6, s // 9))
        elif icon == "checklist":
            draw.rounded_rectangle([cx - int(s * 0.62), cy - s, cx + int(s * 0.62), cy + s],
                                   radius=22, outline=color, width=11)
            for i, yy in enumerate((cy - int(s * 0.55), cy, cy + int(s * 0.55))):
                draw.line([cx - int(s * 0.42), yy, cx - int(s * 0.22), yy + int(s * 0.2)],
                          fill=(34, 197, 94), width=10)
                draw.line([cx - int(s * 0.22), yy + int(s * 0.2),
                           cx + int(s * 0.05), yy - int(s * 0.25)],
                          fill=(34, 197, 94), width=10)
                draw.line([cx + int(s * 0.16), yy, cx + int(s * 0.45), yy],
                          fill=(190, 190, 190), width=9)
        elif icon == "heart":
            draw.ellipse([cx - s, cy - int(s * 0.75), cx, cy + int(s * 0.25)], fill=color)
            draw.ellipse([cx, cy - int(s * 0.75), cx + s, cy + int(s * 0.25)], fill=color)
            draw.polygon([(cx - int(s * 0.92), cy), (cx + int(s * 0.92), cy),
                          (cx, cy + s)], fill=color)
        elif icon == "clock":
            draw.ellipse([cx - s, cy - s, cx + s, cy + s], outline=color, width=13)
            draw.line([cx, cy, cx, cy - int(s * 0.62)], fill=color, width=12)
            draw.line([cx, cy, cx + int(s * 0.45), cy + int(s * 0.2)],
                      fill=color, width=12)
        elif icon == "moon":
            draw.ellipse([cx - s, cy - s, cx + s, cy + s], fill=color)
            draw.ellipse([cx - int(s * 0.25), cy - int(s * 1.05),
                          cx + int(s * 1.15), cy + int(s * 0.55)],
                         fill=(255, 255, 255))
        elif icon == "bolt":
            draw.polygon([(cx + int(s * 0.25), cy - s), (cx - int(s * 0.55), cy + int(s * 0.15)),
                          (cx - int(s * 0.02), cy + int(s * 0.15)),
                          (cx - int(s * 0.25), cy + s),
                          (cx + int(s * 0.55), cy - int(s * 0.15)),
                          (cx + int(s * 0.02), cy - int(s * 0.15))], fill=color)
        elif icon == "leaf":
            draw.pieslice([cx - s, cy - s, cx + s, cy + s], 300, 130, fill=color)
            draw.line([cx - int(s * 0.7), cy + int(s * 0.7),
                       cx + int(s * 0.7), cy - int(s * 0.7)],
                      fill=(255, 255, 255), width=8)
        elif icon == "book":
            draw.rounded_rectangle([cx - int(s * 0.8), cy - s, cx + int(s * 0.8), cy + s],
                                   radius=16, fill=color)
            draw.rectangle([cx - 5, cy - s, cx + 5, cy + s], fill=(255, 255, 255))
        elif icon == "shield":
            draw.polygon([(cx, cy - s), (cx + int(s * 0.8), cy - int(s * 0.6)),
                          (cx + int(s * 0.8), cy + int(s * 0.25)),
                          (cx, cy + s), (cx - int(s * 0.8), cy + int(s * 0.25)),
                          (cx - int(s * 0.8), cy - int(s * 0.6))], fill=color)
            draw.line([cx - int(s * 0.35), cy, cx - int(s * 0.1), cy + int(s * 0.3)],
                      fill=(255, 255, 255), width=12)
            draw.line([cx - int(s * 0.1), cy + int(s * 0.3),
                       cx + int(s * 0.4), cy - int(s * 0.3)],
                      fill=(255, 255, 255), width=12)
        elif icon == "phone":
            draw.rounded_rectangle([cx - int(s * 0.5), cy - s, cx + int(s * 0.5), cy + s],
                                   radius=24, outline=color, width=12)
            draw.ellipse([cx - 9, cy + int(s * 0.72), cx + 9, cy + int(s * 0.72) + 18],
                         fill=color)
        elif icon == "walk":
            draw.ellipse([cx - 22, cy - s, cx + 22, cy - s + 44], fill=color)
            draw.line([cx, cy - s + 48, cx - int(s * 0.2), cy], fill=color, width=15)
            draw.line([cx - int(s * 0.2), cy, cx - int(s * 0.55), cy + s],
                      fill=color, width=15)
            draw.line([cx - int(s * 0.2), cy, cx + int(s * 0.4), cy + int(s * 0.45)],
                      fill=color, width=15)
            draw.line([cx + int(s * 0.4), cy + int(s * 0.45),
                       cx + int(s * 0.35), cy + s], fill=color, width=15)
        else:  # star
            pts = []
            for i in range(10):
                rad = math.radians(-90 + i * 36)
                r = s if i % 2 == 0 else int(s * 0.45)
                pts.append((cx + int(math.cos(rad) * r), cy + int(math.sin(rad) * r)))
            draw.polygon(pts, fill=color)

    def scene_image(self, tpl_key: str, sections: list[str], active: int,
                    seed: int = 1, photo: str | None = None) -> Path:
        from PIL import Image, ImageDraw, ImageFont
        tpl = TEMPLATES[tpl_key]
        img = self._base_canvas(tpl, seed=seed, photo=photo).convert("RGBA")
        overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)
        try:
            num_font = ImageFont.truetype(str(FONT_DIR / "Cairo.ttf"), 44)
        except Exception:  # noqa: BLE001
            num_font = ImageFont.load_default()
        n = max(1, len(sections))
        if n == 4:
            boxes = [(90, 560, 510, 940), (570, 560, 990, 940),
                     (90, 980, 510, 1360), (570, 980, 990, 1360)]
        else:
            card_w = {1: 460, 2: 400, 3: 300}[n]
            card_h = 430 if n < 3 else 400
            gap = 36
            total = card_w * n + gap * (n - 1)
            x0 = (W - total) // 2
            y0 = 640
            boxes = [(x0 + i * (card_w + gap), y0,
                      x0 + i * (card_w + gap) + card_w, y0 + card_h)
                     for i in range(n)]
        for i, (x1, y1, x2, y2) in enumerate(boxes):
            is_active = i == active
            grow = 14 if is_active else 0
            box = [x1 - grow, y1 - grow, x2 + grow, y2 + grow]
            shadow = [box[0] + 8, box[1] + 12, box[2] + 8, box[3] + 12]
            draw.rounded_rectangle(shadow, radius=44, fill=(120, 90, 60, 60))
            card_rgb = tpl["card"]
            alpha = 255 if is_active else 235
            draw.rounded_rectangle(box, radius=44, fill=card_rgb + (alpha,),
                                   outline=tpl["accent"] + (255,) if is_active
                                   else (230, 215, 195, 255),
                                   width=9 if is_active else 3)
            cx, cy = (box[0] + box[2]) // 2, box[1] + int((box[3] - box[1]) * 0.42)
            icon = pick_icon(sections[i] if i < len(sections) else "", i)
            self._draw_icon(draw, icon, cx, cy, 92 if n < 4 else 74,
                            _ICON_COLORS[i % len(_ICON_COLORS)])
            # number badge
            bx, by, br = cx, box[3] - 78, 40
            badge = tpl["accent"] if is_active else (253, 224, 196)
            draw.ellipse([bx - br, by - br, bx + br, by + br], fill=badge + (255,))
            label = str(i + 1)
            bbox = draw.textbbox((0, 0), label, font=num_font)
            draw.text((bx - (bbox[2] - bbox[0]) / 2 - bbox[0],
                       by - (bbox[3] - bbox[1]) / 2 - bbox[1]),
                      label, font=num_font,
                      fill=(255, 255, 255, 255) if is_active else tpl["ink"] + (255,))
        img = Image.alpha_composite(img, overlay).convert("RGB")
        out = self.temp_dir / f"scene_{tpl_key}_{active}_{seed}.jpg"
        img.save(out, "JPEG", quality=92)
        return out

    # ---------- captions / overlays (ASS) ----------
    def build_ass(self, title: str, script: str, duration: float,
                  theme_key: str, word_boundaries: list[dict] | None = None,
                  watermark: str = "صحتك", hook: str = "",
                  watermark_position: str = "top_left",
                  watermark_opacity: float = 0.75) -> Path:
        tpl_key = resolve_template(theme_key)
        tpl = TEMPLATES[tpl_key]
        events = karaoke_events(script, duration, word_boundaries)
        align, wx, wy = WATERMARK_POSITIONS.get(
            watermark_position, WATERMARK_POSITIONS["top_left"])
        wm_alpha = int((1.0 - max(0.05, min(1.0, watermark_opacity))) * 255)
        wm_color = _ass_color(tpl["ink"], wm_alpha)
        lines = [
            "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}",
            f"PlayResY: {H}", "WrapStyle: 0", "",
            "[V4+ Styles]",
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
            "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
            "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
            "Alignment, MarginL, MarginR, MarginV, Encoding",
            # BorderStyle 3 = opaque pill box behind the caption.
            f"Style: Caption,Cairo,100,{tpl['caption']},&H000000FF,{tpl['pill']},"
            f"{tpl['pill']},-1,0,0,0,100,100,0,0,3,24,0,2,48,48,320,1",
            f"Style: HookMain,Cairo,140,{tpl['caption']},&H000000FF,"
            "&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,0,0,5,40,40,0,1",
            f"Style: HookAccent,Cairo,116,{tpl['highlight']},&H000000FF,"
            "&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,0,0,5,40,40,0,1",
            f"Style: Watermark,Cairo,54,{wm_color},&H000000FF,&H00000000,"
            f"&H00000000,-1,0,0,0,100,100,0,0,1,0,0,{align},0,0,0,1",
            f"Style: ProgressTrack,Cairo,10,&HE0000000,&H000000FF,"
            "&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1",
            f"Style: Progress,Cairo,10,{_ass_color(tpl['accent'])},&H000000FF,"
            "&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1",
            "", "[Events]",
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, "
            "MarginV, Effect, Text",
        ]
        hook_text = (hook or title or "").strip()
        if hook_text:
            if "|" in hook_text:
                main, _, accent = hook_text.partition("|")
            elif "\n" in hook_text:
                main, _, accent = hook_text.partition("\n")
            else:
                words = hook_text.split()
                cut = max(1, (len(words) + 1) // 2) if len(words) > 2 else len(words)
                main, accent = " ".join(words[:cut]), " ".join(words[cut:])
            end = min(3.4, duration)
            lines.append(
                f"Dialogue: 2,{_ass_time(0)},{_ass_time(end)},HookMain,,0,0,0,,"
                f"{{\\an5\\pos(540,300)\\fad(250,450)\\fscx85\\fscy85"
                f"\\t(0,350,\\fscx100\\fscy100)}}{_ass_escape(main.strip()[:60])}")
            if accent.strip():
                lines.append(
                    f"Dialogue: 2,{_ass_time(0.15)},{_ass_time(end)},HookAccent,,0,0,0,,"
                    f"{{\\an5\\pos(540,440)\\fad(350,450)}}{_ass_escape(accent.strip()[:60])}")
        if watermark:
            lines.append(
                f"Dialogue: 3,{_ass_time(0)},{_ass_time(duration)},Watermark,,0,0,0,,"
                f"{{\\an{align}\\pos({wx},{wy})}}{_ass_escape(watermark[:40])}")
        # progress bar: ASS vector rectangle scaled 0 -> 100% over time
        dur_ms = int(duration * 1000)
        rect = f"m 0 0 l {W} 0 {W} 14 0 14"
        lines.append(
            f"Dialogue: 4,{_ass_time(0)},{_ass_time(duration)},ProgressTrack,,0,0,0,,"
            f"{{\\an7\\pos(0,{H - 14})\\p1\\bord0\\shad0}}{rect}{{\\p0}}")
        lines.append(
            f"Dialogue: 5,{_ass_time(0)},{_ass_time(duration)},Progress,,0,0,0,,"
            f"{{\\an7\\pos(0,{H - 14})\\p1\\bord0\\shad0\\fscx0\\fscy100"
            f"\\t(0,{dur_ms},\\fscx100)}}{rect}{{\\p0}}")
        for ev in events:
            parts = []
            for j, word in enumerate(ev["words"]):
                if j == ev["active"]:
                    parts.append(f"{{\\1c{tpl['highlight']}}}{_ass_escape(word)}{{\\r}}")
                else:
                    parts.append(_ass_escape(word))
            lines.append(
                f"Dialogue: 1,{_ass_time(ev['start'])},{_ass_time(ev['end'])},"
                f"Caption,,0,0,0,,{' '.join(parts)}")
        out = self.temp_dir / "captions.ass"
        out.write_text("\n".join(lines), encoding="utf-8")
        return out

    # ---------- render ----------
    def _section_spans(self, sections: list[str], duration: float,
                       word_boundaries: list[dict] | None,
                       script: str = "") -> list[tuple[float, float]]:
        from .script_utils import split_sentences
        sentences = split_sentences(script)
        lead = len(sentences[0].split()) if len(sentences) >= 5 else 0
        tail = len(sentences[-1].split()) if len(sentences) >= 5 else 0
        weights = [max(1, len(s.split())) for s in sections]
        if word_boundaries:
            total_words = max(1, len(word_boundaries))
            spans, done = [], lead
            for i, w in enumerate(weights):
                start_word = done
                done += w
                start = (word_boundaries[min(start_word, total_words - 1)]["start"]
                         if i or lead else 0.0)
                if i == 0:
                    start = 0.0  # first card visible during the intro
                # contiguous spans (sentence pauses belong to the
                # outgoing scene) or xfade offsets become invalid
                end = (word_boundaries[min(done, total_words - 1)]["start"]
                       if i < len(weights) - 1 else duration)
                spans.append((float(start), float(max(end, start + 0.5))))
            return spans
        total = lead + sum(weights) + tail
        spans, t = [], 0.0
        for i, w in enumerate(weights):
            span = duration * (w + (lead if i == 0 else 0)
                               + (tail if i == len(weights) - 1 else 0)) / total
            spans.append((t, duration if i == len(weights) - 1 else t + span))
            t += span
        return spans

    def create_shorts_video(self, script: str, audio_path: str, title: str = "",
                            images: list[str] | None = None,
                            theme: str = "soft_cream",
                            word_boundaries: list[dict] | None = None,
                            output_filename: Optional[str] = None,
                            progress: Optional[Callable[[float, str], None]] = None,
                            hook: str = "", watermark: str = "صحتك",
                            watermark_position: str = "top_left",
                            watermark_opacity: float = 0.75,
                            music: bool = True, music_volume: float = 0.12,
                            sfx: bool = True) -> Optional[str]:
        def report(pct: float, msg: str) -> None:
            if progress:
                progress(pct, msg)

        duration = TTSHandler.get_audio_duration(audio_path)
        if duration <= 0:
            print("❌ لا يمكن قراءة مدة الصوت")
            return None
        tpl_key = resolve_template(theme)
        tpl = TEMPLATES[tpl_key]
        report(0.55, "تجهيز المشاهد والترجمة...")
        sections = section_groups(script)
        spans = self._section_spans(sections, duration, word_boundaries, script)
        photos = [p for p in (images or []) if Path(p).exists()]
        scenes: list[Path] = []
        for i in range(len(sections)):
            photo = photos[i % len(photos)] if photos else None
            scenes.append(self.scene_image(tpl_key, sections, i,
                                           seed=i + 1, photo=photo))
        ass = self.build_ass(title, script, duration, tpl_key, word_boundaries,
                             watermark=watermark, hook=hook,
                             watermark_position=watermark_position,
                             watermark_opacity=watermark_opacity)

        fade = 0.35
        inputs: list[str] = []
        filters: list[str] = []
        for i, (scene, (start, end)) in enumerate(zip(scenes, spans)):
            seg = max(0.6, end - start) + (fade if i < len(scenes) - 1 else 0)
            inputs += ["-loop", "1", "-t", f"{seg:.3f}", "-i", str(scene)]
            # gentle slow pan (crop window moves), no zoompan black-out
            filters.append(
                f"[{i}:v]scale=1110:1973,"
                f"crop={W}:{H}:x='15+8*sin(t/{max(seg, 1):.2f}*PI)':y=26,"
                f"fps={FPS},format=yuv420p,setsar=1[v{i}]")
        if len(scenes) == 1:
            chain = "[v0]"
        else:
            chain = "[v0]"
            for i in range(1, len(scenes)):
                offset = max(0.1, spans[i][0] - fade / 2)
                out_label = f"[x{i}]"
                filters.append(
                    f"{chain}[v{i}]xfade=transition=fade:duration={fade}"
                    f":offset={offset:.3f}{out_label}")
                chain = out_label
        ass_path = str(ass).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")
        fonts = str(FONT_DIR).replace("\\", "/").replace(":", "\\:")
        accent = tpl["accent"]
        accent_hex = f"0x{accent[0]:02X}{accent[1]:02X}{accent[2]:02X}"
        filters.append(
            f"{chain}subtitles='{ass_path}':fontsdir='{fonts}'[vout]")

        audio_idx = len(scenes)
        inputs += ["-i", audio_path]
        audio_labels = [f"[{audio_idx}:a]"]
        next_idx = audio_idx + 1
        if music and music_volume > 0:
            bed = music_bed_path(self.temp_dir)
            inputs += ["-stream_loop", "-1", "-i", str(bed)]
            vol = max(0.0, min(0.6, music_volume))
            filters.append(
                f"[{next_idx}:a]volume={vol:.3f},"
                f"afade=t=in:st=0:d=1.2,"
                f"afade=t=out:st={max(0.0, duration - 1.5):.3f}:d=1.5[music]")
            audio_labels.append("[music]")
            next_idx += 1
        if sfx and len(spans) > 1:
            pop = pop_path(self.temp_dir)
            for i, (start, _end) in enumerate(spans[1:], start=1):
                inputs += ["-i", str(pop)]
                delay = int(start * 1000)
                filters.append(
                    f"[{next_idx}:a]volume=0.35,adelay={delay}|{delay}[pop{i}]")
                audio_labels.append(f"[pop{i}]")
                next_idx += 1
        if len(audio_labels) > 1:
            filters.append(
                f"{''.join(audio_labels)}amix=inputs={len(audio_labels)}"
                f":duration=first:dropout_transition=0:normalize=0,"
                f"alimiter=limit=0.95[aout]")
            audio_map = "[aout]"
        else:
            audio_map = f"{audio_idx}:a"

        if not output_filename:
            safe = re.sub(r"[^\w\- ]", "", title[:30]).strip().replace(" ", "_") or "short"
            output_filename = f"short_{int(time.time())}_{safe}.mp4"
        output_path = self.output_dir / output_filename
        cmd = ["ffmpeg", "-y", "-v", "error", "-stats", *inputs,
               "-filter_complex", ";".join(filters),
               "-map", "[vout]", "-map", audio_map,
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
               "-r", str(FPS), "-c:a", "aac", "-b:a", "160k",
               "-t", f"{duration:.3f}", "-movflags", "+faststart",
               str(output_path)]
        report(0.62, "تركيب الفيديو...")
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True)
        buf = ""
        assert proc.stdout is not None
        while True:
            chunk = proc.stdout.read(256)
            if not chunk:
                break
            buf += chunk
            for part in re.split(r"[\r\n]", buf):
                m = re.search(r"time=(\d+):(\d+):([\d.]+)", part)
                if m:
                    t = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
                    report(0.62 + 0.36 * min(1.0, t / duration), "تركيب الفيديو...")
            buf = buf[-8192:]
        proc.wait()
        if proc.returncode != 0 or not output_path.exists():
            print("❌ فشل ffmpeg في تركيب الفيديو")
            print(buf[-1500:])
            return None
        report(1.0, "اكتمل الفيديو")
        return str(output_path)

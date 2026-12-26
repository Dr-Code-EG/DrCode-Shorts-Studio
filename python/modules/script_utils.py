"""Script cleaning, sentence splitting and caption timing."""
from __future__ import annotations

import re

_EMOJI = re.compile(
    "[\U0001F600-\U0001F64F\U0001F300-\U0001F5FF"
    "\U0001F680-\U0001F6FF\U0001F1E0-\U0001F1FF☀-➿]+",
    flags=re.UNICODE,
)


def clean_text(text: str) -> str:
    text = re.sub(r"[*#\[\]{}\\|<>`_]", "", text or "")
    text = re.sub(r"https?://\S+", "", text)
    text = _EMOJI.sub("", text)
    return " ".join(text.split()).strip()


def split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!؟?؛\n])\s+", clean_text(text))
    return [p.strip() for p in parts if p.strip()]


def caption_chunks(text: str, max_words: int = 6) -> list[str]:
    """Group a script into short caption lines (sentence aware)."""
    chunks: list[str] = []
    for sentence in split_sentences(text):
        words = sentence.split()
        for i in range(0, len(words), max_words):
            chunks.append(" ".join(words[i:i + max_words]))
    return chunks


def proportional_timing(chunks: list[str], duration: float) -> list[tuple[float, float, str]]:
    """Fallback timing: each chunk gets time proportional to its length."""
    if not chunks or duration <= 0:
        return []
    weights = [max(1, len(c)) for c in chunks]
    total = sum(weights)
    out, t = [], 0.0
    for chunk, w in zip(chunks, weights):
        span = duration * w / total
        out.append((t, min(duration, t + span), chunk))
        t += span
    if out:
        s, _, c = out[-1]
        out[-1] = (s, duration, c)
    return out


def word_boundary_timing(words: list[dict], max_words: int = 6) -> list[tuple[float, float, str]]:
    """Exact caption timing from TTS word-boundary events.

    words: [{"text": str, "start": float, "end": float}, ...]
    """
    out: list[tuple[float, float, str]] = []
    for i in range(0, len(words), max_words):
        group = words[i:i + max_words]
        if not group:
            continue
        out.append((group[0]["start"], group[-1]["end"],
                    " ".join(w["text"] for w in group)))
    # close small gaps so captions do not flicker
    for i in range(len(out) - 1):
        s, e, c = out[i]
        if out[i + 1][0] - e < 0.35:
            out[i] = (s, out[i + 1][0], c)
    return out


def karaoke_events(script: str, duration: float,
                   words: list[dict] | None = None,
                   max_words: int = 5) -> list[dict]:
    """Word-by-word karaoke events.

    Uses real TTS word boundaries when available; otherwise splits the
    duration proportionally to word length. Each event shows one short
    chunk with exactly one active (highlighted) word:
    {"start", "end", "words": [str, ...], "active": int}
    """
    timed: list[dict] = []
    if words:
        timed = [{"text": w["text"], "start": float(w["start"]),
                  "end": float(w["end"])} for w in words if w.get("text")]
    if not timed:
        plain = clean_text(script).split()
        if not plain or duration <= 0:
            return []
        weights = [max(2, len(w)) for w in plain]
        total = sum(weights)
        t = 0.0
        for w, weight in zip(plain, weights):
            span = duration * weight / total
            timed.append({"text": w, "start": t, "end": min(duration, t + span)})
            t += span
    events: list[dict] = []
    for i in range(0, len(timed), max_words):
        group = timed[i:i + max_words]
        texts = [w["text"] for w in group]
        for j, w in enumerate(group):
            start = w["start"]
            # hold each word until the next one starts (no flicker gaps)
            end = group[j + 1]["start"] if j + 1 < len(group) else w["end"]
            if j == len(group) - 1 and i + max_words < len(timed):
                end = max(end, min(timed[i + max_words]["start"], end + 0.35))
            events.append({"start": start, "end": max(end, start + 0.08),
                           "words": texts, "active": j})
    return events


def section_groups(script: str, max_sections: int = 4) -> list[str]:
    """Group sentences into at most ``max_sections`` visual sections."""
    sentences = split_sentences(script)
    if not sentences:
        text = clean_text(script)
        return [text] if text else []
    if len(sentences) >= 5:
        # intro question + closing line frame the content; cards are
        # for the middle sections (e.g. the 3 habits in the sample)
        sentences = sentences[1:-1]
    if len(sentences) <= max_sections:
        return sentences
    groups: list[str] = []
    per = len(sentences) / max_sections
    for i in range(max_sections):
        part = sentences[int(i * per):int((i + 1) * per)] or [sentences[-1]]
        groups.append(" ".join(part))
    return groups

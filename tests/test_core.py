import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))

from modules.config_manager import ConfigManager
from modules.script_utils import (caption_chunks, clean_text, karaoke_events,
                                  proportional_timing, section_groups,
                                  word_boundary_timing)
from modules.video_maker import (TEMPLATES, VideoMaker, _ass_escape,
                                 public_templates, resolve_template)


class TestScriptUtils(unittest.TestCase):
    def test_clean_removes_markdown_and_emoji(self):
        self.assertEqual(clean_text("**أهلا** 🎬 بالعالم #tag"), "أهلا بالعالم tag")

    def test_caption_chunks_sentence_aware(self):
        chunks = caption_chunks("واحد اتنين تلاتة أربعة خمسة ستة سبعة. جملة تانية هنا.")
        self.assertTrue(all(len(c.split()) <= 6 for c in chunks))
        self.assertEqual(chunks[-1], "جملة تانية هنا.")

    def test_proportional_timing_covers_duration(self):
        cues = proportional_timing(["أ", "ب ب ب", "ج"], 10.0)
        self.assertEqual(cues[0][0], 0.0)
        self.assertEqual(cues[-1][1], 10.0)
        self.assertTrue(all(cues[i][1] <= cues[i + 1][0] + 1e-9
                            for i in range(len(cues) - 1)))

    def test_word_boundary_timing(self):
        words = [{"text": f"ك{i}", "start": i * 0.5, "end": i * 0.5 + 0.4}
                 for i in range(13)]
        cues = word_boundary_timing(words, max_words=6)
        self.assertEqual(len(cues), 3)
        self.assertEqual(cues[0][0], 0.0)
        self.assertIn("ك12", cues[-1][2])


class TestConfig(unittest.TestCase):
    def test_env_key_and_status_hides_secrets(self):
        os.environ["GEMINI_API_KEY"] = "test-key-123456"
        try:
            cfg = ConfigManager(config_file="/nonexistent-dir/config.json")
            self.assertTrue(cfg.status()["gemini"])
            self.assertNotIn("test-key", str(cfg.status()))
        finally:
            del os.environ["GEMINI_API_KEY"]

    def test_defaults_no_keys_needed(self):
        cfg = ConfigManager(config_file="/nonexistent-dir/config.json")
        self.assertEqual(cfg.get("tts_engine"), "edge")
        self.assertFalse(cfg.get("use_n8n"))


class TestVideoMaker(unittest.TestCase):
    def test_ass_escape(self):
        self.assertEqual(_ass_escape("a{b}\\c"), "a\\{b\\}\\\\c")

    def test_templates_present(self):
        self.assertIn("soft_cream", TEMPLATES)
        self.assertGreaterEqual(len(TEMPLATES), 5)
        self.assertEqual(resolve_template("cream"), "soft_cream")
        self.assertEqual(resolve_template("unknown"), "soft_cream")
        for tpl in public_templates().values():
            self.assertIn("css", tpl)
            self.assertIn("label", tpl)

    def test_karaoke_real_word_timings(self):
        words = [{"text": f"ك{i}", "start": i * 0.4, "end": i * 0.4 + 0.35}
                 for i in range(11)]
        events = karaoke_events("نص", 4.4, words)
        self.assertEqual(len(events), 11)
        self.assertEqual(events[0]["active"], 0)
        self.assertEqual(events[5]["words"][0], "ك5")
        self.assertTrue(all(e["end"] > e["start"] for e in events))
        # exactly one active word per event, inside its chunk
        self.assertTrue(all(0 <= e["active"] < len(e["words"]) for e in events))

    def test_karaoke_fallback_proportional(self):
        events = karaoke_events("واحد اتنين تلاتة أربعة", 8.0)
        self.assertEqual(len(events), 4)
        self.assertEqual(events[0]["start"], 0.0)
        self.assertAlmostEqual(events[-1]["end"], 8.0, places=5)

    def test_section_groups_cap(self):
        groups = section_groups("أ. ب. ج. د. هـ. و. ز.")
        self.assertLessEqual(len(groups), 4)
        self.assertEqual(section_groups("جملة واحدة فقط."), ["جملة واحدة فقط."])

    def test_ass_karaoke_hook_watermark(self):
        import tempfile
        cfg = ConfigManager(config_file="/nonexistent-dir/config.json")
        maker = VideoMaker(cfg)
        with tempfile.TemporaryDirectory() as td:
            maker.temp_dir = Path(td)
            words = [{"text": w, "start": i * 0.5, "end": i * 0.5 + 0.45}
                     for i, w in enumerate("هل تعلم أن الماء مهم".split())]
            ass = maker.build_ass("عنوان", "هل تعلم أن الماء مهم", 3.0,
                                  "soft_cream", words,
                                  watermark="صحتك", hook="٣ عادات | تغيّر يومك")
            text = ass.read_text(encoding="utf-8")
        self.assertIn("HookMain", text)
        self.assertIn("HookAccent", text)
        self.assertIn("صحتك", text)
        self.assertIn("\\1c", text)  # highlighted spoken word
        self.assertIn("Caption,Cairo,100", text)  # large readable caption


if __name__ == "__main__":
    unittest.main()

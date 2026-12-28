"""إعادة المحاولة بعد رفض التشابه: زاوية مختلفة + ممنوع نسخ قوائم الأسماء.

الحادثة (٢٨ ديسمبر): NR-20261228-0007 اترفض مرتين لأن الكاتب نسخ قائمة فريق العمل
من «عكاظ» (تشابه ٦٧٪)، وإعادة الصياغة على نفس المحتوى كانت هتفشل تاني.
"""
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common, writer  # noqa: E402


class RetryAngleTests(unittest.TestCase):
    def note_for(self, last_error):
        item = {"request_id": "NR-TEST", "last_error_ar": last_error,
                "topic": {"sources": [{"name": "أ", "url": "https://a.example/1"},
                                      {"name": "ب", "url": "https://b.example/2"}]},
                "events": [], "attempts": {}}
        captured = {}

        def fake_ai(client, model, system, prompt, **kwargs):
            captured["prompt"] = prompt
            return '{"insufficient": true, "reason": "اختبار"}'

        with mock.patch.object(writer, "build_sources_block",
                               lambda src, rid="": ("نص " * 400, [], [])), \
             mock.patch.object(common, "ai_client", lambda: (object(), "m")), \
             mock.patch.object(common, "ai_text", fake_ai), \
             mock.patch.object(common, "save_queue", lambda q: None), \
             mock.patch.object(common, "git_commit", lambda p, m: True), \
             mock.patch.object(common, "log_run", lambda *a, **k: None):
            writer.handler({"items": [], "policy": {}}, item)
        return captured.get("prompt", "")

    def test_similarity_rejection_asks_for_a_different_angle(self):
        prompt = self.note_for("جملة قريبة أوي من نص «عكاظ» (تشابه 67%) …")
        self.assertIn("غيّر الزاوية", prompt)
        self.assertIn("ممنوع نسخ قائمة أسماء", prompt)

    def test_other_rejections_do_not_add_the_angle_rules(self):
        prompt = self.note_for("طول المقال 289 كلمة وأقل من الحد 300")
        self.assertNotIn("غيّر الزاوية", prompt)


if __name__ == "__main__":
    unittest.main()

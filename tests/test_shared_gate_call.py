# -*- coding: utf-8 -*-
"""النداء على البوابة المشتركة: [البوابة, "--json"] + وسائط، ومفيش مسار ملف positional.

النداء القديم كان بيبعت مسار الصورة كوسيط positional، والبوابة المشتركة
(scripts/media_gate2.py) ما بتقبلش الشكل ده، فكانت بترجع خطأ والنشر بيقع على
البوابة المحلية من غير ما حد ياخد باله (تقرير Main، 29 ديسمبر 2026).
"""
import json
import subprocess
import unittest
from pathlib import Path
from unittest import mock

import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from newsroom import common, publisher  # noqa: E402


class SharedGateCallTests(unittest.TestCase):
    def test_shared_gate_is_the_argparse_gate(self):
        self.assertEqual(publisher.SHARED_GATE.name, "media_gate2.py")
        self.assertEqual(publisher.SHARED_GATE.parent.name, "scripts")

    def test_generated_image_uses_local_fallback_flag(self):
        for rights in (common.RIGHTS_AI, common.RIGHTS_LOCAL_FALLBACK):
            self.assertEqual(publisher.media_gate_args({"rights": rights}, "https://x/y.jpg"),
                             ["--local-fallback"])

    def test_real_image_uses_its_published_url(self):
        self.assertEqual(publisher.media_gate_args({"rights": "commons"}, "https://x/y.jpg"),
                         ["--image-url", "https://x/y.jpg"])

    def _run(self, image, url):
        captured = {}

        def fake_run(command, **kwargs):
            captured["command"] = command
            payload = {"ok": True, "reason": "تمام", "checks": {"fill": True}}
            return subprocess.CompletedProcess(command, 0, json.dumps(payload), "")

        with mock.patch.object(publisher.subprocess, "run", side_effect=fake_run):
            verdict = publisher.run_shared_gate(url, image)
        return captured["command"], verdict

    def test_call_shape_has_json_and_no_positional_path(self):
        command, verdict = self._run({"rights": common.RIGHTS_AI}, "https://x/y.jpg")
        self.assertEqual(command[1], str(publisher.SHARED_GATE))
        self.assertEqual(command[2], "--json")
        self.assertIn("--local-fallback", command)
        tail = [part for part in command[3:] if not part.startswith("--")]
        self.assertEqual(tail, [], "مفيش مسار ملف positional في نداء البوابة المشتركة")
        self.assertTrue(verdict["ok"])
        self.assertEqual(verdict["script"], "scripts/media_gate2.py")

    def test_real_image_call_carries_the_url(self):
        command, verdict = self._run({"rights": "commons"}, "https://sozanhnedy-bot.github.io/-/a.jpg")
        self.assertEqual(command[2], "--json")
        self.assertIn("--image-url", command)
        self.assertIn("https://sozanhnedy-bot.github.io/-/a.jpg", command)
        self.assertTrue(verdict["ok"])

    def test_unreadable_output_falls_back_instead_of_passing(self):
        def fake_run(command, **kwargs):
            return subprocess.CompletedProcess(command, 1, "not json", "boom")

        with mock.patch.object(publisher.subprocess, "run", side_effect=fake_run):
            verdict = publisher.run_shared_gate("https://x/y.jpg", {"rights": "commons"})
        self.assertIsNone(verdict)


if __name__ == "__main__":
    unittest.main()

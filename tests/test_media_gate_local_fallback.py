"""البديل المحلي المتولّد لازم يعدّي بوابة الميديا صراحةً، مش بالصدفة.

- البوابة المحلية (scripts/media_gate2.py) بتقبل --local-fallback وبتكتب السبب في التقرير.
- البوابة المشتركة (tools/media_gate2.py) نفس الحكاية على ملف محلي.
- صورة مولّدة غير موثّقة من غير العلم تترفض زي ما هي.
"""
import io
import json
import subprocess
import sys
import unittest
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent


def run(cmd: list[str]) -> tuple[int, str]:
    completed = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, timeout=180)
    return completed.returncode, completed.stdout + completed.stderr


class LocalFallbackGateTests(unittest.TestCase):
    def test_scripts_gate_accepts_local_fallback_explicitly(self):
        code, out = run([sys.executable, "scripts/media_gate2.py", "--local-fallback", "--json"])
        self.assertEqual(code, 0, out)
        payload = json.loads(out.strip().splitlines()[-1])
        self.assertTrue(payload["ok"])
        self.assertIn("local-fallback", payload["reason"])
        self.assertTrue(payload["checks"]["local_fallback"])

    def test_tools_gate_accepts_local_fallback_for_file(self):
        path = Path("/tmp/gate-fallback-test.jpg")
        Image.new("RGB", (1200, 675), (18, 38, 62)).save(path, "JPEG")
        code, out = run([sys.executable, "tools/media_gate2.py", str(path), "--json",
                         "--local-fallback"])
        self.assertEqual(code, 0, out)
        payload = json.loads(out[out.index("["):])
        self.assertTrue(payload[0]["ok"])
        self.assertIn("local-fallback", payload[0]["reasons"][0])

    def test_unverified_flat_image_is_still_rejected(self):
        path = Path("/tmp/gate-flat-test.jpg")
        Image.new("RGB", (1200, 675), (20, 40, 63)).save(path, "JPEG")
        code, out = run([sys.executable, "tools/media_gate2.py", str(path), "--json"])
        self.assertNotEqual(code, 0, out)
        payload = json.loads(out[out.index("["):])
        self.assertFalse(payload[0]["ok"])

    def test_publisher_passes_the_flag_only_for_generated_local(self):
        sys.path.insert(0, str(ROOT))
        from newsroom import publisher
        self.assertEqual(publisher.gate_extra_args({"rights": "generated_local"}),
                         ["--local-fallback"])
        self.assertEqual(publisher.gate_extra_args({"rights": "commons"}), [])
        self.assertEqual(publisher.gate_extra_args({}), [])


if __name__ == "__main__":
    unittest.main()

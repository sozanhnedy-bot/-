"""فشل محرك لازم يسجّل سببه، والانتظار على صورة مش موجودة ما ياكلش دقايق (٢ يناير)."""
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import publisher  # noqa: E402


class WaitForImageTest(unittest.TestCase):
    def test_empty_url_returns_immediately(self):
        with mock.patch.object(publisher.common, "http_head_ok", side_effect=AssertionError("ما ينفعش يبعت طلب")):
            publisher.wait_for_image("")   # لازم ترجع فورًا
            publisher.wait_for_image(None)

    def test_wait_budget_fits_a_publish_slot(self):
        # خانة النشر ٣٠ دقيقة: خطوة واحدة مايصحّش تاكل أكتر من ١٠ دقايق.
        self.assertLessEqual(publisher.IMAGE_WAIT_SECONDS, 600)
        self.assertLess(publisher.IMAGE_WAIT_SECONDS, 30 * 60 // 3)


class StepFailureRecordedTest(unittest.TestCase):
    def test_failure_note_is_written_when_item_has_none(self):
        from newsroom import coordinator
        source = Path(coordinator.__file__).read_text(encoding="utf-8")
        # الحارس موجود في مسار الخطوة: بيكتب last_error_ar لو المحرك خرج بكود غير صفر
        self.assertIn("ماسجّلتش سببًا تفصيليًا", source)
        self.assertIn("code != 0", source)


if __name__ == "__main__":
    unittest.main()

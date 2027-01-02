"""حزام تاني في الناشر: عنوان اسم موضوع ماينشرش (٢ يناير ٢٠٢٧).

الرادار بقى يرمي الترند اللي عنوانه اسم دولة من الأول، وده حزام لو بند زي ده دخل
الطابور قبل الإصلاح — 0014 «الإمارات العربية المتحدة».
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common, publisher  # noqa: E402


def item(title):
    return {"request_id": "NR-T-TITLE", "state": common.STATE_QUEUED,
            "stage": common.STAGE_PUBLISHER, "events": [],
            "article": {"title": title, "html": "<p>نص</p>", "text": "نص"}}


class PublisherTitleGuardTest(unittest.TestCase):
    def test_a_bare_entity_title_is_rejected_to_the_writer(self):
        with self.assertRaises(common.Rejection) as caught:
            publisher.handler({"items": []}, item("الإمارات العربية المتحدة"))
        self.assertEqual(caught.exception.target_stage, common.STAGE_WRITER)
        self.assertIn("مش جملة خبرية", str(caught.exception))

    def test_a_real_headline_is_not_rejected_by_this_gate(self):
        with self.assertRaises(common.Rejection) as caught:
            publisher.handler({"items": []}, item("السعودية تعلن اعتراض 5 صواريخ إيرانية"))
        self.assertNotIn("مش جملة خبرية", str(caught.exception))


if __name__ == "__main__":
    unittest.main()

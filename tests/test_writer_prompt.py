"""قالب الكاتب لازم يتفرمت من غير ما يقع، ويحتفظ بمثال JSON بتاع «مصادر غير كافية».

الحادثة: مثال JSON كان مكتوب بأقواس فردية جوه PROMPT، فـ str.format كان بيقرأ
`{"insufficient": true, ...}` كاسم حقل ويضرب KeyError '"insufficient"' — وكل
شغلانات الكاتب كانت بتتوقف blocked.
"""
import re
import unittest
from pathlib import Path

WRITER = Path(__file__).resolve().parent.parent / "newsroom" / "writer.py"


class WriterPromptTests(unittest.TestCase):
    def setUp(self):
        source = WRITER.read_text(encoding="utf-8")
        self.prompt = re.search(r'PROMPT = """(.*?)"""', source, re.S).group(1)

    def test_prompt_formats_without_key_error(self):
        rendered = self.prompt.format(
            original_heading="قراءة غرفة الأخبار",
            first_source="سكاي نيوز عربية",
            labels="مصر، رياضة",
            editor_note="",
            sources="[المصدر 1] الاسم: سكاي نيوز عربية\nالرابط: https://example.com\nالنص:\n...",
        )
        # الهيكل المطلوب في الطلب هو نفسه REQUIRED_HEADINGS، و«قراءة غرفة الأخبار»
        # اتشالت من الخطة (٣٠ ديسمبر) فمش لازم تظهر في الطلب.
        for heading in ("الحقائق", "الخلفية", "ليه يهمك", "اللي بعده"):
            self.assertIn(heading, rendered)
        self.assertNotIn("قراءة غرفة الأخبار", rendered)
        self.assertIn("سكاي نيوز عربية", rendered)

    def test_insufficient_example_stays_literal_json(self):
        rendered = self.prompt.format(
            original_heading="h", first_source="s", labels="l",
            editor_note="", sources="src",
        )
        self.assertIn('{"insufficient": true', rendered)
        self.assertNotIn('{{"insufficient"', rendered)


if __name__ == "__main__":
    unittest.main()

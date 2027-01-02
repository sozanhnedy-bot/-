"""الحد المطلوب للمقال: أرضية واحدة ٣٨٠ لكل البنود.

القرار النهائي (٣٠ ديسمبر): مسار التمديد اتشال — كان بيرجع insufficient كل مرة،
فكان بيسجل رفض مش بيمدّ حاجة. والأرضية بقت ٣٨٠ لكل بند لأن سقف الكاتب ٣٧٠–٤٠٣.
"""
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common, writer  # noqa: E402

SOURCES = [{"name": "أ", "url": "https://a.example/1"},
           {"name": "ب", "url": "https://b.example/2"}]
FACTS = {"facts": ["الرسوم زادت ٤٠ جنيهًا للرحلة", "التطبيق بدأ يناير",
                   "المطار رفع الطاقة الاستيعابية", "المصادر قالت إن الزيادة سنوية",
                   "الحكومة نفت أي رسوم إضافية", "الزيادة تشمل الرحلات الدولية",
                   "الشركات طلبت مهلة للتطبيق", "الرسوم القديمة كانت ٣٥٠ جنيهًا",
                   "المطار قال إن الزيادة تموّل تطوير الصالات",
                   "شركات الطيران اعترضت على التوقيت",
                   "التطبيق يبدأ مع أول يناير", "الإيصال يوضح بند الرسوم منفصلًا",
                   "المسافرون اشتكوا من التطبيق المفاجئ"],
         "quotes": [], "names": [], "numbers": ["40", "350"]}


def article_html(paragraphs: int, words: int = 40) -> str:
    body = "".join(f'<h2 dir="rtl">{heading}</h2>' for heading in writer.REQUIRED_HEADINGS)
    for index in range(paragraphs):
        chunk = " ".join(f"تفصيل{index}{number} عن الخبر ومعلومة إضافية" for number in range(words // 5))
        body += f'<p dir="rtl">{chunk}</p>'
    return body


def article_json(paragraphs: int) -> str:
    html = article_html(paragraphs)
    return json.dumps({"title": "عنوان تجريبي طويل بما يكفي للفحص", "labels": ["عرب"],
                       "html": html, "text": common.strip_tags(html),
                       "sources": SOURCES}, ensure_ascii=False)


class Script:
    def __init__(self, replies):
        self.replies = list(replies)
        self.prompts = []

    def __call__(self, client, model, system, prompt, **kwargs):
        self.prompts.append(prompt)
        return self.replies.pop(0) if self.replies else "{}"


class RequiredWordsTests(unittest.TestCase):
    def test_the_floor_is_flat_whatever_the_material(self):
        for material in (10, 1417, 2287, 5000, 40000):
            self.assertEqual(writer.required_article_words(material), writer.MIN_WORDS)

    def test_the_floor_is_450_for_every_item(self):
        self.assertEqual(writer.MIN_WORDS, 450)
        self.assertEqual(writer.min_article_words(None), 450)
        self.assertEqual(writer.min_article_words({"sources": SOURCES}), 450)
        self.assertEqual(writer.min_article_words({"sources": SOURCES * 3}), 450)

    def test_the_extension_is_one_explicit_attempt_not_a_loop(self):
        """قرار ٢ يناير ٢٠٢٧: مسار التمديد القديم (حلقة) اتشال، ومحلّه محاولة واحدة صريحة."""
        self.assertFalse(hasattr(writer, "extend_article"))
        self.assertTrue(hasattr(writer, "extend_article_once"))
        self.assertTrue(hasattr(writer, "EXTEND_PROMPT"))


if __name__ == "__main__":
    unittest.main()

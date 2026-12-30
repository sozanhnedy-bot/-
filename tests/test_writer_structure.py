"""الهيكل الإلزامي: المقال مايعدّيش من الكاتب لو ناقص قسم من الأقسام الخمسة.

الحادثة: NR-20261227-0009 اتنشر بأقسام مختلفة (عنوانين اجتهاد من الكاتب بدل
الحقائق/الخلفية/ليه يهمك/اللي بعده/قراءة غرفة الأخبار).
"""
import unittest

from newsroom import common, writer


def payload(headings):
    body = "".join(f'<h2 dir="rtl">{h}</h2>' for h in headings)
    body += "".join('<p dir="rtl">' + ("كلمة " * 40) + "</p>" for _ in range(13))
    html = body
    return {"title": "عنوان تجريبي طويل بما يكفي للفحص", "labels": ["تقارير"],
            "html": html, "text": "نص",
            "sources": [{"name": "أ", "url": "https://a.example/1"},
                        {"name": "ب", "url": "https://b.example/2"}]}


TOPIC = {"sources": [{"name": "أ", "url": "https://a.example/1"},
                     {"name": "ب", "url": "https://b.example/2"}]}


class WriterStructureTests(unittest.TestCase):
    def test_all_five_headings_pass_the_structure_check(self):
        try:
            writer.validate(payload(writer.REQUIRED_HEADINGS), TOPIC)
        except common.RobotError as exc:
            self.fail(f"الهيكل الكامل اترفض: {exc}")

    def test_missing_heading_is_rejected_with_its_name(self):
        headings = [h for h in writer.REQUIRED_HEADINGS if h != "اللي بعده"]
        with self.assertRaises(common.RobotError) as ctx:
            writer.validate(payload(headings), TOPIC)
        self.assertIn("اللي بعده", str(ctx.exception))

    def test_custom_headings_are_rejected(self):
        with self.assertRaises(common.RobotError) as ctx:
            writer.validate(payload(["أسعار اليورو في البنك المركزي",
                                     "خلفية التغيرات الأسبوعية"]), TOPIC)
        self.assertIn("الأقسام الإلزامية", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()

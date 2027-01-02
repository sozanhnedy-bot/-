"""حارس الحشو: الطول مايتحققش بإعادة الصياغة.

الحادثة (٣٠ ديسمبر): NR-20261229-0010 «اعراض متحور كورونا الجديد» رجع ٢٦٣ ثم ٢٨٠
كلمة من ١٤٢٦ كلمة مادة خام، ووقف على حد الـ٣٠٠ كلمة. الطلب من الأب: ممنوع الكاتب
يوصل لحد الطول بلفة حوالين العنوان أو بتكرار نفس الكلام — لو المادة مش قادرة تحمل
خبر حقيقي، البند يترمي بدل ما ينشر ويبقى محتوى رقيق.

الحدود مقاسة على آخر ١٦ مقال منشور من الغرفة: أعلى تكرار ٢.٤٪، وأعلى لفة حوالين
العنوان ٥.٩٪ — فالحدين ١٠٪ و٢٥٪ مابتلمسش أي مقال حقيقي.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common, writer  # noqa: E402

PADDED = " ".join(["ارتفاع الحرارة والتهاب الحلق والسعال من أعراض المتحور الجديد"] * 12)
VARIED = (
    "أعلنت وزارة الصحة تسجيل ١٤ حالة إصابة بالمتحور الجديد خلال الأسبوع الماضي في ثلاث محافظات. "
    "وقال المتحدث إن الحالات تركزت في الفئة العمرية فوق الستين وأصحاب الأمراض المزمنة. "
    "وأضاف أن المستشفيات رفعت جاهزيتها في أقسام العناية المركزة تحسبًا لزيادة الإشغال. "
    "من جهتها، ذكرت منظمة الصحة أن السلالة الجديدة أسرع انتشارًا لكنها أقل حدة من السابقة. "
    "ودعت الوزارة المواطنين إلى تلقي الجرعة التنشيطية في المراكز الصحية المجانية. "
    "وأشارت مصادر محلية إلى أن مخزون اللقاحات يكفي حتى نهاية الربع الأول من العام المقبل."
)
TITLE = "اعراض متحور كورونا الجديد"


class RepeatRatioTests(unittest.TestCase):
    def test_repeated_sentences_score_high(self):
        self.assertGreater(writer.repeat_ratio(PADDED), writer.MAX_REPEAT_RATIO)

    def test_varied_prose_scores_low(self):
        self.assertLess(writer.repeat_ratio(VARIED), writer.MAX_REPEAT_RATIO)


class HeadlineEchoTests(unittest.TestCase):
    def test_sentences_made_of_title_words_score_high(self):
        text = ("متحور كورونا الجديد اعراض متحور كورونا الجديد. "
                "اعراض متحور كورونا الجديد كورونا الجديد. "
                "متحور كورونا الجديد اعراض جديدة.")
        self.assertGreater(writer.headline_echo(text, TITLE), writer.MAX_HEADLINE_ECHO)

    def test_real_reporting_scores_zero(self):
        self.assertEqual(writer.headline_echo(VARIED, TITLE), 0.0)


class CheckPaddingTests(unittest.TestCase):
    def test_padding_is_rejected_with_a_reason(self):
        with self.assertRaises(common.RobotError) as caught:
            writer.check_padding(TITLE, PADDED)
        self.assertIn("تكرار", str(caught.exception))

    def test_headline_looping_is_rejected(self):
        # لفة حوالين العنوان بتوقع على حارس التكرار أو حارس العنوان — المهم إنها ماتنشرش.
        looping = ("متحور كورونا الجديد اعراض متحور كورونا الجديد. "
                   "اعراض متحور كورونا الجديد متحور كورونا الجديد. "
                   "كورونا الجديد اعراض متحور كورونا الجديد.")
        with self.assertRaises(common.RobotError):
            writer.check_padding(TITLE, looping)

    def test_a_real_article_passes(self):
        try:
            writer.check_padding(TITLE, VARIED)
        except common.RobotError as exc:
            self.fail(f"مقال حقيقي اترفض كحشو: {exc}")


class MaterialRatioTests(unittest.TestCase):
    def test_a_thin_source_is_rejected_for_being_thin(self):
        # النسبة بقت فحص على المادة نفسها، مش مضاعف يرفع المطلوب (قرار ٣٠ ديسمبر).
        # قرار ٢ يناير ٢٠٢٧: أرضية المادة ٢٢٠ كلمة، فـ١٥٠ كلمة مادة تترفض.
        with self.assertRaises(common.RobotError) as caught:
            writer.check_material_ratio(450, 150)
        self.assertIn("رقيقة", str(caught.exception))

    def test_a_short_article_from_a_rich_source_is_not_a_ratio_failure(self):
        # ٣٥٦ كلمة من ٢٥٠٠ كانت بتترفض بالنسبة؛ دلوقتي الطول بيتقاس على ٤٥٠ في validate.
        try:
            writer.check_material_ratio(356, 2500)
        except common.RobotError as exc:
            self.fail(f"مقال من مادة غنية اترفض بالنسبة: {exc}")

    def test_an_article_that_uses_the_material_passes(self):
        try:
            writer.check_material_ratio(520, 1600)
        except common.RobotError as exc:
            self.fail(f"مقال بيستخدم المادة اترفض: {exc}")

    def test_a_huge_source_is_still_writable(self):
        writer.check_material_ratio(writer.MAX_WORDS, 40000)


class SourceFloorTests(unittest.TestCase):
    def test_floor_is_below_the_thinnest_real_item(self):
        # أقل بند حقيقي في آخر ١٦ بند كان ٥٧٧ كلمة مادة خام.
        self.assertLess(writer.MIN_SOURCE_WORDS, 577)

    def test_floor_is_its_own_number_not_the_article_floor(self):
        # قرار ٢ يناير ٢٠٢٧: أرضية المادة ٢٢٠، وأرضية المقال ٣٣٠. مش نفس الرقم:
        # بند بمصدر واحد حقيقي ٢٥٠ كلمة مادة لازم يتكتب مش يترمي.
        self.assertEqual(writer.MIN_SOURCE_WORDS, 220)
        self.assertLess(writer.MIN_SOURCE_WORDS, writer.MIN_WORDS)


if __name__ == "__main__":
    unittest.main()

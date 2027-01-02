"""بوابة «خبر واحد» بتحكم على المتن، مش على العنوان (٢ يناير ٢٠٢٧).

بوستين مدمجين نزلوا في ليلة واحدة: 0046 و0001. الاتنين عدّوا لأن الفحص كان
على العنوان بس. الاختبارات دي بتثبت إن الفحص بقى على المتن.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from newsroom import publisher  # noqa: E402


def art(html, title="عنوان"):
    return {"title": title, "html": html}



class BodyRoundupGateTest(unittest.TestCase):
    def test_single_story_passes(self):
        html = ("<p dir='rtl'>أصيب ثمانية أشخاص إثر انفجار شاحنة في مانهاتن، وقالت الشرطة "
                "إن الحادث عرضي.</p><p dir='rtl'>وأضافت أن الانفجار نجم عن قارورة غاز.</p>")
        assert publisher.body_is_roundup(art(html)) is False


    def test_item_0001_regional_roundup_is_rejected(self):
        html = ("<p>أدت الضربات في إيران إلى صفارات إنذار في إسرائيل، وأغلقت طهران مجالها الجوي.</p>"
                "<p>على صعيد الدول المجاورة، أعلنت الإمارات رصدها لتهديد صاروخي.</p>"
                "<p>وفي العراق سُمع دوي انفجارات في المنطقة الخضراء، وشهدت سماء الأردن اعتراضات.</p>"
                "<p>من جهتها، أغلقت سوريا مجالها الجوي ومطار دمشق.</p>")
        assert publisher.body_is_roundup(art(html)) is True


    def test_item_0046_three_topics_is_rejected(self):
        html = ("<p>انفجار شاحنة في مانهاتن أصاب ثمانية.</p>"
                "<p>وفي شأن قضائي منفصل، قرر حاكم ويسكونسن تعديل حكم السجن المؤبد.</p>"
                "<p>على الصعيد العسكري، أفادت تقارير بأن واشنطن تستعد لضربة في كوبا.</p>")
        assert publisher.body_is_roundup(art(html)) is True


    def test_agent_story_naming_several_countries_passes(self):
        """0048: إيران وإسرائيل وأميركا وبريطانيا مذكورين، لكنه خبر واحد."""
        html = ("<p>نقلت «اندبندنت عربية» عن «إرنا» سماع دوي ثلاثة انفجارات في مشهد.</p>"
                "<p>ولم تؤكد إيران ولا الولايات المتحدة ولا إسرائيل رسميًا أي معلومة عن القصف.</p>"
                "<p>وفي ردّ على هذه التطورات، عقد آندي بيرنهام اجتماعًا لبحث الوضع الأمني في إيران، "
                "بالتزامن مع إجلاء بريطانيا طاقمها الدبلوماسي.</p>")
        assert publisher.body_is_roundup(art(html)) is False


    def test_five_countries_without_transition_cues_pass(self):
        """0048: إيران وإسرائيل والعراق وأميركا وبريطانيا — خبر واحد، صفر علامات انتقال."""
        html = ("<p>نقلت «إندبندنت عربية» عن «إرنا» سماع دوي انفجارات في مشهد الإيرانية.</p>"
                "<p>ولم تؤكد إيران ولا الولايات المتحدة ولا إسرائيل أي معلومة عن القصف، "
                "فيما قالت بريطانيا إنها تتابع الوضع، وأعلنت العراق إغلاق مجالها الجوي.</p>")
        self.assertFalse(publisher.body_is_roundup(art(html)))

    def test_one_cue_alone_is_not_a_roundup(self):
        """قرار ٢ يناير: علامة انتقال واحدة مش كفاية — الحكم على علامتين أو أكتر."""
        html = ("<p>دوت صفارات الإنذار في إسرائيل بعد إطلاق صاروخ من إيران.</p>"
                "<p>وفي شأن منفصل، أعلنت سوريا إغلاق معبرها الحدودي مع العراق.</p>")
        self.assertFalse(publisher.body_is_roundup(art(html)))

    def test_two_cues_are_a_roundup_even_without_countries(self):
        html = ("<p>أعلنت الشركة نتائجها الفصلية.</p>"
                "<p>وفي سياق متصل، ارتفع سعر السهم في بورصة لندن.</p>"
                "<p>في غضون ذلك، قال المحللون إن التوقعات إيجابية.</p>")
        self.assertTrue(publisher.body_is_roundup(art(html)))

    def test_empty_body_is_not_a_roundup(self):
        assert publisher.body_is_roundup(art("")) is False
        assert publisher.body_is_roundup({}) is False


    def _root(self, payload):
        """مجلد مصادر مؤقت — بيتحط في common.SOURCES_DIR مش في مسار مبني بالإيد."""
        import json, tempfile
        from pathlib import Path as _P
        from unittest import mock
        sources = _P(tempfile.mkdtemp()) / "sources"
        sources.mkdir(parents=True)
        if payload is not None:
            (sources / "NR-X.json").write_text(
                json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        return sources, mock

    def test_thin_sourcing_blocks_a_single_short_source(self):
        tmp, mock = self._root({"sources": [{"name": "سي إن إن", "text": "كلمة " * 26}]})
        with mock.patch.object(publisher.common, "SOURCES_DIR", tmp):
            reason = publisher.thin_sourcing({"request_id": "NR-X"})
        self.assertIn("مصادر رقيقة", reason)

    def test_two_solid_sources_pass(self):
        tmp, mock = self._root({"sources": [{"name": "أ", "text": "كلمة " * 120},
                                            {"name": "ب", "text": "كلمة " * 90}]})
        with mock.patch.object(publisher.common, "SOURCES_DIR", tmp):
            self.assertEqual(publisher.thin_sourcing({"request_id": "NR-X"}), "")

    def test_agent_written_item_is_exempt_when_it_has_a_readable_source(self):
        # قرار ٢ يناير: الاستثناء شغال طول ما فيه مصدر واحد مقروء على الأقل.
        tmp, mock = self._root({"sources": [{"name": "أ", "text": "كلمة " * 80}]})
        with mock.patch.object(publisher.common, "SOURCES_DIR", tmp):
            self.assertEqual(
                publisher.thin_sourcing({"request_id": "NR-X", "written_by": "agent"}), "")

    def test_agent_written_item_with_only_short_sources_is_blocked_for_review(self):
        tmp, mock = self._root({"sources": [{"name": "أ", "text": "كلمة " * 26}]})
        with mock.patch.object(publisher.common, "SOURCES_DIR", tmp):
            self.assertIn("متوقف للمراجعة",
                          publisher.thin_sourcing({"request_id": "NR-X",
                                                   "written_by": "agent"}))

    def test_agent_written_item_without_a_sources_file_is_blocked_for_review(self):
        tmp, mock = self._root(None)
        with mock.patch.object(publisher.common, "SOURCES_DIR", tmp):
            self.assertIn("بند وكيل من غير ملف نصوص مصادر",
                          publisher.thin_sourcing({"request_id": "NR-X",
                                                   "written_by": "agent"}))

    def test_missing_sources_file_blocks(self):
        tmp, mock = self._root(None)
        with mock.patch.object(publisher.common, "SOURCES_DIR", tmp):
            self.assertIn("مفيش ملف نصوص مصادر",
                          publisher.thin_sourcing({"request_id": "NR-X"}))


if __name__ == "__main__":
    unittest.main()

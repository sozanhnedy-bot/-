"""الروبوت اللي بيرفض أو يبلوك لازم يقدر يرجّع البند (٢ يناير ٢٠٢٧).

الحادثة: الناشر رفض 0048 (بوابة الدمج)، وapply_failure رجّعته للكاتب، وبعدها حارس
«الأحدث بيكسب» شاف main فيه publisher (أبعد) واعتبر الكتابة نسخة قديمة ورجّع
المرحلة، فالبند فضل running والمنسّق كتب مكان الرفض «خرج بكود 1 بدون ما يسجّل حالته».
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common  # noqa: E402


def item(request_id: str, stage: str, state: str, reason: str | None = None) -> dict:
    entry = {"request_id": request_id, "stage": stage, "state": state, "events": []}
    if reason:
        entry["last_error_ar"] = reason
    return entry


class RewindOnRejectionTest(unittest.TestCase):
    def test_the_rejected_item_is_not_restored_from_the_remote(self):
        """الرفض رجّع البند للكاتب — والحارس مايرجّعوش للناشر."""
        local = {"items": [item("NR-1", common.STAGE_WRITER, common.STATE_QUEUED,
                                "المتن فيه أكتر من خبر")]}
        remote = {"items": [item("NR-1", common.STAGE_PUBLISHER, common.STATE_RUNNING)]}
        restored = common.keep_newer_remote_items(local, remote, skip_ids={"NR-1"})
        self.assertEqual(restored, [])
        self.assertEqual(local["items"][0]["stage"], common.STAGE_WRITER)
        self.assertEqual(local["items"][0]["last_error_ar"], "المتن فيه أكتر من خبر")

    def test_other_items_keep_the_newer_wins_guard(self):
        """الحارس لسه شغال لأي بند تاني في نفس الكتابة."""
        local = {"items": [item("NR-1", common.STAGE_WRITER, common.STATE_QUEUED),
                           item("NR-2", common.STAGE_WRITER, common.STATE_QUEUED)]}
        remote = {"items": [item("NR-1", common.STAGE_PUBLISHER, common.STATE_RUNNING),
                            item("NR-2", common.STAGE_PUBLISHER, common.STATE_RUNNING)]}
        restored = common.keep_newer_remote_items(local, remote, skip_ids={"NR-1"})
        self.assertEqual(restored, ["NR-2"])
        self.assertEqual(local["items"][1]["stage"], common.STAGE_PUBLISHER)

    def test_without_a_skip_list_the_guard_still_restores(self):
        local = {"items": [item("NR-1", common.STAGE_WRITER, common.STATE_QUEUED)]}
        remote = {"items": [item("NR-1", common.STAGE_PUBLISHER, common.STATE_RUNNING)]}
        restored = common.keep_newer_remote_items(local, remote)
        self.assertEqual(restored, ["NR-1"])
        self.assertEqual(local["items"][0]["stage"], common.STAGE_PUBLISHER)


if __name__ == "__main__":
    unittest.main()

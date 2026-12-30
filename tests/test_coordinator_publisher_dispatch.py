"""المنسّق بيطلب الناشر أول ما يلاقي بند على مرحلته.

الحادثة (٣٠ ديسمبر): كرون الناشر ما اشتغلش ولا مرة في اليوم، فبند مستحق كان
ممكن يقعد ساعات. الكرون بقى فرصة تانية، والطلب من المنسّق هو الأساس.
"""
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common, coordinator  # noqa: E402


def item(stage, state, rid="NR-20261230-9200"):
    return {"request_id": rid, "stage": stage, "state": state}


def queue(*items):
    return {"schema_version": common.QUEUE_SCHEMA_VERSION, "items": list(items), "log": []}


class PublisherDispatchTests(unittest.TestCase):
    def test_a_due_publisher_item_asks_for_the_publisher(self):
        q = queue(item(common.STAGE_PUBLISHER, common.STATE_QUEUED))
        with mock.patch.object(common, "dispatch_workflow", return_value=True) as sent:
            self.assertTrue(coordinator.dispatch_publisher(q))
        sent.assert_called_once_with("newsroom-publisher-slots.yml")

    def test_nothing_at_the_publisher_stage_means_no_dispatch(self):
        q = queue(item(common.STAGE_WRITER, common.STATE_QUEUED))
        with mock.patch.object(common, "dispatch_workflow") as sent:
            self.assertFalse(coordinator.dispatch_publisher(q))
        sent.assert_not_called()

    def test_a_running_or_done_item_does_not_trigger_a_dispatch(self):
        for state in (common.STATE_RUNNING, common.STATE_DONE):
            q = queue(item(common.STAGE_PUBLISHER, state))
            with mock.patch.object(common, "dispatch_workflow") as sent:
                self.assertFalse(coordinator.dispatch_publisher(q))
            sent.assert_not_called()


if __name__ == "__main__":
    unittest.main()

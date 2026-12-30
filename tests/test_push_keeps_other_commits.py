"""الدفع ما يمسحش شغل حد: كوميت الدمج يطلع فوق آخر main، بملفاتنا بس.

الحادثة (٣٠ ديسمبر): 8e80288 رفع سقف الرياضة لـ٤، وبعده ٥ دقايق 70655e5 رجّعه لـ٢
ومسح ملف اختباره. السبب: _merge_and_push كان بيعمل git reset --soft origin/main،
والـindex فاضل على الشجرة القديمة، فالكوميت اللي بعده كتب الشجرة دي فوق main.
الاختبار ده بيبني ريبو حقيقي ويعيد السيناريو.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common  # noqa: E402


def git(*args, cwd):
    return subprocess.run(["git", *args], cwd=str(cwd), check=True,
                          capture_output=True, text=True)


def write_queue(path: Path, updated_at: str, items: list[dict]) -> None:
    path.write_text(json.dumps({"schema_version": 1, "updated_at": updated_at,
                                "items": items, "policy": {}}, ensure_ascii=False),
                    encoding="utf-8")


class PushKeepsOtherCommitsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="push-"))
        self.origin = self.tmp / "origin.git"
        git("init", "--bare", "-q", str(self.origin), cwd=self.tmp)
        self.work = self.tmp / "work"
        git("clone", "-q", str(self.origin), str(self.work), cwd=self.tmp)
        # هوية git في الريبو المؤقت: في CI مفيش هوية عامة، فالكوميت بيفشل من غيرها.
        for repo in (self.work,):
            git("config", "user.name", "test", cwd=repo)
            git("config", "user.email", "test@example.invalid", cwd=repo)
        (self.work / "newsroom").mkdir()
        self.queue_path = self.work / "newsroom" / "queue.json"
        write_queue(self.queue_path, "2026-12-30T20:00:00Z", [{"request_id": "BASE"}])
        (self.work / "newsroom" / "radar.py").write_text("CAP = 2\n", encoding="utf-8")
        git("add", "-A", cwd=self.work)
        git("commit", "-qm", "base", cwd=self.work)
        git("push", "-q", "origin", "HEAD:main", cwd=self.work)
        git("symbolic-ref", "HEAD", "refs/heads/main", cwd=self.origin)
        # روبوت تاني: بيرفع السقف لـ٤ ويكتب في الطابور
        self.other = self.tmp / "other"
        git("clone", "-q", str(self.origin), str(self.other), cwd=self.tmp)
        git("config", "user.name", "other", cwd=self.other)
        git("config", "user.email", "other@example.invalid", cwd=self.other)
        (self.other / "newsroom" / "radar.py").write_text("CAP = 4\n", encoding="utf-8")
        write_queue(self.other / "newsroom" / "queue.json", "2026-12-30T20:05:00Z",
                    [{"request_id": "BASE"}, {"request_id": "THEIRS"}])
        git("add", "-A", cwd=self.other)
        git("commit", "-qm", "cap 4 + their item", cwd=self.other)
        git("push", "-q", "origin", "HEAD:main", cwd=self.other)

    def tearDown(self):
        subprocess.run(["rm", "-rf", str(self.tmp)], check=False)

    def test_our_push_keeps_their_fix_and_their_item(self):
        env = dict(os.environ, NEWSROOM_COMMIT="1")
        with mock.patch.object(common, "ROOT", self.work), \
             mock.patch.object(common, "QUEUE_PATH", self.queue_path), \
             mock.patch.dict(os.environ, env, clear=False):
            common._QUEUE_STAMP.clear()
            common._QUEUE_BASELINE.clear()
            common._QUEUE_BASELINE_ITEMS.clear()
            common._QUEUE_BASELINE_TOP.clear()
            common._QUEUE_LIVE.clear()
            queue = common.load_queue()          # البصمة على 20:00
            queue["items"].append({"request_id": "MINE"})
            common.save_queue(queue)             # نسختنا على القرص
            pushed = common.git_commit(["newsroom/queue.json"], "our queue change")
        self.assertTrue(pushed, "الدفع ما حصلش")
        # الريموت لازم يكون فيه الاتنين: إصلاحهم وبندنا
        radar = git("show", "main:newsroom/radar.py", cwd=self.origin).stdout
        self.assertIn("CAP = 4", radar)
        remote_queue = json.loads(git("show", "main:newsroom/queue.json", cwd=self.origin).stdout)
        ids = [item["request_id"] for item in remote_queue["items"]]
        self.assertIn("THEIRS", ids)
        self.assertIn("MINE", ids)
        # وكوميتنا يلمس ملف واحد بس
        touched = git("show", "--name-only", "--pretty=format:", "HEAD", cwd=self.work).stdout
        self.assertEqual([line for line in touched.splitlines() if line.strip()],
                         ["newsroom/queue.json"])


class StagedGuardTests(unittest.TestCase):
    def test_a_foreign_file_in_the_index_blocks_the_commit(self):
        with mock.patch.object(common, "_staged_paths", lambda: {"newsroom/queue.json", "newsroom/radar.py"}):
            self.assertFalse(common._staged_only(["newsroom/queue.json"]))
        with mock.patch.object(common, "_staged_paths", lambda: {"newsroom/queue.json"}):
            self.assertTrue(common._staged_only(["newsroom/queue.json"]))


if __name__ == "__main__":
    unittest.main()

"""الرسّام ما بيمسحش صورة مش من إنتاجه (قرار ٢ يناير — غلاف 0043 اتمسح بعد ١١ ثانية)."""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import illustrator  # noqa: E402


class ForeignFilesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        (self.tmp / "gen-nr-20270101-0045.png").write_bytes(b"illustrator own")
        (self.tmp / "NR-20270101-0043.png").write_bytes(b"hand placed cover")

    def fake_restore(self, path: Path) -> None:
        # بنحاكي git checkout: بيرجّع الملف اللي كان متسجّل في آخر كوميت
        if path.name == "NR-20270101-0043.png":
            path.write_bytes(b"hand placed cover")

    def test_foreign_file_survives_cleanup(self):
        before = illustrator.snapshot_images(self.tmp)
        (self.tmp / "NR-20270101-0043.png").unlink()   # اللي بيحصل في التشغيل
        restored = illustrator.restore_deleted_images(before, directory=self.tmp,
                                                      restore=self.fake_restore)
        self.assertEqual(restored, ["NR-20270101-0043.png"])
        self.assertTrue((self.tmp / "NR-20270101-0043.png").is_file())

    def test_own_file_that_survives_is_untouched(self):
        before = illustrator.snapshot_images(self.tmp)
        restored = illustrator.restore_deleted_images(before, directory=self.tmp,
                                                      restore=self.fake_restore)
        self.assertEqual(restored, [])

    def test_new_file_written_by_this_run_is_not_touched(self):
        before = illustrator.snapshot_images(self.tmp)
        (self.tmp / "gen-nr-20270102-0050.png").write_bytes(b"new")
        restored = illustrator.restore_deleted_images(before, directory=self.tmp,
                                                      restore=self.fake_restore)
        self.assertEqual(restored, [])
        self.assertTrue((self.tmp / "gen-nr-20270102-0050.png").is_file())

    def test_missing_directory_is_safe(self):
        self.assertEqual(illustrator.snapshot_images(self.tmp / "nope"), set())
        self.assertEqual(illustrator.restore_deleted_images(set(), directory=self.tmp / "nope"), [])


if __name__ == "__main__":
    unittest.main()

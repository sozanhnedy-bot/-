"""A 402 from the drawer is a wait, not a silent failure.

The drawer answers "Free limit reached: 1 image every 45 seconds per network. Retry after 42s", and
the app logged that once and then produced nothing - no picture, no message, nothing he could act
on. Now every wait is logged, the retry is explicit, and when the quota will not clear the app says
so in one sentence instead of going quiet.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EDITOR = ROOT / "android-app/app/src/main/java/com/threadsdocumentarynews/app/EditorActivity.java"

OLD = """                if ((code == 402 || code == 429) && wait > 0 && attempt < 3) {
                    // Its own number, not a backoff of mine.
                    Thread.sleep((wait + 1) * 1000L);
                    continue;
                }
                return null;"""

NEW = """                if ((code == 402 || code == 429) && wait > 0 && attempt < 4) {
                    // Its own number, not a backoff of mine - and said out loud, because a wait he
                    // cannot see is the same to him as a picture that never came.
                    android.util.Log.i("WorldNewsEditor", "pollinations waiting " + (wait + 1)
                            + "s then attempt " + (attempt + 1));
                    status("الرسّام مشغول، هستنى " + (wait + 1) + " ثانية وأجرّب تاني…");
                    try {
                        Thread.sleep((wait + 1) * 1000L);
                    } catch (InterruptedException interrupted) {
                        Thread.currentThread().interrupt();
                        android.util.Log.i("WorldNewsEditor", "pollinations wait interrupted");
                        return null;
                    }
                    android.util.Log.i("WorldNewsEditor", "pollinations retrying attempt " + (attempt + 1));
                    continue;
                }
                if (code == 402 || code == 429) {
                    android.util.Log.i("WorldNewsEditor", "pollinations gave up after " + attempt
                            + " attempts, wait=" + wait);
                    lastPictureProblem = "الرسّام بيرسم صورة كل ٤٥ ثانية. جرّب تاني بعد شوية.";
                    return null;
                }
                return null;"""

FIELD_OLD = "    private static long lastPictureAt;"
FIELD_NEW = """    private static long lastPictureAt;
    /** Why the last picture did not arrive, said to him instead of a silent stop. */
    private static String lastPictureProblem;"""

# the failure the caller shows
CALLER_OLD = """                    status(problem);"""
CALLER_NEW = """                    status(lastPictureProblem != null && !lastPictureProblem.isEmpty()
                            ? lastPictureProblem : problem);"""


def main() -> int:
    text = EDITOR.read_text(encoding="utf-8")
    if "pollinations waiting" in text:
        print("already patched")
        return 0
    for old, new, label in ((OLD, NEW, "retry block"),
                            (FIELD_OLD, FIELD_NEW, "problem field"),
                            (CALLER_OLD, CALLER_NEW, "caller message")):
        if old not in text:
            print(f"the {label} anchor is missing", file=sys.stderr)
            return 1
        text = text.replace(old, new, 1)
    EDITOR.write_text(text, encoding="utf-8")
    print("patched: a 402 now waits, retries, and says so")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

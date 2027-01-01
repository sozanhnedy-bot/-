"""A plain picture order draws at once, without asking a question first.

He asked «ارسم صورة قطة مصرية بتشرب شاي على مقهى» and the app answered «يا باشا دي صورة سريعة، تحب
أعملها فيديو ولا نكتفي بكده؟» - a question instead of a picture. A sentence that starts with a
picture verb is an order, so it goes straight to the drawer and the picture appears in the chat.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EDITOR = ROOT / "android-app/app/src/main/java/com/threadsdocumentarynews/app/EditorActivity.java"

DISPATCH_OLD = """        final String hint = OrderClassifier.kind(text);
        android.util.Log.i("WorldNewsEditor", "order hint: " + hint + " text=" + text);"""
DISPATCH_NEW = """        final String hint = OrderClassifier.kind(text);
        android.util.Log.i("WorldNewsEditor", "order hint: " + hint + " text=" + text);
        // A sentence that starts with a picture verb is an order, not a subject to discuss: it is
        // drawn now and appears in the chat, which is what he asked for.
        if (plainlyAsksForPicture(text)) {
            android.util.Log.i("WorldNewsEditor", "order: a plain picture order, drawing now");
            runOrder(new ChatOrder(ChatOrder.IMAGE, text, 0, 0, 0, null, null));
            return;
        }"""

METHODS_OLD = "    private void dispatchOrder(final String text) {"
METHODS_NEW = '''    /** True for a sentence that opens with a picture verb: «ارسم»، «اعمل صورة»، «صمم صورة». */
    private static boolean plainlyAsksForPicture(String text) {
        String t = text == null ? "" : text.trim();
        if (t.isEmpty()) return false;
        String flat = t.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replaceAll("\\\\s+", " ");
        String[] openers = {"ارسم", "اعمل صورة", "اعمل لي صورة", "اعمللى صورة", "صمم صورة",
                "صمم لي صورة", "عايز صورة", "عاوز صورة", "عايز صور", "عاوز صور", "صور لي",
                "draw", "make an image", "make a picture"};
        for (String opener : openers) {
            if (flat.startsWith(opener)) return true;
        }
        return false;
    }

    private void dispatchOrder(final String text) {'''


def main() -> int:
    text = EDITOR.read_text(encoding="utf-8")
    if "plainlyAsksForPicture" in text:
        print("already patched")
        return 0
    for old, new, label in ((DISPATCH_OLD, DISPATCH_NEW, "dispatchOrder"),
                            (METHODS_OLD, METHODS_NEW, "helper")):
        if old not in text:
            print(f"the {label} anchor is missing", file=sys.stderr)
            return 1
        text = text.replace(old, new, 1)
    EDITOR.write_text(text, encoding="utf-8")
    print("patched: a plain picture order draws immediately")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

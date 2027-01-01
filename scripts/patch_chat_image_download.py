"""«تنزيل» in the chat saves the last picture he was shown.

He asked for a picture, the app drew it in the chat, and then he said «تنزيل» - and the app treated
the word as a new order. So the word itself is now the command: the last picture goes to the phone's
gallery, and with no picture before it the answer is one plain sentence, not an error.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EDITOR = ROOT / "android-app/app/src/main/java/com/threadsdocumentarynews/app/EditorActivity.java"

ROUTE_OLD = """        ensureChatMemory();
        chatAppendMine(text);"""
ROUTE_NEW = """        ensureChatMemory();
        chatAppendMine(text);
        // «تنزيل» is not a new order: it is the word for taking the picture he just saw.
        if (downloadsLastImage(text)) return;"""

SPEECH_OLD = """        if (callActive && endsCall(text)) {
            endVoiceCall("المكالمة اتقفلت.");
            return;
        }"""
SPEECH_NEW = """        if (downloadsLastImage(text)) {
            if (callActive) continueVoiceCall();
            return;
        }
        if (callActive && endsCall(text)) {
            endVoiceCall("المكالمة اتقفلت.");
            return;
        }"""

METHODS_OLD = "    private void routeChat(String raw) {"
METHODS_NEW = '''    /** «تنزيل»، «نزّل الصورة»، «حمّل الصورة» - the word for taking the last picture he was shown. */
    private static boolean downloadsLastImage(String text) {
        String t = text == null ? "" : text.trim();
        if (t.isEmpty()) return false;
        String flat = t.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
                .replace("ى", "ي").replace("ـ", "").replaceAll("\\\\s+", " ");
        if (flat.equals("تنزيل") || flat.equals("نزل") || flat.equals("تحميل")
                || flat.equals("نزلها") || flat.equals("download")) return true;
        return flat.contains("نزل الصورة") || flat.contains("نزل لي الصورة")
                || flat.contains("نزل اخر صورة") || flat.contains("نزل آخر صورة")
                || flat.contains("نزل صوره") || flat.contains("تنزيل الصورة")
                || flat.contains("حمل الصورة") || flat.contains("حمل لي الصورة")
                || flat.contains("نزل اخر صوره");
    }

    /** Saves the last picture the chat showed; with none before it, one sentence says so. */
    private void saveLastChatImage() {
        if (lastChatImageUri == null) {
            chatAppend("مفيش صورة قبل كده. اطلب صورة الأول وأنا أنزّلها لك على الموبايل.");
            status("مفيش صورة قبل كده.");
            return;
        }
        File picture = new File(lastChatImageUri.getPath());
        if (!picture.isFile()) {
            chatAppend("الصورة اللي فاتت مش موجودة على الجهاز. اطلب صورة جديدة وأنا أنزّلها.");
            return;
        }
        android.util.Log.i("WorldNewsEditor", "chat download: last picture " + picture.getName()
                + " " + picture.length() + " bytes");
        saveOutput(picture, "image/jpeg", null,
                "صورة-" + System.currentTimeMillis() + ".jpg");
    }

    private void routeChat(String raw) {'''


def main() -> int:
    text = EDITOR.read_text(encoding="utf-8")
    if "downloadsLastImage" in text:
        print("already patched")
        return 0
    for old, new, label in ((ROUTE_OLD, ROUTE_NEW, "routeChat"),
                            (SPEECH_OLD, SPEECH_NEW, "handleRecognisedSpeech"),
                            (METHODS_OLD, METHODS_NEW, "helper methods")):
        if old not in text:
            print(f"the {label} anchor is missing", file=sys.stderr)
            return 1
        text = text.replace(old, new, 1)
    # the download path itself, hung off the helper above
    text = text.replace("""        if (downloadsLastImage(text)) return;""",
                        """        if (downloadsLastImage(text)) { saveLastChatImage(); return; }""", 1)
    text = text.replace("""        if (downloadsLastImage(text)) {
            if (callActive) continueVoiceCall();
            return;
        }""",
                        """        if (downloadsLastImage(text)) {
            saveLastChatImage();
            if (callActive) continueVoiceCall();
            return;
        }""", 1)
    EDITOR.write_text(text, encoding="utf-8")
    print("patched the chat: «تنزيل» saves the last picture")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

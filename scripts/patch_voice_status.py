"""Say it out loud when the voice falls back, and give him a one-tap voice test.

He heard the phone's own voice and nothing on screen said why. Now the fallback names its reason,
and «اختبار الصوت» speaks one short sentence and reports نجح or فشل with the code.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EDITOR = ROOT / "android-app/app/src/main/java/com/threadsdocumentarynews/app/EditorActivity.java"

CHIP_OLD = """        LinearLayout.LayoutParams radarParams = new LinearLayout.LayoutParams(-2, -2);
        radarParams.setMargins(dp(6), 0, 0, 0);
        quick.addView(radarChip, radarParams);"""
CHIP_NEW = """        LinearLayout.LayoutParams radarParams = new LinearLayout.LayoutParams(-2, -2);
        radarParams.setMargins(dp(6), 0, 0, 0);
        quick.addView(radarChip, radarParams);

        // One tap says whether our voice works, without sending a whole message first.
        TextView voiceTest = new TextView(this);
        voiceTest.setText("اختبار الصوت");
        voiceTest.setTextColor(WHITE);
        voiceTest.setTextSize(13);
        voiceTest.setGravity(Gravity.CENTER);
        GradientDrawable testEdge = round(0x00000000, 12);
        testEdge.setStroke(dp(1), 0x55FFFFFF);
        voiceTest.setBackground(testEdge);
        voiceTest.setPadding(dp(12), dp(6), dp(12), dp(6));
        voiceTest.setContentDescription("اختبار الصوت");
        voiceTest.setOnClickListener(v -> runVoiceTest());
        LinearLayout.LayoutParams testParams = new LinearLayout.LayoutParams(-2, -2);
        testParams.setMargins(dp(6), 0, 0, 0);
        quick.addView(voiceTest, testParams);"""

METHOD_OLD = """    private void speakWithDevice(String text, String why, long started) {"""
METHOD_NEW = """    /** «اختبار الصوت»: one short sentence through the same read a call uses, then it is played. */
    private void runVoiceTest() {
        final String voice = VoiceChoice.chosen(this);
        chatAppend("اختبار الصوت: بجرب صوت " + voice + "…");
        android.util.Log.i("WorldNewsEditor", "voice test: start voice=" + voice);
        Thread worker = new Thread(() -> {
            final long started = System.currentTimeMillis();
            try {
                final String path = GeminiSpeech.generateConversationalBlocking(
                        getApplicationContext(), "أهلاً بيك، ده اختبار الصوت.", voice);
                android.util.Log.i("WorldNewsEditor", "voice test: gemini ready voice=" + voice
                        + " ms=" + (System.currentTimeMillis() - started));
                runOnUiThread(() -> {
                    boolean played = playVoiceFile(path, System.currentTimeMillis());
                    chatAppend(played
                            ? "اختبار الصوت: نجح — صوت Gemini اشتغل (" + voice + ")."
                            : "اختبار الصوت: فشل — الملف اتولد بس مش بيتشغل.");
                });
            } catch (Throwable error) {
                final String reason = error.getMessage() == null
                        ? error.getClass().getSimpleName() : error.getMessage();
                android.util.Log.i("WorldNewsEditor", "voice test: failed " + reason);
                runOnUiThread(() -> chatAppend("اختبار الصوت: فشل — " + reason));
            }
        }, "voice-test");
        worker.setDaemon(true);
        worker.start();
    }

    private void speakWithDevice(String text, String why, long started) {"""

FALLBACK_OLD = """        callVoice.speak(text, android.speech.tts.TextToSpeech.QUEUE_FLUSH, null, "call");"""
FALLBACK_NEW = """        // He heard the phone's voice and nothing said why: name the reason on screen.
        chatAppend("الصوت مش متاح — بستخدم صوت الجهاز. السبب: "
                + (why.isEmpty() ? "مفيش رد من Gemini" : why));
        callVoice.speak(text, android.speech.tts.TextToSpeech.QUEUE_FLUSH, null, "call");"""


def main() -> int:
    text = EDITOR.read_text(encoding="utf-8")
    if "runVoiceTest" in text:
        print("already patched")
        return 0
    for old, new, label in ((CHIP_OLD, CHIP_NEW, "radar chip row"),
                            (METHOD_OLD, METHOD_NEW, "device voice method"),
                            (FALLBACK_OLD, FALLBACK_NEW, "fallback speak")):
        if old not in text:
            print(f"the {label} anchor is missing", file=sys.stderr)
            return 1
        text = text.replace(old, new, 1)
    EDITOR.write_text(text, encoding="utf-8")
    print("patched: the fallback names its reason, and there is a one-tap voice test")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

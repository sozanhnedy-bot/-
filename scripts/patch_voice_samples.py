"""Render one sample per candidate voice, through the app's own model, in Egyptian Arabic.

The picker must be built on what actually plays on this model, not on a voice list copied from a
page. This adds a conversational read (ar-EG, everyday instruction) next to the narration read,
which keeps its documentary prompt, and a harness gate that renders the six candidates.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "android-app/app/src/main/java/com/threadsdocumentarynews/app"
SPEECH = BASE / "GeminiSpeech.kt"
EDITOR = BASE / "EditorActivity.java"
CHOICE = BASE / "VoiceChoice.java"
DOOR = ROOT / "android-app/app/src/debug/java/com/threadsdocumentarynews/app/HarnessDoor.java"

SPEECH_OLD = '''    suspend fun generateWav(context: Context, text: String, voiceName: String): String =
        withContext(Dispatchers.IO) {'''

SPEECH_NEW = '''    suspend fun generateWav(context: Context, text: String, voiceName: String): String =
        generateWav(context, text, voiceName, "ar-XA", NARRATION_PROMPT)

    /**
     * The same voice as a person talking rather than reading: Egyptian Arabic, everyday pace. The
     * narration read keeps its documentary prompt, so a video does not start sounding like a call.
     */
    @JvmStatic
    fun generateConversationalBlocking(context: Context, text: String, voiceName: String): String =
        runBlocking { generateWav(context, text, voiceName, "ar-EG", CONVERSATIONAL_PROMPT) }

    suspend fun generateWav(
        context: Context,
        text: String,
        voiceName: String,
        language: String,
        prompt: String
    ): String =
        withContext(Dispatchers.IO) {'''

LANG_OLD = '''                .setSpeechConfig(SpeechConfig(Voice(voiceName), "ar-XA"))'''
LANG_NEW = '''                .setSpeechConfig(SpeechConfig(Voice(voiceName), language))'''

PROMPT_OLD = '''            val response = model.generateContent("اقرأ النص العربي التالي كما هو دون إضافة أو حذف، بصوت وثائقي واضح وطبيعي: $safeText")'''
PROMPT_NEW = '''            val response = model.generateContent(prompt + safeText)'''

CONST_OLD = '''    const val MODEL_NAME = "gemini-3.1-flash-tts-preview"'''
CONST_NEW = '''    const val MODEL_NAME = "gemini-3.1-flash-tts-preview"

    /** The narration read: a documentary voice, the language the videos were approved in. */
    private const val NARRATION_PROMPT =
        "اقرأ النص العربي التالي كما هو دون إضافة أو حذف، بصوت وثائقي واضح وطبيعي: "

    /** The call's read: Egyptian, contemporary, the pace of a friend on the phone. */
    private const val CONVERSATIONAL_PROMPT =
        "اتكلم مصري عادي زي صاحبك على التليفون: لهجة قاهرية عصرية، إيقاع طبيعي، " +
            "من غير فصحى ومن غير نبرة مذيع الأخبار. اقرأ النص ده زي ما هو: "'''

EDITOR_OLD = '''    /** The harness runs the three guards in order and logs what each one did. */'''
EDITOR_NEW = '''    /** One sample per candidate voice, so the picker is built on what this model actually plays. */
    void harnessVoiceSamples() {
        Thread worker = new Thread(() -> {
            File external = getExternalFilesDir(null);
            int ok = 0;
            for (String voice : VoiceChoice.VOICES) {
                long started = System.currentTimeMillis();
                try {
                    String path = GeminiSpeech.generateConversationalBlocking(
                            getApplicationContext(), VoiceChoice.SAMPLE_SENTENCE, voice);
                    File target = new File(external, "voice-sample-" + voice + ".wav");
                    copyFile(new File(path), target);
                    ok++;
                    android.util.Log.i("WorldNewsEditor", "voice sample: voice=" + voice + " ok bytes="
                            + target.length() + " ms=" + (System.currentTimeMillis() - started));
                } catch (Throwable error) {
                    android.util.Log.i("WorldNewsEditor", "voice sample: voice=" + voice + " failed "
                            + error.getClass().getSimpleName()
                            + " ms=" + (System.currentTimeMillis() - started));
                }
            }
            android.util.Log.i("WorldNewsEditor", "voice samples: done ok=" + ok
                    + " of " + VoiceChoice.VOICES.length);
        }, "voice-samples");
        worker.setDaemon(true);
        worker.start();
    }

    private static void copyFile(File from, File to) throws java.io.IOException {
        java.io.FileInputStream in = new java.io.FileInputStream(from);
        java.io.FileOutputStream out = new java.io.FileOutputStream(to);
        byte[] buffer = new byte[8192];
        int got;
        while ((got = in.read(buffer)) > 0) out.write(buffer, 0, got);
        in.close();
        out.close();
    }

    /** The harness runs the three guards in order and logs what each one did. */'''

DOOR_CONST_OLD = '    private static final String VOICE_GUARD_FILE = "voice-guard-test.txt";'
DOOR_CONST_NEW = ('    private static final String VOICE_GUARD_FILE = "voice-guard-test.txt";\n'
                  '    private static final String VOICE_SAMPLES_FILE = "voice-samples.txt";')

DOOR_GATE_OLD = '''        // The three guards, run in order, so "it stopped answering itself" is a log line.'''
DOOR_GATE_NEW = '''        // One sample per candidate voice: the picker is built from these, not from a list.
        try {
            File external = context.getExternalFilesDir(null);
            if (external != null) {
                File flag = new File(external, VOICE_SAMPLES_FILE);
                if (flag.isFile()) {
                    flag.delete();
                    target.harnessVoiceSamples();
                    return;
                }
            }
        } catch (Throwable ignored) {
        }
        // The three guards, run in order, so "it stopped answering itself" is a log line.'''

CHOICE_SOURCE = '''package com.threadsdocumentarynews.app;

import android.content.Context;
import android.content.SharedPreferences;

/**
 * The voices he can pick, in one place: what the picker offers and what the call speaks.
 *
 * Male and female Gemini TTS voices, all read with the same Egyptian instruction, so the only
 * difference between them is the voice itself. Charon is the default because he picked it for the
 * videos; the picker is there so he can change it without a new build.
 */
public final class VoiceChoice {
    public static final String DEFAULT = "Charon";

    public static final String[] VOICES = {
            "Charon", "Zubenelgenubi", "Sadachbia", "Sulafat", "Leda", "Zephyr"
    };

    public static final String[] LABELS = {
            "شارون — راجل", "زوبينيلجينوبي — راجل", "ساداكبيا — راجل",
            "سولافات — ست", "ليدا — ست", "زيفير — ست"
    };

    /** What a preview says: short, everyday, and about the app itself. */
    public static final String SAMPLE_SENTENCE =
            "أهلاً، أنا صوتك في التطبيق. قول لي عايز إيه وأنا أنفّذه.";

    private static final String PREFS = "world_news";
    private static final String KEY = "call_voice";

    public static String chosen(Context context) {
        try {
            SharedPreferences prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
            String value = prefs.getString(KEY, DEFAULT);
            if (value != null) {
                for (String voice : VOICES) {
                    if (voice.equals(value)) return value;
                }
            }
        } catch (Throwable ignored) {
        }
        return DEFAULT;
    }

    public static void choose(Context context, String voice) {
        try {
            context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
                    .edit().putString(KEY, voice).apply();
        } catch (Throwable ignored) {
        }
    }

    private VoiceChoice() {
    }
}
'''


def patch(path: Path, pairs: list[tuple[str, str]]) -> None:
    text = path.read_text(encoding="utf-8")
    for old, new in pairs:
        if old not in text:
            sys.exit(f"{path.name}: anchor missing: {old.splitlines()[0][:70]!r}")
        if text.count(old) != 1:
            sys.exit(f"{path.name}: anchor not unique: {old.splitlines()[0][:70]!r}")
        text = text.replace(old, new)
    path.write_text(text, encoding="utf-8")
    print(f"{path.name}: patched")


def main() -> None:
    if "CONVERSATIONAL_PROMPT" in SPEECH.read_text(encoding="utf-8"):
        print("already patched: the conversational read exists")
        return
    patch(SPEECH, [(CONST_OLD, CONST_NEW), (SPEECH_OLD, SPEECH_NEW), (LANG_OLD, LANG_NEW),
                   (PROMPT_OLD, PROMPT_NEW)])
    patch(EDITOR, [(EDITOR_OLD, EDITOR_NEW)])
    patch(DOOR, [(DOOR_CONST_OLD, DOOR_CONST_NEW), (DOOR_GATE_OLD, DOOR_GATE_NEW)])
    CHOICE.write_text(CHOICE_SOURCE, encoding="utf-8")
    print("VoiceChoice.java: written")


if __name__ == "__main__":
    main()

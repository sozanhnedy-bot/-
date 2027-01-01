"""Give the voice call the voice he chose: Gemini's Charon, with the phone's own voice only as a
fallback, and stop cutting the answer at 220 characters.

Runs inside the checked-out repository and edits two files in place. Every anchor is asserted, so a
file that has drifted fails the run instead of being patched somewhere else.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EDITOR = ROOT / "android-app/app/src/main/java/com/threadsdocumentarynews/app/EditorActivity.java"
DOOR = ROOT / "android-app/app/src/debug/java/com/threadsdocumentarynews/app/HarnessDoor.java"

OLD_CALL = '''    /** After an answer, the call says it and listens again. */
    private void continueVoiceCall() {
        if (!callActive) return;
        final String answer = lastAnswerText == null ? "" : lastAnswerText;
        String spoken = answer.length() > 220 ? answer.substring(0, 220) : answer;
        if (callVoice != null && !spoken.isEmpty()) {
            callVoice.speak(spoken, android.speech.tts.TextToSpeech.QUEUE_FLUSH, null, "call");
        }
        android.util.Log.i("WorldNewsEditor", "voice call: answer spoken chars=" + spoken.length());
        later(this::startVoiceOrder, 1200);
    }'''

NEW_CALL = '''    /** After an answer, the call says it and listens again - once it has finished saying it. */
    private void continueVoiceCall() {
        if (!callActive) return;
        speakAnswer(lastAnswerText == null ? "" : lastAnswerText);
    }

    /**
     * The call speaks in the voice he chose, not the phone's: Gemini TTS in Charon, the same voice
     * and language the videos use. The device's own TextToSpeech stays as the fallback so a call
     * never goes silent with no network, and the log always says which one spoke.
     */
    private void speakAnswer(String answer) {
        final String spoken = voiceClip(answer);
        if (spoken.isEmpty()) {
            later(this::startVoiceOrder, 400);
            return;
        }
        final long started = System.currentTimeMillis();
        android.util.Log.i("WorldNewsEditor", "voice call: speaking chars=" + spoken.length()
                + " voice=" + NarrationVoice.VOICE);
        Thread worker = new Thread(() -> {
            String path = null;
            String failure = "";
            try {
                path = GeminiSpeech.generateNarrationBlocking(getApplicationContext(), spoken);
            } catch (Throwable error) {
                failure = error.getClass().getSimpleName();
                android.util.Log.i("WorldNewsEditor", "voice call: gemini tts failed - " + failure
                        + (error.getMessage() == null ? "" : (": " + error.getMessage())));
            }
            final String audio = path;
            final String why = failure;
            runOnUiThread(() -> {
                if (audio != null && playVoiceFile(audio, started)) return;
                speakWithDevice(spoken, why, started);
            });
        }, "call-voice");
        worker.setDaemon(true);
        worker.start();
    }

    /**
     * The answer as it will be said: cut at a complete sentence, never mid-word. The call used to
     * stop dead at 220 characters, which is the cut he heard as the reply being interrupted.
     */
    static String voiceClip(String answer) {
        if (answer == null) return "";
        String text = answer.trim();
        if (text.length() <= 1200) return text;
        int cut = -1;
        for (int i = 0; i < 1200; i++) {
            char c = text.charAt(i);
            if (c == '.' || c == '!' || c == '?' || c == '\\u061F' || c == '\\u06D4' || c == '\\n') cut = i;
        }
        return cut > 200 ? text.substring(0, cut + 1).trim() : text.substring(0, 1200).trim();
    }

    private boolean playVoiceFile(String path, long started) {
        try {
            if (callPlayer == null) callPlayer = new android.media.MediaPlayer();
            callPlayer.reset();
            callPlayer.setDataSource(path);
            callPlayer.setOnCompletionListener(mp -> voiceDone("gemini", started));
            callPlayer.setOnErrorListener((mp, what, extra) -> {
                android.util.Log.i("WorldNewsEditor", "voice call: playback error " + what + "/" + extra);
                voiceDone("gemini-unplayed", started);
                return true;
            });
            callPlayer.prepare();
            callPlayer.start();
            android.util.Log.i("WorldNewsEditor", "voice call: spoken by gemini voice="
                    + NarrationVoice.VOICE + " file=" + path);
            return true;
        } catch (Throwable error) {
            android.util.Log.i("WorldNewsEditor", "voice call: gemini file did not play - "
                    + error.getClass().getSimpleName());
            return false;
        }
    }

    private void speakWithDevice(String text, String why, long started) {
        if (callVoice == null) {
            android.util.Log.i("WorldNewsEditor", "voice call: spoken by nobody gemini="
                    + (why.isEmpty() ? "unavailable" : why));
            voiceDone("nobody", started);
            return;
        }
        callVoice.speak(text, android.speech.tts.TextToSpeech.QUEUE_FLUSH, null, "call");
        android.util.Log.i("WorldNewsEditor", "voice call: spoken by device chars=" + text.length()
                + " gemini=" + (why.isEmpty() ? "unavailable" : why));
        later(() -> voiceDone("device", started), 1200L + text.length() * 70L);
    }

    private void voiceDone(String who, long started) {
        android.util.Log.i("WorldNewsEditor", "voice call: spoken by " + who
                + " ms=" + (System.currentTimeMillis() - started));
        if (!callActive) return;
        later(this::startVoiceOrder, 300);
    }

    /** The harness speaks one sentence through the call's own path, so the WAV is that voice. */
    void harnessSpeak(String text) {
        speakAnswer(text);
    }'''

OLD_STOP = '''        if (callVoice != null) {
            try { callVoice.stop(); } catch (Throwable ignored) { }
        }
        status(why);'''

NEW_STOP = '''        if (callVoice != null) {
            try { callVoice.stop(); } catch (Throwable ignored) { }
        }
        if (callPlayer != null) {
            try { callPlayer.stop(); } catch (Throwable ignored) { }
        }
        status(why);'''

OLD_FIELD = '''    private boolean callActive;
    private android.speech.tts.TextToSpeech callVoice;
    private String lastAnswerText = "";'''

NEW_FIELD = '''    private boolean callActive;
    private android.speech.tts.TextToSpeech callVoice;
    private android.media.MediaPlayer callPlayer;
    private String lastAnswerText = "";'''

DOOR_CONST_OLD = '    private static final String TINYASR_FILE = "tinyasr-test.txt";'
DOOR_CONST_NEW = ('    private static final String TINYASR_FILE = "tinyasr-test.txt";\n'
                  '    private static final String VOICE_TTS_FILE = "voice-tts-test.txt";')

DOOR_GATE_OLD = '''        // The recognizer gate: it runs the on-device model over whatever clips were pushed, and'''

DOOR_GATE_NEW = '''        // The call's voice: the same path a real call speaks through, so the WAV kept here is the
        // voice itself and the log says which engine spoke it.
        try {
            File external = context.getExternalFilesDir(null);
            if (external != null) {
                File flag = new File(external, VOICE_TTS_FILE);
                if (flag.isFile()) {
                    String line = readText(flag);
                    flag.delete();
                    if (line.isEmpty()) line = "\\u0645\\u0631\\u062d\\u0628\\u0627\\u060c \\u0647\\u0630\\u0627 \\u0627\\u062e\\u062a\\u0628\\u0627\\u0631 \\u0644\\u0635\\u0648\\u062a \\u0627\\u0644\\u0645\\u0643\\u0627\\u0644\\u0645\\u0629.";
                    final String sentence = line;
                    android.util.Log.i("WorldNewsEditor", "harness voice: " + sentence);
                    target.harnessSpeak(sentence);
                    new Handler(Looper.getMainLooper()).postDelayed(
                            () -> copyNewestVoice(context, external), 20000L);
                    return;
                }
            }
        } catch (Throwable ignored) {
        }
        // The recognizer gate: it runs the on-device model over whatever clips were pushed, and'''

DOOR_COPY_OLD = '''    /**
     * The on-device recognizer over the pushed clips'''

DOOR_COPY_NEW = '''    /** The WAV this run just made, copied where adb can pull it without run-as. */
    private void copyNewestVoice(Context context, File external) {
        try {
            File[] found = context.getCacheDir().listFiles(
                    (dir, name) -> name.startsWith("gemini-voice-") && name.endsWith(".wav"));
            if (found == null || found.length == 0) {
                android.util.Log.i("WorldNewsEditor", "harness voice: no wav in the cache");
                return;
            }
            File newest = found[0];
            for (File file : found) if (file.lastModified() > newest.lastModified()) newest = file;
            File target = new File(external, "voice-call-proof.wav");
            FileInputStream in = new FileInputStream(newest);
            java.io.FileOutputStream out = new java.io.FileOutputStream(target);
            byte[] buffer = new byte[8192];
            int got;
            while ((got = in.read(buffer)) > 0) out.write(buffer, 0, got);
            in.close();
            out.close();
            android.util.Log.i("WorldNewsEditor", "harness voice: saved " + target.getAbsolutePath()
                    + " bytes=" + target.length() + " source=" + newest.getName());
        } catch (Throwable error) {
            android.util.Log.i("WorldNewsEditor", "harness voice: copy failed - "
                    + error.getClass().getSimpleName());
        }
    }

    /**
     * The on-device recognizer over the pushed clips'''


def patch(path: Path, pairs: list[tuple[str, str]]) -> None:
    text = path.read_text(encoding="utf-8")
    for old, new in pairs:
        if new.splitlines()[0] in text and old not in text:
            print(f"{path.name}: already patched ({new.splitlines()[0][:50]!r})")
            continue
        count = text.count(old)
        if count != 1:
            sys.exit(f"{path.name}: anchor found {count} times: {old.splitlines()[0][:70]!r}")
        text = text.replace(old, new)
    path.write_text(text, encoding="utf-8")
    print(f"{path.name}: patched")


def main() -> None:
    editor_text = EDITOR.read_text(encoding="utf-8")
    door_text = DOOR.read_text(encoding="utf-8")
    if "private android.media.MediaPlayer callPlayer;" in editor_text and "speakAnswer(" in editor_text:
        print("already patched: the call speaks through Gemini")
        return
    patch(EDITOR, [(OLD_FIELD, NEW_FIELD), (OLD_CALL, NEW_CALL), (OLD_STOP, NEW_STOP)])
    if "VOICE_TTS_FILE" not in door_text:
        patch(DOOR, [(DOOR_CONST_OLD, DOOR_CONST_NEW), (DOOR_GATE_OLD, DOOR_GATE_NEW),
                     (DOOR_COPY_OLD, DOOR_COPY_NEW)])


if __name__ == "__main__":
    main()

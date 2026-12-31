"""Stop the call answering itself: no listening while it speaks, its own sentence dropped, two of
them in a row end the call, and a voice order is said back and confirmed before anything runs.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EDITOR = ROOT / "android-app/app/src/main/java/com/threadsdocumentarynews/app/EditorActivity.java"
DOOR = ROOT / "android-app/app/src/debug/java/com/threadsdocumentarynews/app/HarnessDoor.java"

FIELD_OLD = '''    private android.media.MediaPlayer callPlayer;'''
FIELD_NEW = '''    private android.media.MediaPlayer callPlayer;
    /** True from the moment the call starts saying something until the audio finishes. */
    private boolean callSpeaking;
    /** The last sentence the app said out loud, so the same words coming back can be recognised. */
    private String lastSpokenText = "";
    private int echoHits;
    /** A voice order waiting for his «أيوه» before anything runs. */
    private String pendingVoiceOrder;'''

SPEAK_OLD = '''        final long started = System.currentTimeMillis();
        android.util.Log.i("WorldNewsEditor", "voice call: speaking chars=" + spoken.length()'''
SPEAK_NEW = '''        final long started = System.currentTimeMillis();
        callSpeaking = true;
        lastSpokenText = spoken;
        android.util.Log.i("WorldNewsEditor", "voice call: speaking chars=" + spoken.length()'''

DONE_OLD = '''    private void voiceDone(String who, long started) {
        android.util.Log.i("WorldNewsEditor", "voice call: spoken by " + who'''
DONE_NEW = '''    private void voiceDone(String who, long started) {
        callSpeaking = false;
        android.util.Log.i("WorldNewsEditor", "voice call: spoken by " + who'''

START_OLD = '''    private void startVoiceOrder() {
        if (voiceBusy) {
            return;
        }'''
START_NEW = '''    private void startVoiceOrder() {
        if (callSpeaking) {
            // Nothing listens while the app is talking: the microphone would hear the app itself,
            // and the call would answer words he never said.
            android.util.Log.i("WorldNewsEditor", "voice call: ignored listening while speaking");
            return;
        }
        if (voiceBusy) {
            return;
        }'''

HEAR_OLD = '''    private void handleRecognisedSpeech(String spoken) {
        String text = spoken == null ? "" : spoken.trim();
        android.util.Log.i("WorldNewsEditor", "voice order: chars=" + text.length()
                + " call=" + callActive + " text=" + text);
        if (text.isEmpty()) {'''
HEAR_NEW = '''    private void handleRecognisedSpeech(String spoken) {
        String text = spoken == null ? "" : spoken.trim();
        android.util.Log.i("WorldNewsEditor", "voice order: chars=" + text.length()
                + " call=" + callActive + " text=" + text);
        // Guard one: the app never hears itself. While it speaks, every word is dropped - not
        // stored, not routed, not sent - and the drop is logged so the barrier is visible.
        if (callSpeaking) {
            android.util.Log.i("WorldNewsEditor", "voice call: ignored while speaking chars=" + text.length());
            return;
        }
        // Guard two: the phone's recogniser can hand back the sentence the app just said. Two of
        // those in a row end the call instead of feeding it its own words.
        if (callActive && !text.isEmpty() && echoes(lastSpokenText, text)) {
            echoHits++;
            android.util.Log.i("WorldNewsEditor", "voice call: heard its own voice " + echoHits
                    + " of 2, ignored");
            if (echoHits >= 2) endVoiceCall("المكالمة قفلت نفسها: كانت بترد على صوتها.");
            return;
        }
        if (!text.isEmpty()) echoHits = 0;
        if (text.isEmpty()) {'''

CONFIRM_OLD = '''        if (callActive && endsCall(text)) {
            endVoiceCall("المكالمة اتقفلت.");
            return;
        }'''
CONFIRM_NEW = '''        if (callActive && endsCall(text)) {
            endVoiceCall("المكالمة اتقفلت.");
            return;
        }
        // Guard three: a voice order is said back and confirmed first. A misheard sentence that
        // runs on its own is work he never asked for, and in a call the phone hears everything.
        if (callActive && pendingVoiceOrder != null) {
            String pending = pendingVoiceOrder;
            pendingVoiceOrder = null;
            if (saysYes(text)) {
                android.util.Log.i("WorldNewsEditor", "voice call: confirmed, running the order he asked for");
                text = pending;
            } else {
                android.util.Log.i("WorldNewsEditor", "voice call: order cancelled, heard=" + text);
                speakAnswer("تمام، لغيت الطلب.");
                return;
            }
        } else if (callActive && namesAction(text)) {
            pendingVoiceOrder = text;
            android.util.Log.i("WorldNewsEditor", "voice call: asked to confirm chars=" + text.length());
            speakAnswer("أقول إنك عايز: " + text + ". أنفّذه؟");
            return;
        }'''

HELPERS_OLD = '''    /** The harness speaks one sentence through the call's own path, so the WAV is that voice. */'''
HELPERS_NEW = '''    /** True when what was heard is the app's own sentence coming back, not him talking. */
    static boolean echoes(String said, String heard) {
        String a = bareWords(said);
        String b = bareWords(heard);
        if (a.isEmpty() || b.isEmpty()) return false;
        if (a.length() >= 12 && (a.contains(b) || b.contains(a))) return true;
        String[] wanted = a.split(" ");
        String[] got = b.split(" ");
        if (wanted.length < 4 || got.length < 4) return false;
        int hits = 0;
        for (String word : wanted) {
            for (String heardWord : got) {
                if (word.equals(heardWord)) { hits++; break; }
            }
        }
        return hits * 10 >= wanted.length * 6;
    }

    private static String bareWords(String text) {
        if (text == null) return "";
        StringBuilder out = new StringBuilder(text.length());
        for (int i = 0; i < text.length(); i++) {
            char c = text.charAt(i);
            if (Character.isLetterOrDigit(c)) out.append(Character.toLowerCase(c));
            else out.append(' ');
        }
        return out.toString().trim().replaceAll("\\\\s+", " ");
    }

    /** «أيوه» and its friends: the only answer that lets a voice order run. */
    static boolean saysYes(String text) {
        String bare = bareWords(text);
        if (bare.isEmpty()) return false;
        String[] yes = {"ايوه", "أيوه", "ايوة", "أيوة", "نعم", "تمام", "ماشي", "اكد", "أكد",
                "ينفع", "اوكي", "أوكي", "ok", "yes", "اه", "آه"};
        for (String word : yes) {
            if (bare.equals(bareWords(word))) return true;
        }
        return false;
    }

    /** The harness runs the three guards in order and logs what each one did. */
    void harnessVoiceGuard() {
        Thread worker = new Thread(() -> {
            android.util.Log.i("WorldNewsEditor", "guard test: start");
            callActive = true;
            callSpeaking = true;
            handleRecognisedSpeech("اكتب سكريبت عن البحر الأحمر");
            android.util.Log.i("WorldNewsEditor", "guard test: one="
                    + (pendingVoiceOrder == null ? "no-order" : "ORDER-MADE"));
            callSpeaking = false;
            lastSpokenText = "دي جملة قالها التطبيق والميك ممكن يلقطها";
            handleRecognisedSpeech("دي جملة قالها التطبيق والميك ممكن يلقطها");
            handleRecognisedSpeech("دي جملة قالها التطبيق والميك ممكن يلقطها");
            android.util.Log.i("WorldNewsEditor", "guard test: two="
                    + (callActive ? "still-open" : "call-closed"));
            callActive = true;
            echoHits = 0;
            pendingVoiceOrder = null;
            lastSpokenText = "";
            handleRecognisedSpeech("اكتب سكريبت عن البحر الأحمر");
            android.util.Log.i("WorldNewsEditor", "guard test: three="
                    + (pendingVoiceOrder == null ? "no-question" : "ASKED"));
            handleRecognisedSpeech("لأ");
            android.util.Log.i("WorldNewsEditor", "guard test: four="
                    + (pendingVoiceOrder == null ? "cancelled" : "STILL-PENDING") + " call=" + callActive);
            callActive = false;
            android.util.Log.i("WorldNewsEditor", "guard test: done");
        }, "voice-guard");
        worker.setDaemon(true);
        worker.start();
    }

    /** The harness speaks one sentence through the call's own path, so the WAV is that voice. */'''

DOOR_CONST_OLD = '    private static final String VOICE_TTS_FILE = "voice-tts-test.txt";'
DOOR_CONST_NEW = ('    private static final String VOICE_TTS_FILE = "voice-tts-test.txt";\n'
                  '    private static final String VOICE_GUARD_FILE = "voice-guard-test.txt";')

DOOR_GATE_OLD = '''        // The call's voice: the same path a real call speaks through'''
DOOR_GATE_NEW = '''        // The three guards, run in order, so "it stopped answering itself" is a log line.
        try {
            File external = context.getExternalFilesDir(null);
            if (external != null) {
                File flag = new File(external, VOICE_GUARD_FILE);
                if (flag.isFile()) {
                    flag.delete();
                    target.harnessVoiceGuard();
                    return;
                }
            }
        } catch (Throwable ignored) {
        }
        // The call's voice: the same path a real call speaks through'''


def patch(path: Path, pairs: list[tuple[str, str]]) -> None:
    text = path.read_text(encoding="utf-8")
    for old, new in pairs:
        if old not in text:
            if new.strip() and new.strip().splitlines()[0] in text:
                print(f"{path.name}: already patched")
                continue
            sys.exit(f"{path.name}: anchor missing: {old.splitlines()[0][:70]!r}")
        if text.count(old) != 1:
            sys.exit(f"{path.name}: anchor not unique: {old.splitlines()[0][:70]!r}")
        text = text.replace(old, new)
    path.write_text(text, encoding="utf-8")
    print(f"{path.name}: patched")


def main() -> None:
    editor_text = EDITOR.read_text(encoding="utf-8")
    door_text = DOOR.read_text(encoding="utf-8")
    if "private boolean callSpeaking;" in editor_text and "VOICE_GUARD_FILE" in door_text:
        print("already patched: the call's guards are in place")
        return
    patch(EDITOR, [(FIELD_OLD, FIELD_NEW), (SPEAK_OLD, SPEAK_NEW), (DONE_OLD, DONE_NEW),
                   (START_OLD, START_NEW), (HEAR_OLD, HEAR_NEW), (CONFIRM_OLD, CONFIRM_NEW),
                   (HELPERS_OLD, HELPERS_NEW)])
    if "VOICE_GUARD_FILE" not in door_text:
        patch(DOOR, [(DOOR_CONST_OLD, DOOR_CONST_NEW), (DOOR_GATE_OLD, DOOR_GATE_NEW)])


if __name__ == "__main__":
    main()

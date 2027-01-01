"""A voice picker in the chat sheet, and the call speaks the voice it picked.

The row sits beside the narration mute control, shows the current voice, and opens a list of the
voices that render on this model. The choice is saved, and the call reads it on every answer, so a
new voice needs no rebuild.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EDITOR = ROOT / "android-app/app/src/main/java/com/threadsdocumentarynews/app/EditorActivity.java"

ROW_OLD = '''            final Button muteNarration = addPickRow("كتم التعليق الصوتي", () -> {'''
ROW_NEW = '''            addPickRow("صوت الرد", this::chooseCallVoice, VoiceChoice.chosen(this));
            final Button muteNarration = addPickRow("كتم التعليق الصوتي", () -> {'''

METHODS_OLD = '''    /** After an answer, the call says it and listens again - once it has finished saying it. */'''
METHODS_NEW = '''    /** The voices he can pick: the list shows them, and the choice is saved for the next call. */
    private void chooseCallVoice() {
        String current = VoiceChoice.chosen(this);
        int checked = 0;
        for (int i = 0; i < VoiceChoice.VOICES.length; i++) {
            if (VoiceChoice.VOICES[i].equals(current)) checked = i;
        }
        new android.app.AlertDialog.Builder(this)
                .setTitle("صوت الرد")
                .setSingleChoiceItems(VoiceChoice.LABELS, checked, (dialog, which) -> {
                    int index = Math.max(0, Math.min(which, VoiceChoice.VOICES.length - 1));
                    String voice = VoiceChoice.VOICES[index];
                    VoiceChoice.choose(this, voice);
                    android.util.Log.i("WorldNewsEditor", "voice picker: chosen=" + voice);
                    dialog.dismiss();
                    chatAppend("صوت الرد بقى: " + voice);
                    previewVoice(voice);
                })
                .setNegativeButton("إلغاء", null)
                .show();
    }

    /** One line in the chosen voice, through the same read a call uses. */
    private void previewVoice(String voice) {
        Thread worker = new Thread(() -> {
            long started = System.currentTimeMillis();
            try {
                String path = GeminiSpeech.generateConversationalBlocking(getApplicationContext(),
                        VoiceChoice.SAMPLE_SENTENCE, voice);
                android.util.Log.i("WorldNewsEditor", "voice picker: preview ready voice=" + voice
                        + " ms=" + (System.currentTimeMillis() - started) + " file=" + path);
            } catch (Throwable error) {
                android.util.Log.i("WorldNewsEditor", "voice picker: preview failed voice=" + voice
                        + " " + error.getClass().getSimpleName()
                        + (error.getMessage() == null ? "" : (": " + error.getMessage())));
            }
        }, "voice-preview");
        worker.setDaemon(true);
        worker.start();
    }

    /** After an answer, the call says it and listens again - once it has finished saying it. */'''

SPEAK_OLD = '''                path = GeminiSpeech.generateNarrationBlocking(getApplicationContext(), spoken);'''
SPEAK_NEW = '''                // The voice he picked, read as a person talking rather than as a newsreader.
                path = GeminiSpeech.generateConversationalBlocking(getApplicationContext(), spoken,
                        VoiceChoice.chosen(this));'''


def patch(path: Path, pairs: list[tuple[str, str]]) -> None:
    text = path.read_text(encoding="utf-8")
    for old, new in pairs:
        if old not in text:
            sys.exit(f"{path.name}: anchor missing: {old.splitlines()[0][:60]!r}")
        if text.count(old) != 1:
            sys.exit(f"{path.name}: anchor not unique: {old.splitlines()[0][:60]!r}")
        text = text.replace(old, new)
    path.write_text(text, encoding="utf-8")
    print(f"{path.name}: patched")


def main() -> None:
    text = EDITOR.read_text(encoding="utf-8")
    if "chooseCallVoice" in text:
        print("already patched: the voice picker is in the sheet")
        return
    patch(EDITOR, [(ROW_OLD, ROW_NEW), (METHODS_OLD, METHODS_NEW), (SPEAK_OLD, SPEAK_NEW)])


if __name__ == "__main__":
    main()

"""Make the guard test deterministic and say why a voice failed.

The harness fed «لأ» while the confirmation question was still being synthesised, so guard one
correctly dropped it and the cancel looked missing. A real call listens only after the audio
finishes; the harness now says its lines without speaking them. The sample loop also prints the
server's own words when a voice is refused, instead of only the exception class.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EDITOR = ROOT / "android-app/app/src/main/java/com/threadsdocumentarynews/app/EditorActivity.java"

FIELD_OLD = '''    /** A voice order waiting for his «أيوه» before anything runs. */
    private String pendingVoiceOrder;'''
FIELD_NEW = '''    /** A voice order waiting for his «أيوه» before anything runs. */
    private String pendingVoiceOrder;
    /** The harness says its lines without audio, so a test line cannot be swallowed by guard one. */
    private boolean harnessQuiet;'''

SPEAK_OLD = '''        final String spoken = voiceClip(answer);
        if (spoken.isEmpty()) {
            later(this::startVoiceOrder, 400);
            return;
        }'''
SPEAK_NEW = '''        final String spoken = voiceClip(answer);
        if (spoken.isEmpty()) {
            later(this::startVoiceOrder, 400);
            return;
        }
        if (harnessQuiet) {
            lastSpokenText = spoken;
            callSpeaking = false;
            android.util.Log.i("WorldNewsEditor", "voice call: quiet harness, line not spoken");
            return;
        }'''

GUARD_OLD = '''    void harnessVoiceGuard() {
        Thread worker = new Thread(() -> {
            android.util.Log.i("WorldNewsEditor", "guard test: start");'''
GUARD_NEW = '''    void harnessVoiceGuard() {
        harnessQuiet = true;
        Thread worker = new Thread(() -> {
            android.util.Log.i("WorldNewsEditor", "guard test: start");'''

SAMPLE_OLD = '''                    android.util.Log.i("WorldNewsEditor", "voice sample: voice=" + voice + " failed "
                            + error.getClass().getSimpleName()
                            + " ms=" + (System.currentTimeMillis() - started));'''
SAMPLE_NEW = '''                    android.util.Log.i("WorldNewsEditor", "voice sample: voice=" + voice + " failed "
                            + error.getClass().getSimpleName()
                            + (error.getMessage() == null ? "" : (": " + error.getMessage()))
                            + " ms=" + (System.currentTimeMillis() - started));'''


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
    if "harnessQuiet" in text:
        print("already patched: the harness is quiet and the sample log carries the reason")
        return
    patch(EDITOR, [(FIELD_OLD, FIELD_NEW), (SPEAK_OLD, SPEAK_NEW), (GUARD_OLD, GUARD_NEW),
                   (SAMPLE_OLD, SAMPLE_NEW)])


if __name__ == "__main__":
    main()

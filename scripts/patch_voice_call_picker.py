"""The voice belongs to the call, and the call says when it cannot speak.

He could not find the voice list and heard nothing: the picker lived inside the editor's «صوتيات»
tab, and a call that failed said nothing on screen. Now the chat's quick row carries «صوت الرد»
beside «مكالمة», the player asks for speech audio attributes and logs the stream volume, and every
way a call can end up silent leaves a line he can read.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EDITOR = ROOT / "android-app/app/src/main/java/com/threadsdocumentarynews/app/EditorActivity.java"

# 1) a field for the chip, so the label follows the choice
FIELD_OLD = "    private android.media.MediaPlayer callPlayer;"
FIELD_NEW = """    private android.media.MediaPlayer callPlayer;
    /** The chat's «صوت الرد» chip, so its label follows the choice without reopening the chat. */
    private TextView voiceChip;"""

# 2) the chip itself, beside «مكالمة»
CHIP_OLD = """        LinearLayout.LayoutParams callParams = new LinearLayout.LayoutParams(-2, -2);
        callParams.setMargins(dp(6), 0, 0, 0);
        quick.addView(callChip, callParams);"""
CHIP_NEW = """        LinearLayout.LayoutParams callParams = new LinearLayout.LayoutParams(-2, -2);
        callParams.setMargins(dp(6), 0, 0, 0);
        quick.addView(callChip, callParams);

        // The voice sits next to the call, where he looks for it. It used to live only in the
        // editor's «صوتيات» tab, so a call screen offered no voice at all.
        voiceChip = new TextView(this);
        voiceChip.setText("صوت الرد · " + VoiceChoice.chosen(this));
        voiceChip.setTextColor(WHITE);
        voiceChip.setTextSize(13);
        voiceChip.setGravity(Gravity.CENTER);
        GradientDrawable voiceEdge = round(0x00000000, 12);
        voiceEdge.setStroke(dp(1), 0x55FFFFFF);
        voiceChip.setBackground(voiceEdge);
        voiceChip.setPadding(dp(12), dp(6), dp(12), dp(6));
        voiceChip.setContentDescription("اختار صوت الرد");
        voiceChip.setOnClickListener(v -> chooseCallVoice());
        LinearLayout.LayoutParams voiceParams = new LinearLayout.LayoutParams(-2, -2);
        voiceParams.setMargins(dp(6), 0, 0, 0);
        quick.addView(voiceChip, voiceParams);"""

# 3) the label follows the choice
PICK_OLD = """                    dialog.dismiss();
                    chatAppend("صوت الرد بقى: " + voice);
                    previewVoice(voice);"""
PICK_NEW = """                    dialog.dismiss();
                    if (voiceChip != null) voiceChip.setText("صوت الرد · " + voice);
                    chatAppend("صوت الرد بقى: " + voice);
                    previewVoice(voice);"""

# 4) the player: speech attributes, full volume, and the stream volume in the log
PLAY_OLD = """            if (callPlayer == null) callPlayer = new android.media.MediaPlayer();
            callPlayer.reset();
            callPlayer.setDataSource(path);"""
PLAY_NEW = """            if (callPlayer == null) callPlayer = new android.media.MediaPlayer();
            callPlayer.reset();
            // Speech attributes, not the default music stream guessing: the volume line below is
            // what tells a muted phone apart from a call that never got a file to play.
            callPlayer.setAudioAttributes(new android.media.AudioAttributes.Builder()
                    .setUsage(android.media.AudioAttributes.USAGE_ASSISTANT)
                    .setContentType(android.media.AudioAttributes.CONTENT_TYPE_SPEECH)
                    .build());
            callPlayer.setVolume(1f, 1f);
            android.media.AudioManager audio = (android.media.AudioManager) getSystemService(AUDIO_SERVICE);
            if (audio != null) {
                android.util.Log.i("WorldNewsEditor", "voice call: stream volume="
                        + audio.getStreamVolume(android.media.AudioManager.STREAM_MUSIC) + "/"
                        + audio.getStreamMaxVolume(android.media.AudioManager.STREAM_MUSIC));
            }
            callPlayer.setDataSource(path);"""

# 5) a failure the screen can show, in each of the three silent paths
ERR_OLD = """            callPlayer.setOnErrorListener((mp, what, extra) -> {
                android.util.Log.i("WorldNewsEditor", "voice call: playback error " + what + "/" + extra);
                voiceDone("gemini-unplayed", started);
                return true;
            });"""
ERR_NEW = """            callPlayer.setOnErrorListener((mp, what, extra) -> {
                android.util.Log.i("WorldNewsEditor", "voice call: playback error " + what + "/" + extra);
                chatAppend("الصوت مش متاح: الملف اتحفظ بس مش بيتشغل (" + what + "/" + extra + ").");
                voiceDone("gemini-unplayed", started);
                return true;
            });"""

CATCH_OLD = """            android.util.Log.i("WorldNewsEditor", "voice call: gemini file did not play - "
                    + error.getClass().getSimpleName());
            return false;"""
CATCH_NEW = """            android.util.Log.i("WorldNewsEditor", "voice call: gemini file did not play - "
                    + error.getClass().getSimpleName());
            chatAppend("الصوت مش متاح: الملف مش بيتفتح (" + error.getClass().getSimpleName() + ").");
            return false;"""

NOBODY_OLD = """        if (callVoice == null) {
            android.util.Log.i("WorldNewsEditor", "voice call: spoken by nobody gemini="
                    + (why.isEmpty() ? "unavailable" : why));
            voiceDone("nobody", started);
            return;
        }"""
NOBODY_NEW = """        if (callVoice == null) {
            android.util.Log.i("WorldNewsEditor", "voice call: spoken by nobody gemini="
                    + (why.isEmpty() ? "unavailable" : why));
            // Silence with no sentence is the worst answer: say it, and say why.
            chatAppend("الصوت مش متاح: "
                    + (why.isEmpty() ? "مفيش محرك صوت على الجهاز" : why)
                    + " — الجواب مكتوب فوق.");
            voiceDone("nobody", started);
            return;
        }"""


def main() -> int:
    text = EDITOR.read_text(encoding="utf-8")
    if "voiceChip" in text:
        print("already patched")
        return 0
    for old, new, label in ((FIELD_OLD, FIELD_NEW, "call player field"),
                            (CHIP_OLD, CHIP_NEW, "quick row"),
                            (PICK_OLD, PICK_NEW, "picker callback"),
                            (PLAY_OLD, PLAY_NEW, "player"),
                            (ERR_OLD, ERR_NEW, "playback error"),
                            (CATCH_OLD, CATCH_NEW, "playback catch"),
                            (NOBODY_OLD, NOBODY_NEW, "nobody speaks")):
        if old not in text:
            print(f"the {label} anchor is missing", file=sys.stderr)
            return 1
        text = text.replace(old, new, 1)
    EDITOR.write_text(text, encoding="utf-8")
    print("patched: the voice is on the call screen, and a silent call says why")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

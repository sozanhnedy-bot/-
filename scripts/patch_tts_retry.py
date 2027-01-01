"""A voice that survives a 429, one call at a time, and says so when it gives up.

The endpoint answered 200 and then 429 to the burst a video's scenes make, and the app fell straight
to the phone's own voice. Now each call retries three times (2 s, 5 s, 10 s), only one call runs at
a time and never closer than 1.5 s, and a failure that survives all of it is written on screen
instead of being swallowed.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "android-app/app/src/main/java/com/threadsdocumentarynews/app"
SPEECH = APP / "GeminiSpeech.kt"
EDITOR = APP / "EditorActivity.java"

IMPORT_OLD = "import kotlinx.coroutines.runBlocking"
IMPORT_NEW = """import kotlinx.coroutines.delay
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock"""

REQUEST_OLD = """            val key = BuildConfig.AI_API_KEY
            if (key.isBlank()) throw IllegalStateException("مفتاح AI مش موجود في البناء.")
            val connection = URL("https://generativelanguage.googleapis.com/v1beta/models/"
                    + MODEL_NAME + ":generateContent?key=" + key).openConnection() as HttpURLConnection
            connection.requestMethod = "POST"
            connection.connectTimeout = 20_000
            connection.readTimeout = 60_000
            connection.doOutput = true
            connection.setRequestProperty("Content-Type", "application/json; charset=utf-8")
            connection.outputStream.use { it.write(payload.toString().toByteArray(Charsets.UTF_8)) }
            val status = connection.responseCode
            val stream = if (status in 200..299) connection.inputStream else connection.errorStream
            val body = stream?.use { it.readBytes().toString(Charsets.UTF_8) } ?: ""
            connection.disconnect()
            if (status !in 200..299) {
                // The status and a short reason only: the key never reaches a log.
                throw IllegalStateException("TTS HTTP " + status + ": " + body.take(180))
            }"""
REQUEST_NEW = """            val key = BuildConfig.AI_API_KEY
            if (key.isBlank()) throw IllegalStateException("مفتاح AI مش موجود في البناء.")
            val url = "https://generativelanguage.googleapis.com/v1beta/models/"
                    + MODEL_NAME + ":generateContent?key=" + key
            // A video asks for a voice per scene, and a burst of them is what earns the 429. One
            // call at a time, at least 1.5 s apart, and three retries before anything is given up.
            val body = VoiceGate.serialised {
                var lastStatus = 0
                var lastBody = ""
                var answer = ""
                val waits = longArrayOf(2_000L, 5_000L, 10_000L)
                for (attempt in 0..waits.size) {
                    val connection = URL(url).openConnection() as HttpURLConnection
                    connection.requestMethod = "POST"
                    connection.connectTimeout = 20_000
                    connection.readTimeout = 60_000
                    connection.doOutput = true
                    connection.setRequestProperty("Content-Type", "application/json; charset=utf-8")
                    connection.outputStream.use { it.write(payload.toString().toByteArray(Charsets.UTF_8)) }
                    lastStatus = connection.responseCode
                    val stream = if (lastStatus in 200..299) connection.inputStream else connection.errorStream
                    lastBody = stream?.use { it.readBytes().toString(Charsets.UTF_8) } ?: ""
                    connection.disconnect()
                    if (lastStatus in 200..299) {
                        android.util.Log.i("WorldNewsSpeech", "tts: HTTP " + lastStatus
                                + " on attempt " + (attempt + 1))
                        answer = lastBody
                        break
                    }
                    val retryable = lastStatus == 429 || lastStatus >= 500
                    android.util.Log.i("WorldNewsSpeech", "tts: HTTP " + lastStatus
                            + " on attempt " + (attempt + 1)
                            + (if (retryable && attempt < waits.size) " — waiting " + waits[attempt] + " ms" else " — giving up"))
                    if (!retryable || attempt == waits.size) {
                        throw IllegalStateException("TTS HTTP " + lastStatus + ": " + lastBody.take(180))
                    }
                    delay(waits[attempt])
                }
                answer
            }"""

BODY_OLD = """            val audio = JSONObject(body).optJSONArray("candidates")"""
BODY_NEW = """            val audio = JSONObject(body).optJSONArray("candidates")"""

GATE_OLD = """    internal fun pcmToWav(pcm: ByteArray): ByteArray {"""
GATE_NEW = """    /** One voice call at a time, never closer than 1.5 s apart: the 429 came from the burst. */
    internal object VoiceGate {
        private val mutex = Mutex()
        private var lastAt = 0L
        private const val MIN_GAP_MS = 1_500L

        suspend fun serialised(block: suspend () -> String): String = mutex.withLock {
            val now = System.currentTimeMillis()
            val gap = MIN_GAP_MS - (now - lastAt)
            if (gap > 0) delay(gap)
            try {
                block()
            } finally {
                lastAt = System.currentTimeMillis()
            }
        }
    }

    internal fun pcmToWav(pcm: ByteArray): ByteArray {"""

TTS_FAIL_OLD = """                } catch (Throwable error) {
                    android.util.Log.i("WorldNewsEditor", "video order: tts failed: "
                            + (error.getMessage() == null ? error.getClass().getSimpleName() : error.getMessage()));
                }"""
TTS_FAIL_NEW = """                } catch (Throwable error) {
                    final String why = error.getMessage() == null
                            ? error.getClass().getSimpleName() : error.getMessage();
                    android.util.Log.i("WorldNewsEditor", "video order: tts failed: " + why);
                    // Never silent: the video still lands, and the screen says why it has no voice.
                    runOnUiThread(() -> chatAppend("الفيديو هيطلع من غير صوتنا: " + why));
                }"""


def main() -> int:
    speech = SPEECH.read_text(encoding="utf-8")
    if "VoiceGate" in speech:
        print("already patched (speech)")
    else:
        for old, new, label in ((IMPORT_OLD, IMPORT_NEW, "imports"),
                                (REQUEST_OLD, REQUEST_NEW, "request"),
                                (GATE_OLD, GATE_NEW, "gate")):
            if old not in speech:
                print(f"the {label} anchor is missing in GeminiSpeech", file=sys.stderr)
                return 1
            speech = speech.replace(old, new, 1)
        SPEECH.write_text(speech, encoding="utf-8")
        print("patched: retry with backoff and one voice call at a time")

    editor = EDITOR.read_text(encoding="utf-8")
    if "الفيديو هيطلع من غير صوتنا" in editor:
        print("already patched (editor)")
        return 0
    if TTS_FAIL_OLD not in editor:
        print("the tts-failed anchor is missing in EditorActivity", file=sys.stderr)
        return 1
    editor = editor.replace(TTS_FAIL_OLD, TTS_FAIL_NEW, 1)
    EDITOR.write_text(editor, encoding="utf-8")
    print("patched: a failed voice says so instead of disappearing")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

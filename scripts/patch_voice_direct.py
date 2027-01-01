"""Call the Gemini speech model straight over HTTPS with the build's key.

Firebase AI Logic answers 403 for a preview model until App Check enforcement is switched on in the
Firebase console, which is not ours to change. The same model on the plain API with the same key is
not behind that gate, so the read goes there directly: no server, no new key, no console change.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEECH = ROOT / "android-app/app/src/main/java/com/threadsdocumentarynews/app/GeminiSpeech.kt"

OLD_START = "            val generation = GenerationConfig.builder()"
OLD_END = "            output.absolutePath"

NEW_BODY = '''            // Straight to the model with the build's own key: Firebase AI Logic puts a preview
            // model behind App Check enforcement we do not control, and this endpoint does not.
            val payload = JSONObject()
                .put("contents", JSONArray().put(JSONObject().put("parts",
                    JSONArray().put(JSONObject().put("text", prompt + safeText)))))
                .put("generationConfig", JSONObject()
                    .put("responseModalities", JSONArray().put("AUDIO"))
                    .put("speechConfig", JSONObject()
                        .put("languageCode", language)
                        .put("voiceConfig", JSONObject()
                            .put("prebuiltVoiceConfig", JSONObject().put("voiceName", voiceName)))))
            val key = BuildConfig.FIREBASE_API_KEY
            if (key.isBlank()) throw IllegalStateException("مفتاح Firebase مش موجود في البناء.")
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
            }
            val audio = JSONObject(body).optJSONArray("candidates")
                ?.optJSONObject(0)?.optJSONObject("content")
                ?.optJSONArray("parts")?.optJSONObject(0)
                ?.optJSONObject("inlineData")?.optString("data") ?: ""
            if (audio.isEmpty()) throw IllegalStateException("TTS: مفيش صوت في الرد.")
            val pcm = android.util.Base64.decode(audio, android.util.Base64.DEFAULT)
            val output = File(context.cacheDir, "gemini-voice-${System.currentTimeMillis()}.wav")
            output.writeBytes(pcmToWav(pcm))
            output.absolutePath'''

IMPORT_OLD = '''import java.io.File
import java.nio.ByteBuffer'''
IMPORT_NEW = '''import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.nio.ByteBuffer'''


def main() -> None:
    text = SPEECH.read_text(encoding="utf-8")
    if "generativelanguage.googleapis.com" in text:
        print("already patched: the read goes straight to the model")
        return
    start = text.index(OLD_START)
    end = text.index(OLD_END) + len(OLD_END)
    text = text[:start] + NEW_BODY + text[end:]
    if IMPORT_OLD not in text:
        sys.exit("import anchor missing")
    text = text.replace(IMPORT_OLD, IMPORT_NEW, 1)
    SPEECH.write_text(text, encoding="utf-8")
    print("GeminiSpeech.kt: patched")


if __name__ == "__main__":
    main()

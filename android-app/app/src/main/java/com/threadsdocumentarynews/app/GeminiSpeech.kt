package com.threadsdocumentarynews.app

import android.content.Context
import com.google.firebase.Firebase
import com.google.firebase.ai.ai
import com.google.firebase.ai.type.GenerativeBackend
import com.google.firebase.ai.type.GenerationConfig
import com.google.firebase.ai.type.InlineDataPart
import com.google.firebase.ai.type.PublicPreviewAPI
import com.google.firebase.ai.type.ResponseModality
import com.google.firebase.ai.type.SpeechConfig
import com.google.firebase.ai.type.Voice
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.nio.ByteBuffer
import java.nio.ByteOrder

/** Gemini TTS with an optional, on-device Nabra fallback managed by LocalAiMedia. */
object GeminiSpeech {
    const val MODEL_NAME = "gemini-3.1-flash-tts-preview"

    /** The narration read: a documentary voice, the language the videos were approved in. */
    private const val NARRATION_PROMPT =
        "اقرأ النص العربي التالي كما هو دون إضافة أو حذف، بصوت وثائقي واضح وطبيعي: "

    /** The call's read: Egyptian, contemporary, the pace of a friend on the phone. */
    private const val CONVERSATIONAL_PROMPT =
        "اتكلم مصري عادي زي صاحبك على التليفون: لهجة قاهرية عصرية، إيقاع طبيعي، " +
            "من غير فصحى ومن غير نبرة مذيع الأخبار. اقرأ النص ده زي ما هو: "
    private const val SAMPLE_RATE = 24_000

    @OptIn(PublicPreviewAPI::class)
    suspend fun generateWav(context: Context, text: String, voiceName: String): String =
        generateWav(context, text, voiceName, "ar-XA", NARRATION_PROMPT)

    /**
     * The same voice as a person talking rather than reading: Egyptian Arabic, everyday pace. The
     * narration read keeps its documentary prompt, so a video does not start sounding like a call.
     */
    @JvmStatic
    fun generateConversationalBlocking(context: Context, text: String, voiceName: String): String =
        runBlocking { generateWav(context, text, voiceName, "ar-EG", CONVERSATIONAL_PROMPT) }

    @OptIn(PublicPreviewAPI::class)
    suspend fun generateWav(
        context: Context,
        text: String,
        voiceName: String,
        language: String,
        prompt: String
    ): String =
        withContext(Dispatchers.IO) {
            if (!FirebaseAiSetup.initialize(context.applicationContext)) {
                throw IllegalStateException("Firebase غير مهيأ لهذا البناء؛ تعذر تشغيل صوت Gemini.")
            }
            val safeText = text.trim().take(3_500)
            if (safeText.isEmpty()) throw IllegalArgumentException("لا يوجد نص للراوي لإنشاء الصوت.")
            // Straight to the model with the build's own key: Firebase AI Logic puts a preview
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
            // The AI key, not the Firebase key: the Firebase key is refused on this endpoint
            // (403 «Permission denied on the service»), the AI key answers with audio.
            if (!SpeechBudget.take(context)) {
                throw IllegalStateException("حد الصوت اليومي خلص؛ المكالمة هتتكلم بصوت الجهاز.")
            }
            val key = BuildConfig.AI_API_KEY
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
            }
            val audio = JSONObject(body).optJSONArray("candidates")
                ?.optJSONObject(0)?.optJSONObject("content")
                ?.optJSONArray("parts")?.optJSONObject(0)
                ?.optJSONObject("inlineData")?.optString("data") ?: ""
            if (audio.isEmpty()) throw IllegalStateException("TTS: مفيش صوت في الرد.")
            val pcm = android.util.Base64.decode(audio, android.util.Base64.DEFAULT)
            val output = File(context.cacheDir, "gemini-voice-${System.currentTimeMillis()}.wav")
            output.writeBytes(pcmToWav(pcm))
            output.absolutePath
        }

    @JvmStatic
    fun generateWavBlocking(context: Context, text: String, voiceName: String): String =
        runBlocking { generateWav(context, text, voiceName) }

    /**
     * The narration read. It is always the voice he chose, so a screen cannot record a different
     * one: the video commentary used to pass its own voice name and shipped a voice he never picked.
     */
    @JvmStatic
    fun generateNarrationBlocking(context: Context, text: String): String =
        generateWavBlocking(context, text, NarrationVoice.VOICE)

    internal fun pcmToWav(pcm: ByteArray): ByteArray {
        require(pcm.size % 2 == 0) { "بيانات PCM غير مكتملة لعينة 16-bit." }
        val header = ByteBuffer.allocate(44).order(ByteOrder.LITTLE_ENDIAN)
        header.put("RIFF".toByteArray(Charsets.US_ASCII))
        header.putInt(36 + pcm.size)
        header.put("WAVE".toByteArray(Charsets.US_ASCII))
        header.put("fmt ".toByteArray(Charsets.US_ASCII))
        header.putInt(16)
        header.putShort(1)
        header.putShort(1)
        header.putInt(SAMPLE_RATE)
        header.putInt(SAMPLE_RATE * 2)
        header.putShort(2)
        header.putShort(16)
        header.put("data".toByteArray(Charsets.US_ASCII))
        header.putInt(pcm.size)
        return header.array() + pcm
    }
}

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
import kotlinx.coroutines.delay
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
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

    /** One voice call at a time, never closer than 1.5 s apart: the 429 came from the burst. */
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

package com.threadsdocumentarynews.app

import android.content.Context
import com.google.firebase.Firebase
import com.google.firebase.ai.ai
import com.google.firebase.ai.type.GenerativeBackend
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withContext

/**
 * The three text actions behind the chat: a script, a post, and the refusals.
 *
 * It is deliberately not a general assistant. Each action has one prompt, one model and one shape
 * of answer, so what comes back is something he can paste into the app rather than a conversation.
 * The model is the same one the app already uses for its news analysis, through the same Firebase
 * AI Logic path, so the chat needs no credential of its own.
 */
object ChatRouter {

    private const val MODEL_NAME = "gemini-3.5-flash-lite"

    private const val HOUSE_RULES = """
أنت محرر في تطبيق أخبار عربي. القواعد الثابتة:
- اكتب بالعربية المصرية الواضحة، بنفس أسلوب نشرات الأخبار الهادئ.
- لا محتوى سياسي حزبي، ولا طائفي، ولا تحريض.
- لا أرقام مخترعة، ولا ادعاء بلا مصدر. لو المعلومة مش متأكد منها اكتب إنها تحتاج مصدر بدل ما تخترعها.
- مفيش مقدمات ولا اعتذار ولا كلام عن نفسك. الناتج النهائي بس.
"""

    private fun model() = Firebase.ai(backend = GenerativeBackend.googleAI()).generativeModel(MODEL_NAME)

    /** A script he can read on air: an opening, three to five beats, and a closing line. */
    @JvmStatic
    fun script(context: Context, topic: String): String = runBlocking {
        withContext(Dispatchers.IO) {
            requireReady(context)
            val prompt = HOUSE_RULES + """

اكتب سكريبت فيديو قصير عن: $topic
الشكل المطلوب:
- سطر افتتاحي واحد.
- من 3 لـ 5 نقاط، كل واحدة سطرين بالكتير.
- سطر ختامي واحد.
- من غير عناوين ولا ترقيم مزخرف.
"""
            model().generateContent(prompt).text?.trim().orEmpty().ifEmpty {
                throw IllegalStateException("Gemini رجع رد فاضي. جرّب تاني.")
            }
        }
    }

    /** A finished post: headline, body, caption, hashtags. */
    @JvmStatic
    fun post(context: Context, topic: String): String = runBlocking {
        withContext(Dispatchers.IO) {
            requireReady(context)
            val prompt = HOUSE_RULES + """

اكتب بوست جاهز للنشر عن: $topic
الشكل المطلوب بالظبط، بالعناوين دي:
العنوان: سطر واحد قصير.
النص: فقرة من 3 لـ 5 سطور.
الكابشن: سطر واحد.
الهاشتاجات: من 4 لـ 6 هاشتاجات مفصولة بمسافة.
"""
            model().generateContent(prompt).text?.trim().orEmpty().ifEmpty {
                throw IllegalStateException("Gemini رجع رد فاضي. جرّب تاني.")
            }
        }
    }

    private fun requireReady(context: Context) {
        if (!FirebaseAiSetup.initialize(context.applicationContext)) {
            throw IllegalStateException("Firebase مش مهيأ على البناء ده، فالشات مش هيشتغل.")
        }
    }
}

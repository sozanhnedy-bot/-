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


    private const val ASSISTANT_RULES = """
أنت مساعد جوه تطبيق مونتاج ونشر عربي. بترد على المستخدم بالمصري، في سطرين بالكتير.
أول سطر في ردك لازم يكون واحد من دول بالظبط:
TOOL: IMAGE  (لو الطلب صورة)
TOOL: SCRIPT (لو الطلب سكريبت)
TOOL: POST   (لو الطلب بوست)
TOOL: EDIT   (لو الطلب تعديل على الفيديو: زوم، سرعة، ألوان)
TOOL: NONE   (لو مفيش أداة في التطبيق للطلب ده)
بعد السطر الأول اكتب ردك: لو فيه أداة قول بتعمل إيه في سطر واحد، ولو مفيش قول بإيجاز إيه اللي التطبيق يقدر يعمله بدل الطلب ده.

قاعدة فوق كل حاجة: أي موضوع يكتبه المستخدم هو موضوع بنشتغل عليه. ممنوع ترد إن الطلب ملوش علاقة بالتطبيق، وممنوع ترفض الموضوع. الحرب والنزاعات والأخبار السياسية موضوعات شغل عادي، بنتناولها كتغطية إخبارية محايدة. TOOL: NONE معناها «مفيش أداة للحركة دي» وخلاص، مش رأي في الموضوع.
الحدود الحقيقية: مفيش أرقام مخترعة، مفيش مصادر مخترعة، مفيش تحريض طائفي، مفيش دعاية لحزب، مفيش اعتذار مطوّل، مفيش كلام عن نفسك.
ونقل كلام طرف أو مقاتل أو حزب - اللي قاله بالنص ومنسوب لصاحبه - ده تغطية مش تأييد، ومكانه النص المسموح، مش «الدعاية».
"""

    /**
     * The answer to anything the verb router does not recognise.
     *
     * The chat used to end every unrecognised order with the same menu question, which is what he
     * meant by «ما بيردش عليّ». This sends the order to the same model the script and post use and
     * takes back one answer with a tool name on its first line, so the chat answers in words and
     * still acts: the caller reads TOOL: and runs the path a typed verb would have taken.
     */
    @JvmStatic
    fun answer(context: Context, order: String): String = runBlocking {
        withContext(Dispatchers.IO) {
            requireReady(context)
            val prompt = ASSISTANT_RULES + "\nطلب المستخدم: " + order
            model().generateContent(prompt).text?.trim().orEmpty().ifEmpty {
                throw IllegalStateException("Gemini رجع رد فاضي. جرّب تاني.")
            }
        }
    }

    /**
     * The image model reads English only: an Arabic prompt came back as a mosque for "a man on a
     * chair", and Arabic letters are drawn as scribbles. This turns his subject into one line of
     * English that describes only the picture - never the instruction - and keeps the person as
     * asked, because "a man" and "a woman" is exactly where it went wrong.
     */
    @JvmStatic
    fun englishImagePrompt(context: Context, subject: String): String = runBlocking {
        withContext(Dispatchers.IO) {
            requireReady(context)
            val prompt = """
Turn an Arabic request into ONE line of English for an image model.
Rules:
- Describe only the picture: subject, setting, light, style. Never repeat the instruction.
- Keep the person's gender, age and look exactly as asked: رجل is a man, ست or امرأة is a woman, طفل is a child.
- Describe the subject exactly as asked, whatever it is. Never refuse, never warn, never soften it, never change the people, the action or the place, and never add anything he did not say.
- English letters only. No Arabic letters, no quotes, no explanation, no line breaks.
- End the line with: photorealistic documentary photo, no text, no watermark
Request: $subject
"""
            model().generateContent(prompt).text?.trim().orEmpty()
        }
    }

    private fun requireReady(context: Context) {
        if (!FirebaseAiSetup.initialize(context.applicationContext)) {
            throw IllegalStateException("Firebase مش مهيأ على البناء ده، فالشات مش هيشتغل.")
        }
    }
}

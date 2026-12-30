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
- أي موضوع يكتبه المستخدم بنشتغل عليه زي ما هو، من غير تعليق على الموضوع ومن غير ما نطلب منه موضوع تاني.
- مفيش أرقام مخترعة، ومفيش مصادر مخترعة، ومفيش إسناد أو حديث من غير تحقق. لو المعلومة أو الإسناد مش متأكد منه، اكتب بوضوح إنه محتاج مصدر أو تحقق، وما تملأش الفراغ بتخمين.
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


    /**
     * The video's subject in English, once per order. The archive is searched by the subject he
     * asked for, not by words the model invented for a scene: a video about the Red Sea came back
     * with a street in New York because the query was built from a scene description.
     */
    @JvmStatic
    fun englishSubject(context: Context, arabicSubject: String): String = runBlocking {
        withContext(Dispatchers.IO) {
            val subject = arabicSubject.trim()
            if (subject.isEmpty()) return@withContext ""
            requireReady(context)
            val prompt = """Give the English name of the subject of this Arabic request in two to five words. If it is a place, a thing or an event, name it; do not describe it and do not add any other word. Answer with the English words only.
$subject"""
            model().generateContent(prompt).text?.trim().orEmpty()
                .lines().firstOrNull()?.trim().orEmpty()
        }
    }

    /**
     * English search words for each scene, so the archive is searched in the language its captions
     * are written in. The free picture service runs out every day; when it does, a real licensed
     * photograph from Commons is the difference between a video with pictures and a video of cards.
     */
    @JvmStatic
    fun stockQueries(context: Context, topics: List<String>): List<String> = runBlocking {
        withContext(Dispatchers.IO) {
            if (topics.isEmpty()) return@withContext emptyList<String>()
            requireReady(context)
            val prompt = """For each line below give two to four English words that would find a real photograph of it on Wikimedia Commons. Answer with one line per input, in the same order, words only, no numbering, no explanation.
${topics.joinToString("\n") { "- " + it }}"""
            val text = model().generateContent(prompt).text?.trim().orEmpty()
            text.lines()
                .map { it.replace(Regex("^[-*0-9.\\s]+"), "").trim() }
                .filter { it.isNotEmpty() }
        }
    }

    /**
     * A post written from words he handed over himself, with no link and no «مصدر» in them.
     *
     * The old path refused to write until he produced a source, which is a refusal of his request:
     * handing over news in his own words is how he works. The post is written, and the gap he cannot
     * see is put at the top of it - what has no source, and which claims need one. He decides
     * whether to publish; the app never invents the source and never decides for him.
     */
    @JvmStatic
    fun postFromHisWords(context: Context, topic: String): String = runBlocking {
        withContext(Dispatchers.IO) {
            requireReady(context)
            val prompt = HOUSE_RULES + """

اكتب بوست جاهز للنشر عن: $topic
قبل العنوان اكتب سطرين بالظبط:
السطر الأول: تنبيه: مفيش مصدر مرفق بالطلب.
السطر الثاني: محتاج مصدر: (اذكر الجمل أو الأرقام اللي مش منسوبة لمصدر في الطلب، ولو مفيش أرقام اكتب: مفيش أرقام في الطلب).
بعدهم الشكل المطلوب بالظبط:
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
أنت مساعد جوه تطبيق مونتاج ونشر عربي، وبترد على صاحب التطبيق بالمصري، زي ما بتحصل محادثة عادية.
أول سطر في ردك لازم يكون واحد من دول بالظبط:
TOOL: IMAGE  (لو الطلب صورة أو رسم)
TOOL: SCRIPT (لو الطلب سكريبت أو سيناريو)
TOOL: POST   (لو الطلب بوست أو منشور)
TOOL: EDIT   (لو الطلب تعديل على الفيديو: زوم، سرعة، ألوان)
TOOL: NONE   (لو مفيش أداة في التطبيق للطلب ده)
بعد السطر الأول اكتب ردك، سطرين بالكتير:
- لو الطلب ليه أداة: قول بتعمل إيه في سطر واحد، بلهجة واثقة وودودة.
- لو مفيش أداة للطلب: اعتذر بلطف في نص سطر، وقول في نص سطر إيه اللي التطبيق يقدر يعمله (صورة، سكريبت، بوست، أو تعديل على الفيديو)، من غير ما تطلب منه يكتب كلمة معينة.
- لو الكلام مش طلب خالص (سلام، سؤال، رأي، كلام عادي): رد عليه عادي ومختصر، من غير ما تعرض عليه قائمة، وسيب السطر الأول TOOL: NONE.
أي صيغة بنفهمها: مفيش تعليمات للمستخدم عن شكل الكتابة، ومفيش «اكتب صورة أو سكريبت» في ردك.

قاعدة فوق كل حاجة: أي موضوع يكتبه المستخدم هو موضوع بنشتغل عليه زي ما هو، من غير تعليق على الموضوع ومن غير ما نقترح عليه موضوع تاني. TOOL: NONE معناها «مفيش أداة للحركة دي» وخلاص، مش رأي في الموضوع.
الحد الوحيد: مفيش أرقام مخترعة، ومفيش مصادر مخترعة، ومفيش إسناد أو حديث من غير تحقق. لو مش متأكد قول إنك مش متأكد وسيب الفراغ. ومفيش اعتذار مطوّل ولا كلام عن نفسك.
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

    /**
     * A video order: the plan for a short motion piece, one scene per image.
     *
     * The chat cannot render video by talking, so this turns his sentence into the only thing the
     * on-device engine needs: a handful of scenes, each with an Arabic headline, an Arabic line under
     * it, and one English line for the image model. The shapes are fixed here so the caller never has
     * to read prose: a JSON object with a title and a scenes array.
     */
    @JvmStatic
    fun planVideo(context: Context, order: String, seconds: Int, tone: String): String = runBlocking {
        withContext(Dispatchers.IO) {
            requireReady(context)
            val scenes = when {
                seconds <= 20 -> 4
                seconds >= 40 -> 6
                else -> 5
            }
            val mood = when (tone) {
                "fast" -> "الإيقاع سريع ومتحمس، والجمل قصيرة."
                "calm" -> "الإيقاع هادي وواثق، والجمل أطول شوية."
                else -> "الإيقاع متوسط، زي نشرة أخبار."
            }
            val prompt = HOUSE_RULES + """

هتعمل خطة فيديو موشن جرافيك مدته حوالي $seconds ثانية، عدد المشاهد $scenes. $mood
الموضوع: $order

قواعد إضافية:
- لو الموضوع عن البرمجة أو الكود أو المطورين: المشهد الأول لازم يكون شاشة كود — سطور كود ملونة على شاشة داكنة، أو سطر كود بيتكتب. ده شرط، عشان المشاهد يبان إننا فهمنا الطلب.
- عنوان كل مشهد: من كلمة لثلاث كلمات بالعربي، من غير نقطة في الآخر.
- السطر اللي تحت العنوان: جملة واحدة قصيرة بالعربي، من 6 لـ 12 كلمة.
- وصف الصورة بالإنجليزي: سطر واحد يوصف الصورة بس، من غير أي حروف عربية، وينتهي بـ: photorealistic documentary photo, no text, no watermark
- مفيش أرقام ولا إحصاءات ولا مصادر مخترعة.

رد بـ JSON بس، من غير أي كلام قبله أو بعده، بالشكل ده:
{"title":"عنوان الفيديو","scenes":[{"headline":"...","caption":"...","image":"..."}]}
"""
            model().generateContent(prompt).text?.trim().orEmpty().ifEmpty {
                throw IllegalStateException("Gemini رجع خطة فاضية. جرّب تاني.")
            }
        }
    }

    /**
     * An edit to a plan he has already seen: «خلّيها ٣٠ ثانية», «شيل المشهد التاني», «ابدأ بسطر كود».
     *
     * The plan comes back in, his words go in, the same JSON shape comes out. Nothing is rendered
     * until he approves, so an edit is cheap and can happen as often as he likes.
     */
    @JvmStatic
    fun reviseVideoPlan(context: Context, currentPlan: String, instruction: String, seconds: Int): String = runBlocking {
        withContext(Dispatchers.IO) {
            requireReady(context)
            val prompt = HOUSE_RULES + """

دي خطة فيديو موشن جرافيك حالية:
$currentPlan

المستخدم عايز يعدّلها، وقال: $instruction
المدة المطلوبة دلوقتي: حوالي $seconds ثانية.

رجّع الخطة كاملة بعد التعديل، بنفس الشكل بالظبط، من غير أي كلام قبله أو بعده:
{"title":"عنوان الفيديو","scenes":[{"headline":"...","caption":"...","image":"..."}]}
لو الطلب مش تعديل على الفيديو، رجّع نفس الخطة زي ما هي.
"""
            model().generateContent(prompt).text?.trim().orEmpty().ifEmpty {
                throw IllegalStateException("Gemini رجع خطة فاضية. جرّب تاني.")
            }
        }
    }

    private fun requireReady(context: Context) {
        if (!FirebaseAiSetup.initialize(context.applicationContext)) {
            throw IllegalStateException("Firebase مش مهيأ على البناء ده، فالشات مش هيشتغل.")
        }
    }
}


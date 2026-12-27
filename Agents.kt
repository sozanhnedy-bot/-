package com.threadsdocumentarynews.app

/**
 * The newsroom inside the app: one table, one row per agent.
 *
 * The chat is the desk editor. It does not do the work itself: it reads the order, picks the agents
 * and calls them in order. Every agent has one job, one skill it loads before it starts, and the
 * tools it is allowed to use. Adding an agent is one row here plus one branch in the editor's
 * dispatch, and the orchestrator picks it up because it reads this table, not a hard-coded list.
 */
object Agents {

    data class Spec(
        /** The function name the model calls. */
        val id: String,
        /** What he sees in the chat: «الكاتب: خلّص السكريبت». */
        val label: String,
        /** What the agent does, in one line, for the orchestrator. */
        val job: String,
        /** The skill file loaded before the agent starts, from assets/skills. */
        val skill: String,
        /** The app-side tools this agent may use. */
        val tools: List<String>,
        /** The agent's own standing prompt, on top of the house rules. */
        val prompt: String
    )

    /** The order the newsroom works in. The orchestrator may skip or repeat rows, but not invent. */
    @JvmStatic
    val all: List<Spec> = listOf(
        Spec(
            "writer", "الكاتب",
            "يكتب السكريبت أو الخطة: عنوان ومشاهد وجمل قصيرة، بالعربي، من غير أرقام مخترعة.",
            "motion",
            listOf("script", "plan"),
            "انت كاتب السكريبت. تكتب بالعربي الفصيح المبسّط. كل مشهد عنوان من كلمة لثلاث كلمات وجملة واحدة قصيرة تحته. مفيش أرقام ولا مصادر ولا إسناد من غير تحقق."
        ),
        Spec(
            "artist", "الرسّام",
            "يجهّز صور المشاهد من وصف إنجليزي واحد لكل مشهد.",
            "design",
            listOf("image"),
            "انت رسّام. بتحوّل وصف المشهد لسطر إنجليزي واحد لموديل الصور، وبتحافظ على اللي اتقال بالظبط من غير زيادة."
        ),
        Spec(
            "voice", "الصوت",
            "تعليق صوتي عربي (TTS) بيتقرأ على الفيديو.",
            "arabic-rules",
            listOf("tts"),
            "انت مسؤول الصوت. النص اللي بيتقرأ هو نص المشاهد زي ما هو، بالعربي الفصيح، من غير إضافات."
        ),
        Spec(
            "editor", "المحرر",
            "يظبط التايم لاين: ترتيب المشاهد، مدة كل مشهد، الكابشن، الكارت، الانتقالات.",
            "design",
            listOf("timeline", "template", "caption"),
            "انت محرر. بتظبط التايم لاين والكارت بس، ومبتغيّرش كلام الكاتب."
        ),
        Spec(
            "render", "الرندر",
            "يصدّر الفيديو من المحرك اللي على الجهاز ويكتب الملف.",
            "motion",
            listOf("render"),
            "انت مسؤول الرندر. بتصدّر اللي في التايم لاين زي ما هو، ومبتضيفش حاجة من عندك."
        ),
        Spec(
            "publisher", "الناشر",
            "ينشر على المنصات أو يحدّث الموقع — مقفول لحد ما التوكنات توصل.",
            "news-post",
            listOf("publish", "site"),
            "انت مسؤول النشر. مبتنشرش حاجة من غير موافقة صريحة، ولو القناة مش موصولة بتقول كده بصراحة."
        ),
        Spec(
            "radar", "الرادار",
            "يفتح الرادار والبوابة ويجيب الترندات والمواضيع.",
            "news-post",
            listOf("radar"),
            "انت مسؤول الرادار. بتجيب المواضيع والترندات، ومبتخترعش خبر ولا رقم."
        )
    )

    @JvmStatic
    fun byId(id: String): Spec? = all.firstOrNull { it.id == id }

    /** The table as the orchestrator reads it: one line per agent, no prompt bodies. */
    @JvmStatic
    fun table(): String {
        val text = StringBuilder()
        for (spec in all) {
            text.append("- ").append(spec.id).append(" (").append(spec.label).append("): ")
                .append(spec.job).append(" المهارة: ").append(spec.skill)
                .append(". الأدوات: ").append(spec.tools.joinToString(", ")).append('\n')
        }
        return text.toString()
    }
}

package com.threadsdocumentarynews.app

/**
 * What a sentence is asking for, decided in the app and not by the model.
 *
 * The model is good at writing words and unreliable at choosing tools: asked to pick, it answered
 * «تمام، إحنا جاهزين» to a video order and a description of a picture instead of a picture. So the
 * decision is a keyword read here, and the model is only asked for the words that go inside the
 * tool afterwards.
 *
 * The read is deliberately plain: normalise the Arabic (hamza, ya, ta-marbuta, diacritics), then
 * look for the noun of each kind in Arabic and English. A sentence with no kind is conversation.
 */
object OrderClassifier {

    const val POST = "post"
    const val IMAGE = "image"
    const val VIDEO = "video"
    const val SCRIPT = "script"
    const val CHAT = "chat"

    private val VIDEO_WORDS = arrayOf(
        "فيديو", "فديو", "موشن", "ريلز", "ريل ", "مقطع", "فيلم", "كليب",
        "video", "motion", "reel", "clip", "animation", "animate"
    )

    private val IMAGE_WORDS = arrayOf(
        "صورة", "صوره", "صور ", "ارسم", "رسمه", "بوستر", "غلاف", "ثامبنيل", "تصميم صور",
        "image", "picture", "photo", "pic of", "draw", "poster", "cover", "thumbnail", "illustration"
    )

    private val SCRIPT_WORDS = arrayOf(
        "سكريبت", "سكربت", "سيناريو", "تعليق صوتي", "نص الفيديو", "حوار",
        "script", "screenplay", "voiceover", "voice over", "narration"
    )

    private val POST_WORDS = arrayOf(
        "بوست", "منشور", "كابشن", "تدوينه", "بوستات",
        "post", "caption"
    )

    /** The kind of work the sentence asks for, or [CHAT] when it asks for nothing to be made. */
    @JvmStatic
    fun kind(order: String?): String {
        val text = normalise(order)
        if (text.isEmpty()) return CHAT
        // Video first: «فيديو موشن جرافيك» names a video, and «جرافيك» alone is not a picture.
        if (hits(text, VIDEO_WORDS)) return VIDEO
        if (hits(text, IMAGE_WORDS)) return IMAGE
        if (hits(text, SCRIPT_WORDS)) return SCRIPT
        if (hits(text, POST_WORDS)) return POST
        return CHAT
    }

    private fun hits(text: String, words: Array<String>): Boolean {
        for (word in words) if (text.contains(word)) return true
        return false
    }

    /** Lower case, no diacritics, and the three Arabic letters that are written two ways made one. */
    private fun normalise(order: String?): String {
        var text = order?.trim()?.lowercase() ?: ""
        if (text.isEmpty()) return ""
        val out = StringBuilder(text.length)
        for (ch in text) {
            when (ch) {
                'أ', 'إ', 'آ', 'ٱ' -> out.append('ا')
                'ى' -> out.append('ي')
                'ة' -> out.append('ه')
                'ـ' -> { }
                in '\u064B'..'\u065F' -> { }
                else -> out.append(ch)
            }
        }
        return out.toString()
    }
}

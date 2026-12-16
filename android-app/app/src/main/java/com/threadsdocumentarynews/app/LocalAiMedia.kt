package com.threadsdocumentarynews.app

import android.content.Context

/**
 * The on-device Nabra voice was removed: it needed an 83 MB model that was never downloaded, and it
 * carried ~31 MB of sherpa-onnx and onnxruntime in every APK. Gemini TTS is the only voice path now,
 * so this stays as a small, honest shim for the screens that still ask whether a local voice exists.
 */
object LocalAiMedia {
    fun interface ProgressListener {
        fun onProgress(percent: Int)
    }

    @JvmStatic
    fun voiceReady(context: Context?): Boolean = false

    @JvmStatic
    fun downloadVoiceModel(context: Context, listener: ProgressListener?) {
        throw IllegalStateException("الصوت المحلي اتشال من التطبيق. الصوت بييجي من Gemini فقط.")
    }

    @JvmStatic
    fun synthesizeArabic(context: Context, text: String?): String {
        throw IllegalStateException("الصوت المحلي اتشال من التطبيق. الصوت بييجي من Gemini فقط.")
    }
}

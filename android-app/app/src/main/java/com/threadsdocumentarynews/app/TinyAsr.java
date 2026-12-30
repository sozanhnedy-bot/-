package com.threadsdocumentarynews.app;

import android.content.Context;
import android.util.Log;

import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;

/**
 * On-device speech recognition with the tinyasr Arabic pack.
 *
 * The model files ship inside the APK and are copied once to the app's files directory, because the
 * native library reads them from disk (35 MB in a byte[] would sit in RAM twice). Recognition takes
 * mono float PCM at 16 kHz, which AudioPcm produces from any file the phone can decode.
 */
public final class TinyAsr {
    private static final String TAG = "TinyAsr";
    private static boolean loaded;
    private static String lastError = "";

    static {
        try {
            System.loadLibrary("tinyasr_jni");
        } catch (Throwable error) {
            lastError = "native library: " + error;
            Log.e(TAG, lastError);
        }
    }

    private static native boolean nativeLoad(String asrPath, String vadPath);
    private static native String nativeTranscribe(float[] pcm, String lang);
    private static native String nativeLastError();
    private static native int nativeLangCount();
    private static native String nativeLangAt(int index);
    private static native void nativeRelease();

    private TinyAsr() {
    }

    public static synchronized boolean load(Context context) {
        if (loaded) return true;
        File dir = new File(context.getFilesDir(), "tinyasr");
        if (!dir.exists() && !dir.mkdirs()) {
            lastError = "could not create " + dir;
            Log.e(TAG, lastError);
            return false;
        }
        File asr = new File(dir, "ar.tzf");
        File vad = new File(dir, "silero_vad.onnx");
        try {
            copyAsset(context, "tinyasr/ar.tzf", asr);
            copyAsset(context, "tinyasr/silero_vad.onnx", vad);
        } catch (Exception error) {
            lastError = "asset copy failed: " + error;
            Log.e(TAG, lastError);
            return false;
        }
        long started = System.currentTimeMillis();
        boolean ok = nativeLoad(asr.getAbsolutePath(), vad.getAbsolutePath());
        long took = System.currentTimeMillis() - started;
        if (!ok) {
            lastError = nativeLastError();
            Log.e(TAG, "load failed in " + took + "ms: " + lastError);
            return false;
        }
        loaded = true;
        lastError = "";
        Log.i(TAG, "loaded in " + took + "ms, languages: " + languages());
        return true;
    }

    /** The language codes the loaded pack can recognize, comma separated ("ar"). */
    public static String languages() {
        if (!loaded) return "";
        StringBuilder out = new StringBuilder();
        int count = nativeLangCount();
        for (int i = 0; i < count; i++) {
            if (i > 0) out.append(',');
            out.append(nativeLangAt(i));
        }
        return out.toString();
    }

    /** Transcribes 16 kHz mono float PCM. Returns "" when nothing was heard, null when it failed. */
    public static String transcribe(float[] pcm, String lang) {
        if (!loaded) {
            lastError = "the model is not loaded";
            return null;
        }
        if (pcm == null || pcm.length == 0) {
            lastError = "no audio";
            return null;
        }
        long started = System.currentTimeMillis();
        String text = nativeTranscribe(pcm, lang == null || lang.isEmpty() ? "ar" : lang);
        long took = System.currentTimeMillis() - started;
        if (text == null) {
            lastError = nativeLastError();
            Log.e(TAG, "transcribe failed after " + took + "ms: " + lastError);
            return null;
        }
        float seconds = pcm.length / 16000f;
        Log.i(TAG, "transcribed " + String.format(java.util.Locale.US, "%.1f", seconds) + "s of audio in "
                + took + "ms (" + String.format(java.util.Locale.US, "%.1f", seconds * 1000f / Math.max(1, took))
                + "x realtime): " + text);
        return text;
    }

    public static String lastError() {
        return lastError;
    }

    public static synchronized void release() {
        if (loaded) nativeRelease();
        loaded = false;
    }

    private static void copyAsset(Context context, String asset, File target) throws Exception {
        try (InputStream in = context.getAssets().open(asset)) {
            int size = in.available();
            if (target.exists() && size > 0 && target.length() == size) return;
            File temp = new File(target.getAbsolutePath() + ".part");
            try (FileOutputStream out = new FileOutputStream(temp)) {
                byte[] buffer = new byte[1 << 16];
                int read;
                while ((read = in.read(buffer)) > 0) out.write(buffer, 0, read);
            }
            if (target.exists() && !target.delete()) {
                throw new IllegalStateException("could not replace " + target);
            }
            if (!temp.renameTo(target)) throw new IllegalStateException("could not move " + temp);
        }
    }
}

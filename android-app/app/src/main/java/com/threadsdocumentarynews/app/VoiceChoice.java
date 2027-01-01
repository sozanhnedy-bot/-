package com.threadsdocumentarynews.app;

import android.content.Context;
import android.content.SharedPreferences;

/**
 * The voices he can pick, in one place: what the picker offers and what the call speaks.
 *
 * Male and female Gemini TTS voices, all read with the same Egyptian instruction, so the only
 * difference between them is the voice itself. Charon is the default because he picked it for the
 * videos; the picker is there so he can change it without a new build.
 */
public final class VoiceChoice {
    public static final String DEFAULT = "Charon";

    public static final String[] VOICES = {
            "Charon", "Zubenelgenubi", "Sadachbia", "Sulafat", "Leda", "Zephyr"
    };

    public static final String[] LABELS = {
            "شارون — راجل", "زوبينيلجينوبي — راجل", "ساداكبيا — راجل",
            "سولافات — ست", "ليدا — ست", "زيفير — ست"
    };

    /** What a preview says: short, everyday, and about the app itself. */
    public static final String SAMPLE_SENTENCE =
            "أهلاً، أنا صوتك في التطبيق. قول لي عايز إيه وأنا أنفّذه.";

    private static final String PREFS = "world_news";
    private static final String KEY = "call_voice";

    public static String chosen(Context context) {
        try {
            SharedPreferences prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
            String value = prefs.getString(KEY, DEFAULT);
            if (value != null) {
                for (String voice : VOICES) {
                    if (voice.equals(value)) return value;
                }
            }
        } catch (Throwable ignored) {
        }
        return DEFAULT;
    }

    public static void choose(Context context, String voice) {
        try {
            context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
                    .edit().putString(KEY, voice).apply();
        } catch (Throwable ignored) {
        }
    }

    private VoiceChoice() {
    }
}

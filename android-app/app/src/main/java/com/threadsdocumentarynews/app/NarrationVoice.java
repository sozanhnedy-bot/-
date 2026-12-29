package com.threadsdocumentarynews.app;

/**
 * The narration voice, in one place.
 *
 * Alaa picked Charon on 15 December and confirmed it on 18 December; on 25 December he approved
 * playing it at 1.08 speed. Every path that records narration reads this class, so no screen can
 * quietly record a different voice - the video commentary was hardcoded to Kore while the chat
 * offered Charon, which is why his reels did not sound like the voice he chose.
 */
public final class NarrationVoice {
    /** Gemini's male newsreader voice: the one he chose. */
    public static final String VOICE = "Charon";
    /** The speed he approved for the narration. */
    public static final double TEMPO = 1.08;

    private NarrationVoice() {
    }

    /** The FFmpeg audio filter that plays the read at {@link #TEMPO} without changing its pitch. */
    public static String filter() {
        return String.format(java.util.Locale.US, "atempo=%.2f", TEMPO);
    }
}

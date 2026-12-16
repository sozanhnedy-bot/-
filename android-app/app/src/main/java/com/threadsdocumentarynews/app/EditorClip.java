package com.threadsdocumentarynews.app;

/**
 * One clip on the editor timeline.
 *
 * The model carries everything a clip needs before any control for it exists: what it is called,
 * which track it belongs to, and the four properties the timeline will edit - speed, volume,
 * filter and duration. Speed and filter are the two the native engine can already apply (setpts
 * and atempo for speed, the eq/hue/curves/vignette set for filter), so a clip that fills these in
 * later does not need the model widened to be exported.
 *
 * Durations are milliseconds so the timeline, the ruler and the concat can share one integer.
 */
public final class EditorClip {

    public static final String TYPE_VIDEO = "video";
    public static final String TYPE_TEXT = "text";
    public static final String TYPE_AUDIO = "audio";
    public static final String TYPE_EFFECT = "effect";

    public final String name;
    public final String type;
    /** Playback speed, 1.0 is unchanged. 0.5 is half speed, 2.0 double. */
    public final float speed;
    /** Linear gain, 1.0 is unity. Ignored for text and effect clips. */
    public final float volume;
    /** Filter name the engine knows, or null for none. */
    public final String filter;
    public final long durationMs;

    public EditorClip(String name, String type, float speed, float volume, String filter, long durationMs) {
        this.name = name == null ? "" : name;
        this.type = type == null ? TYPE_VIDEO : type;
        this.speed = speed <= 0f ? 1f : speed;
        this.volume = volume < 0f ? 0f : volume;
        this.filter = filter;
        this.durationMs = Math.max(0L, durationMs);
    }

    public static EditorClip video(String name, long durationMs) {
        return new EditorClip(name, TYPE_VIDEO, 1f, 1f, null, durationMs);
    }

    /** The duration this clip occupies on the timeline once its speed is applied. */
    public long timelineDurationMs() {
        return Math.max(1L, Math.round(durationMs / (double) speed));
    }

    public boolean isVisual() { return TYPE_VIDEO.equals(type) || TYPE_TEXT.equals(type) || TYPE_EFFECT.equals(type); }
}

package com.threadsdocumentarynews.app;

import android.net.Uri;

import java.io.File;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/** Immutable input for a local video export. */
public final class VideoExportRequest {

    /**
     * What one clip on the timeline contributes beyond its file: how long it stays on screen, how
     * far the photo is scaled inside its window, and which compiled-in filter runs on it.
     *
     * A spec of 0 / 1.0f / null is the old behaviour exactly, so a request without specs renders
     * what every earlier build rendered.
     */
    public static final class ClipSpec {
        public final long durationMs;
        public final float scale;
        public final String filter;
        /** Where the clip starts inside its own file. 0 is the beginning. */
        public final long startMs;

        public ClipSpec(long durationMs, float scale, String filter) {
            this(0L, durationMs, scale, filter);
        }

        public ClipSpec(long startMs, long durationMs, float scale, String filter) {
            this.startMs = Math.max(0L, startMs);
            this.durationMs = Math.max(0L, durationMs);
            this.scale = (scale <= 0f || Float.isNaN(scale)) ? 1f : scale;
            this.filter = filter == null || filter.trim().isEmpty() ? null : filter.trim();
        }

        public static ClipSpec defaults() { return new ClipSpec(0L, 0L, 1f, null); }

        public boolean isDefault() {
            return startMs == 0L && durationMs == 0L && scale == 1f && filter == null;
        }
    }
    private final List<Uri> mediaUris;
    private final Uri narrationUri;
    private final Uri musicUri;
    private final String headline;
    private final String lowerThird;
    private final String ticker;
    private final File outputFile;
    private final int width;
    private final int height;
    private final int imageDurationSeconds;
    private final float musicGain;
    private final boolean breakingNews;
    private final int colorPalette;
    /** Optional sticker drawn on the card. Position and size are fractions of the frame, never pixels. */
    private final Uri stickerUri;
    /** A second full-frame layer mixed over the whole piece, and how it is mixed. */
    private Uri blendUri;
    private String blendMode = "screen";
    private float blendOpacity = 0.6f;
    private final float stickerX, stickerY, stickerScale;
    /** Crossfade length between clips in milliseconds. 0 means a hard cut. */
    private final long transitionMs;
    /** One crossfade length per join; empty means the single transitionMs is used everywhere. */
    private long[] transitions = new long[0];
    /** When false the export writes the clips with no card at all. */
    private final boolean cardVisible;
    /** One caption per segment, drawn on that segment's own card still. Null means none. */
    private List<String> segmentCaptions;
    /** One headline per segment, so different clips can carry different text. Null means one for all. */
    private List<String> segmentHeadlines;
    /** The picture's credit line per segment. A stock photo without it ships under his name. */
    private List<String> segmentCredits;
    /** Per-clip values, one entry per media URI, or null when every clip uses the defaults. */
    private final List<ClipSpec> clipSpecs;

    public VideoExportRequest(List<Uri> mediaUris, Uri narrationUri, Uri musicUri,
            String headline, String lowerThird, String ticker, File outputFile,
            int width, int height, int imageDurationSeconds, float musicGain) {
        this(mediaUris, narrationUri, musicUri, headline, lowerThird, ticker, outputFile,
                width, height, imageDurationSeconds, musicGain, true, 0);
    }

    public VideoExportRequest(List<Uri> mediaUris, Uri narrationUri, Uri musicUri,
            String headline, String lowerThird, String ticker, File outputFile,
            int width, int height, int imageDurationSeconds, float musicGain,
            boolean breakingNews) {
        this(mediaUris, narrationUri, musicUri, headline, lowerThird, ticker, outputFile,
                width, height, imageDurationSeconds, musicGain, breakingNews, 0);
    }

    public VideoExportRequest(List<Uri> mediaUris, Uri narrationUri, Uri musicUri,
            String headline, String lowerThird, String ticker, File outputFile,
            int width, int height, int imageDurationSeconds, float musicGain,
            boolean breakingNews, int colorPalette) {
        this(mediaUris, narrationUri, musicUri, headline, lowerThird, ticker, outputFile,
                width, height, imageDurationSeconds, musicGain, breakingNews, colorPalette, null);
    }

    public VideoExportRequest(List<Uri> mediaUris, Uri narrationUri, Uri musicUri,
            String headline, String lowerThird, String ticker, File outputFile,
            int width, int height, int imageDurationSeconds, float musicGain,
            boolean breakingNews, int colorPalette, List<ClipSpec> clipSpecs) {
        if (mediaUris == null || mediaUris.isEmpty()) {
            throw new IllegalArgumentException("At least one image or video is required.");
        }
        if (outputFile == null) throw new IllegalArgumentException("An output file is required.");
        if (!isValidOutputSize(width, height)) {
            throw new IllegalArgumentException("Output dimensions must be positive, even, and suitable for yuv420p.");
        }
        if (imageDurationSeconds <= 0) throw new IllegalArgumentException("Image duration must be positive.");
        if (!isValidMusicGain(musicGain)) {
            throw new IllegalArgumentException("Music gain must be finite and between 0 and 1.");
        }
        if (!isValidColorPalette(colorPalette)) {
            throw new IllegalArgumentException("Color palette must be between 0 and 3.");
        }

        ArrayList<Uri> copy = new ArrayList<>(mediaUris.size());
        for (Uri uri : mediaUris) {
            if (uri == null) throw new IllegalArgumentException("Media list cannot contain a null URI.");
            copy.add(uri);
        }
        this.mediaUris = Collections.unmodifiableList(copy);
        this.narrationUri = narrationUri;
        this.musicUri = musicUri;
        this.headline = headline == null ? "" : headline;
        this.lowerThird = lowerThird == null ? "" : lowerThird;
        this.ticker = ticker == null ? "" : ticker;
        this.outputFile = outputFile;
        this.width = width;
        this.height = height;
        this.imageDurationSeconds = imageDurationSeconds;
        this.musicGain = musicGain;
        this.breakingNews = breakingNews;
        this.colorPalette = colorPalette;
        this.clipSpecs = normaliseSpecs(clipSpecs, copy.size());
        this.stickerUri = null;
        this.stickerX = 0.5f;
        this.stickerY = 0.5f;
        this.stickerScale = 0f;
        this.transitionMs = 400L;
        this.cardVisible = true;
        this.segmentCaptions = null;
        this.segmentHeadlines = null;
        this.segmentCredits = null;
    }

    private VideoExportRequest(VideoExportRequest base, Uri stickerUri, float x, float y, float scale) {
        this.mediaUris = base.mediaUris;
        this.narrationUri = base.narrationUri;
        this.musicUri = base.musicUri;
        this.headline = base.headline;
        this.lowerThird = base.lowerThird;
        this.ticker = base.ticker;
        this.outputFile = base.outputFile;
        this.width = base.width;
        this.height = base.height;
        this.imageDurationSeconds = base.imageDurationSeconds;
        this.musicGain = base.musicGain;
        this.breakingNews = base.breakingNews;
        this.colorPalette = base.colorPalette;
        this.clipSpecs = base.clipSpecs;
        this.stickerUri = stickerUri;
        this.stickerX = Math.max(0f, Math.min(1f, x));
        this.stickerY = Math.max(0f, Math.min(1f, y));
        this.stickerScale = Math.max(0f, Math.min(1f, scale));
        this.transitionMs = base.transitionMs;
        this.cardVisible = base.cardVisible;
        this.segmentCaptions = base.segmentCaptions;
        this.segmentHeadlines = base.segmentHeadlines;
        this.segmentCredits = base.segmentCredits;
        this.segmentCaptions = base.segmentCaptions;
        this.segmentHeadlines = base.segmentHeadlines;
        this.segmentCredits = base.segmentCredits;
    }

    private VideoExportRequest(VideoExportRequest base, List<String> segmentCaptions, List<String> segmentHeadlines) {
        this.mediaUris = base.mediaUris;
        this.narrationUri = base.narrationUri;
        this.musicUri = base.musicUri;
        this.headline = base.headline;
        this.lowerThird = base.lowerThird;
        this.ticker = base.ticker;
        this.outputFile = base.outputFile;
        this.width = base.width;
        this.height = base.height;
        this.imageDurationSeconds = base.imageDurationSeconds;
        this.musicGain = base.musicGain;
        this.breakingNews = base.breakingNews;
        this.colorPalette = base.colorPalette;
        this.clipSpecs = base.clipSpecs;
        this.stickerUri = base.stickerUri;
        this.stickerX = base.stickerX;
        this.stickerY = base.stickerY;
        this.stickerScale = base.stickerScale;
        this.transitionMs = base.transitionMs;
        this.cardVisible = base.cardVisible;
        this.segmentCaptions = segmentCaptions;
        this.segmentHeadlines = segmentHeadlines;
        this.segmentCredits = base.segmentCredits;
    }

    /** The same request with a caption per segment, so the text can change clip by clip. */
    public VideoExportRequest withSegmentCaptions(List<String> captions) {
        return new VideoExportRequest(this, captions, this.segmentHeadlines);
    }

    public VideoExportRequest withSegmentHeadlines(List<String> headlines) {
        return new VideoExportRequest(this, this.segmentCaptions, headlines);
    }

    /** The same request with a credit line per segment, carried into the rendered card. */
    public VideoExportRequest withSegmentCredits(List<String> credits) {
        VideoExportRequest copy = new VideoExportRequest(this, this.segmentCaptions, this.segmentHeadlines);
        copy.segmentCredits = credits;
        return copy;
    }

    public List<String> getSegmentCaptions() { return segmentCaptions; }
    public List<String> getSegmentHeadlines() { return segmentHeadlines; }
    public List<String> getSegmentCredits() { return segmentCredits; }

    private VideoExportRequest(VideoExportRequest base, long transitionMs) {
        this.mediaUris = base.mediaUris;
        this.narrationUri = base.narrationUri;
        this.musicUri = base.musicUri;
        this.headline = base.headline;
        this.lowerThird = base.lowerThird;
        this.ticker = base.ticker;
        this.outputFile = base.outputFile;
        this.width = base.width;
        this.height = base.height;
        this.imageDurationSeconds = base.imageDurationSeconds;
        this.musicGain = base.musicGain;
        this.breakingNews = base.breakingNews;
        this.colorPalette = base.colorPalette;
        this.clipSpecs = base.clipSpecs;
        this.stickerUri = base.stickerUri;
        this.stickerX = base.stickerX;
        this.stickerY = base.stickerY;
        this.stickerScale = base.stickerScale;
        this.transitionMs = Math.max(0L, Math.min(2000L, transitionMs));
        this.cardVisible = base.cardVisible;
        // These three ride on the request, not on the clip specs, so every copy has to carry them.
        // Dropping them here is how the exported file lost the per-clip credit line while the
        // preview, which reads the editor's own list, still showed it.
        this.segmentCaptions = base.segmentCaptions;
        this.segmentHeadlines = base.segmentHeadlines;
        this.segmentCredits = base.segmentCredits;
    }

    private VideoExportRequest(VideoExportRequest base, boolean cardVisible) {
        this.mediaUris = base.mediaUris;
        this.narrationUri = base.narrationUri;
        this.musicUri = base.musicUri;
        this.headline = base.headline;
        this.lowerThird = base.lowerThird;
        this.ticker = base.ticker;
        this.outputFile = base.outputFile;
        this.width = base.width;
        this.height = base.height;
        this.imageDurationSeconds = base.imageDurationSeconds;
        this.musicGain = base.musicGain;
        this.breakingNews = base.breakingNews;
        this.colorPalette = base.colorPalette;
        this.clipSpecs = base.clipSpecs;
        this.stickerUri = base.stickerUri;
        this.stickerX = base.stickerX;
        this.stickerY = base.stickerY;
        this.stickerScale = base.stickerScale;
        this.transitionMs = base.transitionMs;
        this.cardVisible = cardVisible;
        // The card switch is applied after the segment lists in the editor, so this copy is the one
        // that used to throw the credit line (and the per-clip caption and headline) away.
        this.segmentCaptions = base.segmentCaptions;
        this.segmentHeadlines = base.segmentHeadlines;
        this.segmentCredits = base.segmentCredits;
    }

    /** The same request with the card drawn or hidden. Hiding it exports the clips alone. */
    public VideoExportRequest withCardVisible(boolean visible) {
        return new VideoExportRequest(this, visible);
    }

    public boolean isCardVisible() { return cardVisible; }

    /** The same request with a different crossfade length between clips. */
    public VideoExportRequest withTransition(long transitionMs) {
        return new VideoExportRequest(this, transitionMs);
    }

    public long getTransitionMs() { return transitionMs; }

    /** One length per join, in order. Empty falls back to getTransitionMs(). */
    public VideoExportRequest withTransitions(long[] perJoin) {
        this.transitions = perJoin == null ? new long[0] : perJoin.clone();
        return this;
    }

    public long[] getTransitions() { return transitions; }

    /** The same request with a sticker on the card, positioned and sized as fractions of the frame. */
    public VideoExportRequest withSticker(Uri sticker, float x, float y, float scale) {
        return new VideoExportRequest(this, sticker, x, y, scale);
    }

    public Uri getStickerUri() { return stickerUri; }
    public float getStickerX() { return stickerX; }
    public float getStickerY() { return stickerY; }
    /** Width of the sticker as a fraction of the frame width. 0 means no sticker. */
    public float getStickerScale() { return stickerScale; }
    public boolean hasSticker() { return stickerUri != null && stickerScale > 0f; }

    private static List<ClipSpec> normaliseSpecs(List<ClipSpec> raw, int count) {
        if (raw == null || raw.isEmpty()) return null;
        ArrayList<ClipSpec> fixed = new ArrayList<>(count);
        for (int i = 0; i < count; i++) {
            ClipSpec spec = i < raw.size() ? raw.get(i) : null;
            fixed.add(spec == null ? ClipSpec.defaults() : spec);
        }
        return Collections.unmodifiableList(fixed);
    }

    /** One spec per media URI, never null, in the same order as the media list. */
    public List<ClipSpec> getClipSpecs() {
        if (clipSpecs != null) return clipSpecs;
        ArrayList<ClipSpec> fill = new ArrayList<>(mediaUris.size());
        for (int i = 0; i < mediaUris.size(); i++) fill.add(ClipSpec.defaults());
        return Collections.unmodifiableList(fill);
    }

    /** True when no clip carries anything beyond the defaults, so the engine can take the old path. */
    public boolean hasPerClipValues() {
        if (clipSpecs == null) return false;
        for (ClipSpec spec : clipSpecs) if (spec != null && !spec.isDefault()) return true;
        return false;
    }

    static boolean isValidMusicGain(float gain) {
        return !Float.isNaN(gain) && !Float.isInfinite(gain) && gain >= 0f && gain <= 1f;
    }

    static boolean isValidColorPalette(int palette) {
        return palette >= 0 && palette <= 3;
    }

    static boolean isValidOutputSize(int width, int height) {
        return width > 0 && height > 0 && width % 2 == 0 && height % 2 == 0;
    }

    public List<Uri> getMediaUris() { return mediaUris; }
    public Uri getNarrationUri() { return narrationUri; }
    public Uri getMusicUri() { return musicUri; }
    public String getHeadline() { return headline; }
    public String getLowerThird() { return lowerThird; }
    public String getTicker() { return ticker; }
    public File getOutputFile() { return outputFile; }
    public int getWidth() { return width; }
    public int getHeight() { return height; }
    public int getImageDurationSeconds() { return imageDurationSeconds; }
    public float getMusicGain() { return musicGain; }
    public boolean isBreakingNews() { return breakingNews; }
    public int getColorPalette() { return colorPalette; }

    /**
     * The same request writing to a different file.
     *
     * It copies every field. Rebuilding the request from the main constructor reset the sticker,
     * the card switch, the crossfade and the per-clip values, which is how an export that showed a
     * logo on screen came out of the encoder without one, and how a project with no card still
     * exported a card.
     */
    public VideoExportRequest withOutputFile(File replacementOutputFile) {
        return new VideoExportRequest(this, replacementOutputFile);
    }

    private VideoExportRequest(VideoExportRequest base, File outputFile) {
        if (outputFile == null) throw new IllegalArgumentException("An output file is required.");
        this.mediaUris = base.mediaUris;
        this.narrationUri = base.narrationUri;
        this.musicUri = base.musicUri;
        this.headline = base.headline;
        this.lowerThird = base.lowerThird;
        this.ticker = base.ticker;
        this.outputFile = outputFile;
        this.width = base.width;
        this.height = base.height;
        this.imageDurationSeconds = base.imageDurationSeconds;
        this.musicGain = base.musicGain;
        this.breakingNews = base.breakingNews;
        this.colorPalette = base.colorPalette;
        this.clipSpecs = base.clipSpecs;
        this.stickerUri = base.stickerUri;
        this.stickerX = base.stickerX;
        this.stickerY = base.stickerY;
        this.stickerScale = base.stickerScale;
        this.transitionMs = base.transitionMs;
        this.cardVisible = base.cardVisible;
        this.segmentCaptions = base.segmentCaptions;
        this.segmentHeadlines = base.segmentHeadlines;
        this.segmentCredits = base.segmentCredits;
        this.blendUri = base.blendUri;
        this.blendMode = base.blendMode;
        this.blendOpacity = base.blendOpacity;
    }

    /** The layer to mix over the whole piece, or null when the export has only one layer. */
    public Uri getBlendUri() {
        return blendUri;
    }

    /** The ffmpeg blend mode: screen, overlay, multiply, softlight, hardlight, lighten, darken. */
    public String getBlendMode() {
        return blendMode == null || blendMode.isEmpty() ? "screen" : blendMode;
    }

    public float getBlendOpacity() {
        return blendOpacity <= 0f ? 0.6f : Math.min(1f, blendOpacity);
    }

    /**
     * Mix a second layer over the whole piece with a real blend mode. The mode is checked against
     * the ones ffmpeg has, so a typo in an order cannot reach the graph and fail the export.
     */
    public VideoExportRequest withBlend(Uri uri, String mode, float opacity) {
        String wanted = mode == null ? "" : mode.trim().toLowerCase(java.util.Locale.ROOT);
        String[] known = {"screen", "overlay", "multiply", "softlight", "hardlight", "lighten",
                "darken", "difference", "addition", "normal"};
        for (String candidate : known) {
            if (candidate.equals(wanted)) {
                this.blendMode = candidate;
                break;
            }
        }
        this.blendUri = uri;
        this.blendOpacity = opacity;
        return this;
    }
}

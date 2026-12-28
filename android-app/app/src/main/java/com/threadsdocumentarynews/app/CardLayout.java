package com.threadsdocumentarynews.app;

/**
 * The card geometry, in pixels, for one canvas size.
 *
 * One fraction set cannot serve both aspects: in 16:9 the old window was a 908x198 slice
 * (4.6:1) and the headline box was taller than the text inside it, which is why the 16:9
 * export looked like a small white card floating in navy. Portrait and landscape therefore
 * have their own stack, and both the overlay renderer and the ffmpeg graph read the photo
 * window from here, so the punched hole and the clip placed into it can never drift apart.
 *
 * The text heights are measured by the caller and passed in, so the photo window can grow into
 * whatever the text does not need instead of reserving a worst case and leaving a white band.
 *
 * All sizes marked s are fractions of the short side; positions are fractions of the canvas.
 */
public final class CardLayout {

    public final boolean portrait;
    public final int width, height;
    public final float shortSide;

    public final float cardLeft, cardTop, cardRight, cardBottom, corner;
    public final float brandLeft, brandTop, brandRight, brandBottom;
    public final float photoLeft, photoTop, photoRight, photoBottom;
    public final float badgeLeft, badgeTop, badgeRight, badgeBottom;
    public final float textLeft, textRight, textTop, textBottom, captionBottom, textGap;
    public final boolean textAnchoredTop;
    public final float footerTop;

    public final float headlineSize, captionSize, tickerSize, brandSize, badgeSize;
    public final int headlineMaxLines, captionMaxLines;
    public final float tickerFade, tickerGap;

    private CardLayout(boolean portrait, int width, int height,
            float measuredHeadline, float measuredCaption) {
        this.portrait = portrait;
        this.width = width;
        this.height = height;
        float w = width, h = height;
        float s = Math.min(w, h);
        this.shortSide = s;

        if (portrait) {
            // The card owns the frame: 89% of each axis instead of 85% x 78.5%.
            cardLeft = 0.055f * w; cardRight = 0.945f * w;
            cardTop = 0.055f * h; cardBottom = 0.945f * h;
            corner = 0.045f * s;
            float pad = 0.042f * s;
            brandLeft = cardLeft + pad; brandRight = cardRight - pad;
            brandTop = cardTop + 0.030f * s; brandBottom = brandTop + 0.045f * s;

            headlineSize = 0.060f * s;      // was 0.052s
            captionSize = 0.032f * s;       // was 0.029s
            tickerSize = 0.028f * s;        // was 0.026s
            brandSize = 0.026f * s;
            badgeSize = 0.030f * s;
            headlineMaxLines = 3;
            captionMaxLines = 2;
            textGap = 0.018f * s;

            footerTop = cardBottom - 0.075f * s;
            textBottom = footerTop - 0.022f * s;
            textTop = 0f;
            captionBottom = 0f;
            textAnchoredTop = false;
            textLeft = brandLeft; textRight = brandRight;

            // The text is bottom-anchored just above the footer, and the photo takes every pixel
            // above it. Heights come from the measured text, so a two-line headline leaves no band.
            float headlineBlock = measuredHeadline > 0f ? measuredHeadline : headlineMaxLines * headlineSize * 1.30f;
            float captionBlock = measuredCaption > 0f ? measuredCaption + textGap : 0f;
            photoLeft = brandLeft; photoRight = brandRight;
            photoTop = brandBottom + 0.028f * s;
            // The badge hangs half its height below the window, so leave room for it plus a breath.
            photoBottom = Math.max(photoTop + 0.20f * h,
                    textBottom - headlineBlock - captionBlock - 0.040f * s);

            float badgeW = 0.34f * (cardRight - cardLeft);
            float badgeH = 0.052f * s;
            float cx = (photoLeft + photoRight) / 2f;
            badgeLeft = cx - badgeW / 2f; badgeRight = cx + badgeW / 2f;
            badgeTop = photoBottom - badgeH / 2f; badgeBottom = photoBottom + badgeH / 2f;
        } else {
            // 16:9: two columns, RTL, photo on the right, text top-aligned with it on the left.
            cardLeft = 0.045f * w; cardRight = 0.955f * w;
            cardTop = 0.050f * h; cardBottom = 0.950f * h;
            corner = 0.035f * s;
            float pad = 0.035f * s;
            brandLeft = cardLeft + pad; brandRight = cardRight - pad;
            brandTop = cardTop + pad; brandBottom = brandTop + 0.050f * s;

            // Sizes he set himself, on the exported 1920x1080 frame: a headline of 84px and a
            // line of 36px under it, 24px apart. At 1080 short side that is 0.078 / 0.034 / 0.022.
            headlineSize = 0.078f * s;
            captionSize = 0.034f * s;
            tickerSize = 0.026f * s;
            brandSize = 0.024f * s;
            badgeSize = 0.028f * s;
            headlineMaxLines = 3;
            captionMaxLines = 2;
            textGap = 0.022f * s;

            footerTop = cardBottom - 0.080f * s;

            // The picture takes 55% of the card and the full column height, with no white band
            // above or below it; the text column is the other 45%.
            float photoW = 0.55f * (cardRight - cardLeft);
            photoRight = cardRight - pad;
            photoLeft = photoRight - photoW;
            photoTop = brandBottom + 0.020f * s;
            photoBottom = footerTop - 0.020f * s;

            textLeft = cardLeft + pad;
            textRight = photoLeft - 0.025f * s;
            // The block is centred in the column instead of pinned to its top: a short headline
            // used to leave 60% of the card empty under it, which reads as a broken card.
            float blockH = (measuredHeadline > 0f ? measuredHeadline : headlineMaxLines * headlineSize * 1.30f)
                    + (measuredCaption > 0f ? measuredCaption + textGap : 0f);
            float columnH = Math.max(0f, photoBottom - photoTop);
            textTop = photoTop + Math.max(0f, (columnH - blockH) / 2f);
            captionBottom = textTop + blockH;
            textBottom = 0f;
            textAnchoredTop = true;

            float badgeW = 0.30f * photoW;
            float badgeH = 0.050f * s;
            badgeRight = photoRight - 0.025f * s;
            badgeLeft = badgeRight - badgeW;
            badgeBottom = photoBottom - 0.025f * s;
            badgeTop = badgeBottom - badgeH;
        }

        tickerFade = 0.06f;
        tickerGap = 0.035f * w;
    }


    /**
     * The same layout, built from a template in assets/catalog-style.json.
     *
     * Every rect is a fraction of the canvas and every size a fraction of the short side, so one
     * template describes the card at any size, and the preview and the export read the same numbers.
     */
    public static CardLayout of(int width, int height, CardTemplate template,
            float measuredHeadline, float measuredCaption) {
        return new CardLayout(width, height, template, measuredHeadline, measuredCaption);
    }

    private CardLayout(int width, int height, CardTemplate t, float measuredHeadline,
            float measuredCaption) {
        this.portrait = height >= width;
        this.width = width;
        this.height = height;
        float w = width, h = height;
        float s = Math.min(w, h);
        this.shortSide = s;

        cardLeft = t.card[0] * w; cardTop = t.card[1] * h;
        cardRight = t.card[2] * w; cardBottom = t.card[3] * h;
        corner = t.corner * s;

        brandLeft = t.brand[0] * w; brandTop = t.brand[1] * h;
        brandRight = t.brand[2] * w; brandBottom = t.brand[3] * h;

        photoLeft = t.photo[0] * w; photoTop = t.photo[1] * h;
        photoRight = t.photo[2] * w; photoBottom = t.photo[3] * h;

        badgeLeft = t.badge[0] * w; badgeTop = t.badge[1] * h;
        badgeRight = t.badge[2] * w; badgeBottom = t.badge[3] * h;

        textLeft = t.text[0] * w; textTop = t.text[1] * h;
        textRight = t.text[2] * w; textBottom = t.text[3] * h;

        headlineSize = t.headlineSize * s;
        captionSize = t.captionSize * s;
        tickerSize = t.tickerSize * s;
        brandSize = 0.026f * s;
        badgeSize = 0.030f * s;
        headlineMaxLines = t.headlineLines;
        captionMaxLines = Math.max(1, t.captionLines);
        textGap = 0.012f * s;
        textAnchoredTop = true;
        captionBottom = textBottom;
        footerTop = t.footer * h;
        tickerFade = 0.06f;
        tickerGap = 0.035f * w;
    }

    public static CardLayout of(int width, int height) {
        return of(width, height, 0f, 0f);
    }

    /** Pass the measured text heights in pixels; 0 falls back to the worst-case reservation. */
    public static CardLayout of(int width, int height, float headlineHeight, float captionHeight) {
        return new CardLayout(width < height, Math.max(1, width), Math.max(1, height),
                Math.max(0f, headlineHeight), Math.max(0f, captionHeight));
    }

    public float textWidth() { return Math.max(1f, textRight - textLeft); }

    /** Photo window in whole pixels, forced even so 4:2:0 encoding never has to round it. */
    public int photoWidth() { return Math.max(2, Math.round(photoRight - photoLeft) & ~1); }
    public int photoHeight() { return Math.max(2, Math.round(photoBottom - photoTop) & ~1); }
    public int photoX() { return Math.max(0, Math.round(photoLeft) & ~1); }
    public int photoY() { return Math.max(0, Math.round(photoTop) & ~1); }
}

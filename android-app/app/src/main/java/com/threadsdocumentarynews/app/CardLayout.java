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
 * All sizes marked s are fractions of the short side; positions are fractions of the canvas.
 */
public final class CardLayout {

    private static final float LINE_HEIGHT = 1.30f;

    public final boolean portrait;
    public final int width, height;
    public final float shortSide;

    public final float cardLeft, cardTop, cardRight, cardBottom, corner;
    public final float brandLeft, brandTop, brandRight, brandBottom;
    public final float photoLeft, photoTop, photoRight, photoBottom;
    public final float badgeLeft, badgeTop, badgeRight, badgeBottom;
    public final float textLeft, textRight, textBottom, textCenterY, textGap;
    public final boolean textCentered;
    public final float footerTop;

    public final float headlineSize, captionSize, tickerSize, brandSize, badgeSize;
    public final int headlineMaxLines, captionMaxLines;
    public final float tickerFade, tickerGap;

    private CardLayout(boolean portrait, int width, int height) {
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
            textLeft = brandLeft; textRight = brandRight;
            textCentered = false; textCenterY = 0f;

            // The photo takes every pixel the text does not need, so no dead white band is left
            // anywhere in the card. The text block is bottom-anchored just above the footer.
            float headlineBlock = headlineMaxLines * headlineSize * LINE_HEIGHT;
            float captionBlock = captionMaxLines * captionSize * LINE_HEIGHT;
            photoLeft = brandLeft; photoRight = brandRight;
            photoTop = brandBottom + 0.028f * s;
            photoBottom = Math.max(photoTop + 0.20f * h,
                    textBottom - headlineBlock - captionBlock - textGap - 0.020f * s);

            float badgeW = 0.34f * (cardRight - cardLeft);
            float badgeH = 0.052f * s;
            float cx = (photoLeft + photoRight) / 2f;
            badgeLeft = cx - badgeW / 2f; badgeRight = cx + badgeW / 2f;
            badgeTop = photoBottom - badgeH / 2f; badgeBottom = photoBottom + badgeH / 2f;
        } else {
            // 16:9: two columns, RTL, photo on the right, text vertically centred beside it.
            cardLeft = 0.045f * w; cardRight = 0.955f * w;
            cardTop = 0.050f * h; cardBottom = 0.950f * h;
            corner = 0.035f * s;
            float pad = 0.035f * s;
            brandLeft = cardLeft + pad; brandRight = cardRight - pad;
            brandTop = cardTop + pad; brandBottom = brandTop + 0.050f * s;

            headlineSize = 0.052f * s;
            captionSize = 0.030f * s;
            tickerSize = 0.026f * s;
            brandSize = 0.024f * s;
            badgeSize = 0.028f * s;
            headlineMaxLines = 4;
            captionMaxLines = 2;
            textGap = 0.016f * s;

            footerTop = cardBottom - 0.080f * s;

            float photoW = 0.44f * (cardRight - cardLeft);
            photoRight = cardRight - pad;
            photoLeft = photoRight - photoW;
            photoTop = brandBottom + 0.020f * s;
            photoBottom = footerTop - 0.020f * s;

            textLeft = cardLeft + pad;
            textRight = photoLeft - 0.030f * s;
            textCentered = true;
            textCenterY = (photoTop + photoBottom) / 2f;
            textBottom = 0f;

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

    public static CardLayout of(int width, int height) {
        return new CardLayout(width < height, Math.max(1, width), Math.max(1, height));
    }

    public float textWidth() { return Math.max(1f, textRight - textLeft); }

    /** Photo window in whole pixels, forced even so 4:2:0 encoding never has to round it. */
    public int photoWidth() { return Math.max(2, Math.round(photoRight - photoLeft) & ~1); }
    public int photoHeight() { return Math.max(2, Math.round(photoBottom - photoTop) & ~1); }
    public int photoX() { return Math.max(0, Math.round(photoLeft) & ~1); }
    public int photoY() { return Math.max(0, Math.round(photoTop) & ~1); }
}

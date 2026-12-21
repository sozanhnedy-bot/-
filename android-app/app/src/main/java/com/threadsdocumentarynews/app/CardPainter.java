package com.threadsdocumentarynews.app;

import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.PorterDuff;
import android.graphics.PorterDuffXfermode;
import android.graphics.RectF;
import android.graphics.Shader;
import android.graphics.Typeface;
import android.text.Layout;
import android.text.StaticLayout;
import android.text.TextDirectionHeuristics;
import android.text.TextPaint;
import android.text.TextUtils;

/**
 * Draws the news card into any canvas with the same geometry and fractions the export uses, so
 * the editor preview shows what the export will produce rather than an approximation. The photo
 * window is punched transparent, because the video plays underneath this view.
 */
public final class CardPainter {

    public static final int[] NAVY_WHITE_RED = {
            Color.rgb(17, 43, 78), Color.WHITE, Color.rgb(16, 37, 67),
            Color.rgb(220, 28, 40), Color.rgb(16, 37, 67), Color.rgb(239, 243, 248) };

    private CardPainter() { }

    private static StaticLayout layout(String value, float width, float size, int maxLines, int color) {
        TextPaint paint = new TextPaint(Paint.ANTI_ALIAS_FLAG);
        paint.setColor(color);
        paint.setTextSize(size);
        paint.setTypeface(Typeface.create("sans-serif", Typeface.BOLD));
        return StaticLayout.Builder.obtain(value, 0, value.length(), paint, Math.max(1, (int) width))
                .setAlignment(Layout.Alignment.ALIGN_CENTER)
                .setTextDirection(TextDirectionHeuristics.RTL)
                .setIncludePad(false)
                .setMaxLines(maxLines)
                .setEllipsize(TextUtils.TruncateAt.END)
                .build();
    }

    /** The measured card for this size and text, shared with anything that needs the window rect. */
    public static CardLayout cardFor(int width, int height, String headline, String caption) {
        CardLayout base = CardLayout.of(width, height);
        // No sample headline: an empty field stays empty and holds its line, it does not fill itself
        // in with someone else's words.
        String head = headline == null || headline.trim().isEmpty() ? " " : headline;
        String lower = caption == null ? "" : caption.trim();
        StaticLayout headLayout = layout(head, base.textWidth(), base.headlineSize, base.headlineMaxLines, 0);
        StaticLayout capLayout = lower.isEmpty() ? null
                : layout(lower, base.textWidth(), base.captionSize, base.captionMaxLines, 0);
        return CardLayout.of(width, height, headLayout.getHeight(),
                capLayout == null ? 0f : capLayout.getHeight());
    }

    public static void paint(Canvas canvas, int width, int height, String headline, String caption,
            String ticker, boolean breaking, int[] palette, long timeUs) {
        paint(canvas, width, height, headline, caption, ticker, breaking, palette, timeUs, true, "");
    }

    /** The same card with the picture's credit line, drawn on the picture itself. */
    public static void paint(Canvas canvas, int width, int height, String headline, String caption,
            String ticker, boolean breaking, int[] palette, long timeUs, boolean withBackground) {
        paint(canvas, width, height, headline, caption, ticker, breaking, palette, timeUs,
                withBackground, "");
    }

    /**
     * The window the card leaves clear for the picture, in the card's own coordinates. The editor
     * needs it to put the player inside the window instead of behind the whole card.
     */
    public static RectF photoWindow(int width, int height, String headline, String caption) {
        if (width <= 0 || height <= 0) return new RectF();
        String head = headline == null || headline.trim().isEmpty() ? " " : headline;
        String lower = caption == null ? "" : caption.trim();
        CardLayout base = CardLayout.of(width, height);
        StaticLayout headLayout = layout(head, base.textWidth(), base.headlineSize,
                base.headlineMaxLines, Color.BLACK);
        StaticLayout capLayout = lower.isEmpty() ? null
                : layout(lower, base.textWidth(), base.captionSize, base.captionMaxLines, Color.BLACK);
        CardLayout cardLayout = CardLayout.of(width, height, headLayout.getHeight(),
                capLayout == null ? 0f : capLayout.getHeight());
        return new RectF(cardLayout.photoLeft, cardLayout.photoTop,
                cardLayout.photoRight, cardLayout.photoBottom);
    }

    /**
     * withBackground=false leaves the frame clear so a video underneath shows through the window.
     *
     * credit is the picture's own credit line. It is drawn ON the picture, bottom corner, because a
     * credit that lives in a status line or a panel does not travel with the exported file - and a
     * stock photo that leaves this app with no credit on it goes out under his name.
     */
    public static void paint(Canvas canvas, int width, int height, String headline, String caption,
            String ticker, boolean breaking, int[] palette, long timeUs, boolean withBackground,
            String credit) {
        if (width <= 0 || height <= 0) return;
        int background = palette[0], card = palette[1], ink = palette[2];
        int accent = palette[3], footer = palette[4], soft = palette[5];
        float s = Math.min(width, height);
        boolean headEmpty = headline == null || headline.trim().isEmpty();
        String head = headEmpty ? " " : headline;
        String lower = caption == null ? "" : caption.trim();
        String band = ticker == null ? "" : ticker.trim();

        CardLayout base = CardLayout.of(width, height);
        StaticLayout headLayout = layout(head, base.textWidth(), base.headlineSize, base.headlineMaxLines, ink);
        StaticLayout capLayout = lower.isEmpty() ? null
                : layout(lower, base.textWidth(), base.captionSize, base.captionMaxLines, ink);
        CardLayout cardLayout = CardLayout.of(width, height, headLayout.getHeight(),
                capLayout == null ? 0f : capLayout.getHeight());

        Paint shape = new Paint(Paint.ANTI_ALIAS_FLAG);
        if (withBackground) canvas.drawColor(background);
        RectF cardRect = new RectF(cardLayout.cardLeft, cardLayout.cardTop, cardLayout.cardRight, cardLayout.cardBottom);
        shape.setColor(Color.argb(58, 0, 0, 0));
        canvas.drawRoundRect(new RectF(cardRect.left, cardRect.top + s * 0.018f, cardRect.right, cardRect.bottom + s * 0.018f), cardLayout.corner, cardLayout.corner, shape);
        shape.setColor(card);
        canvas.drawRoundRect(cardRect, cardLayout.corner, cardLayout.corner, shape);

        RectF brand = new RectF(cardLayout.brandLeft, cardLayout.brandTop, cardLayout.brandRight, cardLayout.brandBottom);
        shape.setColor(soft);
        canvas.drawRoundRect(brand, s * 0.018f, s * 0.018f, shape);
        drawText(canvas, "WORLD NEWS  •  أخبار العالم", brand.left, brand.centerY() - cardLayout.brandSize * 0.62f,
                brand.width(), cardLayout.brandSize, 1, ink);

        RectF window = new RectF(cardLayout.photoLeft, cardLayout.photoTop, cardLayout.photoRight, cardLayout.photoBottom);
        Paint clear = new Paint(Paint.ANTI_ALIAS_FLAG);
        clear.setXfermode(new PorterDuffXfermode(PorterDuff.Mode.CLEAR));
        canvas.drawRoundRect(window, s * 0.027f, s * 0.027f, clear);
        shape.setColor(accent);
        canvas.drawRoundRect(new RectF(window.left, window.top, window.right, window.top + s * 0.010f), s * 0.005f, s * 0.005f, shape);

        RectF badge = new RectF(cardLayout.badgeLeft, cardLayout.badgeTop, cardLayout.badgeRight, cardLayout.badgeBottom);
        shape.setColor(Color.argb(38, 0, 0, 0));
        canvas.drawRoundRect(new RectF(badge.left, badge.top + s * 0.006f, badge.right, badge.bottom + s * 0.006f), s * 0.028f, s * 0.028f, shape);
        shape.setColor(card);
        canvas.drawRoundRect(badge, s * 0.028f, s * 0.028f, shape);
        drawText(canvas, breaking ? "عاجل" : "الآن", badge.left, badge.centerY() - cardLayout.badgeSize * 0.62f,
                badge.width(), cardLayout.badgeSize, 1, ink);

        float blockHeight = headLayout.getHeight() + (capLayout == null ? 0f : capLayout.getHeight() + cardLayout.textGap);
        float headTop = cardLayout.textAnchoredTop ? cardLayout.textTop : cardLayout.textBottom - blockHeight;
        canvas.save();
        canvas.translate(cardLayout.textLeft, headTop);
        headLayout.draw(canvas);
        canvas.restore();
        if (capLayout != null) {
            float capTop = headTop + headLayout.getHeight() + cardLayout.textGap;
            if (cardLayout.textAnchoredTop) {
                capTop = Math.max(capTop, cardLayout.captionBottom - capLayout.getHeight());
            }
            canvas.save();
            canvas.translate(cardLayout.textLeft, capTop);
            capLayout.draw(canvas);
            canvas.restore();
        }

        Path cardClip = new Path();
        cardClip.addRoundRect(cardRect, cardLayout.corner, cardLayout.corner, Path.Direction.CW);
        canvas.save();
        canvas.clipPath(cardClip);
        shape.setColor(footer);
        canvas.drawRect(cardRect.left, cardLayout.footerTop, cardRect.right, cardRect.bottom, shape);
        shape.setColor(accent);
        canvas.drawRect(cardRect.left, cardLayout.footerTop, cardRect.right, cardLayout.footerTop + s * 0.007f, shape);

        Paint text = new Paint(Paint.ANTI_ALIAS_FLAG);
        text.setColor(card);
        text.setTextSize(cardLayout.tickerSize);
        text.setTypeface(Typeface.create("sans-serif", Typeface.BOLD));
        text.setTextAlign(Paint.Align.LEFT);
        // An empty ticker is an empty band: the strip is part of the card, the words in it are his.
        String moving = band.isEmpty() ? "" : band + "   •   WORLD NEWS   •   ";
        float textWidth = text.measureText(moving);
        float period = textWidth + cardLayout.tickerGap;
        float offset = VideoTransitionMath.tickerOffset(timeUs, period, s * 0.09f);
        float baseline = cardLayout.footerTop + (cardRect.bottom - cardLayout.footerTop) * 0.62f;
        RectF footerRect = new RectF(cardRect.left, cardLayout.footerTop, cardRect.right, cardRect.bottom);
        int layer = canvas.saveLayer(footerRect, null);
        if (!moving.isEmpty()) {
            for (float x = cardRect.right - offset; x > cardRect.left - period; x -= period) {
                canvas.drawText(moving, x, baseline, text);
            }
        }
        Paint fade = new Paint();
        fade.setShader(new LinearGradient(footerRect.left, 0f, footerRect.right, 0f,
                new int[]{0x00FFFFFF, 0xFFFFFFFF, 0xFFFFFFFF, 0x00FFFFFF},
                new float[]{0f, cardLayout.tickerFade, 1f - cardLayout.tickerFade, 1f}, Shader.TileMode.CLAMP));
        fade.setXfermode(new PorterDuffXfermode(PorterDuff.Mode.DST_IN));
        canvas.drawRect(footerRect, fade);
        canvas.restoreToCount(layer);
        // The credit goes in the card body just above the footer, NOT inside the picture window:
        // the window is punched transparent and the video is composited underneath it, so anything
        // drawn in the window is covered by the picture in the exported file. Not in the footer
        // either - the footer is the ticker's, and a pill there sat on top of the words.
        drawCredit(canvas, cardLayout, ink, credit, s);
        canvas.restore();
    }

    /**
     * The credit line: the picture's source, in the card's own ink, on the text column just above
     * the footer band. Muted rather than boxed, because a pill in the footer covered the ticker and
     * the card's white body has room for a line that belongs there.
     *
     * Sized as a fraction of the short side and then checked at his size: the export is 1920 wide
     * and he watches it in a 591-wide window, so 0.045 of the short side lands at about 15px there -
     * the same weight as the ticker, which is the smallest thing already legible in the file.
     */
    private static void drawCredit(Canvas canvas, CardLayout layout, int ink, String credit, float s) {
        if (credit == null || layout == null) return;
        String line = credit.trim();
        if (line.isEmpty() || layout.textWidth() <= 0) return;
        float size = s * 0.045f;
        TextPaint text = new TextPaint(Paint.ANTI_ALIAS_FLAG);
        text.setColor(ink);
        text.setAlpha(185);
        text.setTextSize(size);
        text.setTypeface(Typeface.create("sans-serif", Typeface.NORMAL));
        CharSequence shown = TextUtils.ellipsize(line, text, layout.textWidth(), TextUtils.TruncateAt.END);
        canvas.drawText(shown.toString(), layout.textLeft, layout.footerTop - size * 0.55f, text);
    }

    private static void drawText(Canvas canvas, String value, float x, float y, float maxWidth,
            float textSize, int maxLines, int color) {
        StaticLayout layout = layout(value, maxWidth, textSize, maxLines, color);
        canvas.save();
        canvas.translate(x, y);
        layout.draw(canvas);
        canvas.restore();
    }
}

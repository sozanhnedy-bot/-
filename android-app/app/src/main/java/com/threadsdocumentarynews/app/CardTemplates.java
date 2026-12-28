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
 * Draws one card template into any canvas.
 *
 * The geometry comes from the template and the colours from the catalog, so this file holds no
 * style values at all - it only knows how to lay a card out. The same painter draws the preview on
 * the phone and the card frames the exporter lays over the video, which is why the preview and the
 * file cannot drift apart.
 */
public final class CardTemplates {

    private CardTemplates() { }

    public static void paint(Canvas canvas, int width, int height, CardTemplate template,
            CardCatalog style, String headline, String caption, String ticker, boolean breaking,
            long timeUs, boolean withBackground, String credit) {
        if (canvas == null || width <= 0 || height <= 0 || template == null || style == null) return;
        float w = width, h = height, s = Math.min(w, h);
        float radius = template.corner * s;

        if (withBackground) canvas.drawColor(style.paper);

        RectF card = rect(template.card, w, h);
        Paint shape = new Paint(Paint.ANTI_ALIAS_FLAG);
        if (radius > 0f) {
            shape.setColor(Color.argb(70, 0, 0, 0));
            canvas.drawRoundRect(new RectF(card.left, card.top + s * 0.012f, card.right,
                    card.bottom + s * 0.012f), radius, radius, shape);
        }
        shape.setColor(blend(style.paper, Color.WHITE, 0.10f));
        if (radius > 0f) canvas.drawRoundRect(card, radius, radius, shape);
        else canvas.drawRect(card, shape);

        // The picture window: punched out so the video shows through it, and the picture itself in
        // the exporter. A template whose photo rect is the card is a full-bleed card.
        if (template.has(template.photo)) {
            RectF window = rect(template.photo, w, h);
            float windowRadius = Math.min(radius, s * 0.027f);
            Paint clear = new Paint(Paint.ANTI_ALIAS_FLAG);
            clear.setXfermode(new PorterDuffXfermode(PorterDuff.Mode.CLEAR));
            if (windowRadius > 0f) canvas.drawRoundRect(window, windowRadius, windowRadius, clear);
            else canvas.drawRect(window, clear);

            if (template.scrim) {
                Paint scrim = new Paint(Paint.ANTI_ALIAS_FLAG);
                scrim.setShader(new LinearGradient(0, window.top, 0, window.bottom,
                        new int[]{Color.TRANSPARENT, Color.argb(120, 0, 0, 0), Color.argb(232, 0, 0, 0)},
                        new float[]{0f, 0.55f, 1f}, Shader.TileMode.CLAMP));
                canvas.drawRect(window, scrim);
            }
        }

        // The brand bar, when the template has one.
        if (template.has(template.brand)) {
            RectF brand = rect(template.brand, w, h);
            shape.setColor(style.soft);
            canvas.drawRoundRect(brand, s * 0.018f, s * 0.018f, shape);
            text(canvas, "عين الخبر  •  AIN AL KHABAR", brand, s * 0.026f, style.paper, 1);
        }

        // The badge, when the template has one and the story is actually breaking. A red «عاجل» on
        // an Eid video is a claim nobody made, and «الآن» is still a badge he never asked for.
        if (breaking && template.has(template.badge)) {
            RectF badge = rect(template.badge, w, h);
            shape.setColor(style.accent);
            canvas.drawRoundRect(badge, badge.height() / 2f, badge.height() / 2f, shape);
            text(canvas, "عاجل", badge, s * 0.030f, Color.WHITE, 1);
        }

        // The words.
        if (template.has(template.text)) {
            RectF area = rect(template.text, w, h);
            Layout.Alignment align = "right".equals(template.align) ? Layout.Alignment.ALIGN_OPPOSITE
                    : "left".equals(template.align) ? Layout.Alignment.ALIGN_NORMAL
                    : Layout.Alignment.ALIGN_CENTER;
            float y = area.top;
            String head = headline == null || headline.trim().isEmpty() ? " " : headline.trim();
            StaticLayout headLayout = layout(head, area.width(), template.headlineSize * s,
                    template.headlineLines, style.text, align);
            canvas.save();
            canvas.translate(area.left, y);
            headLayout.draw(canvas);
            canvas.restore();
            y += headLayout.getHeight() + s * 0.012f;
            String lower = caption == null ? "" : caption.trim();
            if (!lower.isEmpty() && template.captionLines > 0) {
                StaticLayout capLayout = layout(lower, area.width(), template.captionSize * s,
                        template.captionLines, style.ink, align);
                canvas.save();
                canvas.translate(area.left, Math.min(y, area.bottom - capLayout.getHeight()));
                capLayout.draw(canvas);
                canvas.restore();
            }
        }

        // The footer and its ticker, when the template has them.
        if (template.ticker && template.footer > 0f) {
            float footerTop = template.footer * h;
            Path clip = new Path();
            if (radius > 0f) clip.addRoundRect(card, radius, radius, Path.Direction.CW);
            else clip.addRect(card, Path.Direction.CW);
            canvas.save();
            canvas.clipPath(clip);
            shape.setColor(blend(style.paper, Color.BLACK, 0.25f));
            canvas.drawRect(card.left, footerTop, card.right, card.bottom, shape);
            shape.setColor(style.accent);
            canvas.drawRect(card.left, footerTop, card.right, footerTop + s * 0.006f, shape);
            String band = ticker == null ? "" : ticker.trim();
            if (!band.isEmpty()) {
                Paint tick = new Paint(Paint.ANTI_ALIAS_FLAG);
                tick.setColor(style.soft);
                tick.setTextSize(template.tickerSize * s);
                tick.setTypeface(Typeface.create(style.font, Typeface.BOLD));
                String moving = band + "   •   " + band + "   •   ";
                float period = tick.measureText(moving) / 2f;
                if (period <= 0f) period = card.width();
                float offset = ((timeUs / 1000L) % (long) Math.max(1, (long) period)) * 0.06f;
                float baseline = footerTop + (card.bottom - footerTop) * 0.62f;
                for (float x = card.right - offset; x > card.left - period; x -= period) {
                    canvas.drawText(moving, x, baseline, tick);
                }
            }
            canvas.restore();
        }

        if (credit != null && !credit.trim().isEmpty()) {
            // Small, at the end of the card, in his own words: a Latin line across the top cut the
            // design and read as a watermark.
            Paint note = new Paint(Paint.ANTI_ALIAS_FLAG);
            note.setColor(style.soft);
            note.setTextSize(s * 0.016f);
            note.setTextAlign(Paint.Align.RIGHT);
            canvas.drawText(credit.trim(), card.right - s * 0.03f, card.bottom - s * 0.016f, note);
        }
    }

    private static RectF rect(float[] r, float w, float h) {
        return new RectF(r[0] * w, r[1] * h, r[2] * w, r[3] * h);
    }

    private static void text(Canvas canvas, String value, RectF box, float size, int color, int maxLines) {
        StaticLayout layout = layout(value, box.width(), size, maxLines, color, Layout.Alignment.ALIGN_CENTER);
        canvas.save();
        canvas.translate(box.left, box.centerY() - layout.getHeight() / 2f);
        layout.draw(canvas);
        canvas.restore();
    }

    private static StaticLayout layout(String value, float width, float size, int maxLines, int color,
            Layout.Alignment align) {
        TextPaint paint = new TextPaint(Paint.ANTI_ALIAS_FLAG);
        paint.setColor(color);
        paint.setTextSize(Math.max(1f, size));
        paint.setTypeface(Typeface.create("sans-serif", Typeface.BOLD));
        return StaticLayout.Builder.obtain(value, 0, value.length(), paint,
                        Math.max(1, (int) width))
                .setAlignment(align)
                .setTextDirection(TextDirectionHeuristics.RTL)
                .setIncludePad(false)
                .setMaxLines(Math.max(1, maxLines))
                .setEllipsize(TextUtils.TruncateAt.END)
                .build();
    }

    private static int blend(int base, int over, float amount) {
        int r = (int) (Color.red(base) * (1 - amount) + Color.red(over) * amount);
        int g = (int) (Color.green(base) * (1 - amount) + Color.green(over) * amount);
        int b = (int) (Color.blue(base) * (1 - amount) + Color.blue(over) * amount);
        return Color.rgb(r, g, b);
    }
}

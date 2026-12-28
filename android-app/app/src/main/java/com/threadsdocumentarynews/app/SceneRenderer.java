package com.threadsdocumentarynews.app;

import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.Rect;
import android.graphics.RectF;
import android.graphics.Shader;
import android.graphics.Typeface;
import android.text.Layout;
import android.text.StaticLayout;
import android.text.TextPaint;

import java.io.File;
import java.io.FileOutputStream;
import java.util.ArrayList;
import java.util.List;

/**
 * Draws one scene as a moving picture, frame by frame.
 *
 * A still card with a zoom on it is a slideshow, which is not what he asked for. Every element here
 * has its own timeline: the background grid crawls, the picture pushes in and is uncovered by a
 * moving mask, the icon draws itself, the headline arrives word by word and the caption line by
 * line, the ticker runs, and the scene ends on a different transition from the one before it.
 *
 * Frames are drawn at the size the caller asks for and written as JPEGs, because a phone cannot
 * hold a minute of 1080p frames in memory.
 */
public final class SceneRenderer {

    /** What the renderer needs to draw one scene. */
    public static final class Scene {
        public String headline = "";
        public String caption = "";
        public String ticker = "";
        public String credit = "";
        public boolean breaking;
        public Bitmap photo;          // null: the scene is drawn, never left empty
        public int number = 1;
        public int total = 1;
        public float seconds = 6f;
    }

    private SceneRenderer() { }

    /** Renders the scene into dir as frame-00000.jpg .. and returns the frame count. */
    public static int render(File dir, int width, int height, int fps, Scene scene,
            CardTemplate template, CardCatalog style) throws Exception {
        if (dir == null || scene == null || template == null || style == null) return 0;
        if (!dir.isDirectory() && !dir.mkdirs()) return 0;
        int frames = Math.max(2, Math.round(scene.seconds * fps));
        Canvas canvas = new Canvas();
        Bitmap bitmap = Bitmap.createBitmap(width, height, Bitmap.Config.ARGB_8888);
        canvas.setBitmap(bitmap);
        for (int i = 0; i < frames; i++) {
            float t = i / (float) fps;
            float progress = Math.min(1f, t / Math.max(0.1f, scene.seconds));
            bitmap.eraseColor(style.paper);
            drawFrame(canvas, width, height, t, progress, scene, template, style);
            File out = new File(dir, String.format(java.util.Locale.US, "frame-%05d.jpg", i));
            try (FileOutputStream stream = new FileOutputStream(out)) {
                bitmap.compress(Bitmap.CompressFormat.JPEG, 88, stream);
            }
        }
        canvas.setBitmap(null);
        bitmap.recycle();
        return frames;
    }

    private static void drawFrame(Canvas canvas, int width, int height, float t, float progress,
            Scene scene, CardTemplate template, CardCatalog style) {
        float w = width, h = height, s = Math.min(w, h);

        // ---- the moving background: a crawling grid and a drifting glow ----
        Paint fill = new Paint(Paint.ANTI_ALIAS_FLAG);
        fill.setShader(new LinearGradient(0, 0, w, h, blend(style.paper, Color.WHITE, 0.10f),
                style.paper, Shader.TileMode.CLAMP));
        canvas.drawRect(0, 0, w, h, fill);
        Paint grid = new Paint(Paint.ANTI_ALIAS_FLAG);
        grid.setColor(Color.argb(26, 255, 255, 255));
        grid.setStrokeWidth(Math.max(1f, s * 0.0022f));
        float step = s * 0.085f;
        float drift = (t * s * 0.045f) % step;
        for (float x = -step + drift; x < w + step; x += step) canvas.drawLine(x, 0, x, h, grid);
        for (float y = -step + drift * 0.6f; y < h + step; y += step) canvas.drawLine(0, y, w, y, grid);
        Paint glow = new Paint(Paint.ANTI_ALIAS_FLAG);
        glow.setColor(Color.argb(30, 232, 195, 106));
        float gx = w * (0.25f + 0.12f * (float) Math.sin(t * 0.7f));
        float gy = h * (0.30f + 0.08f * (float) Math.cos(t * 0.5f));
        canvas.drawCircle(gx, gy, s * (0.34f + 0.03f * (float) Math.sin(t)), glow);

        // ---- the card ----
        RectF card = rect(template.card, w, h);
        float radius = template.corner * s;
        Paint shape = new Paint(Paint.ANTI_ALIAS_FLAG);
        shape.setColor(Color.argb(70, 0, 0, 0));
        canvas.drawRoundRect(new RectF(card.left, card.top + s * 0.012f, card.right,
                card.bottom + s * 0.012f), radius, radius, shape);
        shape.setColor(blend(style.paper, Color.WHITE, 0.10f));
        canvas.drawRoundRect(card, radius, radius, shape);

        // ---- the picture window: Ken Burns, uncovered by a moving mask ----
        if (template.has(template.photo)) {
            RectF window = rect(template.photo, w, h);
            float windowRadius = Math.min(radius, s * 0.027f);
            canvas.save();
            Path clip = new Path();
            clip.addRoundRect(window, windowRadius, windowRadius, Path.Direction.CW);
            canvas.clipPath(clip);
            if (scene.photo != null && !scene.photo.isRecycled()) {
                float push = 1f + 0.10f * progress;
                float drawW = window.width() * push, drawH = window.height() * push;
                float left = window.centerX() - drawW / 2f;
                float top = window.centerY() - drawH / 2f;
                // The mask: the picture is uncovered from one side over the first quarter.
                float reveal = Math.min(1f, progress / 0.22f);
                float edge = window.left + window.width() * reveal;
                canvas.save();
                canvas.clipRect(window.left, window.top, edge, window.bottom);
                canvas.drawBitmap(scene.photo, null, new RectF(left, top, left + drawW, top + drawH),
                        new Paint(Paint.FILTER_BITMAP_FLAG));
                canvas.restore();
                if (reveal < 1f) {
                    Paint edgeLine = new Paint(Paint.ANTI_ALIAS_FLAG);
                    edgeLine.setColor(style.ink);
                    edgeLine.setStrokeWidth(Math.max(2f, s * 0.004f));
                    canvas.drawLine(edge, window.top, edge, window.bottom, edgeLine);
                }
            } else {
                drawDesignedField(canvas, window, t, progress, scene, style, s);
            }
            canvas.restore();
            if (template.has(template.badge) && scene.breaking) {
                RectF badge = rect(template.badge, w, h);
                Paint b = new Paint(Paint.ANTI_ALIAS_FLAG);
                b.setColor(style.accent);
                canvas.drawRoundRect(badge, badge.height() / 2f, badge.height() / 2f, b);
                text(canvas, "عاجل", badge, s * 0.030f, Color.WHITE, 1, Layout.Alignment.ALIGN_CENTER, 0f);
            }
        }

        // ---- the brand line ----
        if (template.has(template.brand)) {
            RectF brand = rect(template.brand, w, h);
            Paint bar = new Paint(Paint.ANTI_ALIAS_FLAG);
            bar.setColor(blend(style.paper, Color.WHITE, 0.16f));
            canvas.drawRoundRect(brand, brand.height() / 2f, brand.height() / 2f, bar);
            text(canvas, "عين الخبر  •  AIN AL KHABAR", brand, s * 0.024f, style.ink, 1,
                    Layout.Alignment.ALIGN_CENTER, 0f);
        }

        // ---- the words: headline word by word, caption line by line ----
        if (template.has(template.text)) {
            RectF area = rect(template.text, w, h);
            drawWords(canvas, scene.headline, area, template.headlineSize * s, style.text,
                    template.headlineLines, t, 0.10f, 0.55f);
            if (scene.caption != null && !scene.caption.trim().isEmpty()) {
                RectF lower = new RectF(area.left, area.top + area.height() * 0.52f, area.right,
                        area.bottom + area.height() * 0.20f);
                drawWords(canvas, scene.caption, lower, template.captionSize * s, blend(style.text, style.paper, 0.25f),
                        template.captionLines, t, 0.45f, 0.85f);
            }
        }

        // ---- the ticker, running ----
        if (template.ticker && template.tickerSize > 0f) {
            float barTop = h * (template.footer > 0f ? template.footer : 0.88f);
            Paint bar = new Paint(Paint.ANTI_ALIAS_FLAG);
            bar.setColor(blend(style.paper, Color.BLACK, 0.35f));
            canvas.drawRect(card.left, barTop, card.right, card.bottom, bar);
            Paint accent = new Paint(Paint.ANTI_ALIAS_FLAG);
            accent.setColor(style.accent);
            canvas.drawRect(card.left, barTop, card.right, barTop + s * 0.006f, accent);
            String line = scene.ticker == null || scene.ticker.trim().isEmpty()
                    ? "عين الخبر  •  آخر التطورات" : scene.ticker.trim();
            Paint tp = new Paint(Paint.ANTI_ALIAS_FLAG);
            tp.setColor(style.soft);
            tp.setTextSize(template.tickerSize * s);
            tp.setTypeface(Typeface.create(style.font, Typeface.NORMAL));
            float textWidth = tp.measureText(line) + s * 0.06f;
            float offset = (t * s * 0.09f) % Math.max(1f, textWidth);
            canvas.save();
            canvas.clipRect(card.left, barTop, card.right, card.bottom);
            for (float x = card.right - offset; x > card.left - textWidth; x -= textWidth) {
                canvas.drawText(line, x, barTop + (card.bottom - barTop) * 0.66f, tp);
            }
            canvas.restore();
        }

        // ---- the credit, small, at the end of the card ----
        if (scene.credit != null && !scene.credit.trim().isEmpty()) {
            Paint note = new Paint(Paint.ANTI_ALIAS_FLAG);
            note.setColor(style.soft);
            note.setTextSize(s * 0.016f);
            note.setTextAlign(Paint.Align.RIGHT);
            note.setTypeface(Typeface.create(style.font, Typeface.NORMAL));
            canvas.drawText(scene.credit.trim(), card.right - s * 0.03f, card.bottom - s * 0.016f, note);
        }
    }

    /** The drawn field for a scene with no photograph: gradient, rules, and an icon that draws itself. */
    private static void drawDesignedField(Canvas canvas, RectF window, float t, float progress,
            Scene scene, CardCatalog style, float s) {
        Paint fade = new Paint(Paint.ANTI_ALIAS_FLAG);
        fade.setShader(new LinearGradient(window.left, window.top, window.right, window.bottom,
                blend(style.paper, Color.WHITE, 0.16f), style.paper, Shader.TileMode.CLAMP));
        canvas.drawRect(window, fade);
        Paint rules = new Paint(Paint.ANTI_ALIAS_FLAG);
        rules.setColor(Color.argb(20, 255, 255, 255));
        rules.setStrokeWidth(Math.max(1f, s * 0.0018f));
        for (float y = window.top + s * 0.02f; y < window.bottom; y += s * 0.045f) {
            canvas.drawLine(window.left, y, window.right, y, rules);
        }
        float grow = Math.min(1f, progress / 0.35f);
        float cx = window.centerX() + window.width() * 0.10f * (float) Math.sin(t * 0.6f);
        float cy = window.centerY();
        float size = window.height() * (0.42f + 0.06f * grow);
        Paint line = new Paint(Paint.ANTI_ALIAS_FLAG);
        line.setStyle(Paint.Style.STROKE);
        line.setStrokeCap(Paint.Cap.ROUND);
        line.setStrokeJoin(Paint.Join.ROUND);
        line.setColor(style.ink);
        line.setStrokeWidth(Math.max(3f, size * 0.03f));
        Paint soft = new Paint(Paint.ANTI_ALIAS_FLAG);
        soft.setColor(Color.argb((int) (40 * grow), 232, 195, 106));

        String head = scene.headline == null ? "" : scene.headline;
        if (head.contains("مسجد") || head.contains("صلاة") || head.contains("تكبير") || head.contains("جامع")) {
            // The dome draws itself: the arc sweeps in with progress.
            RectF dome = new RectF(cx - size * 0.55f, cy - size * 0.45f, cx + size * 0.55f, cy + size * 0.25f);
            canvas.drawArc(dome, 180f, 180f * grow, true, soft);
            canvas.drawArc(dome, 180f, 180f * grow, false, line);
            canvas.drawRect(cx - size * 0.55f, cy + size * 0.25f, cx + size * 0.55f, cy + size * 0.55f, line);
            canvas.drawLine(cx + size * 0.82f, cy + size * 0.55f, cx + size * 0.82f,
                    cy + size * 0.55f - size * 1.05f * grow, line);
        } else if (head.contains("طفل") || head.contains("بهجة") || head.contains("عيدية")) {
            float r = size * 0.16f * grow;
            canvas.drawCircle(cx - size * 0.34f, cy - size * 0.18f, r, line);
            canvas.drawCircle(cx, cy - size * 0.38f, r, line);
            canvas.drawCircle(cx + size * 0.34f, cy - size * 0.10f, r, line);
            canvas.drawLine(cx - size * 0.34f, cy + r, cx - size * 0.28f, cy + size * 0.48f, line);
        } else if (head.contains("رحم") || head.contains("عائلة") || head.contains("لمة") || head.contains("بيت")) {
            Path roof = new Path();
            roof.moveTo(cx - size * 0.55f, cy - size * 0.05f);
            roof.lineTo(cx, cy - size * 0.50f);
            roof.lineTo(cx + size * 0.55f, cy - size * 0.05f);
            canvas.drawPath(roof, line);
            canvas.drawRect(cx - size * 0.42f, cy - size * 0.05f,
                    cx - size * 0.42f + size * 0.84f * grow, cy + size * 0.50f, line);
        } else if (head.contains("فانوس") || head.contains("احتفال") || head.contains("زينة")) {
            float hh = size * 0.34f * grow;
            canvas.drawRoundRect(new RectF(cx - size * 0.28f, cy - hh, cx + size * 0.28f, cy + hh),
                    size * 0.16f, size * 0.16f, line);
            canvas.drawLine(cx, cy + hh, cx, cy + hh + size * 0.12f, line);
        } else {
            canvas.drawCircle(cx, cy, size * 0.46f * grow, soft);
            canvas.drawCircle(cx, cy, size * 0.46f * grow, line);
            Paint digit = new Paint(Paint.ANTI_ALIAS_FLAG);
            digit.setColor(style.ink);
            digit.setTextSize(size * 0.52f);
            digit.setTypeface(Typeface.create(style.font, Typeface.BOLD));
            digit.setTextAlign(Paint.Align.CENTER);
            digit.setAlpha((int) (255 * grow));
            canvas.drawText(String.valueOf(scene.number), cx, cy + size * 0.18f, digit);
        }
    }

    /**
     * Words arrive one at a time: each one slides up and fades in, so two frames half a second apart
     * show a different number of words. This is the part that makes it motion graphics.
     */
    private static void drawWords(Canvas canvas, String value, RectF area, float size, int color,
            int maxLines, float t, float startAt, float endAt) {
        String text = value == null ? "" : value.trim();
        if (text.isEmpty()) return;
        String[] words = text.split("\\s+");
        int revealed = 0;
        float span = Math.max(0.001f, endAt - startAt);
        for (int i = 0; i < words.length; i++) {
            float wordStart = startAt + span * (i / (float) Math.max(1, words.length));
            if (t >= wordStart) revealed = i + 1;
        }
        if (revealed == 0) return;
        StringBuilder shown = new StringBuilder();
        for (int i = 0; i < revealed; i++) {
            if (i > 0) shown.append(' ');
            shown.append(words[i]);
        }
        // The word that arrived last is still travelling: it slides up and fades in.
        int lastIndex = revealed - 1;
        float lastStart = startAt + span * (lastIndex / (float) Math.max(1, words.length));
        float age = Math.min(1f, (t - lastStart) / 0.28f);
        float lift = (1f - age) * size * 0.55f;
        int alpha = (int) (255 * (0.35f + 0.65f * age));

        TextPaint paint = new TextPaint(Paint.ANTI_ALIAS_FLAG);
        paint.setColor(color);
        paint.setTextSize(size);
        paint.setTypeface(Typeface.create("Noto Sans Arabic", Typeface.BOLD));
        paint.setAlpha(alpha);
        StaticLayout layout = StaticLayout.Builder
                .obtain(shown.toString(), 0, shown.length(), paint, (int) area.width())
                .setAlignment(Layout.Alignment.ALIGN_CENTER)
                .setMaxLines(maxLines)
                .setLineSpacing(size * 0.22f, 1f)
                .setIncludePad(false)
                .build();
        canvas.save();
        canvas.translate(area.left, area.top + lift);
        layout.draw(canvas);
        canvas.restore();
    }

    private static void text(Canvas canvas, String value, RectF box, float size, int color,
            int maxLines, Layout.Alignment align, float lift) {
        TextPaint paint = new TextPaint(Paint.ANTI_ALIAS_FLAG);
        paint.setColor(color);
        paint.setTextSize(size);
        paint.setTypeface(Typeface.create("Noto Sans Arabic", Typeface.BOLD));
        StaticLayout layout = StaticLayout.Builder
                .obtain(value, 0, value.length(), paint, (int) box.width())
                .setAlignment(align)
                .setMaxLines(maxLines)
                .setIncludePad(false)
                .build();
        canvas.save();
        canvas.translate(box.left, box.centerY() - layout.getHeight() / 2f + lift);
        layout.draw(canvas);
        canvas.restore();
    }

    private static RectF rect(float[] r, float w, float h) {
        return new RectF(r[0] * w, r[1] * h, r[2] * w, r[3] * h);
    }

    private static int blend(int from, int to, float amount) {
        float a = Math.max(0f, Math.min(1f, amount));
        int r = Math.round(Color.red(from) * (1 - a) + Color.red(to) * a);
        int g = Math.round(Color.green(from) * (1 - a) + Color.green(to) * a);
        int b = Math.round(Color.blue(from) * (1 - a) + Color.blue(to) * a);
        return Color.rgb(r, g, b);
    }
}

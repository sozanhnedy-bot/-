package com.threadsdocumentarynews.app;

import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RectF;
import android.graphics.Shader;
import android.graphics.Typeface;
import android.text.Layout;
import android.text.StaticLayout;
import android.text.TextPaint;

import java.io.File;
import java.io.FileOutputStream;
import java.util.Locale;

/**
 * Draws one scene as a moving picture, frame by frame.
 *
 * The card with a picture on top and a title underneath is what he rejected: it is a poster with a
 * zoom on it. Here the picture is the scene. It fills the frame or grows into it, the words are
 * written on the picture over a scrim instead of under it, a cut-out detail drifts across the
 * picture on its own, the frame changes size while the scene runs, and the three layouts take turns
 * so two scenes in a row never look the same.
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
        /** 0 full bleed, 1 the frame grows into the picture, 2 split with a drifting detail. */
        public int layout = 0;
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
            File out = new File(dir, String.format(Locale.US, "frame-%05d.jpg", i));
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
        drawBackground(canvas, w, h, s, t, style);
        switch (Math.floorMod(scene.layout, 3)) {
            case 1: drawGrowingFrame(canvas, w, h, s, t, progress, scene, style); break;
            case 2: drawSplit(canvas, w, h, s, t, progress, scene, style); break;
            default: drawFullBleed(canvas, w, h, s, t, progress, scene, style); break;
        }
        drawBrand(canvas, w, h, s, scene, style);
        if (template.ticker && template.tickerSize > 0f) drawTicker(canvas, w, h, s, t, scene, style);
        drawCredit(canvas, w, h, s, scene, style, template.ticker && template.tickerSize > 0f);
    }

    // ---------------------------------------------------------------- backgrounds

    private static void drawBackground(Canvas canvas, float w, float h, float s, float t,
            CardCatalog style) {
        Paint fill = new Paint(Paint.ANTI_ALIAS_FLAG);
        fill.setShader(new LinearGradient(0, 0, w, h, blend(style.paper, Color.WHITE, 0.08f),
                style.paper, Shader.TileMode.CLAMP));
        canvas.drawRect(0, 0, w, h, fill);
        Paint grid = new Paint(Paint.ANTI_ALIAS_FLAG);
        grid.setColor(Color.argb(24, 255, 255, 255));
        grid.setStrokeWidth(Math.max(1f, s * 0.0022f));
        float step = s * 0.085f;
        float drift = (t * s * 0.045f) % step;
        for (float x = -step + drift; x < w + step; x += step) canvas.drawLine(x, 0, x, h, grid);
        for (float y = -step + drift * 0.6f; y < h + step; y += step) canvas.drawLine(0, y, w, y, grid);
    }

    // ---------------------------------------------------------------- layout 0: the picture is the scene

    private static void drawFullBleed(Canvas canvas, float w, float h, float s, float t,
            float progress, Scene scene, CardCatalog style) {
        RectF frame = new RectF(0, 0, w, h);
        if (!drawPhoto(canvas, scene.photo, frame, 1.06f + 0.10f * progress,
                (progress - 0.5f) * w * 0.02f, 0f, 0f)) {
            drawDesignedField(canvas, frame, t, progress, scene, style, s);
        }
        // The words are written on the picture, so a scrim goes under them, not a card.
        Paint scrim = new Paint(Paint.ANTI_ALIAS_FLAG);
        scrim.setShader(new LinearGradient(0, h * 0.34f, 0, h,
                new int[]{Color.TRANSPARENT, Color.argb(150, 0, 0, 0), Color.argb(232, 0, 0, 0)},
                new float[]{0f, 0.45f, 1f}, Shader.TileMode.CLAMP));
        canvas.drawRect(0, h * 0.34f, w, h, scrim);
        float left = w * 0.07f, right = w * 0.93f;
        // A rule that draws itself across the frame above the headline.
        Paint rule = new Paint(Paint.ANTI_ALIAS_FLAG);
        rule.setColor(style.accent);
        rule.setStrokeWidth(Math.max(3f, s * 0.008f));
        float ruleEnd = right - (right - left) * (1f - Math.min(1f, progress / 0.35f));
        canvas.drawLine(right, h * 0.55f, ruleEnd, h * 0.55f, rule);
        RectF head = new RectF(left, h * 0.575f, right, h * 0.78f);
        drawWords(canvas, scene.headline, head, s * 0.082f, Color.WHITE, 2, t, 0.10f, 0.55f,
                Layout.Alignment.ALIGN_CENTER);
        if (!isBlank(scene.caption)) {
            RectF cap = new RectF(left, h * 0.79f, right, h * 0.87f);
            drawWords(canvas, scene.caption, cap, s * 0.036f, Color.argb(232, 255, 255, 255), 2,
                    t, 0.45f, 0.9f, Layout.Alignment.ALIGN_CENTER);
        }
    }

    // ---------------------------------------------------------------- layout 1: the frame grows into the picture

    private static void drawGrowingFrame(Canvas canvas, float w, float h, float s, float t,
            float progress, Scene scene, CardCatalog style) {
        float grow = Math.min(1f, progress / 0.62f);
        float eased = grow * grow * (3f - 2f * grow);
        float inset = (1f - eased) * w * 0.17f;
        RectF frame = new RectF(inset, inset * 0.9f, w - inset, h - inset * 0.9f);
        float radius = (1f - eased) * s * 0.035f;
        canvas.save();
        Path clip = new Path();
        clip.addRoundRect(frame, radius, radius, Path.Direction.CW);
        canvas.clipPath(clip);
        if (!drawPhoto(canvas, scene.photo, frame, 1.04f + 0.08f * progress, 0f, 0f, 0f)) {
            drawDesignedField(canvas, frame, t, progress, scene, style, s);
        }
        Paint scrim = new Paint(Paint.ANTI_ALIAS_FLAG);
        scrim.setShader(new LinearGradient(0, frame.bottom - frame.height() * 0.5f, 0,
                frame.bottom, new int[]{Color.TRANSPARENT, Color.argb(226, 0, 0, 0)},
                new float[]{0f, 1f}, Shader.TileMode.CLAMP));
        canvas.drawRect(frame.left, frame.bottom - frame.height() * 0.5f, frame.right, frame.bottom, scrim);
        canvas.restore();
        // The frame line stays a moment after the frame has opened, so the growth is visible.
        Paint edge = new Paint(Paint.ANTI_ALIAS_FLAG);
        edge.setStyle(Paint.Style.STROKE);
        edge.setColor(Color.argb((int) (170 * (1f - eased * 0.7f)), 255, 255, 255));
        edge.setStrokeWidth(Math.max(2f, s * 0.005f));
        canvas.drawRoundRect(frame, radius, radius, edge);
        float left = frame.left + w * 0.05f, right = frame.right - w * 0.05f;
        RectF head = new RectF(left, frame.bottom - frame.height() * 0.34f, right,
                frame.bottom - frame.height() * 0.10f);
        drawWords(canvas, scene.headline, head, s * 0.074f, Color.WHITE, 2, t, 0.28f, 0.72f,
                Layout.Alignment.ALIGN_CENTER);
        if (!isBlank(scene.caption)) {
            RectF cap = new RectF(left, frame.bottom - frame.height() * 0.10f, right,
                    frame.bottom - frame.height() * 0.02f);
            drawWords(canvas, scene.caption, cap, s * 0.034f, Color.argb(226, 255, 255, 255), 1,
                    t, 0.6f, 0.95f, Layout.Alignment.ALIGN_CENTER);
        }
    }

    // ---------------------------------------------------------------- layout 2: split, with a drifting detail

    private static void drawSplit(Canvas canvas, float w, float h, float s, float t,
            float progress, Scene scene, CardCatalog style) {
        // Arabic reads right to left, so the picture takes the right and the words the left.
        RectF frame = new RectF(w * 0.42f, 0, w, h);
        canvas.save();
        canvas.clipRect(frame);
        if (!drawPhoto(canvas, scene.photo, frame, 1.05f + 0.07f * progress, 0f, 0f, 0f)) {
            drawDesignedField(canvas, frame, t, progress, scene, style, s);
        }
        // A cut-out of the same picture, drifting across it: the shape inside the picture moves on
        // its own instead of the whole picture sliding.
        if (scene.photo != null && !scene.photo.isRecycled()) {
            float radius = frame.width() * (0.20f + 0.02f * (float) Math.sin(t * 1.4f));
            float cx = frame.centerX() + (float) Math.sin(t * 0.9f) * frame.width() * 0.22f;
            float cy = frame.centerY() + (float) Math.cos(t * 0.7f) * frame.height() * 0.26f;
            Paint ring = new Paint(Paint.ANTI_ALIAS_FLAG);
            ring.setStyle(Paint.Style.STROKE);
            ring.setColor(style.accent);
            ring.setStrokeWidth(Math.max(3f, s * 0.007f));
            canvas.save();
            Path circle = new Path();
            circle.addCircle(cx, cy, radius, Path.Direction.CW);
            canvas.clipPath(circle);
            int bw = scene.photo.getWidth(), bh = scene.photo.getHeight();
            RectF src = new RectF(bw * 0.18f, bh * 0.12f, bw * 0.82f, bh * 0.88f);
            canvas.drawBitmap(scene.photo, src, new RectF(cx - radius, cy - radius, cx + radius,
                    cy + radius), new Paint(Paint.FILTER_BITMAP_FLAG));
            canvas.restore();
            canvas.drawCircle(cx, cy, radius, ring);
        }
        // A wipe from the picture into the words.
        Paint fade = new Paint(Paint.ANTI_ALIAS_FLAG);
        fade.setShader(new LinearGradient(frame.left, 0, frame.left + w * 0.10f, 0,
                Color.argb(180, 0, 0, 0), Color.TRANSPARENT, Shader.TileMode.CLAMP));
        canvas.drawRect(frame.left, 0, frame.left + w * 0.10f, h, fade);
        canvas.restore();
        Paint bar = new Paint(Paint.ANTI_ALIAS_FLAG);
        bar.setColor(style.accent);
        float barTop = h * 0.5f - h * 0.22f * Math.min(1f, progress / 0.4f);
        float barBottom = h * 0.5f + h * 0.22f * Math.min(1f, progress / 0.4f);
        canvas.drawRect(frame.left - s * 0.006f, barTop, frame.left, barBottom, bar);
        float left = w * 0.06f, right = frame.left - w * 0.045f;
        RectF head = new RectF(left, h * 0.20f, right, h * 0.62f);
        drawWords(canvas, scene.headline, head, s * 0.070f, style.text, 3, t, 0.08f, 0.55f,
                Layout.Alignment.ALIGN_CENTER);
        if (!isBlank(scene.caption)) {
            RectF cap = new RectF(left, h * 0.64f, right, h * 0.80f);
            drawWords(canvas, scene.caption, cap, s * 0.033f, style.soft, 3, t, 0.42f, 0.9f,
                    Layout.Alignment.ALIGN_CENTER);
        }
        Paint dot = new Paint(Paint.ANTI_ALIAS_FLAG);
        dot.setColor(style.accent);
        canvas.drawCircle(right - s * 0.012f, h * 0.86f, s * 0.008f, dot);
    }

    // ---------------------------------------------------------------- pieces

    /**
     * Draws the photo over the whole rect, centre-cropped so it can never leave a gap, pushed in and
     * shifted for the move. Returns false when there is no picture to draw.
     */
    private static boolean drawPhoto(Canvas canvas, Bitmap photo, RectF window, float push,
            float dx, float dy, float unused) {
        if (photo == null || photo.isRecycled()) return false;
        float cover = Math.max(window.width() / Math.max(1f, photo.getWidth()),
                window.height() / Math.max(1f, photo.getHeight())) * push;
        float drawW = photo.getWidth() * cover, drawH = photo.getHeight() * cover;
        float left = window.centerX() - drawW / 2f + dx;
        float top = window.centerY() - drawH / 2f + dy;
        canvas.drawBitmap(photo, null, new RectF(left, top, left + drawW, top + drawH),
                new Paint(Paint.FILTER_BITMAP_FLAG));
        return true;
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
        line.setColor(blend(style.text, Color.WHITE, 0.15f));
        line.setStrokeWidth(Math.max(3f, size * 0.03f));
        Paint soft = new Paint(Paint.ANTI_ALIAS_FLAG);
        soft.setColor(Color.argb((int) (40 * grow), 232, 195, 106));

        String head = scene.headline == null ? "" : scene.headline;
        if (head.contains("مسجد") || head.contains("صلاة") || head.contains("تكبير") || head.contains("جامع")) {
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

    private static void drawBrand(Canvas canvas, float w, float h, float s, Scene scene,
            CardCatalog style) {
        TextPaint paint = new TextPaint(Paint.ANTI_ALIAS_FLAG);
        paint.setColor(Color.argb(235, 255, 255, 255));
        paint.setTextSize(s * 0.028f);
        paint.setTypeface(Typeface.create("Noto Sans Arabic", Typeface.BOLD));
        paint.setTextAlign(Paint.Align.CENTER);
        paint.setShadowLayer(s * 0.006f, 0, s * 0.002f, Color.argb(160, 0, 0, 0));
        canvas.drawText("عين الخبر  •  AIN AL KHABAR", w / 2f, s * 0.055f, paint);
    }

    private static void drawTicker(Canvas canvas, float w, float h, float s, float t, Scene scene,
            CardCatalog style) {
        float barTop = h * 0.885f;
        Paint bar = new Paint(Paint.ANTI_ALIAS_FLAG);
        bar.setColor(Color.argb(200, 0, 0, 0));
        canvas.drawRect(0, barTop, w, h, bar);
        Paint accent = new Paint(Paint.ANTI_ALIAS_FLAG);
        accent.setColor(style.accent);
        canvas.drawRect(0, barTop, w, barTop + s * 0.006f, accent);
        String line = firstNonEmpty(scene.ticker, scene.caption, scene.headline, "عين الخبر");
        Paint tp = new Paint(Paint.ANTI_ALIAS_FLAG);
        tp.setColor(Color.argb(240, 255, 255, 255));
        tp.setTextSize(s * 0.032f);
        tp.setTypeface(Typeface.create(style.font, Typeface.NORMAL));
        float textWidth = tp.measureText(line) + s * 0.10f;
        float gap = Math.max(textWidth, w);
        float offset = (t * s * 0.09f) % gap;
        canvas.save();
        canvas.clipRect(0, barTop, w, h);
        for (float x = w - offset; x > -textWidth; x -= gap) {
            canvas.drawText(line, x, barTop + (h - barTop) * 0.66f, tp);
        }
        canvas.restore();
    }

    private static void drawCredit(Canvas canvas, float w, float h, float s, Scene scene,
            CardCatalog style, boolean ticker) {
        if (isBlank(scene.credit)) return;
        Paint note = new Paint(Paint.ANTI_ALIAS_FLAG);
        note.setColor(Color.argb(210, 255, 255, 255));
        note.setTextSize(s * 0.019f);
        note.setTextAlign(Paint.Align.LEFT);
        note.setTypeface(Typeface.create(style.font, Typeface.NORMAL));
        note.setShadowLayer(s * 0.005f, 0, s * 0.001f, Color.argb(180, 0, 0, 0));
        float y = ticker ? h * 0.885f - s * 0.014f : h - s * 0.020f;
        canvas.drawText(scene.credit.trim(), s * 0.030f, y, note);
    }

    /**
     * Words arrive one at a time: each one slides up and fades in, so two frames half a second apart
     * show a different number of words. This is the part that makes it motion graphics.
     */
    private static void drawWords(Canvas canvas, String value, RectF area, float size, int color,
            int maxLines, float t, float startAt, float endAt, Layout.Alignment align) {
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
        int lastIndex = revealed - 1;
        float lastStart = startAt + span * (lastIndex / (float) Math.max(1, words.length));
        float age = Math.min(1f, (t - lastStart) / 0.28f);
        float lift = (1f - age) * size * 0.55f;
        int alpha = (int) (255 * (0.30f + 0.70f * age));

        TextPaint paint = new TextPaint(Paint.ANTI_ALIAS_FLAG);
        paint.setColor(color);
        paint.setTextSize(size);
        paint.setTypeface(Typeface.create("Noto Sans Arabic", Typeface.BOLD));
        paint.setAlpha(alpha);
        paint.setShadowLayer(size * 0.09f, 0, size * 0.02f, Color.argb(170, 0, 0, 0));
        StaticLayout layout = StaticLayout.Builder
                .obtain(shown.toString(), 0, shown.length(), paint, (int) area.width())
                .setAlignment(align)
                .setMaxLines(maxLines)
                .setLineSpacing(size * 0.22f, 1f)
                .setIncludePad(false)
                .build();
        canvas.save();
        canvas.translate(area.left, area.top + lift);
        layout.draw(canvas);
        canvas.restore();
    }

    private static boolean isBlank(String value) {
        return value == null || value.trim().isEmpty();
    }

    private static String firstNonEmpty(String... values) {
        for (String value : values) {
            if (value != null && !value.trim().isEmpty()) return value.trim();
        }
        return "";
    }

    private static int blend(int from, int to, float amount) {
        float a = Math.max(0f, Math.min(1f, amount));
        int r = Math.round(Color.red(from) * (1 - a) + Color.red(to) * a);
        int g = Math.round(Color.green(from) * (1 - a) + Color.green(to) * a);
        int b = Math.round(Color.blue(from) * (1 - a) + Color.blue(to) * a);
        return Color.rgb(r, g, b);
    }
}

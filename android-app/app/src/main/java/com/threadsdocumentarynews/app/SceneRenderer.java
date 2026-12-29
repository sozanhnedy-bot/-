package com.threadsdocumentarynews.app;

import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.RadialGradient;
import android.graphics.RectF;
import android.graphics.Shader;
import android.graphics.Typeface;
import android.text.Layout;
import android.text.StaticLayout;
import android.text.TextPaint;

import java.io.File;
import java.io.FileOutputStream;
import java.util.Locale;
import java.util.Random;

/**
 * Draws one scene as a moving picture, frame by frame, from the catalog's own preset.
 *
 * Nothing here is a hand-written card. The palette, the five type sizes, the safe areas, the slide
 * distance, the stagger between elements, the rule that draws itself, the drifting background, the
 * grain and the vignette all come from assets/catalog-motion.json. Two compositions take turns: a
 * full-bleed picture with the words written on it, and a drawn scene for a shot with no picture.
 */
public final class SceneRenderer {

    /** What the renderer needs to draw one scene. */
    public static final class Scene {
        public String headline = "";
        public String caption = "";
        public String credit = "";
        public String badge = "";
        public String index = "";
        public Bitmap photo;
        public int number = 1;
        public int total = 1;
        public float seconds = 3f;
    }

    private SceneRenderer() { }

    /** Renders the scene into dir as frame-00000.jpg .. and returns the frame count. */
    public static int render(File dir, int width, int height, int fps, Scene scene,
            MotionPreset preset) throws Exception {
        if (dir == null || scene == null || preset == null) return 0;
        if (!dir.isDirectory() && !dir.mkdirs()) return 0;
        int frames = Math.max(2, Math.round(scene.seconds * fps));
        Canvas canvas = new Canvas();
        Bitmap bitmap = Bitmap.createBitmap(width, height, Bitmap.Config.ARGB_8888);
        canvas.setBitmap(bitmap);
        for (int i = 0; i < frames; i++) {
            float t = i / (float) fps;
            float progress = Math.min(1f, t / Math.max(0.1f, scene.seconds));
            drawFrame(canvas, width, height, t, progress, i, scene, preset);
            File out = new File(dir, String.format(Locale.US, "frame-%05d.jpg", i));
            try (FileOutputStream stream = new FileOutputStream(out)) {
                bitmap.compress(Bitmap.CompressFormat.JPEG, 90, stream);
            }
        }
        canvas.setBitmap(null);
        bitmap.recycle();
        return frames;
    }

    private static void drawFrame(Canvas canvas, int width, int height, float t, float progress,
            int frame, Scene scene, MotionPreset p) {
        float w = width, h = height;
        // Every preset length is drawn for a 1080-tall grid and scaled to this frame.
        float k = h / 1080f;
        drawBackground(canvas, w, h, t, k, p);

        if (scene.photo != null && !scene.photo.isRecycled()) {
            // Ken Burns over the whole scene: the picture never sits still.
            float push = p.backgroundScale + 0.05f * progress;
            drawCover(canvas, scene.photo, new RectF(0, 0, w, h), push,
                    (float) Math.sin(t * 0.35f) * p.backgroundDriftPx * k * 3f);
            Paint scrim = new Paint(Paint.ANTI_ALIAS_FLAG);
            scrim.setShader(new LinearGradient(0, h * 0.20f, 0, h,
                    new int[]{Color.TRANSPARENT, Color.argb(160, 0, 0, 0), Color.argb(236, 0, 0, 0)},
                    new float[]{0f, 0.55f, 1f}, Shader.TileMode.CLAMP));
            canvas.drawRect(0, h * 0.20f, w, h, scrim);
        }

        // The stack, bottom up: credit, body, title, rule, kicker. Each one enters on its own beat.
        float margin = p.margin * k;
        float left = margin, right = w - margin;
        float safeBottom = p.safeBottom * k;
        float beat = p.staggerMs / 1000f;
        float enter = p.enterMs / 1000f;
        float y = h - safeBottom;

        if (!blank(scene.credit)) {
            float appear = 3f * beat;
            y = drawBlock(canvas, scene.credit, left, right, y, p.creditSize * k, p.muted,
                    1, t, appear, enter, p.slidePx * k, Layout.Alignment.ALIGN_NORMAL, false);
            y -= p.blockGap * k * 1.4f;
        }
        if (!blank(scene.caption)) {
            float appear = 2f * beat;
            y = drawBlock(canvas, scene.caption, left, right, y, p.bodySize * k, p.ink,
                    3, t, appear, enter, p.slidePx * k, Layout.Alignment.ALIGN_NORMAL, false);
            y -= p.blockGap * k;
        }
        if (!blank(scene.headline)) {
            float appear = 1f * beat;
            y = drawBlock(canvas, scene.headline, left, right, y, p.titleSize * k, p.ink,
                    3, t, appear, enter, p.slidePx * k, Layout.Alignment.ALIGN_NORMAL, true);
            y -= p.blockGap * k;
        }
        // The rule draws itself after the title and before the kicker.
        float ruleAppear = p.ruleDelayMs / 1000f;
        float ruleProgress = clamp((t - ruleAppear) / Math.max(0.05f, p.ruleDrawMs / 1000f));
        if (ruleProgress > 0f) {
            Paint rule = new Paint(Paint.ANTI_ALIAS_FLAG);
            rule.setColor(p.accent);
            rule.setAlpha((int) (255 * (0.55f + 0.45f * ruleProgress)));
            rule.setStrokeWidth(Math.max(2f, 3f * k));
            float ruleRight = right;
            float ruleLeft = right - p.ruleWidth * k * ruleProgress;
            canvas.drawLine(ruleRight, y, ruleLeft, y, rule);
            y -= p.blockGap * k * 1.2f;
        }
        String kicker = firstNonEmpty(scene.badge, scene.index, "عين الخبر");
        float kickerAppear = 0f;
        float kickerAlpha = clamp((t - kickerAppear) / Math.max(0.05f, enter));
        if (kickerAlpha > 0f) {
            TextPaint kickerPaint = new TextPaint(Paint.ANTI_ALIAS_FLAG);
            kickerPaint.setColor(p.accent);
            kickerPaint.setTextSize(p.kickerSize * k);
            kickerPaint.setTypeface(Typeface.create("Noto Sans Arabic", Typeface.BOLD));
            kickerPaint.setLetterSpacing(0.06f);
            kickerPaint.setAlpha((int) (255 * kickerAlpha));
            float lift = (1f - easeOut(kickerAlpha)) * p.slidePx * k;
            canvas.drawText(kicker, right - kickerPaint.measureText(kicker),
                    y - p.kickerSize * k * 0.25f + lift, kickerPaint);
        }
        drawTexture(canvas, w, h, frame, k, p);
    }

    /** One element of the stack: it fades in and slides up, and its words arrive in order. */
    private static float drawBlock(Canvas canvas, String value, float left, float right, float bottom,
            float size, int color, int maxLines, float t, float appear, float enter, float slide,
            Layout.Alignment align, boolean wordByWord) {
        float alpha = clamp((t - appear) / Math.max(0.05f, enter));
        if (alpha <= 0f) return bottom;
        String text = wordByWord ? wordsUpTo(value, t, appear, enter) : value.trim();
        if (text.isEmpty()) return bottom;
        TextPaint paint = new TextPaint(Paint.ANTI_ALIAS_FLAG);
        paint.setColor(color);
        paint.setTextSize(size);
        paint.setTypeface(Typeface.create("Noto Sans Arabic", wordByWord ? Typeface.BOLD : Typeface.NORMAL));
        paint.setAlpha((int) (255 * alpha));
        paint.setShadowLayer(size * 0.06f, 0, size * 0.012f, Color.argb(150, 0, 0, 0));
        StaticLayout layout = StaticLayout.Builder
                .obtain(text, 0, text.length(), paint, (int) (right - left))
                .setAlignment(align)
                .setMaxLines(maxLines)
                .setLineSpacing(size * 0.28f, 1f)
                .setIncludePad(false)
                .build();
        float lift = (1f - easeOut(alpha)) * slide;
        canvas.save();
        canvas.translate(left, bottom - layout.getHeight() + lift);
        layout.draw(canvas);
        canvas.restore();
        return bottom - layout.getHeight();
    }

    /** The words of one line arrive one at a time, 90 ms apart, so two frames never read alike. */
    private static String wordsUpTo(String value, float t, float appear, float enter) {
        String text = value == null ? "" : value.trim();
        if (text.isEmpty()) return "";
        String[] words = text.split("\\s+");
        float per = 0.09f;
        int shown = 0;
        for (int i = 0; i < words.length; i++) {
            if (t >= appear + i * per) shown = i + 1;
        }
        if (shown == 0) return "";
        StringBuilder out = new StringBuilder();
        for (int i = 0; i < shown; i++) {
            if (i > 0) out.append(' ');
            out.append(words[i]);
        }
        return out.toString();
    }

    private static void drawBackground(Canvas canvas, float w, float h, float t, float k,
            MotionPreset p) {
        Paint fill = new Paint(Paint.ANTI_ALIAS_FLAG);
        fill.setShader(new LinearGradient(0, 0, w, h, p.backgroundFrom, p.backgroundTo,
                Shader.TileMode.CLAMP));
        canvas.drawRect(0, 0, w, h, fill);
        // A slow drifting sheen: the frame is never completely still behind the words.
        Paint sheen = new Paint(Paint.ANTI_ALIAS_FLAG);
        float cx = w * (0.5f + 0.18f * (float) Math.sin(t * 0.28f));
        float cy = h * (0.42f + 0.10f * (float) Math.cos(t * 0.22f));
        sheen.setShader(new RadialGradient(cx, cy, Math.max(w, h) * 0.55f,
                Color.argb(38, 255, 255, 255), Color.TRANSPARENT, Shader.TileMode.CLAMP));
        canvas.drawRect(0, 0, w, h, sheen);
    }

    /** Grain and vignette: the preset's film texture, not a flat background. */
    private static void drawTexture(Canvas canvas, float w, float h, int frame, float k,
            MotionPreset p) {
        if (p.vignette > 0f) {
            Paint vignette = new Paint(Paint.ANTI_ALIAS_FLAG);
            vignette.setShader(new RadialGradient(w / 2f, h / 2f, Math.max(w, h) * 0.62f,
                    new int[]{Color.TRANSPARENT, Color.argb((int) (255 * p.vignette), 0, 0, 0)},
                    new float[]{0.55f, 1f}, Shader.TileMode.CLAMP));
            canvas.drawRect(0, 0, w, h, vignette);
        }
        if (p.grain > 0f) {
            Random random = new Random(frame * 7919L);
            Paint dot = new Paint();
            dot.setColor(Color.WHITE);
            dot.setAlpha((int) (255 * p.grain * 1.6f));
            float[] points = new float[2 * 2600];
            for (int i = 0; i < 2600; i++) {
                points[i * 2] = random.nextFloat() * w;
                points[i * 2 + 1] = random.nextFloat() * h;
            }
            canvas.drawPoints(points, dot);
        }
    }

    private static void drawCover(Canvas canvas, Bitmap photo, RectF window, float push, float dx) {
        float cover = Math.max(window.width() / Math.max(1f, photo.getWidth()),
                window.height() / Math.max(1f, photo.getHeight())) * push;
        float drawW = photo.getWidth() * cover, drawH = photo.getHeight() * cover;
        float left = window.centerX() - drawW / 2f + dx;
        float top = window.centerY() - drawH / 2f;
        canvas.drawBitmap(photo, new android.graphics.Rect(0, 0, photo.getWidth(), photo.getHeight()),
                new RectF(left, top, left + drawW, top + drawH), new Paint(Paint.FILTER_BITMAP_FLAG));
    }

    private static float clamp(float value) {
        return Math.max(0f, Math.min(1f, value));
    }

    private static float easeOut(float value) {
        float v = clamp(value);
        return 1f - (1f - v) * (1f - v);
    }

    private static boolean blank(String value) {
        return value == null || value.trim().isEmpty();
    }

    private static String firstNonEmpty(String... values) {
        for (String value : values) {
            if (value != null && !value.trim().isEmpty()) return value.trim();
        }
        return "";
    }
}

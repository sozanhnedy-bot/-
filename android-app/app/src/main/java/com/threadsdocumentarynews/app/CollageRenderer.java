package com.threadsdocumentarynews.app;

import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RadialGradient;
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
import java.util.Locale;
import java.util.Random;

/**
 * The documentary collage scene: archival prints torn out by hand, taped to a black wall, with a
 * yellow marker strip for the title and a red annotation that draws itself.
 *
 * Every piece moves on its own: the print settles into its tilt, the strip lands after it, the year
 * scales in, the tape appears with the print, and the annotation is drawn stroke by stroke. The
 * whole frame drifts in slightly, so nothing is ever perfectly still.
 */
public final class CollageRenderer {

    public static final class Scene {
        public String title = "";
        public String year = "";
        public String line1 = "";
        public String line2 = "";
        public String credit = "";
        public Bitmap photo;
        public float seconds = 4f;
        public int seed = 1;
    }

    // The theme, in one place. Colours and sizes are the reference's own.
    private static final int WALL = Color.parseColor("#0A0A0A");
    private static final int YELLOW = Color.parseColor("#F7C500");
    private static final int INK = Color.parseColor("#26241F");
    private static final int PAPER = Color.parseColor("#F6F1E4");
    private static final int CUT_EDGE = Color.parseColor("#FCF8ED");
    private static final int RED = Color.parseColor("#E1251B");
    private static final int TAPE = Color.parseColor("#E8E2C4");

    private CollageRenderer() { }

    public static int render(File dir, int width, int height, int fps, Scene scene) throws Exception {
        if (dir == null || scene == null) return 0;
        if (!dir.isDirectory() && !dir.mkdirs()) return 0;
        int frames = Math.max(2, Math.round(scene.seconds * fps));
        Canvas canvas = new Canvas();
        Bitmap bitmap = Bitmap.createBitmap(width, height, Bitmap.Config.ARGB_8888);
        canvas.setBitmap(bitmap);
        for (int i = 0; i < frames; i++) {
            float t = i / (float) fps;
            bitmap.eraseColor(WALL);
            drawFrame(canvas, width, height, t, scene);
            File out = new File(dir, String.format(Locale.US, "frame-%05d.jpg", i));
            try (FileOutputStream stream = new FileOutputStream(out)) {
                bitmap.compress(Bitmap.CompressFormat.JPEG, 92, stream);
            }
        }
        canvas.setBitmap(null);
        bitmap.recycle();
        return frames;
    }

    /**
     * A still in the same documentary-collage look as the video: the picture torn out, taped to the
     * black wall, with the marker strip, grain and vignette. A picture order that comes back as a
     * bare photograph is not the app's own look; this is.
     */
    public static File renderStill(File photoFile, String title, String credit, int width, int height) {
        if (photoFile == null || !photoFile.isFile()) return null;
        Bitmap photo = null;
        Bitmap canvasBitmap = null;
        try {
            android.graphics.BitmapFactory.Options options = new android.graphics.BitmapFactory.Options();
            options.inSampleSize = 1;
            photo = android.graphics.BitmapFactory.decodeFile(photoFile.getAbsolutePath(), options);
            if (photo == null) return null;
            canvasBitmap = Bitmap.createBitmap(width, height, Bitmap.Config.ARGB_8888);
            Canvas canvas = new Canvas(canvasBitmap);
            canvasBitmap.eraseColor(WALL);
            float w = width, h = height;
            Random rng = new Random(photoFile.getName().hashCode());
            drawWall(canvas, w, h, rng);

            boolean hasTitle = title != null && !title.trim().isEmpty();
            float printTop = hasTitle ? h * 0.19f : h * 0.06f;
            RectF print = new RectF(w * 0.055f, printTop, w * 0.945f, h * 0.90f);
            drawTornCard(canvas, print, -1.6f, 0f, photo, rng, 0f, true, 0f);
            drawTape(canvas, print.left + w * 0.02f, print.top + h * 0.01f, w * 0.17f, h * 0.075f, -7f);
            drawTape(canvas, print.right - w * 0.19f, print.top + h * 0.01f, w * 0.17f, h * 0.075f, 6f);
            if (hasTitle) {
                RectF strip = new RectF(w * 0.06f, h * 0.045f, w * 0.94f, h * 0.045f + h * 0.115f);
                drawMarkerStrip(canvas, strip, -1.2f, 0f, title.trim(), w, rng);
            }
            drawTexture(canvas, w, h, photoFile.getName().hashCode(), 0.4f);
            if (credit != null && !credit.trim().isEmpty()) {
                TextPaint creditPaint = new TextPaint(Paint.ANTI_ALIAS_FLAG);
                creditPaint.setColor(Color.parseColor("#8E8E8E"));
                creditPaint.setTextSize(h * 0.022f);
                creditPaint.setTypeface(Typeface.create("Noto Sans Arabic", Typeface.NORMAL));
                creditPaint.setTextAlign(Paint.Align.CENTER);
                canvas.drawText(credit.trim(), w / 2f, h * 0.965f, creditPaint);
            }
            canvas.setBitmap(null);
            File out = new File(photoFile.getParentFile(), "collage-" + System.currentTimeMillis() + ".jpg");
            try (FileOutputStream stream = new FileOutputStream(out)) {
                canvasBitmap.compress(Bitmap.CompressFormat.JPEG, 94, stream);
            }
            return out.length() > 0 ? out : null;
        } catch (Throwable error) {
            android.util.Log.i("WorldNewsEditor", "collage still failed: " + error);
            return null;
        } finally {
            if (photo != null && !photo.isRecycled()) photo.recycle();
            if (canvasBitmap != null && !canvasBitmap.isRecycled()) canvasBitmap.recycle();
        }
    }

    /** One frame as a bitmap: the editor's card shows the scene without rendering a whole file. */
    public static void renderInto(Bitmap bitmap, float t, Scene scene) {
        if (bitmap == null || scene == null) return;
        Canvas canvas = new Canvas(bitmap);
        bitmap.eraseColor(WALL);
        drawFrame(canvas, bitmap.getWidth(), bitmap.getHeight(), t, scene);
        canvas.setBitmap(null);
    }

    private static void drawFrame(Canvas canvas, int width, int height, float t, Scene scene) {
        float w = width, h = height;
        Random rng = new Random(scene.seed * 7919L);
        drawWall(canvas, w, h, rng);

        // The whole wall drifts in: a slow push so the frame is never static.
        float zoom = 1.0f + 0.03f * Math.min(1f, t / Math.max(0.5f, scene.seconds));
        canvas.save();
        canvas.scale(zoom, zoom, w / 2f, h / 2f);

        // Paper flies in: 0.9 s, blur 34 px to 0, and it settles at a 2-5 degree tilt.
        float settle = Math.min(1f, t / 0.9f);
        float enter = powerOut(settle, 4f);
        float enterBlur = (1f - enter) * 34f;

        // The print: torn paper, tilted, with its shadow.
        RectF print = new RectF(w * 0.045f, h * 0.215f, w * 0.955f, h * 0.825f);
        float printTilt = 2.0f + 1.6f * (1f - enter) + 0.9f * (float) Math.sin(t * 2.1f) * 0.25f;
        float printLift = (1f - enter) * h * 0.05f;
        drawTornCard(canvas, print, printTilt, printLift, scene.photo, rng, t, true, enterBlur);
        // Tape at two corners, arriving with the print.
        if (enter > 0.4f) {
            drawTape(canvas, print.left + w * 0.02f, print.top + h * 0.005f, w * 0.20f, h * 0.030f, -7f);
            drawTape(canvas, print.right - w * 0.22f, print.top + h * 0.005f, w * 0.20f, h * 0.030f, 6f);
        }

        // The marker strip with the title, landing just after the print.
        float stripIn = powerOut(clamp((t - 0.20f) / 0.4f), 3f);
        if (stripIn > 0f) {
            RectF strip = new RectF(w * 0.035f, h * 0.100f, w * 0.965f, h * 0.100f + h * 0.096f);
            drawMarkerStrip(canvas, strip, -3.2f + 1.2f * (1f - stripIn), (1f - stripIn) * h * 0.03f,
                    scene.title, w, rng);
        }

        // The year, scaling in above everything.
        float yearIn = easeOut(clamp((t - 0.05f) / 0.45f));
        if (yearIn > 0f && scene.year != null && !scene.year.isEmpty()) {
            TextPaint yearPaint = new TextPaint(Paint.ANTI_ALIAS_FLAG);
            yearPaint.setColor(YELLOW);
            yearPaint.setTextSize(h * 0.105f * (0.9f + 0.1f * yearIn));
            yearPaint.setTypeface(Typeface.create(Typeface.SANS_SERIF, Typeface.BOLD));
            yearPaint.setTextAlign(Paint.Align.CENTER);
            yearPaint.setAlpha((int) (255 * yearIn));
            // Measured and clamped: a number running off the edge reads as a mistake.
            float yearWidth = yearPaint.measureText(scene.year);
            float yearX = Math.max(w * 0.08f + yearWidth / 2f,
                    Math.min(w * 0.92f - yearWidth / 2f, w * 0.60f));
            canvas.drawText(scene.year, yearX, h * 0.085f + (1f - yearIn) * h * 0.02f, yearPaint);
        }

        // The note card with two lines, over the print's lower corner.
        float cardIn = powerOut(clamp((t - 0.40f) / 0.5f), 3f);
        if (blank(scene.line1) && !blank(scene.credit)) scene.line1 = scene.credit;
        if (cardIn > 0f && (!blank(scene.line1) || !blank(scene.line2))) {
            // The card is measured from its own text: a fixed height cut the second line in half.
            float lineSize = h * 0.025f;
            TextPaint cardPaint = new TextPaint(Paint.ANTI_ALIAS_FLAG);
            cardPaint.setColor(INK);
            cardPaint.setTextSize(lineSize);
            cardPaint.setTypeface(Typeface.create("Noto Sans Arabic", Typeface.BOLD));
            float textWidth = w * 0.56f;
            java.util.List<StaticLayout> lines = new java.util.ArrayList<>();
            for (String line : new String[]{scene.line1, scene.line2}) {
                if (blank(line)) continue;
                lines.add(StaticLayout.Builder
                        .obtain(line, 0, line.length(), cardPaint, (int) textWidth)
                        .setAlignment(Layout.Alignment.ALIGN_CENTER)
                        .setMaxLines(2)
                        .setLineSpacing(lineSize * 0.30f, 1f)
                        .setIncludePad(false)
                        .build());
            }
            float textHeight = 0f;
            for (StaticLayout layout : lines) textHeight += layout.getHeight();
            float pad = lineSize * 1.05f;
            float cardH = textHeight + pad * 2f;
            float cardW = textWidth + pad * 2.4f;
            float cardTop = print.bottom - cardH * 0.34f;
            RectF card = new RectF(w * 0.94f - cardW, cardTop, w * 0.94f, cardTop + cardH);
            drawNoteCard(canvas, card, -1.4f, (1f - cardIn) * h * 0.04f, lines, cardPaint,
                    rng, cardIn);
        }

        // The red annotation draws itself stroke by stroke.
        float drawStart = 0.80f, drawEnd = 1.55f;
        float drawn = clamp((t - drawStart) / (drawEnd - drawStart));
        if (drawn > 0f) {
            float drift = (float) Math.sin(t * (2 * Math.PI / 1.5f)) * print.height() * 0.012f;
            drawAnnotation(canvas, print, printTilt, drift, drawn, scene.seed);
        }

        canvas.restore();

        drawWatermark(canvas, w, h);
        drawTexture(canvas, w, h, scene.seed, t);
    }

    // ---------------------------------------------------------------- the wall

    private static void drawWall(Canvas canvas, float w, float h, Random rng) {
        Paint fill = new Paint(Paint.ANTI_ALIAS_FLAG);
        fill.setShader(new LinearGradient(0, 0, 0, h, Color.parseColor("#0E0E0E"), WALL,
                Shader.TileMode.CLAMP));
        canvas.drawRect(0, 0, w, h, fill);
        Paint seam = new Paint(Paint.ANTI_ALIAS_FLAG);
        seam.setColor(Color.parseColor("#1A1A1A"));
        seam.setStrokeWidth(Math.max(1f, w * 0.0018f));
        for (float x = w * 0.2f; x < w; x += w * 0.2f) canvas.drawLine(x, 0, x, h, seam);
        for (float y = h * 0.11f; y < h; y += h * 0.11f) canvas.drawLine(0, y, w, y, seam);
    }

    // ---------------------------------------------------------------- pieces

    /** A newspaper clipping drawn on the phone when the picture never arrived: never an empty box. */
    /**
     * A scene with no picture at all. It used to be a ruled page with a black band across it, which
     * read as a broken frame; this is a pencil-hatched picture area on the same cream paper, so the
     * card still looks like a clipping and never like a hole.
     */
    private static void drawClipping(Canvas canvas, RectF box, float border, float tear, Random rng) {
        float left = box.left + border, top = box.top + border;
        float right = box.right - border, bottom = box.bottom - border;
        Paint paperFill = new Paint(Paint.ANTI_ALIAS_FLAG);
        paperFill.setColor(Color.parseColor("#EFE9D9"));
        canvas.drawRect(left, top, right, bottom, paperFill);
        // Faint ruled lines, the notebook paper the collage is built from.
        Paint rule = new Paint(Paint.ANTI_ALIAS_FLAG);
        rule.setColor(Color.parseColor("#D8D0BC"));
        rule.setStrokeWidth(Math.max(1f, box.width() * 0.0016f));
        for (float y = top + box.height() * 0.05f; y < bottom; y += box.height() * 0.05f) {
            canvas.drawLine(left, y, right, y, rule);
        }
        // A pencil-hatched picture area: clearly a picture that is not there yet, not a black hole.
        RectF frame = new RectF(left + box.width() * 0.07f, top + box.height() * 0.10f,
                right - box.width() * 0.07f, bottom - box.height() * 0.10f);
        Paint hatch = new Paint(Paint.ANTI_ALIAS_FLAG);
        hatch.setColor(Color.parseColor("#B7AD96"));
        hatch.setStrokeWidth(Math.max(1f, box.width() * 0.0022f));
        float step = Math.max(6f, box.height() * 0.022f);
        canvas.save();
        canvas.clipRect(frame);
        for (float x = frame.left - frame.height(); x < frame.right; x += step) {
            canvas.drawLine(x, frame.bottom, x + frame.height(), frame.top, hatch);
        }
        canvas.restore();
        Paint frameEdge = new Paint(Paint.ANTI_ALIAS_FLAG);
        frameEdge.setStyle(Paint.Style.STROKE);
        frameEdge.setColor(Color.parseColor("#9E947C"));
        frameEdge.setStrokeWidth(Math.max(1.5f, box.width() * 0.0026f));
        canvas.drawRect(frame, frameEdge);
    }

    /** A torn piece of paper: a ragged outline, a cream border, the picture inside, a shadow under. */
    private static void drawTornCard(Canvas canvas, RectF box, float tilt, float lift, Bitmap photo,
            Random rng, float t, boolean shadow, float blur) {
        canvas.save();
        canvas.rotate(tilt, box.centerX(), box.centerY());
        canvas.translate(0, lift + (float) Math.sin(t * (2 * Math.PI / 1.5f)) * box.height() * 0.012f);
        if (shadow) {
            Paint shadowPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
            shadowPaint.setColor(Color.argb(140, 0, 0, 0));
            shadowPaint.setMaskFilter(new android.graphics.BlurMaskFilter(box.width() * 0.02f,
                    android.graphics.BlurMaskFilter.Blur.NORMAL));
            Path shadowPath = tornPath(box.left + box.width() * 0.012f, box.top + box.height() * 0.03f,
                    box.right + box.width() * 0.012f, box.bottom + box.height() * 0.03f, rng, box.width() * 0.008f);
            canvas.drawPath(shadowPath, shadowPaint);
        }
        // The tear takes 1-4% of the shorter side, the way a hand tears paper.
        float tear = Math.min(box.width(), box.height()) * 0.022f;
        Path paper = tornPath(box.left, box.top, box.right, box.bottom, rng, tear);
        Paint paperPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        paperPaint.setColor(PAPER);
        if (blur > 0.5f) {
            paperPaint.setMaskFilter(new android.graphics.BlurMaskFilter(blur,
                    android.graphics.BlurMaskFilter.Blur.NORMAL));
        }
        canvas.drawPath(paper, paperPaint);
        paperPaint.setMaskFilter(null);
        // A 2 px cut edge, the shine of the knife.
        Paint cut = new Paint(Paint.ANTI_ALIAS_FLAG);
        cut.setStyle(Paint.Style.STROKE);
        cut.setColor(CUT_EDGE);
        cut.setStrokeWidth(Math.max(1.5f, box.width() * 0.0026f));
        canvas.drawPath(paper, cut);
        float border = box.width() * 0.022f;
        if (photo == null || photo.isRecycled()) {
            drawClipping(canvas, box, border, tear, rng);
        }
        if (photo != null && !photo.isRecycled()) {
            canvas.save();
            canvas.clipPath(tornPath(box.left + border, box.top + border, box.right - border,
                    box.bottom - border, rng, tear * 0.8f));
            drawCover(canvas, photo, new RectF(box.left + border, box.top + border,
                    box.right - border, box.bottom - border), 1.02f);
            canvas.restore();
        }
        canvas.restore();
    }

    private static void drawMarkerStrip(Canvas canvas, RectF box, float tilt, float lift,
            String title, float w, Random rng) {
        canvas.save();
        canvas.rotate(tilt, box.centerX(), box.centerY());
        canvas.translate(0, lift);
        Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
        paint.setColor(YELLOW);
        canvas.drawPath(tornPath(box.left, box.top, box.right, box.bottom, rng, box.height() * 0.06f), paint);
        if (!blank(title)) {
            // A long title used to run off both ends of the strip. The size comes down until the
            // words fit, and the strip clips whatever is left.
            TextPaint text = new TextPaint(Paint.ANTI_ALIAS_FLAG);
            text.setColor(INK);
            text.setTypeface(Typeface.create("Noto Sans Arabic", Typeface.BOLD));
            text.setTextAlign(Paint.Align.CENTER);
            float usable = box.width() * 0.92f;
            float size = box.height() * 0.58f;
            // A title, not a sentence: the strip carries the first few words, and the rest of the
            // order stays in the note card. Shrinking a whole sentence to fit made it unreadable.
            String shown = firstWords(title.trim(), 4);
            for (int pass = 0; pass < 14; pass++) {
                text.setTextSize(size);
                if (text.measureText(shown) <= usable || size < box.height() * 0.34f) break;
                size *= 0.92f;
            }
            canvas.save();
            canvas.clipRect(box.left + box.width() * 0.03f, box.top,
                    box.right - box.width() * 0.03f, box.bottom);
            canvas.drawText(shown, box.centerX(),
                    box.centerY() + size * 0.34f, text);
            canvas.restore();
        }
        canvas.restore();
    }

    private static void drawNoteCard(Canvas canvas, RectF box, float tilt, float lift,
            java.util.List<StaticLayout> lines, TextPaint text, Random rng, float alpha) {
        canvas.save();
        canvas.rotate(tilt, box.centerX(), box.centerY());
        canvas.translate(0, lift);
        Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
        paint.setColor(PAPER);
        paint.setAlpha((int) (255 * alpha));
        canvas.drawPath(tornPath(box.left, box.top, box.right, box.bottom, rng, box.width() * 0.012f), paint);
        text.setAlpha((int) (255 * alpha));
        float pad = box.width() * 0.06f;
        float y = box.top + (box.height() - totalHeight(lines)) / 2f;
        for (StaticLayout layout : lines) {
            canvas.save();
            canvas.translate(box.left + pad, y);
            layout.draw(canvas);
            canvas.restore();
            y += layout.getHeight();
        }
        canvas.restore();
    }

    private static float totalHeight(java.util.List<StaticLayout> lines) {
        float height = 0f;
        for (StaticLayout layout : lines) height += layout.getHeight();
        return height;
    }

    private static void drawTape(Canvas canvas, float x, float y, float tw, float th, float tilt) {
        canvas.save();
        canvas.rotate(tilt, x + tw / 2f, y + th / 2f);
        Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
        paint.setColor(TAPE);
        paint.setAlpha(215);
        canvas.drawRect(x, y, x + tw, y + th, paint);
        Paint edge = new Paint(Paint.ANTI_ALIAS_FLAG);
        edge.setColor(Color.argb(40, 0, 0, 0));
        edge.setStyle(Paint.Style.STROKE);
        edge.setStrokeWidth(1.5f);
        canvas.drawRect(x, y, x + tw, y + th, edge);
        canvas.restore();
    }

    /** A red circle drawn by hand, stroke by stroke: at half progress it is a half circle. */
    private static void drawAnnotation(Canvas canvas, RectF print, float tilt, float drift,
            float progress, int seed) {
        Random rng = new Random(seed * 104729L);
        // Drawn on the picture itself, in the paper's own tilted space: a mark floating on the
        // wall beside the print reads as a bug, and an untilted circle spilled off a tilted edge.
        float border = print.width() * 0.022f;
        float stroke = Math.max(3f, print.width() * 0.0055f);
        float margin = stroke * 2.2f;
        float left = print.left + border, top = print.top + border;
        float right = print.right - border, bottom = print.bottom - border;
        float halfW = (right - left) / 2f, halfH = (bottom - top) / 2f;
        float rx = Math.max(1f, Math.min((right - left) * 0.32f, halfW - margin));
        float ry = Math.max(1f, Math.min((bottom - top) * 0.15f, halfH - margin));
        float cx = (left + right) / 2f + (right - left) * 0.03f;
        float cy = (top + bottom) / 2f + (bottom - top) * 0.14f;
        cx = Math.max(left + rx + margin, Math.min(right - rx - margin, cx));
        cy = Math.max(top + ry + margin, Math.min(bottom - ry - margin, cy));
        int total = 96;
        int upto = Math.max(2, (int) (total * progress));
        Path path = new Path();
        for (int i = 0; i < upto; i++) {
            double a = Math.toRadians(-30 + i * (403.0 / total));
            float jitter = 1f + (rng.nextFloat() - 0.5f) * 0.05f;
            float px = cx + (float) Math.cos(a) * rx * jitter;
            float py = cy + (float) Math.sin(a) * ry * jitter;
            if (i == 0) path.moveTo(px, py); else path.lineTo(px, py);
        }
        Paint red = new Paint(Paint.ANTI_ALIAS_FLAG);
        red.setColor(RED);
        red.setStyle(Paint.Style.STROKE);
        red.setStrokeWidth(stroke);
        red.setStrokeCap(Paint.Cap.ROUND);
        red.setStrokeJoin(Paint.Join.ROUND);
        canvas.save();
        canvas.rotate(tilt, print.centerX(), print.centerY());
        canvas.translate(0, drift);
        canvas.drawPath(path, red);
        canvas.restore();
    }

    private static void drawWatermark(Canvas canvas, float w, float h) {
        TextPaint arabic = new TextPaint(Paint.ANTI_ALIAS_FLAG);
        arabic.setColor(Color.parseColor("#EDEDED"));
        arabic.setTextSize(h * 0.021f);
        arabic.setTypeface(Typeface.create("Noto Sans Arabic", Typeface.BOLD));
        arabic.setTextAlign(Paint.Align.CENTER);
        canvas.drawText("موشن جرافيك", w / 2f, h - h * 0.048f, arabic);
        TextPaint latin = new TextPaint(Paint.ANTI_ALIAS_FLAG);
        latin.setColor(Color.parseColor("#9A9A9A"));
        latin.setTextSize(h * 0.012f);
        latin.setTypeface(Typeface.create(Typeface.SANS_SERIF, Typeface.NORMAL));
        latin.setTextAlign(Paint.Align.CENTER);
        latin.setLetterSpacing(0.14f);
        canvas.drawText("MOTION GRAPHIC", w / 2f, h - h * 0.026f, latin);
    }

    /** Grain and vignette, drawn last so they sit over the whole collage. */
    private static void drawTexture(Canvas canvas, float w, float h, int seed, float t) {
        Paint vignette = new Paint(Paint.ANTI_ALIAS_FLAG);
        vignette.setShader(new RadialGradient(w / 2f, h / 2f, Math.max(w, h) * 0.66f,
                new int[]{Color.TRANSPARENT, Color.argb(112, 0, 0, 0)}, new float[]{0.5f, 1f},
                Shader.TileMode.CLAMP));
        canvas.drawRect(0, 0, w, h, vignette);
        Random random = new Random((long) (t * 1000) * 7919L + seed);
        Paint dot = new Paint();
        dot.setColor(Color.WHITE);
        dot.setAlpha(34);
        float[] points = new float[2 * 2200];
        for (int i = 0; i < 2200; i++) {
            points[i * 2] = random.nextFloat() * w;
            points[i * 2 + 1] = random.nextFloat() * h;
        }
        canvas.drawPoints(points, dot);
    }

    // ---------------------------------------------------------------- helpers

    /** A rectangle with all four edges ragged, the way torn paper is. */
    private static Path tornPath(float x0, float y0, float x1, float y1, Random rng, float amplitude) {
        Path path = new Path();
        List<Float> xs = new ArrayList<>();
        List<Float> ys = new ArrayList<>();
        addEdge(xs, ys, x0, y0, x1, y0, 0f, 1f, rng, amplitude);
        addEdge(xs, ys, x1, y0, x1, y1, -1f, 0f, rng, amplitude);
        addEdge(xs, ys, x1, y1, x0, y1, 0f, -1f, rng, amplitude);
        addEdge(xs, ys, x0, y1, x0, y0, 1f, 0f, rng, amplitude);
        for (int i = 0; i < xs.size(); i++) {
            if (i == 0) path.moveTo(xs.get(i), ys.get(i));
            else path.lineTo(xs.get(i), ys.get(i));
        }
        path.close();
        return path;
    }

    private static void addEdge(List<Float> xs, List<Float> ys, float ax, float ay, float bx, float by,
            float nx, float ny, Random rng, float amplitude) {
        float length = (float) Math.hypot(bx - ax, by - ay);
        int steps = Math.max(2, (int) (length / Math.max(6f, amplitude * 3.2f)));
        for (int i = 0; i < steps; i++) {
            float f = i / (float) steps;
            float jitter = (rng.nextFloat() - 0.5f) * 2f * amplitude;
            xs.add(ax + (bx - ax) * f + nx * jitter);
            ys.add(ay + (by - ay) * f + ny * jitter);
        }
    }

    private static void drawCover(Canvas canvas, Bitmap photo, RectF window, float push) {
        float cover = Math.max(window.width() / Math.max(1f, photo.getWidth()),
                window.height() / Math.max(1f, photo.getHeight())) * push;
        float drawW = photo.getWidth() * cover, drawH = photo.getHeight() * cover;
        float left = window.centerX() - drawW / 2f;
        float top = window.centerY() - drawH / 2f;
        // Archive prints are black and white with a little more bite than the original.
        Paint paint = new Paint(Paint.FILTER_BITMAP_FLAG);
        android.graphics.ColorMatrix matrix = new android.graphics.ColorMatrix();
        matrix.setSaturation(0f);
        float contrast = 1.06f, shift = 8f;
        matrix.postConcat(new android.graphics.ColorMatrix(new float[]{
                contrast, 0, 0, 0, shift,
                0, contrast, 0, 0, shift,
                0, 0, contrast, 0, shift,
                0, 0, 0, 1, 0}));
        paint.setColorFilter(new android.graphics.ColorMatrixColorFilter(matrix));
        canvas.drawBitmap(photo, new android.graphics.Rect(0, 0, photo.getWidth(), photo.getHeight()),
                new RectF(left, top, left + drawW, top + drawH), paint);
    }

    private static float clamp(float value) {
        return Math.max(0f, Math.min(1f, value));
    }

    private static float powerOut(float value, float power) {
        return (float) (1f - Math.pow(1f - clamp(value), power));
    }

    private static float easeOut(float value) {
        float v = clamp(value);
        return 1f - (1f - v) * (1f - v);
    }


    private static String firstWords(String value, int count) {
        String[] words = value.split("\\s+");
        StringBuilder out = new StringBuilder();
        for (int i = 0; i < words.length && i < count; i++) {
            if (i > 0) out.append(' ');
            out.append(words[i]);
        }
        return out.toString();
    }

    private static boolean blank(String value) {
        return value == null || value.trim().isEmpty();
    }
}

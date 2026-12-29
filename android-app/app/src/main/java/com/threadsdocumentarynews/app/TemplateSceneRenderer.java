package com.threadsdocumentarynews.app;

import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RectF;

import java.io.File;
import java.io.FileOutputStream;
import java.util.Locale;

/**
 * One scene drawn with a card template from assets/catalog-style.json.
 *
 * The chat used to draw every video scene as a collage, so the five templates in the catalog - the
 * video card, the breaking card and the three alternatives - were never seen in a video that came
 * out of the chat. This renders a scene with the template the order named, keeps the picture in the
 * template's own window, and still moves: the picture drifts in slowly and the card settles.
 */
public final class TemplateSceneRenderer {

    private TemplateSceneRenderer() {
    }

    /** Draws every frame of one scene into {@code dir} and returns how many it wrote. */
    public static int render(File dir, int width, int height, int fps, float seconds,
            CardCatalog catalog, CardTemplate template, Bitmap photo, String headline,
            String caption, String ticker, boolean breaking, String credit) throws Exception {
        if (dir == null || catalog == null || template == null) throw new IllegalArgumentException("no template");
        if (!dir.isDirectory() && !dir.mkdirs()) throw new IllegalStateException("no frame dir");
        float s = Math.min(width, height);

        // The card is the same on every frame, so it is painted once and laid over the moving
        // picture. No background fill: the picture shows through the template's window.
        Bitmap card = Bitmap.createBitmap(width, height, Bitmap.Config.ARGB_8888);
        Canvas cardCanvas = new Canvas(card);
        CardTemplates.paint(cardCanvas, width, height, template, catalog, headline, caption, ticker,
                breaking, 0L, false, credit);

        RectF window = new RectF(template.photo[0] * width, template.photo[1] * height,
                template.photo[2] * width, template.photo[3] * height);
        boolean hasWindow = template.has(template.photo);

        int frames = Math.max(1, Math.round(seconds * Math.max(1, fps)));
        Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
        for (int i = 0; i < frames; i++) {
            float t = frames <= 1 ? 0f : (float) i / (frames - 1);
            Bitmap frame = Bitmap.createBitmap(width, height, Bitmap.Config.ARGB_8888);
            Canvas canvas = new Canvas(frame);
            canvas.drawColor(catalog.paper);
            if (photo != null && hasWindow) {
                // The picture drifts in: 1.00 to 1.035 of its window, the same restraint as the
                // collage, so the scene is never perfectly still.
                float zoom = 1f + 0.035f * t;
                canvas.save();
                Path clip = new Path();
                float radius = Math.min(template.corner * s, s * 0.027f);
                if (radius > 0f) clip.addRoundRect(window, radius, radius, Path.Direction.CW);
                else clip.addRect(window, Path.Direction.CW);
                canvas.clipPath(clip);
                RectF target = new RectF(
                        window.centerX() - window.width() * zoom / 2f,
                        window.centerY() - window.height() * zoom / 2f,
                        window.centerX() + window.width() * zoom / 2f,
                        window.centerY() + window.height() * zoom / 2f);
                drawCentreCropped(canvas, photo, target, paint);
                canvas.restore();
            }
            canvas.drawBitmap(card, 0f, -s * 0.004f * t, null);
            File out = new File(dir, String.format(Locale.US, "frame-%05d.jpg", i));
            try (FileOutputStream stream = new FileOutputStream(out)) {
                frame.compress(Bitmap.CompressFormat.JPEG, 92, stream);
            }
            frame.recycle();
        }
        card.recycle();
        return frames;
    }

    /** Fills the target rect with the picture, cropped in the middle rather than stretched. */
    private static void drawCentreCropped(Canvas canvas, Bitmap photo, RectF target, Paint paint) {
        float scale = Math.max(target.width() / photo.getWidth(), target.height() / photo.getHeight());
        float drawnWidth = photo.getWidth() * scale, drawnHeight = photo.getHeight() * scale;
        float left = target.centerX() - drawnWidth / 2f, top = target.centerY() - drawnHeight / 2f;
        canvas.save();
        canvas.translate(left, top);
        canvas.scale(scale, scale);
        canvas.drawBitmap(photo, 0f, 0f, paint);
        canvas.restore();
    }
}

package com.threadsdocumentarynews.app;

import android.app.Activity;
import android.content.ContentValues;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.Rect;
import android.graphics.RectF;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Bundle;
import android.os.Environment;
import android.os.Handler;
import android.os.Looper;
import android.provider.MediaStore;
import android.util.Log;
import android.view.Gravity;
import android.view.HapticFeedbackConstants;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewGroup;
import android.widget.FrameLayout;
import android.widget.HorizontalScrollView;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/**
 * The scene editor: one strip of scene cards, the collage playing inside the card, and an export
 * that writes exactly what the strip shows. A card can be grabbed and moved, trimmed from either
 * end, or thrown away, and the file that comes out is the strip.
 *
 * Opened from the chat once a video order has its scenes and pictures (the project JSON path is in
 * the intent). With no project it opens a four scene demo, so the screen can be tried on its own.
 */
public final class SceneEditorActivity extends Activity {

    private static final int WALL = Color.parseColor("#0E0E0E");
    private static final int PAPER = Color.parseColor("#FCF8ED");
    private static final int INK = Color.parseColor("#14110E");
    private static final int GOLD = Color.parseColor("#F7C500");
    private static final int RED = Color.parseColor("#E1251B");
    private static final int MUTED = Color.parseColor("#9A9A9A");

    /** One scene on the strip: the words the card carries, its picture, and how long it runs. */
    static final class Scene {
        String title = "";
        String line = "";
        String credit = "";
        String image = "";
        float seconds = 4f;
        Bitmap photo;

        CollageRenderer.Scene toCollage() {
            CollageRenderer.Scene scene = new CollageRenderer.Scene();
            scene.title = title;
            scene.line1 = line;
            scene.line2 = "";
            scene.credit = credit;
            scene.year = yearIn(title + " " + line);
            scene.seed = Math.max(1, Math.abs((title + line).hashCode() % 97));
            scene.seconds = seconds;
            scene.photo = photo;
            return scene;
        }
    }

    private final List<Scene> scenes = new ArrayList<>();
    private final Handler handler = new Handler(Looper.getMainLooper());
    private ImageView previewCard;
    private Strip strip;
    private TextView statusLine;
    private TextView playButton;
    private TextView exportButton;
    private Bitmap previewBitmap;
    private float previewTime;
    private boolean playing;
    private boolean exporting;
    private int selected;
    private String projectPath;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        loadProject(getIntent() == null ? null : getIntent().getStringExtra("project"));
        if (scenes.isEmpty()) demoProject();
        setContentView(buildScreen());
        select(0);
        startPreview();
    }

    /** A second project arriving while the editor is open must load, not be ignored. */
    @Override
    protected void onNewIntent(android.content.Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        String path = intent == null ? null : intent.getStringExtra("project");
        if (path == null || path.isEmpty() || path.equals(projectPath)) return;
        android.util.Log.i("WorldNewsEditor", "scene editor: new project intent " + path);
        playing = false;
        handler.removeCallbacksAndMessages(null);
        for (Scene scene : scenes) {
            if (scene.photo != null && !scene.photo.isRecycled()) scene.photo.recycle();
            scene.photo = null;
        }
        scenes.clear();
        loadProject(path);
        if (scenes.isEmpty()) demoProject();
        setContentView(buildScreen());
        select(0);
        startPreview();
    }

    @Override
    protected void onPause() {
        super.onPause();
        playing = false;
    }

    @Override
    protected void onDestroy() {
        super.onDestroy();
        playing = false;
        handler.removeCallbacksAndMessages(null);
        for (Scene scene : scenes) {
            if (scene.photo != null && !scene.photo.isRecycled()) scene.photo.recycle();
            scene.photo = null;
        }
        if (previewBitmap != null && !previewBitmap.isRecycled()) previewBitmap.recycle();
        previewBitmap = null;
    }

    // ------------------------------------------------------------------ the project

    private void loadProject(String path) {
        projectPath = path;
        if (path == null || path.isEmpty()) return;
        File file = new File(path);
        if (!file.isFile()) return;
        try {
            String raw = readText(file);
            JSONObject root = new JSONObject(raw);
            JSONArray array = root.optJSONArray("scenes");
            if (array == null) return;
            for (int i = 0; i < array.length(); i++) {
                JSONObject item = array.optJSONObject(i);
                if (item == null) continue;
                Scene scene = new Scene();
                scene.title = item.optString("title", "");
                scene.line = item.optString("line", "");
                scene.credit = item.optString("credit", "");
                scene.image = item.optString("image", "");
                scene.seconds = (float) item.optDouble("seconds", 4d);
                if (scene.seconds < 1f) scene.seconds = 4f;
                scenes.add(scene);
            }
            android.util.Log.i("WorldNewsEditor", "scene editor: project scenes=" + scenes.size()
                    + " path=" + path);
        } catch (Throwable error) {
            android.util.Log.i("WorldNewsEditor", "scene editor: project unreadable: " + error);
            scenes.clear();
        }
    }

    private void demoProject() {
        String[][] demo = {
                {"أدوات حجرية", "أول أداة صنعها الإنسان من الحجر"},
                {"النار", "النار غيّرت الطعام والمسكن والحماية"},
                {"الكتابة", "الكتابة حفظت المعرفة عبر الأجيال"},
                {"الطباعة", "الطباعة نقلت الكتب من نسخة إلى الناس"},
        };
        for (String[] row : demo) {
            Scene scene = new Scene();
            scene.title = row[0];
            scene.line = row[1];
            scene.seconds = 4f;
            scenes.add(scene);
        }
    }

    private static String readText(File file) throws Exception {
        try (InputStream in = new FileInputStream(file)) {
            java.io.ByteArrayOutputStream out = new java.io.ByteArrayOutputStream();
            byte[] buffer = new byte[8192];
            int read;
            while ((read = in.read(buffer)) > 0) out.write(buffer, 0, read);
            return out.toString("UTF-8");
        }
    }

    // ------------------------------------------------------------------ the screen

    private View buildScreen() {
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(WALL);
        root.setPadding(dp(14), dp(12), dp(14), dp(12));

        // Top bar: back, title, export.
        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        bar.setGravity(Gravity.CENTER_VERTICAL);
        TextView back = chip("رجوع", Color.parseColor("#222222"), Color.WHITE);
        back.setOnClickListener(v -> finish());
        bar.addView(back, new LinearLayout.LayoutParams(-2, -2));
        TextView title = new TextView(this);
        title.setText("المحرر");
        title.setTextColor(Color.WHITE);
        title.setTextSize(18);
        title.setTypeface(Typeface.create("Noto Sans Arabic", Typeface.BOLD));
        title.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams titleParams = new LinearLayout.LayoutParams(0, -2, 1f);
        bar.addView(title, titleParams);
        exportButton = chip("تصدير", GOLD, INK);
        exportButton.setOnClickListener(v -> export());
        bar.addView(exportButton, new LinearLayout.LayoutParams(-2, -2));
        root.addView(bar, new LinearLayout.LayoutParams(-1, -2));

        // The card: the collage plays inside it, 9:16, like the file that comes out.
        FrameLayout cardArea = new FrameLayout(this);
        cardArea.setPadding(0, dp(10), 0, dp(10));
        FrameLayout card = new FrameLayout(this);
        GradientDrawable cardShape = new GradientDrawable();
        cardShape.setColor(WALL);
        cardShape.setCornerRadius(dp(22));
        cardShape.setStroke(dp(2), Color.parseColor("#2A2A2A"));
        card.setBackground(cardShape);
        card.setClipToOutline(true);
        previewCard = new ImageView(this);
        previewCard.setScaleType(ImageView.ScaleType.FIT_CENTER);
        card.addView(previewCard, new FrameLayout.LayoutParams(-1, -1));
        FrameLayout.LayoutParams cardParams = new FrameLayout.LayoutParams(-2, -2);
        cardParams.gravity = Gravity.CENTER;
        cardArea.addView(card, cardParams);
        // The card is the file's own shape: a taller box left black bands above and below the
        // collage, which read as a mistake rather than a preview.
        cardArea.addOnLayoutChangeListener((v, l, t, r, b, ol, ot, or, ob) -> {
            int availableWidth = Math.max(1, r - l);
            int availableHeight = Math.max(1, b - t);
            int width = Math.min(availableWidth, (int) (availableHeight * 9f / 16f));
            int height = (int) (width * 16f / 9f);
            if (card.getLayoutParams().width != width || card.getLayoutParams().height != height) {
                card.getLayoutParams().width = width;
                card.getLayoutParams().height = height;
                card.requestLayout();
            }
        });
        root.addView(cardArea, new LinearLayout.LayoutParams(-1, 0, 1f));

        // The single strip.
        HorizontalScrollView scroller = new HorizontalScrollView(this);
        scroller.setHorizontalScrollBarEnabled(false);
        scroller.setLayoutDirection(View.LAYOUT_DIRECTION_LTR);
        strip = new Strip();
        scroller.addView(strip, new FrameLayout.LayoutParams(-2, dp(96)));
        root.addView(scroller, new LinearLayout.LayoutParams(-1, dp(96)));

        // Under the strip: what the strip adds up to, and play.
        LinearLayout footer = new LinearLayout(this);
        footer.setOrientation(LinearLayout.HORIZONTAL);
        footer.setGravity(Gravity.CENTER_VERTICAL);
        footer.setPadding(0, dp(8), 0, 0);
        playButton = chip("إيقاف", Color.parseColor("#222222"), Color.WHITE);
        playButton.setOnClickListener(v -> togglePlay());
        footer.addView(playButton, new LinearLayout.LayoutParams(-2, -2));
        statusLine = new TextView(this);
        statusLine.setTextColor(MUTED);
        statusLine.setTextSize(13);
        statusLine.setGravity(Gravity.END | Gravity.CENTER_VERTICAL);
        footer.addView(statusLine, new LinearLayout.LayoutParams(0, -2, 1f));
        root.addView(footer, new LinearLayout.LayoutParams(-1, -2));
        root.post(() -> logGeometry(strip));
        return root;
    }

    /** Where everything landed on screen: the harness drives the strip from these numbers. */
    private void logGeometry(View stripView) {
        if (stripView == null || exportButton == null || scenes.isEmpty()) return;
        int[] exportLoc = new int[2];
        exportButton.getLocationOnScreen(exportLoc);
        int[] stripLoc = new int[2];
        stripView.getLocationOnScreen(stripLoc);
        int exportX = exportLoc[0] + exportButton.getWidth() / 2;
        int exportY = exportLoc[1] + exportButton.getHeight() / 2;
        android.util.Log.i("WorldNewsEditor", "editor geometry: export at " + exportX + "," + exportY
                + " strip x=" + stripLoc[0] + " y=" + stripLoc[1]
                + " size=" + stripView.getWidth() + "x" + stripView.getHeight());
        int scroll = 0;
        for (int i = 0; i < scenes.size(); i++) {
            int left = stripLoc[0] + (int) strip.cardLeft(i) - scroll;
            int width = (int) strip.cardWidth(scenes.get(i));
            android.util.Log.i("WorldNewsEditor", "editor card " + i
                    + ": cx=" + (left + width / 2)
                    + " left=" + left + " right=" + (left + width)
                    + " top=" + stripLoc[1] + " bottom=" + (stripLoc[1] + stripView.getHeight())
                    + " seconds=" + scenes.get(i).seconds + " title=" + scenes.get(i).title);
        }
    }

    private TextView chip(String text, int background, int textColor) {
        TextView view = new TextView(this);
        view.setText(text);
        view.setTextColor(textColor);
        view.setTextSize(14);
        view.setTypeface(Typeface.create("Noto Sans Arabic", Typeface.BOLD));
        view.setGravity(Gravity.CENTER);
        GradientDrawable shape = new GradientDrawable();
        shape.setColor(background);
        shape.setCornerRadius(dp(12));
        view.setBackground(shape);
        view.setPadding(dp(16), dp(9), dp(16), dp(9));
        return view;
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    // ------------------------------------------------------------------ preview

    private Scene selectedScene() {
        if (scenes.isEmpty()) return null;
        if (selected < 0) selected = 0;
        if (selected >= scenes.size()) selected = scenes.size() - 1;
        return scenes.get(selected);
    }

    private void select(int index) {
        if (scenes.isEmpty()) return;
        selected = Math.max(0, Math.min(scenes.size() - 1, index));
        previewTime = 0f;
        android.util.Log.i("WorldNewsEditor", "editor selected: " + selected
                + " title=" + scenes.get(selected).title);
        refreshStatus();
        scrollStripTo(selected);
        drawPreviewFrame();
    }

    /** The strip scrolls itself so the card being edited is never off the screen. */
    private void scrollStripTo(int index) {
        if (strip == null || strip.getParent() == null || index < 0 || index >= scenes.size()) return;
        final View scroller = (View) strip.getParent();
        strip.post(() -> {
            float left = strip.cardLeft(index);
            float width = strip.cardWidth(scenes.get(index));
            int viewWidth = scroller.getWidth();
            int scrollX = scroller.getScrollX();
            if (left < scrollX) scroller.scrollTo((int) left, 0);
            else if (left + width > scrollX + viewWidth) {
                scroller.scrollTo((int) Math.max(0, left + width - viewWidth), 0);
            }
        });
    }

    private void togglePlay() {
        playing = !playing;
        playButton.setText(playing ? "إيقاف" : "تشغيل");
        if (playing) startPreview();
    }

    private void startPreview() {
        playing = true;
        if (playButton != null) playButton.setText("إيقاف");
        handler.removeCallbacks(ticker);
        handler.post(ticker);
    }

    private final Runnable ticker = new Runnable() {
        @Override
        public void run() {
            if (!playing || isFinishing()) return;
            Scene scene = selectedScene();
            if (scene == null) {
                handler.postDelayed(this, 300);
                return;
            }
            previewTime += 0.07f;
            if (previewTime > Math.max(1f, scene.seconds)) previewTime = 0f;
            drawPreviewFrame();
            handler.postDelayed(this, 55);
        }
    };

    private void drawPreviewFrame() {
        Scene scene = selectedScene();
        if (scene == null || previewCard == null) return;
        int width = 540, height = 960;
        if (previewBitmap == null || previewBitmap.isRecycled()
                || previewBitmap.getWidth() != width || previewBitmap.getHeight() != height) {
            previewBitmap = Bitmap.createBitmap(width, height, Bitmap.Config.ARGB_8888);
        }
        ensurePhoto(scene);
        CollageRenderer.Scene collage = scene.toCollage();
        try {
            CollageRenderer.renderInto(previewBitmap, previewTime, collage);
            previewCard.setImageBitmap(previewBitmap);
        } catch (Throwable error) {
            android.util.Log.i("WorldNewsEditor", "scene editor: preview frame failed: " + error);
        }
    }

    private void ensurePhoto(Scene scene) {
        if (scene.photo != null && !scene.photo.isRecycled()) return;
        if (scene.image == null || scene.image.isEmpty()) return;
        File file = new File(scene.image);
        if (!file.isFile()) return;
        try {
            BitmapFactory.Options bounds = new BitmapFactory.Options();
            bounds.inJustDecodeBounds = true;
            BitmapFactory.decodeFile(file.getAbsolutePath(), bounds);
            int sample = 1;
            while (bounds.outWidth / (sample * 2) >= 1080) sample *= 2;
            BitmapFactory.Options options = new BitmapFactory.Options();
            options.inSampleSize = sample;
            scene.photo = BitmapFactory.decodeFile(file.getAbsolutePath(), options);
        } catch (Throwable error) {
            android.util.Log.i("WorldNewsEditor", "scene editor: photo failed: " + error);
        }
    }

    private void refreshStatus() {
        if (statusLine == null) return;
        float total = 0f;
        for (Scene scene : scenes) total += scene.seconds;
        statusLine.setText(String.format(Locale.US, "%d مشاهد · %.1f ثانية", scenes.size(), total));
    }


    // ------------------------------------------------------------------ the strip

    /**
     * One strip of scene cards. Tap a card to select it, hold and drag to move it, drag the gold
     * edge of the selected card to trim that end, and tap the red cross to throw the scene away.
     * A card's width is its running time, so the strip reads as the video it will export.
     */
    private final class Strip extends View {
        private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final android.text.TextPaint text = new android.text.TextPaint(Paint.ANTI_ALIAS_FLAG);
        private final Path clip = new Path();
        private final Rect src = new Rect();
        private final RectF dst = new RectF();
        private float downX, lastX;
        private boolean moved, longPressed, dragging, trimming;
        private int dragIndex = -1, trimEdge = 0;
        private float startSeconds;

        Strip() {
            super(SceneEditorActivity.this);
            setWillNotDraw(false);
            text.setTypeface(Typeface.create("Noto Sans Arabic", Typeface.BOLD));
            setLayoutDirection(View.LAYOUT_DIRECTION_LTR);
        }

        private float pxPerSecond() {
            return dp(30);
        }

        private float cardWidth(Scene scene) {
            return Math.max(dp(112), Math.max(1f, scene.seconds) * pxPerSecond());
        }

        private float gap() {
            return dp(6);
        }

        @Override
        protected void onLayout(boolean changed, int left, int top, int right, int bottom) {
            super.onLayout(changed, left, top, right, bottom);
            // The harness reads these numbers after every change: a trimmed card moves the ones
            // after it, and stale coordinates tapped the wrong card.
            if (changed) {
                final View self = this;
                post(() -> logGeometry(self));
            }
        }

        @Override
        protected void onMeasure(int widthMeasureSpec, int heightMeasureSpec) {
            int width = dp(8);
            for (Scene scene : scenes) width += (int) cardWidth(scene) + (int) gap();
            setMeasuredDimension(Math.max(width, dp(40)), dp(96));
        }

        private float cardLeft(int index) {
            float x = dp(4);
            for (int i = 0; i < index && i < scenes.size(); i++) x += cardWidth(scenes.get(i)) + gap();
            return x;
        }

        private RectF cardRect(int index) {
            float left = cardLeft(index);
            return new RectF(left, dp(6), left + cardWidth(scenes.get(index)), dp(90));
        }

        private int indexAt(float x) {
            for (int i = 0; i < scenes.size(); i++) {
                RectF rect = cardRect(i);
                if (x >= rect.left && x <= rect.right) return i;
            }
            return -1;
        }

        private RectF deleteRect(int index) {
            RectF rect = cardRect(index);
            return new RectF(rect.right - dp(26), rect.top + dp(5), rect.right - dp(6), rect.top + dp(25));
        }

        private RectF trimRect(int index, int edge) {
            RectF rect = cardRect(index);
            if (edge == 0) return new RectF(rect.left, rect.top, rect.left + dp(16), rect.bottom);
            return new RectF(rect.right - dp(16), rect.top, rect.right, rect.bottom);
        }

        @Override
        protected void onDraw(Canvas canvas) {
            super.onDraw(canvas);
            for (int i = 0; i < scenes.size(); i++) {
                Scene scene = scenes.get(i);
                RectF rect = cardRect(i);
                float radius = dp(10);
                paint.setStyle(Paint.Style.FILL);
                paint.setColor(PAPER);
                canvas.drawRoundRect(rect, radius, radius, paint);
                ensurePhoto(scene);
                if (scene.photo != null && !scene.photo.isRecycled()) {
                    clip.reset();
                    clip.addRoundRect(rect, radius, radius, Path.Direction.CW);
                    canvas.save();
                    canvas.clipPath(clip);
                    drawCover(canvas, scene.photo, rect);
                    canvas.restore();
                    paint.setColor(Color.argb(120, 0, 0, 0));
                    canvas.drawRect(rect.left, rect.bottom - dp(22), rect.right, rect.bottom, paint);
                }
                // The running time sits on the card, because the width alone is hard to read.
                canvas.save();
                canvas.clipRect(rect.left + dp(2), rect.top, rect.right - dp(2), rect.bottom);
                text.setColor(scene.photo != null ? Color.WHITE : INK);
                text.setTextSize(dp(11));
                text.setTextAlign(Paint.Align.LEFT);
                canvas.drawText(String.format(Locale.US, "%.0fث", scene.seconds),
                        rect.left + dp(6), rect.bottom - dp(7), text);
                text.setTextSize(dp(10));
                boolean roomForTitle = rect.width() >= dp(150);
                String label = scene.title == null || scene.title.isEmpty()
                        ? "مشهد " + (i + 1) : firstWords(scene.title, 4);
                if (!roomForTitle) label = "";
                // Arabic reads right to left, so the title starts at the card's right edge and is
                // cut to fit: it used to run across the card beside it.
                float labelRight = rect.right - dp(i == selected ? 36 : 6);
                float labelRoom = Math.max(dp(8), labelRight - (rect.left + dp(24)));
                CharSequence fitted = android.text.TextUtils.ellipsize(label, text, labelRoom,
                        android.text.TextUtils.TruncateAt.END);
                canvas.drawText(fitted.toString(), labelRight, rect.top + dp(17), text);
                canvas.restore();
                text.setTextAlign(Paint.Align.LEFT);
                // The number, so the order is readable even when the words are not.
                paint.setColor(Color.argb(150, 0, 0, 0));
                canvas.drawCircle(rect.left + dp(12), rect.top + dp(30), dp(8), paint);
                text.setColor(Color.WHITE);
                text.setTextSize(dp(10));
                text.setTextAlign(Paint.Align.CENTER);
                canvas.drawText(String.valueOf(i + 1), rect.left + dp(12), rect.top + dp(34), text);
                text.setTextAlign(Paint.Align.LEFT);
                if (i == selected) {
                    paint.setStyle(Paint.Style.STROKE);
                    paint.setStrokeWidth(dp(3));
                    paint.setColor(GOLD);
                    canvas.drawRoundRect(rect, radius, radius, paint);
                    paint.setStyle(Paint.Style.FILL);
                    // Trim handles.
                    paint.setColor(GOLD);
                    canvas.drawRoundRect(trimRect(i, 0), dp(4), dp(4), paint);
                    canvas.drawRoundRect(trimRect(i, 1), dp(4), dp(4), paint);
                    // Delete.
                    RectF cross = deleteRect(i);
                    paint.setColor(RED);
                    canvas.drawCircle(cross.centerX(), cross.centerY(), dp(9), paint);
                    paint.setColor(Color.WHITE);
                    paint.setStrokeWidth(dp(2));
                    paint.setStyle(Paint.Style.STROKE);
                    canvas.drawLine(cross.centerX() - dp(4), cross.centerY() - dp(4),
                            cross.centerX() + dp(4), cross.centerY() + dp(4), paint);
                    canvas.drawLine(cross.centerX() + dp(4), cross.centerY() - dp(4),
                            cross.centerX() - dp(4), cross.centerY() + dp(4), paint);
                    paint.setStyle(Paint.Style.FILL);
                }
            }
            if (dragging && dragIndex >= 0 && dragIndex < scenes.size()) {
                paint.setStyle(Paint.Style.STROKE);
                paint.setStrokeWidth(dp(2));
                paint.setColor(Color.parseColor("#66F7C500"));
                canvas.drawRoundRect(cardRect(dragIndex), dp(10), dp(10), paint);
                paint.setStyle(Paint.Style.FILL);
            }
        }

        private final Runnable longPressRunnable = new Runnable() {
            @Override
            public void run() {
                if (moved || scenes.isEmpty()) return;
                longPressed = true;
                int index = indexAt(downX);
                if (index >= 0) {
                    dragging = true;
                    dragIndex = index;
                    performHapticFeedback(HapticFeedbackConstants.LONG_PRESS);
                    invalidate();
                }
            }
        };

        @Override
        public boolean onTouchEvent(MotionEvent event) {
            switch (event.getActionMasked()) {
                case MotionEvent.ACTION_DOWN: {
                    downX = event.getX();
                    lastX = downX;
                    moved = false;
                    longPressed = false;
                    dragging = false;
                    trimming = false;
                    dragIndex = -1;
                    int index = indexAt(downX);
                    if (index < 0) {
                        getParent().requestDisallowInterceptTouchEvent(false);
                        return false;
                    }
                    getParent().requestDisallowInterceptTouchEvent(true);
                    if (index == selected) {
                        RectF cross = deleteRect(index);
                        if (cross.contains(downX, event.getY())) {
                            deleteScene(index);
                            return true;
                        }
                        if (trimRect(index, 0).contains(downX, event.getY())
                                || trimRect(index, 1).contains(downX, event.getY())) {
                            trimming = true;
                            trimEdge = trimRect(index, 0).contains(downX, event.getY()) ? 0 : 1;
                            startSeconds = scenes.get(index).seconds;
                            return true;
                        }
                    }
                    select(index);
                    invalidate();
                    postDelayed(longPressRunnable, 200);
                    return true;
                }
                case MotionEvent.ACTION_MOVE: {
                    float x = event.getX();
                    float dx = x - lastX;
                    if (Math.abs(x - downX) > dp(36)) moved = true;
                    if (trimming) {
                        Scene scene = selectedScene();
                        if (scene != null) {
                            float delta = (trimEdge == 0 ? -dx : dx) / pxPerSecond();
                            scene.seconds = Math.max(1f, Math.min(12f, scene.seconds + delta));
                            requestLayout();
                            refreshStatus();
                            invalidate();
                        }
                    } else if (dragging) {
                        int over = indexAt(x);
                        if (over >= 0 && over != dragIndex) {
                            Scene scene = scenes.remove(dragIndex);
                            scenes.add(over, scene);
                            dragIndex = over;
                            selected = over;
                            android.util.Log.i("WorldNewsEditor", "editor moved scene to " + over
                                    + " title=" + scenes.get(over).title);
                            requestLayout();
                            invalidate();
                        }
                    } else if (moved) {
                        handler.removeCallbacks(longPressRunnable);
                        // A plain sideways drag scrolls the strip.
                        View parent = (View) getParent();
                        parent.scrollBy((int) -dx, 0);
                    }
                    lastX = x;
                    return true;
                }
                case MotionEvent.ACTION_UP:
                case MotionEvent.ACTION_CANCEL: {
                    handler.removeCallbacks(longPressRunnable);
                    boolean wasTrimming = trimming;
                    boolean wasDragging = dragging;
                    trimming = false;
                    dragging = false;
                    dragIndex = -1;
                    if (wasTrimming) {
                        Scene scene = selectedScene();
                        if (scene != null) android.util.Log.i("WorldNewsEditor",
                                "editor trimmed scene " + selected + " to " + scene.seconds + "s");
                        select(selected);
                        refreshStatus();
                    }
                    if (wasDragging) {
                        select(selected);
                        refreshStatus();
                    }
                    invalidate();
                    return true;
                }
                default:
                    return super.onTouchEvent(event);
            }
        }

        private void deleteScene(int index) {
            if (index < 0 || index >= scenes.size()) return;
            if (scenes.size() <= 1) {
                toast("لازم يفضل مشهد واحد على الأقل.");
                return;
            }
            Scene removed = scenes.remove(index);
            android.util.Log.i("WorldNewsEditor", "editor deleted scene " + index
                    + " remaining=" + scenes.size());
            if (removed.photo != null && !removed.photo.isRecycled()) removed.photo.recycle();
            removed.photo = null;
            select(Math.min(index, scenes.size() - 1));
            requestLayout();
            invalidate();
        }

        private void drawCover(Canvas canvas, Bitmap photo, RectF window) {
            float cover = Math.max(window.width() / Math.max(1f, photo.getWidth()),
                    window.height() / Math.max(1f, photo.getHeight()));
            float drawW = photo.getWidth() * cover, drawH = photo.getHeight() * cover;
            float left = window.centerX() - drawW / 2f;
            float top = window.centerY() - drawH / 2f;
            src.set(0, 0, photo.getWidth(), photo.getHeight());
            dst.set(left, top, left + drawW, top + drawH);
            canvas.drawBitmap(photo, src, dst, paint);
        }
    }

    private static String firstWords(String text, int count) {
        String[] words = text.trim().split("\\s+");
        StringBuilder out = new StringBuilder();
        for (int i = 0; i < words.length && i < count; i++) {
            if (i > 0) out.append(' ');
            out.append(words[i]);
        }
        return out.toString();
    }

    private void toast(String message) {
        Toast.makeText(this, message, Toast.LENGTH_SHORT).show();
    }

    // ------------------------------------------------------------------ export

    private void export() {
        if (exporting) return;
        if (scenes.isEmpty()) return;
        exporting = true;
        playing = false;
        exportButton.setText("جارٍ…");
        statusLine.setText("بجهّز الرندر…");
        final List<Scene> plan = new ArrayList<>(scenes);
        new Thread(() -> {
            File work = new File(getCacheDir(), "scene-editor-" + System.currentTimeMillis());
            List<File> dirs = new ArrayList<>();
            List<Float> lengths = new ArrayList<>();
            try {
                int width = 1080, height = 1920, fps = 30;
                File movies = getExternalFilesDir(Environment.DIRECTORY_MOVIES);
                if (movies == null) movies = getFilesDir();
                File folder = new File(movies, "WorldNews");
                if (!folder.exists() && !folder.mkdirs()) throw new Exception("no output folder");
                File output = new File(folder, "world-news-" + System.currentTimeMillis() + ".mp4");
                for (int i = 0; i < plan.size(); i++) {
                    final int number = i + 1;
                    Scene scene = plan.get(i);
                    ensurePhoto(scene);
                    CollageRenderer.Scene collage = scene.toCollage();
                    File dir = new File(work, "scene" + i);
                    runOnUiThread(() -> statusLine.setText("مشهد " + number + " من " + plan.size()));
                    int frames = CollageRenderer.render(dir, width, height, fps, collage);
                    if (frames <= 0) throw new IllegalStateException("scene " + number + " drew no frames");
                    dirs.add(dir);
                    lengths.add(Math.max(1f, scene.seconds));
                    android.util.Log.i("WorldNewsEditor", "scene editor export: scene " + number
                            + " frames=" + frames + " seconds=" + scene.seconds);
                }
                runOnUiThread(() -> statusLine.setText("بجمّع الفيديو…"));
                FfmpegVideoExportEngine engine = new FfmpegVideoExportEngine(getApplicationContext());
                final Exception[] failure = new Exception[1];
                engine.assembleAnimated(dirs, lengths, fps, width, height, null, output,
                        new VideoExportEngine.Listener() {
                            @Override public void onProgress(int percent) { }
                            @Override public void onCompleted(File file) { }
                            @Override public void onError(Exception error) { failure[0] = error; }
                        });
                if (failure[0] != null) throw failure[0];
                if (output.length() <= 0) throw new Exception("empty file");
                Uri published = publishToGallery(output);
                final String name = output.getName();
                final long size = output.length();
                android.util.Log.i("WorldNewsEditor", "scene editor export done: " + name + " "
                        + size + " bytes uri=" + published);
                runOnUiThread(() -> {
                    exporting = false;
                    exportButton.setText("تصدير");
                    statusLine.setText(String.format(Locale.US, "تم التصدير · %.1f ميجا",
                            size / (1024f * 1024f)));
                    toast("تم التصدير وحفظته في الاستوديو، مجلد World News.");
                    startPreview();
                });
            } catch (Throwable error) {
                String detail = error.getMessage() == null
                        ? error.getClass().getSimpleName() : error.getMessage();
                android.util.Log.i("WorldNewsEditor", "scene editor export failed: " + detail);
                runOnUiThread(() -> {
                    exporting = false;
                    exportButton.setText("تصدير");
                    statusLine.setText("التصدير وقف: " + detail);
                    toast("التصدير وقف: " + detail);
                });
            } finally {
                deleteTree(work);
            }
        }).start();
    }

    private Uri publishToGallery(File file) {
        if (file == null || !file.isFile()) return null;
        ContentValues values = new ContentValues();
        values.put(MediaStore.Video.Media.DISPLAY_NAME, file.getName());
        values.put(MediaStore.Video.Media.MIME_TYPE, "video/mp4");
        values.put(MediaStore.Video.Media.RELATIVE_PATH, Environment.DIRECTORY_MOVIES + "/World News");
        values.put(MediaStore.Video.Media.IS_PENDING, 1);
        Uri target = getContentResolver().insert(MediaStore.Video.Media.EXTERNAL_CONTENT_URI, values);
        if (target == null) return null;
        try (InputStream in = new FileInputStream(file);
             OutputStream out = getContentResolver().openOutputStream(target)) {
            if (out == null) throw new java.io.IOException("no output stream");
            byte[] buffer = new byte[1 << 16];
            int read;
            while ((read = in.read(buffer)) > 0) out.write(buffer, 0, read);
        } catch (Exception error) {
            getContentResolver().delete(target, null, null);
            return null;
        }
        values.clear();
        values.put(MediaStore.Video.Media.IS_PENDING, 0);
        getContentResolver().update(target, values, null, null);
        return target;
    }

    private static void deleteTree(File file) {
        if (file == null || !file.exists()) return;
        File[] children = file.listFiles();
        if (children != null) for (File child : children) deleteTree(child);
        //noinspection ResultOfMethodCallIgnored
        file.delete();
    }

    private static String yearIn(String text) {
        if (text == null) return "";
        java.util.regex.Matcher matcher = java.util.regex.Pattern
                .compile("(1[89][0-9]{2}|20[0-9]{2})").matcher(text);
        return matcher.find() ? matcher.group(1) : "";
    }
}

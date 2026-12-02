package com.threadsdocumentarynews.app;

import android.app.Activity;
import android.content.Intent;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.Rect;
import android.graphics.RectF;
import android.graphics.Shader;
import android.net.Uri;
import android.os.Bundle;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.EditText;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.Spinner;
import android.widget.ArrayAdapter;
import android.widget.TextView;
import android.text.Layout;
import android.text.StaticLayout;
import android.text.TextDirectionHeuristics;
import android.graphics.Typeface;
import android.widget.Toast;

import java.io.InputStream;
import java.io.OutputStream;

/** Offline World News social graphic designer. No Meta AI/API or paid service required. */
public final class SocialGraphicDesignerActivity extends Activity {
    private static final int PICK_IMAGE = 8101;
    private static final int CREATE_IMAGE = 8102;
    private static final int NAVY = Color.rgb(12, 28, 48);
    private static final int RED = Color.rgb(210, 28, 42);
    private static final int WHITE = Color.WHITE;
    private EditText headline;
    private EditText subhead;
    private EditText source;
    private Spinner format;
    private ImageView preview;
    private Bitmap selectedImage;
    private Bitmap rendered;

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().setStatusBarColor(NAVY);
        getWindow().setNavigationBarColor(NAVY);
        getWindow().getDecorView().setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        setTitle("World News — مصمم الصور");

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(Color.rgb(242, 241, 237));
        TextView header = new TextView(this);
        header.setText("مصمم منشورات World News");
        header.setTextColor(WHITE);
        header.setTextSize(20);
        header.setTypeface(null, Typeface.BOLD);
        header.setPadding(dp(16), dp(16), dp(16), dp(16));
        header.setBackgroundColor(NAVY);
        root.addView(header);

        ScrollView scroll = new ScrollView(this);
        LinearLayout body = new LinearLayout(this);
        body.setOrientation(LinearLayout.VERTICAL);
        body.setPadding(dp(14), dp(12), dp(14), dp(20));
        scroll.addView(body);
        root.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1));

        addLabel(body, "عنوان الخبر");
        headline = edit("اكتب عنوان الخبر هنا", 3);
        body.addView(headline, params(-1, -2, 0, 4, 0, 8));
        addLabel(body, "تفاصيل قصيرة");
        subhead = edit("أهم تفاصيل الخبر في سطرين أو ثلاثة", 4);
        body.addView(subhead, params(-1, -2, 0, 4, 0, 8));
        addLabel(body, "المصدر");
        source = edit("المصدر: World News", 1);
        source.setText("المصدر: World News");
        String incomingTitle = getIntent().getStringExtra("worldnews.headline");
        String incomingSummary = getIntent().getStringExtra("worldnews.summary");
        String incomingSource = getIntent().getStringExtra("worldnews.source");
        String incomingUrl = getIntent().getStringExtra("worldnews.url");
        if (incomingTitle != null && !incomingTitle.trim().isEmpty()) headline.setText(incomingTitle);
        if (incomingSummary != null && !incomingSummary.trim().isEmpty()) subhead.setText(incomingSummary);
        if (incomingSource != null && !incomingSource.trim().isEmpty()) source.setText("المصدر: " + incomingSource);
        if (incomingUrl != null && !incomingUrl.trim().isEmpty()) source.setText(source.getText() + " — " + incomingUrl);
        body.addView(source, params(-1, dp(48), 0, 4, 0, 8));

        addLabel(body, "مقاس التصميم");
        format = new Spinner(this);
        String[] formats = {"منشور مربع 1:1", "فيسبوك/إنستجرام 4:5", "ستوري/ريلز 9:16", "فيديو أفقي 16:9"};
        format.setAdapter(new ArrayAdapter<>(this, android.R.layout.simple_spinner_dropdown_item, formats));
        body.addView(format, params(-1, dp(48), 0, 4, 0, 8));

        Button imageButton = button("اختيار صورة للخبر");
        body.addView(imageButton, params(-1, dp(48), 0, 0, 0, 7));
        imageButton.setOnClickListener(v -> {
            Intent pick = new Intent(Intent.ACTION_OPEN_DOCUMENT);
            pick.setType("image/*");
            pick.addCategory(Intent.CATEGORY_OPENABLE);
            pick.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);
            startActivityForResult(pick, PICK_IMAGE);
        });

        Button metaAiButton = button("جهّز وصفًا وافتح Meta AI مجانًا");
        body.addView(metaAiButton, params(-1, dp(48), 0, 0, 0, 7));
        metaAiButton.setOnClickListener(v -> openMetaAiWithPrompt());

        Button previewButton = button("إنشاء / تحديث المعاينة");
        body.addView(previewButton, params(-1, dp(48), 0, 0, 0, 8));
        previewButton.setOnClickListener(v -> renderPreview());

        preview = new ImageView(this);
        preview.setAdjustViewBounds(true);
        preview.setScaleType(ImageView.ScaleType.FIT_CENTER);
        preview.setBackgroundColor(Color.rgb(224, 224, 224));
        body.addView(preview, params(-1, dp(380), 0, 0, 0, 10));

        Button saveButton = button("حفظ التصميم كصورة PNG");
        body.addView(saveButton, params(-1, dp(50), 0, 0, 0, 6));
        saveButton.setOnClickListener(v -> savePng());

        TextView note = new TextView(this);
        note.setText("التصميم يتم محليًا على الهاتف بدون Meta AI أو اشتراك. استخدم صورًا تملك حق استخدامها. ربط Meta الرسمي للنشر مرحلة منفصلة.");
        note.setTextColor(Color.DKGRAY);
        note.setTextSize(12);
        body.addView(note, params(-1, -2, 0, 4, 0, 4));
        setContentView(root);
        renderPreview();
    }

    private void openMetaAiWithPrompt() {
        String prompt = "Create a polished professional World News social media news image. "
                + "Use a modern Arabic newsroom visual style, strong editorial hierarchy, deep navy and white with a restrained red accent, "
                + "high contrast, clean composition, realistic relevant news photography, no logos copied from other publishers. "
                + "Leave clear space for Arabic headline text to be added later in the World News app. "
                + "News topic: " + headline.getText().toString().trim() + ". "
                + "Supporting context: " + subhead.getText().toString().trim()
                + ". Do not invent facts or add unreadable text.";
        ClipboardManager clipboard = (ClipboardManager) getSystemService(CLIPBOARD_SERVICE);
        clipboard.setPrimaryClip(ClipData.newPlainText("World News image prompt", prompt));
        Toast.makeText(this, "نسخنا وصف التصميم. الصقه داخل Meta AI، وبعد حفظ الصورة ارجع واستوردها هنا.", Toast.LENGTH_LONG).show();
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse("https://www.meta.ai/")));
        } catch (Exception e) {
            Toast.makeText(this, "تعذر فتح Meta AI على الجهاز.", Toast.LENGTH_LONG).show();
        }
    }

    private void renderPreview() {
        int w = 1080, h = 1080;
        switch (format.getSelectedItemPosition()) {
            case 1: h = 1350; break;
            case 2: h = 1920; break;
            case 3: w = 1920; h = 1080; break;
            default: break;
        }
        rendered = drawGraphic(w, h);
        preview.setImageBitmap(rendered);
    }

    private Bitmap drawGraphic(int width, int height) {
        Bitmap out = Bitmap.createBitmap(width, height, Bitmap.Config.ARGB_8888);
        Canvas canvas = new Canvas(out);
        Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG | Paint.FILTER_BITMAP_FLAG);
        canvas.drawColor(NAVY);

        float photoBottom = height * 0.62f;
        if (selectedImage != null) {
            Rect src = centerCrop(selectedImage.getWidth(), selectedImage.getHeight(), width, (int) photoBottom);
            canvas.drawBitmap(selectedImage, src, new Rect(0, 0, width, (int) photoBottom), paint);
            paint.setShader(new LinearGradient(0, photoBottom * 0.55f, 0, photoBottom,
                    new int[]{Color.TRANSPARENT, 0xCC08182B}, null, Shader.TileMode.CLAMP));
            canvas.drawRect(0, 0, width, photoBottom, paint);
            paint.setShader(null);
        } else {
            paint.setShader(new LinearGradient(0, 0, width, photoBottom,
                    new int[]{Color.rgb(38, 65, 91), NAVY}, null, Shader.TileMode.CLAMP));
            canvas.drawRect(0, 0, width, photoBottom, paint);
            paint.setShader(null);
            paint.setColor(0x33FFFFFF);
            paint.setTextSize(width * 0.075f);
            paint.setTextAlign(Paint.Align.CENTER);
            canvas.drawText("WORLD NEWS", width / 2f, photoBottom * 0.48f, paint);
        }

        paint.setColor(RED);
        canvas.drawRect(0, 0, width, height * 0.018f, paint);
        float pad = width * 0.075f;
        float base = photoBottom + height * 0.055f;

        paint.setColor(RED);
        canvas.drawRoundRect(new RectF(pad, base, pad + width * 0.30f, base + height * 0.052f),
                height * 0.012f, height * 0.012f, paint);
        paint.setColor(WHITE);
        paint.setTextAlign(Paint.Align.CENTER);
        paint.setTypeface(Typeface.create("sans-serif", Typeface.BOLD));
        paint.setTextSize(height * 0.027f);
        canvas.drawText("آخر الأخبار", pad + width * 0.15f, base + height * 0.037f, paint);

        float textTop = base + height * 0.105f;
        float textBottom = height * 0.91f;
        drawArabicText(canvas, headline.getText().toString().trim(), pad, textTop,
                (int) (width - pad * 2), (int) (height * 0.18f), height * 0.060f, WHITE, true);
        String details = subhead.getText().toString().trim();
        if (!details.isEmpty()) {
            drawArabicText(canvas, details, pad, textTop + height * 0.19f,
                    (int) (width - pad * 2), (int) (height * 0.12f), height * 0.032f, 0xFFE6EDF4, false);
        }
        paint.setColor(RED);
        canvas.drawRect(pad, textBottom, width - pad, textBottom + height * 0.006f, paint);
        paint.setColor(0xFFD7E0E8);
        paint.setTextAlign(Paint.Align.RIGHT);
        paint.setTypeface(Typeface.create("sans-serif", Typeface.NORMAL));
        paint.setTextSize(height * 0.024f);
        canvas.drawText(source.getText().toString().trim(), width - pad, height * 0.955f, paint);
        paint.setTextAlign(Paint.Align.LEFT);
        paint.setColor(WHITE);
        paint.setTypeface(Typeface.create("sans-serif", Typeface.BOLD));
        canvas.drawText("WORLD NEWS", pad, height * 0.955f, paint);
        return out;
    }

    private void drawArabicText(Canvas canvas, String value, float x, float y, int width,
                                int maxHeight, float size, int color, boolean bold) {
        if (value == null || value.trim().isEmpty()) value = "عنوان الخبر";
        android.text.TextPaint p = new android.text.TextPaint(Paint.ANTI_ALIAS_FLAG);
        p.setColor(color);
        p.setTextSize(size);
        p.setTypeface(Typeface.create("sans-serif", bold ? Typeface.BOLD : Typeface.NORMAL));
        StaticLayout layout = StaticLayout.Builder.obtain(value, 0, value.length(), p, width)
                .setAlignment(Layout.Alignment.ALIGN_OPPOSITE)
                .setTextDirection(TextDirectionHeuristics.RTL)
                .setIncludePad(false)
                .setMaxLines(bold ? 3 : 3)
                .build();
        canvas.save();
        canvas.translate(x, y);
        layout.draw(canvas);
        canvas.restore();
    }

    private Rect centerCrop(int sw, int sh, int dw, int dh) {
        float sourceRatio = sw / (float) sh, destRatio = dw / (float) dh;
        if (sourceRatio > destRatio) {
            int cropWidth = Math.round(sh * destRatio);
            int left = (sw - cropWidth) / 2;
            return new Rect(left, 0, left + cropWidth, sh);
        }
        int cropHeight = Math.round(sw / destRatio);
        int top = (sh - cropHeight) / 2;
        return new Rect(0, top, sw, top + cropHeight);
    }

    private void savePng() {
        if (rendered == null) renderPreview();
        Intent create = new Intent(Intent.ACTION_CREATE_DOCUMENT);
        create.addCategory(Intent.CATEGORY_OPENABLE);
        create.setType("image/png");
        create.putExtra(Intent.EXTRA_TITLE, "WorldNews-" + System.currentTimeMillis() + ".png");
        startActivityForResult(create, CREATE_IMAGE);
    }

    @Override protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (resultCode != RESULT_OK || data == null || data.getData() == null) return;
        Uri uri = data.getData();
        if (requestCode == PICK_IMAGE) {
            try {
                selectedImage = decodeImageSafely(uri);
                renderPreview();
                Toast.makeText(this, "تم تحميل الصورة للمعاينة", Toast.LENGTH_SHORT).show();
            } catch (Exception e) {
                Toast.makeText(this, "تعذر فتح الصورة: " + e.getMessage(), Toast.LENGTH_LONG).show();
            }
        } else if (requestCode == CREATE_IMAGE) {
            try (OutputStream out = getContentResolver().openOutputStream(uri)) {
                if (out == null) throw new IllegalStateException("تعذر فتح ملف الحفظ");
                if (rendered == null) renderPreview();
                rendered.compress(Bitmap.CompressFormat.PNG, 100, out);
                out.flush();
                Toast.makeText(this, "تم حفظ صورة World News", Toast.LENGTH_LONG).show();
            } catch (Exception e) {
                Toast.makeText(this, "فشل حفظ الصورة: " + e.getMessage(), Toast.LENGTH_LONG).show();
            }
        }
    }

    private Bitmap decodeImageSafely(Uri uri) throws Exception {
        BitmapFactory.Options bounds = new BitmapFactory.Options();
        bounds.inJustDecodeBounds = true;
        try (InputStream in = getContentResolver().openInputStream(uri)) {
            BitmapFactory.decodeStream(in, null, bounds);
        }
        int sample = 1;
        while (bounds.outWidth / sample > 2048 || bounds.outHeight / sample > 2048) sample *= 2;
        BitmapFactory.Options options = new BitmapFactory.Options();
        options.inSampleSize = sample;
        options.inPreferredConfig = Bitmap.Config.ARGB_8888;
        try (InputStream in = getContentResolver().openInputStream(uri)) {
            Bitmap bitmap = BitmapFactory.decodeStream(in, null, options);
            if (bitmap == null) throw new IllegalArgumentException("ملف الصورة غير مدعوم أو تالف.");
            return bitmap;
        }
    }

    private EditText edit(String hint, int lines) {
        EditText e = new EditText(this);
        e.setHint(hint);
        e.setTextColor(Color.BLACK);
        e.setTextSize(15);
        e.setGravity(Gravity.RIGHT | Gravity.TOP);
        e.setTextDirection(View.TEXT_DIRECTION_RTL);
        e.setMinLines(lines);
        e.setPadding(dp(12), dp(10), dp(12), dp(10));
        e.setBackgroundColor(WHITE);
        return e;
    }
    private void addLabel(LinearLayout root, String text) {
        TextView t = new TextView(this); t.setText(text); t.setTextColor(NAVY);
        t.setTypeface(null, Typeface.BOLD); t.setTextSize(14);
        root.addView(t, params(-1, -2, 0, 2, 0, 2));
    }
    private Button button(String text) {
        Button b = new Button(this); b.setText(text); b.setAllCaps(false);
        b.setTextColor(WHITE); b.setBackgroundColor(RED); return b;
    }
    private LinearLayout.LayoutParams params(int w, int h, int l, int t, int r, int b) {
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(w, h);
        p.setMargins(l == 0 ? 0 : dp(l), dp(t), r == 0 ? 0 : dp(r), dp(b)); return p;
    }
    private int dp(int value) { return Math.round(value * getResources().getDisplayMetrics().density); }
}

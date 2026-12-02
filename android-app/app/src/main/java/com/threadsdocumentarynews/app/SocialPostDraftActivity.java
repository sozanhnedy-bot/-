package com.threadsdocumentarynews.app;

import android.app.Activity;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Intent;
import android.graphics.Color;
import android.graphics.Typeface;
import android.net.Uri;
import android.os.Bundle;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * Creates a locally editable social draft from a published World News item.
 * It deliberately does not publish or upload anything to a social account.
 */
public final class SocialPostDraftActivity extends Activity {
    private static final String NEWS_URL = "https://sozanhnedy-bot.github.io/-/data/news.json";
    private static final int NAVY = Color.rgb(20, 40, 63);
    private static final int PAPER = Color.rgb(245, 241, 233);
    private static final int INK = Color.rgb(31, 39, 48);
    private static final int MUTED = Color.rgb(92, 102, 111);
    private final ExecutorService executor = Executors.newSingleThreadExecutor();
    private final List<JSONObject> articles = new ArrayList<>();
    private LinearLayout articleList;
    private EditText draft;
    private TextView status;
    private ProgressBar progress;
    private Button copyButton;
    private Button shareButton;
    private JSONObject selectedArticle;
    private Button designImageButton;

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().setStatusBarColor(NAVY);
        getWindow().setNavigationBarColor(NAVY);
        getWindow().getDecorView().setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        setTitle("غرفة الأخبار الاجتماعية");

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(PAPER);

        TextView heading = text("غرفة الأخبار الاجتماعية", 20, Color.WHITE, true);
        heading.setBackgroundColor(NAVY);
        heading.setPadding(dp(18), dp(16), dp(18), dp(16));
        root.addView(heading, new LinearLayout.LayoutParams(-1, -2));

        ScrollView scroll = new ScrollView(this);
        LinearLayout body = new LinearLayout(this);
        body.setOrientation(LinearLayout.VERTICAL);
        body.setPadding(dp(16), dp(14), dp(16), dp(18));
        scroll.addView(body);
        root.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1));

        status = text("بيتم تحميل أحدث أخبار الموقع...", 14, MUTED, false);
        body.addView(status, margins(-1, -2, 0, 0, 0, 8));
        progress = new ProgressBar(this);
        body.addView(progress, margins(-1, dp(5), 0, 0, 0, 10));

        TextView listTitle = text("اختار خبر عشان نجهز منشور", 17, INK, true);
        body.addView(listTitle, margins(-1, -2, 0, 0, 0, 8));
        articleList = new LinearLayout(this);
        articleList.setOrientation(LinearLayout.VERTICAL);
        body.addView(articleList, margins(-1, -2, 0, 0, 0, 14));

        TextView draftTitle = text("نص المنشور — قابل للتعديل", 17, INK, true);
        body.addView(draftTitle, margins(-1, -2, 0, 0, 0, 6));
        draft = new EditText(this);
        draft.setGravity(Gravity.TOP | Gravity.RIGHT);
        draft.setTextDirection(View.TEXT_DIRECTION_RTL);
        draft.setMinLines(5);
        draft.setTextSize(16);
        draft.setTextColor(INK);
        draft.setHint("اختار خبر من القائمة...");
        draft.setPadding(dp(12), dp(12), dp(12), dp(12));
        draft.setBackgroundColor(Color.WHITE);
        body.addView(draft, margins(-1, -2, 0, 0, 0, 8));

        TextView safety = text("دي مسودة محلية فقط. مفيش نشر تلقائي ولا إرسال لأي حساب من الشاشة دي. راجع الخبر والمصدر وحقوق الصورة قبل النشر.", 13, MUTED, false);
        body.addView(safety, margins(-1, -2, 0, 0, 0, 10));

        LinearLayout actions = new LinearLayout(this);
        actions.setOrientation(LinearLayout.HORIZONTAL);
        copyButton = new Button(this);
        copyButton.setText("نسخ المنشور");
        copyButton.setAllCaps(false);
        copyButton.setEnabled(false);
        copyButton.setOnClickListener(v -> copyDraft());
        actions.addView(copyButton, new LinearLayout.LayoutParams(0, dp(50), 1));
        shareButton = new Button(this);
        shareButton.setText("مشاركة...");
        shareButton.setAllCaps(false);
        shareButton.setEnabled(false);
        shareButton.setOnClickListener(v -> shareDraft());
        actions.addView(shareButton, new LinearLayout.LayoutParams(0, dp(50), 1));
        body.addView(actions);

        Button designImageButton = new Button(this);
        designImageButton.setText("صمّم صورة لهذا الخبر");
        designImageButton.setAllCaps(false);
        designImageButton.setEnabled(false);
        designImageButton.setOnClickListener(v -> openGraphicDesigner());
        body.addView(designImageButton, margins(-1, dp(48), 0, 0, 0, 7));
        this.designImageButton = designImageButton;

        Button refresh = new Button(this);
        refresh.setText("تحديث الأخبار");
        refresh.setAllCaps(false);
        refresh.setOnClickListener(v -> loadNews());
        body.addView(refresh, margins(-1, dp(48), 0, 0, 0, 4));

        setContentView(root);
        loadNews();
    }

    private void loadNews() {
        status.setText("بيتم تحميل أحدث أخبار الموقع...");
        progress.setVisibility(View.VISIBLE);
        articleList.removeAllViews();
        executor.execute(() -> {
            HttpURLConnection connection = null;
            try {
                connection = (HttpURLConnection) new URL(NEWS_URL + "?v=" + System.currentTimeMillis()).openConnection();
                connection.setRequestMethod("GET");
                connection.setConnectTimeout(12000);
                connection.setReadTimeout(15000);
                connection.setRequestProperty("Accept", "application/json");
                int code = connection.getResponseCode();
                if (code < 200 || code >= 300) throw new IllegalStateException("تعذر تحميل الأخبار (HTTP " + code + ").");
                ByteArrayOutputStream out = new ByteArrayOutputStream();
                try (InputStream input = connection.getInputStream()) {
                    byte[] chunk = new byte[8192];
                    int count;
                    while ((count = input.read(chunk)) != -1) {
                        if (out.size() + count > 1_500_000) throw new IllegalStateException("ملف الأخبار أكبر من الحد المسموح.");
                        out.write(chunk, 0, count);
                    }
                }
                JSONObject root = new JSONObject(new String(out.toByteArray(), StandardCharsets.UTF_8));
                JSONArray items = root.optJSONArray("items");
                List<JSONObject> loaded = new ArrayList<>();
                if (items != null) {
                    for (int i = 0; i < items.length() && loaded.size() < 30; i++) {
                        JSONObject item = items.optJSONObject(i);
                        if (item == null) continue;
                        String title = item.optString("title", "").trim();
                        String url = item.optString("url", "").trim();
                        if (!title.isEmpty() && isHttpUrl(url)) loaded.add(item);
                    }
                }
                runOnUiThread(() -> showArticles(loaded));
            } catch (Exception error) {
                String message = error.getMessage() == null ? "حصل خطأ أثناء تحميل الأخبار." : error.getMessage();
                runOnUiThread(() -> {
                    progress.setVisibility(View.GONE);
                    status.setText(message);
                });
            } finally {
                if (connection != null) connection.disconnect();
            }
        });
    }

    private void showArticles(List<JSONObject> loaded) {
        articles.clear();
        articles.addAll(loaded);
        articleList.removeAllViews();
        progress.setVisibility(View.GONE);
        status.setText(loaded.size() + " خبر متاح من آخر تحديث للموقع.");
        if (loaded.isEmpty()) {
            status.setText("مفيش أخبار صالحة للعرض حاليًا. جرّب التحديث بعد شوية.");
            return;
        }
        for (int i = 0; i < articles.size(); i++) {
            final int index = i;
            JSONObject item = articles.get(i);
            String title = item.optString("title", "").trim();
            String source = item.optString("source_name", "مصدر الخبر").trim();
            Button article = new Button(this);
            article.setAllCaps(false);
            article.setText((i + 1) + ". " + title + "\n" + source);
            article.setTextSize(13);
            article.setTextColor(NAVY);
            article.setGravity(Gravity.RIGHT | Gravity.CENTER_VERTICAL);
            article.setOnClickListener(v -> selectArticle(index));
            articleList.addView(article, margins(-1, -2, 0, 0, 0, 5));
        }
        selectArticle(0);
    }

    private void selectArticle(int index) {
        if (index < 0 || index >= articles.size()) return;
        JSONObject item = articles.get(index);
        selectedArticle = item;
        if (designImageButton != null) designImageButton.setEnabled(true);
        String title = item.optString("title", "").trim();
        String summary = item.optString("summary", "").trim();
        String source = item.optString("source_name", "مصدر الخبر").trim();
        String url = item.optString("url", "").trim();
        String text = title;
        if (!summary.isEmpty() && !summary.equalsIgnoreCase(title)) text += "\n\n" + summary;
        text += "\n\nالمصدر: " + source + "\nالتفاصيل: " + url + "\n\n#WorldNews";
        draft.setText(text);
        copyButton.setEnabled(true);
        shareButton.setEnabled(true);
        status.setText("تم تجهيز مسودة من خبر: " + source + ". راجع النص قبل استخدامه.");
    }

    private void openGraphicDesigner() {
        if (selectedArticle == null) return;
        Intent intent = new Intent(this, SocialGraphicDesignerActivity.class);
        intent.putExtra("worldnews.headline", selectedArticle.optString("title", ""));
        intent.putExtra("worldnews.summary", selectedArticle.optString("summary", ""));
        intent.putExtra("worldnews.source", selectedArticle.optString("source_name", "World News"));
        intent.putExtra("worldnews.url", selectedArticle.optString("url", ""));
        startActivity(intent);
    }

    private void copyDraft() {
        String value = draft.getText().toString().trim();
        if (value.isEmpty()) return;
        ClipboardManager clipboard = (ClipboardManager) getSystemService(CLIPBOARD_SERVICE);
        if (clipboard != null) {
            clipboard.setPrimaryClip(ClipData.newPlainText("World News social draft", value));
            Toast.makeText(this, "تم نسخ المسودة", Toast.LENGTH_SHORT).show();
        }
    }

    private void shareDraft() {
        String value = draft.getText().toString().trim();
        if (value.isEmpty()) return;
        Intent intent = new Intent(Intent.ACTION_SEND);
        intent.setType("text/plain");
        intent.putExtra(Intent.EXTRA_TEXT, value);
        startActivity(Intent.createChooser(intent, "مشاركة مسودة World News"));
    }

    private static boolean isHttpUrl(String value) {
        try {
            Uri uri = Uri.parse(value);
            return ("https".equalsIgnoreCase(uri.getScheme()) || "http".equalsIgnoreCase(uri.getScheme()))
                    && uri.getHost() != null && !uri.getHost().isEmpty();
        } catch (Exception ignored) { return false; }
    }

    private TextView text(String value, int size, int color, boolean bold) {
        TextView view = new TextView(this);
        view.setText(value);
        view.setTextSize(size);
        view.setTextColor(color);
        if (bold) view.setTypeface(null, Typeface.BOLD);
        view.setGravity(Gravity.RIGHT);
        return view;
    }

    private LinearLayout.LayoutParams margins(int width, int height, int left, int top, int right, int bottom) {
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(width, height);
        params.setMargins(dp(left), dp(top), dp(right), dp(bottom));
        return params;
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    @Override protected void onDestroy() {
        executor.shutdownNow();
        super.onDestroy();
    }
}

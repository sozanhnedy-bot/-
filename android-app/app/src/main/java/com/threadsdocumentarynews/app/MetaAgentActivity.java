package com.threadsdocumentarynews.app;

import android.app.Activity;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Color;
import android.os.Bundle;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.EditText;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * Client for the separately hosted World News Cloud Meta Agent.
 * Credentials are kept only in Activity memory and are never persisted in APK prefs.
 */
public final class MetaAgentActivity extends Activity {
    private static final int NAVY = Color.rgb(12, 28, 48);
    private static final int RED = Color.rgb(210, 28, 42);
    private final ExecutorService io = Executors.newSingleThreadExecutor();
    private EditText endpoint;
    private EditText token;
    private EditText prompt;
    private TextView status;
    private ImageView screenshot;
    private String latestJobId;

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().setStatusBarColor(NAVY);
        getWindow().setNavigationBarColor(NAVY);
        getWindow().getDecorView().setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        setTitle("World News — وكيل Meta السحابي");

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(Color.rgb(244, 242, 237));
        TextView header = new TextView(this);
        header.setText("وكيل Meta السحابي");
        header.setTextColor(Color.WHITE);
        header.setTextSize(20);
        header.setGravity(Gravity.CENTER_VERTICAL | Gravity.RIGHT);
        header.setPadding(dp(16), dp(14), dp(16), dp(14));
        header.setBackgroundColor(NAVY);
        root.addView(header, new LinearLayout.LayoutParams(-1, dp(58)));

        ScrollView scroll = new ScrollView(this);
        LinearLayout body = new LinearLayout(this);
        body.setOrientation(LinearLayout.VERTICAL);
        body.setPadding(dp(14), dp(12), dp(14), dp(20));
        scroll.addView(body);
        root.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1));

        addLabel(body, "رابط خدمة Cloudflare Worker");
        endpoint = field("https://your-worker.workers.dev");
        body.addView(endpoint, params(-1, dp(50), 0, 4, 0, 10));

        addLabel(body, "رمز اتصال الوكيل (لن يتم حفظه)");
        token = field("Bearer token");
        token.setSingleLine(true);
        token.setInputType(129);
        body.addView(token, params(-1, dp(50), 0, 4, 0, 10));

        addLabel(body, "أمر Meta AI");
        prompt = field("اكتب وصف الصورة أو المهمة المطلوبة...");
        prompt.setMinLines(4);
        prompt.setGravity(Gravity.RIGHT | Gravity.TOP);
        body.addView(prompt, params(-1, dp(130), 0, 4, 0, 10));

        Button submit = button("إرسال المهمة وفحص واجهة Meta");
        body.addView(submit, params(-1, dp(52), 0, 4, 0, 8));
        submit.setOnClickListener(v -> submitJob());

        Button refresh = button("تحديث حالة آخر مهمة");
        body.addView(refresh, params(-1, dp(48), 0, 0, 0, 8));
        refresh.setOnClickListener(v -> refreshJob());

        status = new TextView(this);
        status.setText("الحالة: لم يتم إرسال أي مهمة بعد");
        status.setTextColor(NAVY);
        status.setTextSize(14);
        status.setPadding(dp(10), dp(12), dp(10), dp(12));
        status.setBackgroundColor(Color.WHITE);
        body.addView(status, params(-1, -2, 0, 4, 0, 10));

        screenshot = new ImageView(this);
        screenshot.setAdjustViewBounds(true);
        screenshot.setScaleType(ImageView.ScaleType.FIT_CENTER);
        body.addView(screenshot, params(-1, dp(300), 0, 0, 0, 10));

        TextView note = new TextView(this);
        note.setText("النسخة الحالية تختبر اتصال السحابة وتفتح واجهة Meta AI وتعيد لقطة شاشة وحالة الواجهة فقط. لا تولّد صورة تلقائيًا بعد. لا تدخل كلمة مرور Meta أو رمز OTP هنا. تشغيل Browser Run محدود بالرصيد المجاني وقد تتطلب Meta تدخّلًا بشريًا.");
        note.setTextColor(Color.DKGRAY);
        note.setTextSize(12);
        body.addView(note, params(-1, -2, 0, 8, 0, 8));
        setContentView(root);
    }

    private void submitJob() {
        final String base = endpoint.getText().toString().trim().replaceAll("/+$", "");
        final String secret = token.getText().toString().trim();
        final String taskPrompt = prompt.getText().toString().trim();
        if (!base.startsWith("https://") || secret.isEmpty() || taskPrompt.isEmpty()) {
            Toast.makeText(this, "أدخل رابط HTTPS والرمز ووصف المهمة", Toast.LENGTH_LONG).show();
            return;
        }
        setBusy("جارٍ إرسال المهمة إلى الوكيل السحابي...");
        io.execute(() -> {
            try {
                JSONObject payload = new JSONObject();
                payload.put("kind", "image");
                payload.put("prompt", taskPrompt);
                JSONObject created = request(base + "/v1/jobs", secret, "POST", payload.toString());
                JSONObject job = created.getJSONObject("job");
                String id = job.getString("id");
                latestJobId = id;
                runOnUiThread(() -> status.setText("تم إنشاء المهمة: " + id + "\nجارٍ فحص واجهة Meta AI..."));
                JSONObject inspected = request(base + "/v1/jobs/" + id + "/inspect", secret, "POST", "{}");
                JSONObject finalJob = inspected.optJSONObject("job");
                String resultText = finalJob == null ? inspected.toString(2) :
                        "رقم المهمة: " + id + "\nالحالة: " + finalJob.optString("status") +
                        "\nالتفاصيل: " + (finalJob.optJSONObject("result") == null ? finalJob.optString("error") :
                        finalJob.optJSONObject("result").optJSONObject("pageInfo"));
                byte[] image = null;
                if (finalJob != null && finalJob.optJSONObject("result") != null &&
                        finalJob.optJSONObject("result").has("screenshotPath")) {
                    image = requestBytes(base + finalJob.getJSONObject("result").getString("screenshotPath"), secret);
                }
                final byte[] shot = image;
                runOnUiThread(() -> {
                    status.setText(resultText);
                    if (shot != null) screenshot.setImageBitmap(BitmapFactory.decodeByteArray(shot, 0, shot.length));
                });
            } catch (Exception e) {
                showError("فشلت المهمة: " + e.getMessage());
            }
        });
    }

    private void refreshJob() {
        final String base = endpoint.getText().toString().trim().replaceAll("/+$", "");
        final String secret = token.getText().toString().trim();
        final String id = latestJobId;
        if (id == null || base.isEmpty() || secret.isEmpty()) {
            Toast.makeText(this, "لا توجد مهمة سابقة أو بيانات اتصال", Toast.LENGTH_SHORT).show();
            return;
        }
        setBusy("جارٍ تحديث حالة المهمة...");
        io.execute(() -> {
            try {
                JSONObject response = request(base + "/v1/jobs/" + id, secret, "GET", null);
                JSONObject job = response.optJSONObject("job");
                String value = job == null ? response.toString(2) :
                        "رقم المهمة: " + id + "\nالحالة: " + job.optString("status") +
                        "\nالخطأ: " + job.optString("error", "لا يوجد");
                runOnUiThread(() -> status.setText(value));
            } catch (Exception e) { showError("تعذر تحديث الحالة: " + e.getMessage()); }
        });
    }

    private JSONObject request(String address, String secret, String method, String body) throws Exception {
        HttpURLConnection c = (HttpURLConnection) new URL(address).openConnection();
        try {
            c.setRequestMethod(method);
            c.setConnectTimeout(20000);
            c.setReadTimeout(60000);
            c.setRequestProperty("Authorization", "Bearer " + secret);
            c.setRequestProperty("Accept", "application/json");
            if (body != null) {
                c.setDoOutput(true);
                c.setRequestProperty("Content-Type", "application/json; charset=utf-8");
                try (OutputStream out = c.getOutputStream()) { out.write(body.getBytes(StandardCharsets.UTF_8)); }
            }
            int code = c.getResponseCode();
            InputStream in = code >= 200 && code < 300 ? c.getInputStream() : c.getErrorStream();
            String response = readText(in);
            JSONObject json = new JSONObject(response);
            if (code < 200 || code >= 300) throw new IllegalStateException(json.optString("error", "HTTP " + code));
            return json;
        } finally { c.disconnect(); }
    }

    private byte[] requestBytes(String address, String secret) throws Exception {
        HttpURLConnection c = (HttpURLConnection) new URL(address).openConnection();
        try {
            c.setRequestProperty("Authorization", "Bearer " + secret);
            c.setConnectTimeout(15000);
            c.setReadTimeout(30000);
            if (c.getResponseCode() != 200) return null;
            try (InputStream in = c.getInputStream(); ByteArrayOutputStream out = new ByteArrayOutputStream()) {
                byte[] buffer = new byte[8192];
                int n;
                while ((n = in.read(buffer)) > 0 && out.size() < 4 * 1024 * 1024) out.write(buffer, 0, n);
                return out.toByteArray();
            }
        } finally { c.disconnect(); }
    }

    private String readText(InputStream in) throws Exception {
        if (in == null) return "{}";
        try (InputStream input = in; ByteArrayOutputStream out = new ByteArrayOutputStream()) {
            byte[] buffer = new byte[4096]; int n;
            while ((n = input.read(buffer)) > 0 && out.size() < 1024 * 1024) out.write(buffer, 0, n);
            return new String(out.toByteArray(), StandardCharsets.UTF_8);
        }
    }

    private void setBusy(String text) { status.setText(text); }
    private void showError(String message) { runOnUiThread(() -> status.setText(message)); }
    private EditText field(String hint) {
        EditText e = new EditText(this); e.setHint(hint); e.setTextColor(Color.BLACK);
        e.setTextSize(14); e.setGravity(Gravity.RIGHT | Gravity.CENTER_VERTICAL);
        e.setPadding(dp(12), dp(8), dp(12), dp(8)); e.setBackgroundColor(Color.WHITE); return e;
    }
    private void addLabel(LinearLayout parent, String value) {
        TextView t = new TextView(this); t.setText(value); t.setTextColor(NAVY);
        t.setTypeface(null, android.graphics.Typeface.BOLD); t.setTextSize(14);
        parent.addView(t, params(-1, -2, 0, 2, 0, 2));
    }
    private Button button(String value) {
        Button b = new Button(this); b.setText(value); b.setAllCaps(false);
        b.setTextColor(Color.WHITE); b.setBackgroundColor(RED); return b;
    }
    private LinearLayout.LayoutParams params(int w, int h, int l, int t, int r, int b) {
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(w, h);
        p.setMargins(dp(l), dp(t), dp(r), dp(b)); return p;
    }
    private int dp(int value) { return Math.round(value * getResources().getDisplayMetrics().density); }

    @Override protected void onDestroy() {
        io.shutdownNow();
        super.onDestroy();
    }
}

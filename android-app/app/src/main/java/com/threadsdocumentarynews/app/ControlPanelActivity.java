package com.threadsdocumentarynews.app;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.text.TextUtils;
import android.util.Log;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.List;
import java.util.Locale;
import java.util.TimeZone;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * The control panel: one screen that answers "what is the project doing right now", without
 * opening GitHub, the blog or the Actions page one at a time.
 *
 * Everything here is a read. The three tabs are the newsroom state (queue, status, trends), the
 * last blog posts, and the channel's last videos. Nothing is published, edited or deleted from
 * this screen, and no key or token is stored in the app: every source is a public file or feed.
 *
 * The screen is deliberately built in code rather than XML: the rest of the app draws its screens
 * the same way, and a missing resource file is one more thing that can fail a build.
 */
public final class ControlPanelActivity extends Activity {

    private static final String TAG = "WorldNewsControlPanel";

    private static final int BG = 0xFF0B1220;
    private static final int CARD = 0xFF141C2B;
    private static final int CARD_ALT = 0xFF1C2637;
    private static final int INK = 0xFFE8EEF7;
    private static final int MUTED = 0xFF8FA0B5;
    private static final int ACCENT = 0xFF2F8BFF;
    private static final int OK = 0xFF34D399;
    private static final int BAD = 0xFFFF5A5F;

    private static final String RAW = "https://raw.githubusercontent.com/sozanhnedy-bot/-/main/";
    private static final String QUEUE_URL = RAW + "newsroom/queue.json";
    private static final String STATUS_URL = RAW + "data/newsroom-status.json";
    private static final String TOPICS_URL = RAW + "content/topics-log.json";
    private static final String STATS_URL = RAW + "data/blogger-stats.json";
    private static final String FEED_URL =
            "https://ain-alkhabar-news.blogspot.com/feeds/posts/default?alt=json&max-results=10";
    /**
     * The channel the videos tab reads. The RSS feed only accepts a channel id (UC…), never a
     * handle, so this is the one fact that cannot be derived from the rest of the project. While it
     * is empty the tab says so instead of showing a feed from the wrong channel.
     */
    private static final String CHANNEL_ID = "UCMd8ckb4PdeQJI_gCsOB-bQ";
    private static final String CHANNEL_URL =
            "https://www.youtube.com/channel/UCMd8ckb4PdeQJI_gCsOB-bQ";
    private static final String SITE_URL = "https://sozanhnedy-bot.github.io/-/";
    private static final String ACTIONS_URL = "https://github.com/sozanhnedy-bot/-/actions";

    private static final String EXTRA_TAB = "tab";
    private static final int TAB_STATUS = 0;
    private static final int TAB_POSTS = 1;
    private static final int TAB_VIDEOS = 2;

    private final Handler mainHandler = new Handler(Looper.getMainLooper());
    private final ExecutorService executor = Executors.newFixedThreadPool(3);

    private LinearLayout body;
    private final TextView[] tabs = new TextView[3];
    private int tab = TAB_STATUS;
    private boolean loading;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        getWindow().setStatusBarColor(BG);
        getWindow().setNavigationBarColor(BG);
        getWindow().getDecorView().setLayoutDirection(View.LAYOUT_DIRECTION_RTL);

        tab = clampTab(getIntent() == null ? TAB_STATUS : getIntent().getIntExtra(EXTRA_TAB, TAB_STATUS));

        LinearLayout screen = new LinearLayout(this);
        screen.setOrientation(LinearLayout.VERTICAL);
        screen.setBackgroundColor(BG);

        screen.addView(header());
        screen.addView(tabRow());

        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        body = new LinearLayout(this);
        body.setOrientation(LinearLayout.VERTICAL);
        body.setPadding(dp(14), dp(12), dp(14), dp(20));
        scroll.addView(body, new FrameLayout.LayoutParams(-1, -2));
        screen.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1f));

        screen.addView(bottomBar());
        setContentView(screen);

        showTab(tab);
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        if (intent == null) return;
        int requested = clampTab(intent.getIntExtra(EXTRA_TAB, tab));
        if (requested != tab) showTab(requested);
    }

    private static int clampTab(int value) {
        return value < 0 || value > 2 ? TAB_STATUS : value;
    }

    // ---------------------------------------------------------------- chrome

    private View header() {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setPadding(dp(14), dp(14), dp(14), dp(8));

        LinearLayout titles = new LinearLayout(this);
        titles.setOrientation(LinearLayout.VERTICAL);
        TextView title = text("لوحة التحكم", 20, INK, true);
        titles.addView(title);
        TextView sub = text("الموقع والأخبار والفيديوهات في مكان واحد", 12, MUTED, false);
        titles.addView(sub);
        // The two numbers that decide whether an update installs, on screen: versionName and
        // versionCode. Without them «which build is on my phone» is a guess.
        TextView build = text("الإصدار " + versionLine(), 11, MUTED, false);
        titles.addView(build);
        row.addView(titles, new LinearLayout.LayoutParams(0, -2, 1f));

        TextView refresh = text("تحديث", 13, ACCENT, true);
        refresh.setGravity(Gravity.CENTER);
        refresh.setPadding(dp(12), dp(8), dp(12), dp(8));
        refresh.setBackground(round(CARD, 12));
        refresh.setOnClickListener(v -> showTab(tab));
        row.addView(refresh);
        return row;
    }

    /** «1.8.3 (10803)» - the name and the code Android compares, read from the installed package. */
    private String versionLine() {
        try {
            android.content.pm.PackageInfo info = getPackageManager().getPackageInfo(getPackageName(), 0);
            return info.versionName + " (" + info.versionCode + ")";
        } catch (Throwable error) {
            return "";
        }
    }

    private View tabRow() {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setPadding(dp(14), 0, dp(14), dp(10));

        String[] labels = {"الحالة", "المنشورات", "الفيديو"};
        for (int i = 0; i < labels.length; i++) {
            final int index = i;
            TextView chip = text(labels[i], 14, MUTED, false);
            chip.setGravity(Gravity.CENTER);
            chip.setPadding(0, dp(9), 0, dp(9));
            chip.setOnClickListener(v -> showTab(index));
            LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(0, -2, 1f);
            params.setMargins(dp(3), 0, dp(3), 0);
            row.addView(chip, params);
            tabs[i] = chip;
        }
        return row;
    }

    private View bottomBar() {
        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        bar.setBackgroundColor(CARD);
        bar.setPadding(dp(10), dp(10), dp(10), dp(10));

        TextView site = action("افتح الموقع", ACCENT, 0xFF06121F);
        site.setOnClickListener(v -> openUrl(SITE_URL));
        TextView newsroom = action("غرفة الأخبار", CARD_ALT, INK);
        newsroom.setOnClickListener(v -> openUrl(ACTIONS_URL));

        LinearLayout.LayoutParams left = new LinearLayout.LayoutParams(0, dp(46), 1f);
        left.setMargins(0, 0, dp(5), 0);
        LinearLayout.LayoutParams right = new LinearLayout.LayoutParams(0, dp(46), 1f);
        right.setMargins(dp(5), 0, 0, 0);
        bar.addView(site, left);
        bar.addView(newsroom, right);
        return bar;
    }

    private TextView action(String label, int background, int ink) {
        TextView view = text(label, 15, ink, true);
        view.setGravity(Gravity.CENTER);
        view.setBackground(round(background, 12));
        return view;
    }

    // ---------------------------------------------------------------- tabs

    private void showTab(int index) {
        tab = index;
        for (int i = 0; i < tabs.length; i++) {
            if (tabs[i] == null) continue;
            boolean active = i == index;
            tabs[i].setTextColor(active ? ACCENT : MUTED);
            tabs[i].setTypeface(null, active ? Typeface.BOLD : Typeface.NORMAL);
            tabs[i].setBackground(active ? round(CARD, 12) : null);
        }
        if (index == TAB_POSTS) {
            loadPosts();
        } else if (index == TAB_VIDEOS) {
            loadVideos();
        } else {
            loadStatus();
        }
    }

    private void setBody(View view) {
        body.removeAllViews();
        body.addView(view);
    }

    private void showLoading(String message) {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        TextView label = text(message, 14, MUTED, false);
        label.setPadding(dp(4), dp(24), dp(4), dp(8));
        box.addView(label);
        setBody(box);
    }

    private void showError(String message) {
        LinearLayout box = card(CARD, 16);
        box.setPadding(dp(14), dp(16), dp(14), dp(16));
        box.addView(text(message, 14, INK, false));
        TextView retry = text("جرّب تاني", 14, ACCENT, true);
        retry.setPadding(0, dp(12), 0, 0);
        retry.setOnClickListener(v -> showTab(tab));
        box.addView(retry);
        setBody(box);
    }

    // ---------------------------------------------------------------- status tab

    private void loadStatus() {
        showLoading("بيجيب حالة غرفة الأخبار…");
        executor.execute(() -> {
            StatusData data = new StatusData();
            String queueJson = get(QUEUE_URL);
            String statusJson = get(STATUS_URL);
            String topicsJson = get(TOPICS_URL);
            String statsJson = get(STATS_URL);
            if (queueJson == null && statusJson == null) {
                data.error = "مقدرتش أوصل لملفات غرفة الأخبار. اتأكد من النت وجرّب تاني.";
            } else {
                readStatus(statusJson, data);
                readQueue(queueJson, data);
                readTrends(topicsJson, data);
                readVisits(statsJson, data);
            }
            mainHandler.post(() -> {
                if (isFinishing() || tab != TAB_STATUS) return;
                if (data.error != null) {
                    showError(data.error);
                } else {
                    setBody(statusView(data));
                }
            });
        });
    }

    private View statusView(StatusData data) {
        LinearLayout column = new LinearLayout(this);
        column.setOrientation(LinearLayout.VERTICAL);

        column.addView(sectionTitle("غرفة الأخبار"));

        LinearLayout counts = new LinearLayout(this);
        counts.setOrientation(LinearLayout.HORIZONTAL);
        counts.addView(countChip("في الانتظار", data.queued, ACCENT));
        counts.addView(countChip("شغّال", data.running, ACCENT));
        counts.addView(countChip("متعطّل", data.blocked, data.blocked > 0 ? BAD : MUTED));
        counts.addView(countChip("خلص", data.done, OK));
        counts.addView(countChip("فشل", data.failed, data.failed > 0 ? BAD : MUTED));
        column.addView(counts);

        if (data.attention || data.blocked > 0 || data.failed > 0) {
            String reason = data.attentionReason == null || data.attentionReason.trim().isEmpty()
                    ? "في شغل واقف محتاج تدخّل. افتح غرفة الأخبار وشوف السجل."
                    : data.attentionReason;
            column.addView(banner(reason));
        }

        column.addView(sectionTitle("الزيارات"));
        column.addView(visitsCard(data));

        column.addView(sectionTitle("آخر خبر منشور"));
        if (TextUtils.isEmpty(data.lastTitle)) {
            column.addView(emptyCard("مفيش خبر منشور لسه."));
        } else {
            LinearLayout post = card(CARD, 16);
            post.setPadding(dp(14), dp(14), dp(14), dp(14));
            post.addView(text(data.lastTitle, 16, INK, true));
            post.addView(meta(join(" · ", ago(data.lastAt), hostOf(data.lastUrl))));
            post.setOnClickListener(v -> openUrl(data.lastUrl));
            column.addView(post);
        }

        column.addView(sectionTitle("آخر ترند"));
        if (TextUtils.isEmpty(data.trendTitle)) {
            column.addView(emptyCard("مفيش ترند مسجّل لسه."));
        } else {
            LinearLayout trend = card(CARD, 16);
            trend.setPadding(dp(14), dp(14), dp(14), dp(14));
            LinearLayout head = new LinearLayout(this);
            head.setOrientation(LinearLayout.HORIZONTAL);
            head.setGravity(Gravity.CENTER_VERTICAL);
            TextView badge = text(platformLabel(data.trendPlatform), 11, BG, true);
            badge.setGravity(Gravity.CENTER);
            badge.setPadding(dp(8), dp(3), dp(8), dp(3));
            badge.setBackground(round(ACCENT, 20));
            head.addView(badge);
            TextView when = text(join(" · ", data.trendDate, ago(data.trendAt)), 11, MUTED, false);
            LinearLayout.LayoutParams whenParams = new LinearLayout.LayoutParams(-2, -2);
            whenParams.setMargins(dp(8), 0, 0, 0);
            head.addView(when, whenParams);
            trend.addView(head);
            TextView title = text(data.trendTitle, 15, INK, false);
            title.setPadding(0, dp(8), 0, 0);
            trend.addView(title);
            if (!TextUtils.isEmpty(data.trendLink)) {
                trend.setOnClickListener(v -> openUrl(data.trendLink));
                TextView open = text("افتح المصدر", 12, ACCENT, true);
                open.setPadding(0, dp(8), 0, 0);
                trend.addView(open);
            }
            column.addView(trend);
        }

        column.addView(sectionTitle("آخر تحديث"));
        column.addView(meta(join("\n",
                "الطابور: " + ago(data.queueUpdated),
                "الحالة: " + ago(data.statusGenerated),
                "الترندات: " + ago(data.topicsUpdated))));

        return column;
    }


    /**
     * The blog's page views. Blogger's API answers with three totals and nothing else, so the card
     * shows exactly those three and says so out loud: a fourth number here would be invented.
     */
    private View visitsCard(StatusData data) {
        if (!data.visitsLoaded) {
            return emptyCard("أرقام الزيارات لسه مش جاهزة. الملف بيتحدّث لوحده كل ٣ ساعات.");
        }
        LinearLayout box = card(CARD, 16);
        box.setPadding(dp(14), dp(14), dp(14), dp(14));

        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.addView(visitChip("آخر ٧ أيام", data.visits7));
        row.addView(visitChip("آخر ٣٠ يوم", data.visits30));
        row.addView(visitChip("الإجمالي", data.visitsAll));
        box.addView(row);

        if (!TextUtils.isEmpty(data.visitsAt)) {
            TextView when = meta("أرقام بلوجر · " + ago(data.visitsAt));
            when.setPadding(0, dp(10), 0, 0);
            box.addView(when);
        }
        box.addView(meta("بلوجر بيرجّع إجماليات بس: مفيش تفصيل يومي ولا مصادر ولا دول من الـAPI."));
        return box;
    }

    private View visitChip(String label, long value) {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setGravity(Gravity.CENTER);
        box.setBackground(round(CARD_ALT, 14));
        box.setPadding(dp(6), dp(12), dp(6), dp(12));

        TextView number = text(String.format(Locale.US, "%,d", value), 20, INK, true);
        number.setGravity(Gravity.CENTER);
        number.setSingleLine(true);
        box.addView(number);

        TextView name = text(label, 11, MUTED, false);
        name.setGravity(Gravity.CENTER);
        name.setSingleLine(true);
        box.addView(name);

        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(0, -2, 1f);
        params.setMargins(dp(3), 0, dp(3), 0);
        box.setLayoutParams(params);
        return box;
    }

    private void readVisits(String json, StatusData data) {
        if (json == null) {
            Log.i(TAG, "control panel visits: no file");
            return;
        }
        try {
            JSONObject root = new JSONObject(json);
            JSONObject ranges = root.optJSONObject("ranges");
            if (ranges == null) {
                Log.i(TAG, "control panel visits: no ranges in the file");
                return;
            }
            data.visits7 = ranges.optLong("seven_days", 0);
            data.visits30 = ranges.optLong("thirty_days", 0);
            data.visitsAll = ranges.optLong("all_time", 0);
            data.visitsAt = root.optString("generated_at", "");
            data.visitsLoaded = true;
            Log.i(TAG, "control panel visits: 7d=" + data.visits7 + " 30d=" + data.visits30
                    + " all=" + data.visitsAll + " generated=" + data.visitsAt);
        } catch (Exception error) {
            Log.i(TAG, "control panel visits: unreadable file (" + error.getClass().getSimpleName() + ")");
        }
    }

    private View countChip(String label, int value, int colour) {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setGravity(Gravity.CENTER);
        box.setBackground(round(CARD, 14));
        box.setPadding(dp(4), dp(10), dp(4), dp(10));

        TextView number = text(String.valueOf(value), 20, colour, true);
        number.setGravity(Gravity.CENTER);
        box.addView(number);

        TextView name = text(label, 10, MUTED, false);
        name.setGravity(Gravity.CENTER);
        name.setSingleLine(true);
        box.addView(name);

        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(0, -2, 1f);
        params.setMargins(dp(3), 0, dp(3), 0);
        box.setLayoutParams(params);
        return box;
    }

    private View banner(String message) {
        LinearLayout box = card(0xFF3A1519, 16);
        box.setPadding(dp(14), dp(12), dp(14), dp(12));
        TextView label = text("محتاج تدخّل", 13, BAD, true);
        box.addView(label);
        TextView reason = text(message, 13, 0xFFFFD9DB, false);
        reason.setPadding(0, dp(6), 0, 0);
        box.addView(reason);
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, -2);
        params.setMargins(0, dp(10), 0, 0);
        box.setLayoutParams(params);
        return box;
    }

    private void readStatus(String json, StatusData data) {
        if (json == null) return;
        try {
            JSONObject root = new JSONObject(json);
            data.statusGenerated = root.optString("generated_at", "");
            data.attention = root.optBoolean("needs_attention", false);
            data.attentionReason = root.optString("attention_reason_ar", "");
            JSONObject counts = root.optJSONObject("counts");
            if (counts != null) {
                data.queued = counts.optInt("queued", 0);
                data.running = counts.optInt("running", 0);
                data.blocked = counts.optInt("blocked", 0);
                data.done = counts.optInt("done", 0);
                data.failed = counts.optInt("failed", 0);
                data.countsFromStatus = true;
            }
            JSONObject last = root.optJSONObject("last_publication");
            if (last != null) {
                data.lastTitle = last.optString("title", "");
                data.lastUrl = last.optString("url", "");
                data.lastAt = last.optString("published_at", "");
            }
        } catch (Exception ignored) {
            // A malformed status file must not hide the queue counts below.
        }
    }

    private void readQueue(String json, StatusData data) {
        if (json == null) return;
        try {
            JSONObject root = new JSONObject(json);
            data.queueUpdated = root.optString("updated_at", "");
            if (data.countsFromStatus) return;
            JSONArray items = root.optJSONArray("items");
            if (items == null) return;
            for (int i = 0; i < items.length(); i++) {
                JSONObject item = items.optJSONObject(i);
                if (item == null) continue;
                String state = item.optString("state", "");
                if ("queued".equals(state)) data.queued++;
                else if ("running".equals(state)) data.running++;
                else if ("blocked".equals(state)) data.blocked++;
                else if ("done".equals(state)) data.done++;
                else if ("failed".equals(state)) data.failed++;
            }
        } catch (Exception ignored) {
        }
    }

    private void readTrends(String json, StatusData data) {
        if (json == null) return;
        try {
            JSONObject root = new JSONObject(json);
            data.topicsUpdated = root.optString("updated_at", "");
            JSONArray topics = root.optJSONArray("topics");
            if (topics == null || topics.length() == 0) return;
            JSONObject first = topics.optJSONObject(0);
            if (first == null) return;
            data.trendTitle = first.optString("title", "");
            data.trendLink = first.optString("link", "");
            data.trendPlatform = first.optString("platform", "");
            data.trendDate = first.optString("date", "");
            data.trendAt = data.trendDate;
        } catch (Exception ignored) {
        }
    }

    // ---------------------------------------------------------------- posts tab

    private void loadPosts() {
        showLoading("بيجيب آخر المنشورات…");
        executor.execute(() -> {
            List<Post> posts = new ArrayList<>();
            String failure = null;
            String json = get(FEED_URL);
            if (json == null) {
                failure = "مقدرتش أجيب خلاصة المدونة. اتأكد من النت وجرّب تاني.";
            } else {
                try {
                    JSONObject root = new JSONObject(json);
                    JSONObject feed = root.optJSONObject("feed");
                    JSONArray entries = feed == null ? null : feed.optJSONArray("entry");
                    if (entries != null) {
                        for (int i = 0; i < entries.length() && posts.size() < 10; i++) {
                            JSONObject entry = entries.optJSONObject(i);
                            if (entry == null) continue;
                            Post post = new Post();
                            JSONObject title = entry.optJSONObject("title");
                            post.title = title == null ? "" : title.optString("$t", "");
                            post.published = textOf(entry.opt("published"));
                            JSONArray links = entry.optJSONArray("link");
                            if (links != null) {
                                for (int j = 0; j < links.length(); j++) {
                                    JSONObject link = links.optJSONObject(j);
                                    if (link != null && "alternate".equals(link.optString("rel", ""))) {
                                        post.url = link.optString("href", "");
                                        break;
                                    }
                                }
                            }
                            JSONObject content = entry.optJSONObject("content");
                            if (content != null) {
                                post.thumb = firstImage(content.optString("$t", ""));
                            }
                            if (!TextUtils.isEmpty(post.title)) posts.add(post);
                        }
                    }
                } catch (Exception error) {
                    failure = "الخلاصة رجعت بشكل مش مفهوم. جرّب تاني بعد شوية.";
                }
            }
            final String error = failure;
            mainHandler.post(() -> {
                if (isFinishing() || tab != TAB_POSTS) return;
                if (error != null) {
                    showError(error);
                } else if (posts.isEmpty()) {
                    showError("مفيش بوستات في الخلاصة.");
                } else {
                    setBody(listView(posts, "آخر " + posts.size() + " بوست من عين الخبر"));
                }
            });
        });
    }

    private LinearLayout listView(List<Post> posts, String caption) {
        return listView(posts, caption, false);
    }

    /** The same rows; a video row opens the player here instead of handing the link to YouTube. */
    private LinearLayout listView(List<Post> posts, String caption, boolean playInApp) {
        LinearLayout column = new LinearLayout(this);
        column.setOrientation(LinearLayout.VERTICAL);
        column.addView(meta(caption));
        for (Post post : posts) {
            LinearLayout row = card(CARD, 16);
            row.setOrientation(LinearLayout.HORIZONTAL);
            row.setPadding(dp(10), dp(10), dp(10), dp(10));
            row.setGravity(Gravity.CENTER_VERTICAL);

            ImageView thumb = new ImageView(this);
            thumb.setScaleType(ImageView.ScaleType.CENTER_CROP);
            thumb.setBackground(round(CARD_ALT, 12));
            loadThumb(thumb, post.thumb);
            LinearLayout.LayoutParams thumbParams = new LinearLayout.LayoutParams(dp(74), dp(74));
            thumbParams.setMargins(0, 0, dp(10), 0);
            row.addView(thumb, thumbParams);

            LinearLayout texts = new LinearLayout(this);
            texts.setOrientation(LinearLayout.VERTICAL);
            TextView title = text(post.title, 14, INK, false);
            title.setMaxLines(3);
            title.setEllipsize(TextUtils.TruncateAt.END);
            texts.addView(title);
            texts.addView(meta(ago(post.published)));
            row.addView(texts, new LinearLayout.LayoutParams(0, -2, 1f));

            row.setOnClickListener(v -> {
                if (playInApp) startVideo(post.url);
                else openUrl(post.url);
            });
            LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, -2);
            params.setMargins(0, dp(8), 0, 0);
            column.addView(row, params);
        }
        return column;
    }

    // ---------------------------------------------------------------- videos tab

    private void loadVideos() {
        if (TextUtils.isEmpty(CHANNEL_ID)) {
            LinearLayout box = card(CARD, 16);
            box.setPadding(dp(14), dp(16), dp(14), dp(16));
            box.addView(text("شاشة الفيديو مستنية لينك قناة اليوتيوب.", 15, INK, true));
            TextView note = text("RSS بيوتيوب محتاج معرّف القناة نفسه (UC…)، مش الـ@handle. "
                    + "أول ما اللينك يوصل هتتعرض آخر الفيديوهات هنا.", 13, MUTED, false);
            note.setPadding(0, dp(8), 0, 0);
            box.addView(note);
            setBody(box);
            return;
        }
        showLoading("بيجيب آخر فيديوهات القناة…");
        executor.execute(() -> {
            List<Post> videos = new ArrayList<>();
            String xml = get("https://www.youtube.com/feeds/videos.xml?channel_id=" + CHANNEL_ID);
            String failure = null;
            if (xml == null) {
                failure = "مقدرتش أجيب فيديوهات القناة. اتأكد من النت وجرّب تاني.";
            } else {
                videos.addAll(parseFeed(xml));
                if (videos.isEmpty()) failure = "القناة رجعت فاضية أو الخلاصة اتغيرت.";
            }
            final String error = failure;
            mainHandler.post(() -> {
                if (isFinishing() || tab != TAB_VIDEOS) return;
                if (error != null) {
                    showError(error);
                } else {
                    LinearLayout column = listView(videos,
                            "آخر " + videos.size() + " فيديو على القناة", true);
                    TextView open = action("افتح القناة", CARD_ALT, INK);
                    open.setOnClickListener(v -> openUrl(CHANNEL_URL));
                    LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, dp(46));
                    params.setMargins(0, dp(14), 0, 0);
                    column.addView(open, params);
                    setBody(column);
                }
            });
        });
    }

    private List<Post> parseFeed(String xml) {
        List<Post> videos = new ArrayList<>();
        Matcher entries = Pattern.compile("<entry>([\\s\\S]*?)</entry>").matcher(xml);
        while (entries.find() && videos.size() < 10) {
            String entry = entries.group(1);
            Post video = new Post();
            video.title = unescape(firstGroup(entry, "<title[^>]*>([\\s\\S]*?)</title>"));
            video.published = firstGroup(entry, "<published>([^<]+)</published>");
            String id = firstGroup(entry, "<yt:videoId>([^<]+)</yt:videoId>");
            video.thumb = firstGroup(entry, "<media:thumbnail[^>]*url=\"([^\"]+)\"");
            if (!TextUtils.isEmpty(id)) video.url = "https://www.youtube.com/watch?v=" + id;
            if (!TextUtils.isEmpty(video.title)) videos.add(video);
        }
        return videos;
    }

    // ---------------------------------------------------------------- helpers

    private static final class Post {
        String title = "";
        String url = "";
        String thumb = "";
        String published = "";
    }

    private static final class StatusData {
        int queued;
        int running;
        int blocked;
        int done;
        int failed;
        boolean countsFromStatus;
        boolean attention;
        String attentionReason = "";
        String lastTitle = "";
        String lastUrl = "";
        String lastAt = "";
        String trendTitle = "";
        String trendLink = "";
        String trendPlatform = "";
        String trendDate = "";
        String trendAt = "";
        String queueUpdated = "";
        String statusGenerated = "";
        String topicsUpdated = "";
        boolean visitsLoaded;
        long visits7;
        long visits30;
        long visitsAll;
        String visitsAt = "";
        String error;
    }

    private TextView sectionTitle(String label) {
        TextView view = text(label, 14, MUTED, true);
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-2, -2);
        params.setMargins(dp(4), dp(16), dp(4), dp(8));
        view.setLayoutParams(params);
        return view;
    }

    private TextView meta(String label) {
        TextView view = text(label, 12, MUTED, false);
        view.setLineSpacing(dp(2), 1f);
        return view;
    }

    private View emptyCard(String label) {
        LinearLayout box = card(CARD, 16);
        box.setPadding(dp(14), dp(14), dp(14), dp(14));
        box.addView(text(label, 13, MUTED, false));
        return box;
    }

    private TextView text(String value, float size, int colour, boolean bold) {
        TextView view = new TextView(this);
        view.setText(value);
        view.setTextSize(size);
        view.setTextColor(colour);
        view.setGravity(Gravity.START);
        if (bold) view.setTypeface(null, Typeface.BOLD);
        return view;
    }

    private LinearLayout card(int colour, int radiusDp) {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setBackground(round(colour, radiusDp));
        return box;
    }

    private GradientDrawable round(int colour, int radiusDp) {
        GradientDrawable shape = new GradientDrawable();
        shape.setColor(colour);
        shape.setCornerRadius(dp(radiusDp));
        return shape;
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    /** Opens the in-app player for this video. Nothing is fetched before the tap. */
    private void startVideo(String url) {
        String id = videoIdOf(url);
        if (TextUtils.isEmpty(id)) {
            openUrl(url);
            return;
        }
        android.util.Log.i("WorldNewsControlPanel", "control panel video: open id=" + id);
        try {
            startActivity(new Intent(this, VideoPlayerActivity.class)
                    .putExtra(VideoPlayerActivity.EXTRA_ID, id));
        } catch (Exception error) {
            openUrl(url);
        }
    }

    /** The id out of watch?v=… or youtu.be/…; empty when the link carries none. */
    static String videoIdOf(String url) {
        if (url == null) return "";
        String value = url.trim();
        int watch = value.indexOf("watch?v=");
        if (watch >= 0) {
            String rest = value.substring(watch + 8);
            int cut = rest.indexOf('&');
            return cut > 0 ? rest.substring(0, cut) : rest;
        }
        int shortLink = value.indexOf("youtu.be/");
        if (shortLink >= 0) {
            String rest = value.substring(shortLink + 9);
            int cut = rest.indexOf('?');
            return cut > 0 ? rest.substring(0, cut) : rest;
        }
        int embed = value.indexOf("/embed/");
        if (embed >= 0) {
            String rest = value.substring(embed + 7);
            int cut = rest.indexOf('?');
            return cut > 0 ? rest.substring(0, cut) : rest;
        }
        return "";
    }

    private void openUrl(String url) {
        if (TextUtils.isEmpty(url)) return;
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url)));
        } catch (Exception error) {
            android.widget.Toast.makeText(this, "مقدرتش أفتح اللينك ده.",
                    android.widget.Toast.LENGTH_SHORT).show();
        }
    }

    private void loadThumb(final ImageView view, final String url) {
        if (TextUtils.isEmpty(url)) return;
        executor.execute(() -> {
            Bitmap bitmap = downloadBitmap(url);
            if (bitmap == null) return;
            mainHandler.post(() -> {
                if (!isFinishing()) view.setImageBitmap(bitmap);
            });
        });
    }

    private Bitmap downloadBitmap(String address) {
        HttpURLConnection connection = null;
        try {
            connection = (HttpURLConnection) new URL(address).openConnection();
            connection.setConnectTimeout(10000);
            connection.setReadTimeout(15000);
            connection.setRequestProperty("User-Agent", "WorldNewsEditor/1.8");
            if (connection.getResponseCode() != 200) return null;
            try (InputStream input = connection.getInputStream()) {
                return BitmapFactory.decodeStream(input);
            }
        } catch (Exception error) {
            return null;
        } finally {
            if (connection != null) connection.disconnect();
        }
    }

    /** A GET with a timeout, returning null instead of throwing: every caller has a fallback line. */
    private String get(String address) {
        HttpURLConnection connection = null;
        try {
            connection = (HttpURLConnection) new URL(address).openConnection();
            connection.setConnectTimeout(12000);
            connection.setReadTimeout(15000);
            connection.setRequestProperty("User-Agent", "WorldNewsEditor/1.8");
            connection.setRequestProperty("Accept", "*/*");
            connection.setInstanceFollowRedirects(true);
            if (connection.getResponseCode() != 200) return null;
            try (InputStream input = connection.getInputStream()) {
                ByteArrayOutputStream buffer = new ByteArrayOutputStream();
                byte[] chunk = new byte[8192];
                int read;
                while ((read = input.read(chunk)) != -1) buffer.write(chunk, 0, read);
                return new String(buffer.toByteArray(), StandardCharsets.UTF_8);
            }
        } catch (Exception error) {
            return null;
        } finally {
            if (connection != null) connection.disconnect();
        }
    }

    private static String firstGroup(String source, String pattern) {
        Matcher matcher = Pattern.compile(pattern).matcher(source);
        return matcher.find() ? matcher.group(1) : "";
    }

    private static String firstImage(String html) {
        Matcher matcher = Pattern.compile("<img[^>]+src=\"([^\"]+)\"").matcher(html);
        return matcher.find() ? unescape(matcher.group(1)) : "";
    }

    private static String unescape(String value) {
        if (value == null) return "";
        return value.replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", "\"")
                .replace("&#39;", "'").replace("&apos;", "'").replace("&amp;", "&");
    }

    private static String hostOf(String url) {
        if (TextUtils.isEmpty(url)) return "";
        try {
            String host = new URL(url).getHost();
            return host == null ? "" : host.replace("www.", "");
        } catch (Exception error) {
            return "";
        }
    }

    private static String platformLabel(String platform) {
        if (platform == null) return "?";
        switch (platform) {
            case "blog": return "المدونة";
            case "x": return "X";
            case "facebook": return "فيسبوك";
            case "youtube": return "يوتيوب";
            default: return platform;
        }
    }

    private static String join(String separator, String... parts) {
        StringBuilder out = new StringBuilder();
        for (String part : parts) {
            if (part == null || part.trim().isEmpty()) continue;
            if (out.length() > 0) out.append(separator);
            out.append(part.trim());
        }
        return out.toString();
    }

    /**
     * Arabic for "how long ago". A timestamp that cannot be parsed says so instead of claiming
     * "now", which is the one answer that would be wrong in a way he cannot see.
     */
    private static String ago(String iso) {
        if (TextUtils.isEmpty(iso)) return "";
        long then = parseTime(iso);
        if (then <= 0) return iso;
        long seconds = Math.max(0, (System.currentTimeMillis() - then) / 1000L);
        if (seconds < 60) return "دلوقتي";
        long minutes = seconds / 60;
        if (minutes < 60) return "منذ " + arabicCount(minutes, "دقيقة", "دقيقتين", "دقايق");
        long hours = minutes / 60;
        if (hours < 24) return "منذ " + arabicCount(hours, "ساعة", "ساعتين", "ساعات");
        long days = hours / 24;
        if (days < 30) return "منذ " + arabicCount(days, "يوم", "يومين", "أيام");
        SimpleDateFormat format = new SimpleDateFormat("d MMM yyyy", new Locale("ar"));
        return format.format(new Date(then));
    }

    /**
     * One, two and many: "منذ دقيقة" and "منذ ساعتين" already carry the number, so prefixing it
     * again would read "منذ 2 ساعتين".
     */
    private static String arabicCount(long value, String one, String two, String many) {
        if (value == 1) return one;
        if (value == 2) return two;
        if (value <= 10) return value + " " + many;
        return value + " " + one;
    }

    /** A Blogger feed field is an object with a $t inside it; RSS gives a plain string. */
    private static String textOf(Object value) {
        if (value instanceof JSONObject) return ((JSONObject) value).optString("$t", "");
        return value == null ? "" : String.valueOf(value);
    }

    private static long parseTime(String value) {
        String[] patterns = {"yyyy-MM-dd'T'HH:mm:ss.SSSXXX", "yyyy-MM-dd'T'HH:mm:ssXXX",
                "yyyy-MM-dd'T'HH:mm:ss.SSS'Z'", "yyyy-MM-dd'T'HH:mm:ss'Z'", "yyyy-MM-dd"};
        for (String pattern : patterns) {
            try {
                SimpleDateFormat format = new SimpleDateFormat(pattern, Locale.US);
                if (pattern.endsWith("'Z'")) format.setTimeZone(TimeZone.getTimeZone("UTC"));
                Date date = format.parse(value);
                if (date != null) return date.getTime();
            } catch (Exception ignored) {
            }
        }
        return -1;
    }

    @Override
    protected void onDestroy() {
        super.onDestroy();
        executor.shutdownNow();
    }
}

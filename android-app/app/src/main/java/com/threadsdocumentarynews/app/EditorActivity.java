package com.threadsdocumentarynews.app;

import android.app.Activity;
import android.content.Intent;
import android.content.pm.ActivityInfo;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Bundle;
import android.os.Environment;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.HorizontalScrollView;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.SeekBar;
import android.widget.TextView;
import android.widget.VideoView;

import androidx.media3.effect.CanvasOverlay;

import java.io.File;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/**
 * Landscape editor shell, built to the shape he sent: top bar with the project name, the format
 * and export; a library on the right with a section strip and a grid of preset tiles; the 9:16
 * preview in the middle carrying the same card the export draws; properties on the left; and the
 * timeline strip underneath with a ruler, four tracks and the tool row.
 *
 * Step 1. Everything that cannot change the export yet is drawn inert and says so when tapped,
 * rather than looking live. The export button builds exactly the request the studio screen builds
 * and runs it through the same coordinator, so the working path is untouched.
 */
public final class EditorActivity extends Activity {

    private static final int PICK_MEDIA = 7301;
    private static final int BG = 0xFF171717;
    private static final int CHROME = 0xFF1D1D1D;
    private static final int PANEL = 0xFF1E1E1E;
    private static final int EDGE = 0xFF2B2B2B;
    private static final int INERT = 0xFF262626;
    private static final int WHITE = 0xFFF2F2F2;
    private static final int MUTED = 0xFF9A9A9A;
    private static final int GOLD = 0xFF0A84FF;
    private static final int GREEN = 0xFF0A84FF;
    private static final int DARK = 0xFF0A0A0A;
    private static final int RED = Color.rgb(226, 90, 90);

    private static final String[] SECTIONS = {"وسائط", "الشات", "أدوات AI", "صوتيات", "نصوص", "تأثيرات", "فلاتر", "ضبط", "قوالب", "إعدادات"};
    /** What each library section holds, in his own naming. Items are listed now, wired later. */
    private static final String[][] SECTION_ITEMS = {
            {"فيديو افتتاحي", "صورة غلاف", "فيديو ختامي"},
            {"موسيقى خلفية", "تعليق صوتي", "مؤثر صوتي"},
            {"عنوان رئيسي", "عنوان فرعي", "كابشن"},
            {"زوم", "توهج", "سينمائي"},
            {"سريع", "تلاشي", "زوم"},
            {"قلب", "نار", "اشتراك"},
            {"تريند وثائقي", "ديني"},
    };
    private static final String[] PRESETS = {"عنوان رئيسي", "عنوان فرعي", "بطاقة اقتباس", "ملاحظة سريعة", "توهج خلفي", "بطاقة عيد ميلاد"};
    private static final String[] PRESET_LENGTHS = {"0:12", "0:06", "0:09", "0:11", "0:08", "0:10"};
    private static final String[] SLIDERS = {"الحجم", "الحدود", "الظل", "التمويه", "العتامة", "سرعة الحركة", "تمويه الحركة"};
    private static final String[] MOTION = {"دخول", "ثابت", "خروج"};
    private static final String[] TOOLS = {"تحرير", "الصوت", "السرعة", "الفلاتر", "تعديل", "حذف"};
    /** One grade, applied as a single filter string so the export and the preview agree. */
    private static final String CINEMATIC_FILTER =
            "eq=contrast=1.08:saturation=1.15:brightness=-0.02,colorbalance=rs=0.03:bs=-0.03";
    private static final String[] TRACKS = {"فيديو", "نص", "صوت", "تأثيرات"};

    private final List<Uri> clips = new ArrayList<>();
    /** One entry per clip, in the same order as clips. These are the values the export reads. */
    private final List<Long> clipDurations = new ArrayList<>();
    private final List<Long> clipStarts = new ArrayList<>();
    private final List<Float> clipZooms = new ArrayList<>();
    private final List<String> clipFilters = new ArrayList<>();
    private Uri narrationUri, musicUri;
    private Uri stickerUri;
    private android.graphics.Bitmap stickerBitmap;
    private float stickerX = 0.5f, stickerY = 0.5f, stickerScale = 0f;
    private int paletteIndex = 1;
    private boolean breakingNews = true;
    private LinearLayout libraryControls;
    private TextView chatLog;
    private String currentSection = "وسائط";
    private static final int MEDIA_GRID_ID = 0x7f0f0001;
    private final java.util.ArrayDeque<String[]> history = new java.util.ArrayDeque<>();
    private final java.util.ArrayDeque<String[]> redoStack = new java.util.ArrayDeque<>();
    private final List<Float> clipRotations = new ArrayList<>();
    private final List<Float> clipBrightness = new ArrayList<>();
    private final List<Float> clipContrast = new ArrayList<>();
    private final List<Float> clipSaturation = new ArrayList<>();
    private int defaultClipSeconds = 5;
    private List<Long> undoDurations, undoStarts;
    private List<Float> undoZooms;
    private List<String> undoFilters;
    private FrameLayout previewFrame;
    private String lowerThird = "";
    private VideoView previewVideo;
    private ImageView previewStill;
    private CardOverlayView cardOverlay;
    private TextView statusText, timeReadout, libraryBody, clipCount;
    private boolean exporting;
    private Uri lastExportUri;
    private TextView shareButton;
    /** The export size the presets write and the request reads. */
    private int outputW = 1080, outputH = 1920;
    private int selectedClip = -1;
    private LinearLayout clipRow;
    private TextView infoLine, formatChip;

    private String headline = "أخبار العالم";
    private final String caption = "";
    private String ticker = "آخر التطورات  |  أخبار العالم";

    @Override protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setRequestedOrientation(ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE);
        getWindow().setStatusBarColor(BG);
        getWindow().setNavigationBarColor(BG);
        getWindow().getDecorView().setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        setTitle("مشروعي - تريند وثائقي");
        buildUi();
    }

    private void buildUi() {
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(BG);
        root.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        root.addView(buildTopBar(), new LinearLayout.LayoutParams(-1, 0, 0.089f));

        LinearLayout columns = new LinearLayout(this);
        columns.setOrientation(LinearLayout.HORIZONTAL);
        columns.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        columns.setPadding(dp(6), dp(5), dp(6), dp(5));
        columns.addView(buildLibrary(), new LinearLayout.LayoutParams(0, -1, 1.00f));
        columns.addView(buildPreviewColumn(), new LinearLayout.LayoutParams(0, -1, 3.00f));
        columns.addView(buildProperties(), new LinearLayout.LayoutParams(0, -1, 1.10f));
        root.addView(columns, new LinearLayout.LayoutParams(-1, 0, 0.591f));

        root.addView(buildTimeline(), new LinearLayout.LayoutParams(-1, 0, 0.320f));
        setContentView(root);
        status("جاهز. اختر وسائط ثم اضغط تصدير.");
    }

    private LinearLayout buildTopBar() {
        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        bar.setGravity(Gravity.CENTER_VERTICAL);
        bar.setBackgroundColor(CHROME);
        bar.setPadding(dp(8), 0, dp(8), 0);

        Button back = inert("‹", 12);
        back.setOnClickListener(v -> finish());
        bar.addView(back, new LinearLayout.LayoutParams(dp(34), dp(32)));

        // The studio is still one tap away: the editor opens the app now, but the old screen has the
        // licence notices and the other tools, so it must stay reachable.
        Button studio = new Button(this);
        studio.setText("الاستوديو");
        studio.setAllCaps(false);
        studio.setTextColor(WHITE);
        studio.setTextSize(11);
        studio.setBackground(round(INERT, 8));
        studio.setOnClickListener(v -> startActivity(new Intent(EditorActivity.this, PortalActivity.class)));
        LinearLayout.LayoutParams studioParams = new LinearLayout.LayoutParams(dp(84), dp(30));
        studioParams.setMargins(0, 0, dp(6), 0);
        bar.addView(studio, studioParams);

        TextView title = new TextView(this);
        title.setText("مشروعي - تريند وثائقي");
        title.setTextColor(WHITE);
        title.setTextSize(17);
        title.setGravity(Gravity.CENTER_VERTICAL);
        LinearLayout.LayoutParams titleParams = new LinearLayout.LayoutParams(0, -1, 1f);
        titleParams.setMargins(dp(8), 0, dp(8), 0);
        bar.addView(title, titleParams);

        TextView format = new TextView(this);
        formatChip = format;
        format.setText(outputW + "×" + outputH + "   30fps");
        format.setTextColor(MUTED);
        format.setTextSize(13);
        format.setGravity(Gravity.CENTER);
        format.setBackground(round(INERT, 8));
        format.setPadding(dp(8), 0, dp(8), 0);
        bar.addView(format, new LinearLayout.LayoutParams(-2, dp(28)));

        Button export = new Button(this);
        export.setText("تصدير");
        export.setAllCaps(false);
        export.setTextColor(DARK);
        export.setTextSize(15);
        export.setBackground(round(GREEN, 9));
        export.setOnClickListener(v -> export());
        LinearLayout.LayoutParams exportParams = new LinearLayout.LayoutParams(dp(88), dp(34));
        exportParams.setMargins(dp(10), 0, 0, 0);
        bar.addView(export, exportParams);
        return bar;
    }

    private LinearLayout buildLibrary() {
        LinearLayout panel = card();
        panel.setOrientation(LinearLayout.HORIZONTAL);

        LinearLayout strip = new LinearLayout(this);
        strip.setOrientation(LinearLayout.VERTICAL);
        strip.setBackground(round(CHROME, 9));
        for (String section : SECTIONS) {
            Button icon = inert(section, 10);
            final String name = section;
            icon.setOnClickListener(v -> showSection(name));
            LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(-1, 0, 1f);
            p.setMargins(dp(3), dp(3), dp(3), dp(3));
            strip.addView(icon, p);
        }
        panel.addView(strip, new LinearLayout.LayoutParams(dp(64), -1));

        LinearLayout body = new LinearLayout(this);
        body.setOrientation(LinearLayout.VERTICAL);
        body.setPadding(dp(6), 0, dp(6), 0);
        Button pick = new Button(this);
        pick.setText("اختيار صور وفيديوهات");
        pick.setAllCaps(false);
        pick.setTextColor(DARK);
        pick.setTextSize(13);
        pick.setBackground(round(GOLD, 9));
        pick.setOnClickListener(v -> openPicker());
        body.addView(pick, new LinearLayout.LayoutParams(-1, dp(32)));

        clipCount = new TextView(this);
        clipCount.setTextColor(GOLD);
        clipCount.setTextSize(13);
        body.addView(clipCount);

        ScrollView scroll = new ScrollView(this);
        LinearLayout content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        libraryBody = new TextView(this);
        libraryBody.setTextColor(MUTED);
        libraryBody.setTextSize(13);
        content.addView(libraryBody);
        libraryControls = new LinearLayout(this);
        libraryControls.setOrientation(LinearLayout.VERTICAL);
        content.addView(libraryControls);
        scroll.addView(content);
        body.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1f));
        panel.addView(body, new LinearLayout.LayoutParams(0, -1, 1f));
        showSection("الوسائط");
        return panel;
    }

    private LinearLayout buildPresetGrid() {
        LinearLayout grid = new LinearLayout(this);
        grid.setOrientation(LinearLayout.VERTICAL);
        grid.setPadding(0, dp(6), 0, 0);
        for (int row = 0; row < PRESETS.length; row += 2) {
            LinearLayout line = new LinearLayout(this);
            line.setOrientation(LinearLayout.HORIZONTAL);
            for (int col = 0; col < 2 && row + col < PRESETS.length; col++) {
                final String preset = PRESETS[row + col];
                FrameLayout tile = new FrameLayout(this);
                tile.setBackground(round(Color.rgb(38 + row * 8, 44 + row * 4, 58), 8));
                TextView name = new TextView(this);
                name.setText(preset);
                name.setTextColor(WHITE);
                name.setTextSize(13);
                name.setGravity(Gravity.CENTER);
                tile.addView(name, new FrameLayout.LayoutParams(-1, -1));
                TextView badge = new TextView(this);
                badge.setText(PRESET_LENGTHS[row + col]);
                badge.setTextColor(WHITE);
                badge.setTextSize(9);
                badge.setGravity(Gravity.CENTER);
                badge.setBackground(round(Color.argb(180, 0, 0, 0), 5));
                FrameLayout.LayoutParams badgeParams = new FrameLayout.LayoutParams(dp(38), dp(16));
                badgeParams.gravity = Gravity.BOTTOM | Gravity.START;
                badgeParams.setMargins(dp(4), 0, 0, dp(4));
                tile.addView(badge, badgeParams);
                tile.setOnClickListener(v -> status("قالب «" + preset + "» ظاهر هنا، ولسه مش مربوط بالتصدير."));
                LinearLayout.LayoutParams tileParams = new LinearLayout.LayoutParams(0, dp(64), 1f);
                tileParams.setMargins(dp(3), dp(3), dp(3), dp(3));
                line.addView(tile, tileParams);
            }
            grid.addView(line);
        }
        return grid;
    }

    private void showSection(String section) {
        if (libraryControls == null) return;
        currentSection = section;
        libraryControls.removeAllViews();
        libraryBody.setText("");
        if ("وسائط".equals(section)) {
            updateLibrary();
            TextView imageHead = new TextView(this);
            imageHead.setText("اعمل صورة بكلامك");
            imageHead.setTextColor(MUTED);
            imageHead.setTextSize(13);
            libraryControls.addView(imageHead);
            final android.widget.EditText promptField = new android.widget.EditText(this);
            promptField.setHint("اكتب الصورة اللي عايزها");
            promptField.setTextColor(WHITE);
            promptField.setHintTextColor(MUTED);
            promptField.setTextSize(14);
            promptField.setSingleLine(true);
            promptField.setBackground(round(INERT, 10));
            libraryControls.addView(promptField, new LinearLayout.LayoutParams(-1, dp(36)));
            addPickRow("اعمل الصورة", () -> generateImage(promptField.getText().toString()), "");
        } else if ("الشات".equals(section)) {
            libraryBody.setText("اكتب اللي عايزه: صورة، سكريبت، ولا بوست. النشر من التطبيق لسه مش متاح.");
            chatLog = new TextView(this);
            chatLog.setTextColor(WHITE);
            chatLog.setTextSize(13);
            chatLog.setLineSpacing(dp(3), 1f);
            chatLog.setTextIsSelectable(true);
            libraryControls.addView(chatLog);
            final android.widget.EditText chatField = new android.widget.EditText(this);
            chatField.setHint("اعمل لي سكريبت عن…");
            chatField.setTextColor(WHITE);
            chatField.setHintTextColor(MUTED);
            chatField.setTextSize(14);
            chatField.setSingleLine(false);
            chatField.setMaxLines(3);
            chatField.setBackground(round(INERT, 10));
            libraryControls.addView(chatField, new LinearLayout.LayoutParams(-1, dp(52)));
            addPickRow("ابعت", () -> routeChat(chatField.getText().toString()), "");
        } else if ("أدوات AI".equals(section)) {
            showSection("الشات");
        } else if ("فلاتر".equals(section)) {
            showSection("تأثيرات");
        } else if ("ضبط".equals(section)) {
            libraryBody.setText("ضبط المقطع المتحدد: الإضاءة والتضاد والتشبع. كل رقم بيتكتب في التصدير.");
            addPickRow("الإضاءة +", () -> adjustSelected(0, 0.05f), "");
            addPickRow("الإضاءة −", () -> adjustSelected(0, -0.05f), "");
            addPickRow("التضاد +", () -> adjustSelected(1, 0.05f), "");
            addPickRow("التضاد −", () -> adjustSelected(1, -0.05f), "");
            addPickRow("التشبع +", () -> adjustSelected(2, 0.05f), "");
            addPickRow("التشبع −", () -> adjustSelected(2, -0.05f), "");
            addPickRow("رجّع الضبط", () -> resetAdjust(), "");
        } else if ("إعدادات".equals(section)) {
            libraryBody.setText("المقاس الافتراضي ومدة المقطع الافتراضية. الفيديوهات بتتحفظ في الاستوديو، مجلد World News.");
            addPickRow("مدة المقطع الافتراضية +", () -> { defaultClipSeconds = Math.min(15, defaultClipSeconds + 1); showSection("إعدادات"); }, "");
            addPickRow("مدة المقطع الافتراضية −", () -> { defaultClipSeconds = Math.max(2, defaultClipSeconds - 1); showSection("إعدادات"); }, "");
            addPickRow("المدة الافتراضية: " + defaultClipSeconds + " ثانية", () -> { }, "");
        } else if ("نصوص".equals(section)) {
            libraryBody.setText("النص اللي بيتكتب هنا هو اللي بيطلع في الفيديو.");
            addTextField("العنوان", headline, v -> headline = v);
            addTextField("السطر التحتي", lowerThird, v -> lowerThird = v);
            addTextField("الشريط السفلي", ticker, v -> ticker = v);
        } else if ("صوتيات".equals(section)) {
            libraryBody.setText("التعليق الصوتي والموسيقى من ملفات الهاتف، ونفس المسار اللي في الاستوديو.");
            addPickRow("اختار التعليق الصوتي", () -> pickAudio(1), narrationUri == null ? "مفيش تعليق" : "التعليق متحدد");
            addPickRow("اختار الموسيقى", () -> pickAudio(2), musicUri == null ? "مفيش موسيقى" : "الموسيقى متحددة");
        } else if ("تأثيرات".equals(section)) {
            libraryBody.setText("الفلاتر دي متجمعة في المحرك نفسه، وبتتطبق على المقطع المتحدد.");
            final String[] names = {"بدون", "eq", "hue", "curves", "vignette", "colorbalance"};
            for (String name : names) {
                addPickRow(name, () -> setClipFilter("بدون".equals(name) ? null : name), "");
            }
            addPickRow("دوران +15°", () -> rotateSelected(15f), "");
            addPickRow("دوران −15°", () -> rotateSelected(-15f), "");
            addPickRow("دوران صفر", () -> rotateSelected(-999f), "");
        } else if ("قوالب".equals(section)) {
            libraryBody.setText("القالب بيغير الكارت اللي بيطلع في الفيديو: الألوان وشكل الخبر.");
            final String[] palettes = {"أحمر + أبيض + كحلي", "أسود + أبيض", "أخضر + أبيض", "أزرق + أبيض"};
            for (int p = 0; p < palettes.length; p++) {
                final int choice = p;
                addPickRow(palettes[p], () -> { paletteIndex = choice; status("القالب بقى «" + palettes[choice] + "»."); }, "");
            }
            addPickRow(breakingNews ? "خبر عاجل: مفعّل" : "خبر عاجل: مقفول",
                    () -> { breakingNews = !breakingNews; showSection("قوالب"); }, "");
            libraryBody.setText("القالب بيغير الكارت. والملصق بيتحط على الكارت في مكان ومقاس ثابتين على النسبة، فلو غيرت المقاس يفضل مكانه صح.");
            addPickRow(stickerUri == null ? "اختار ملصق" : "الملصق متحدد · اختار غيره",
                    () -> pickSticker(), "");
            if (stickerUri != null) {
                addPickRow("أكبر", () -> nudgeSticker(0f, 0f, 0.05f), "");
                addPickRow("أصغر", () -> nudgeSticker(0f, 0f, -0.05f), "");
                addPickRow("يمين", () -> nudgeSticker(0.05f, 0f, 0f), "");
                addPickRow("شمال", () -> nudgeSticker(-0.05f, 0f, 0f), "");
                addPickRow("فوق", () -> nudgeSticker(0f, -0.05f, 0f), "");
                addPickRow("تحت", () -> nudgeSticker(0f, 0.05f, 0f), "");
                addPickRow("مسح الملصق", () -> {
                    stickerUri = null; stickerScale = 0f;
                    if (stickerBitmap != null) { stickerBitmap.recycle(); stickerBitmap = null; }
                    showSection("قوالب");
                    if (cardOverlay != null) cardOverlay.invalidate();
                }, "");
            }
        } else if ("انتقالات".equals(section)) {
            libraryBody.setText("الانتقالات لسه مش في البناء ده. مش هنحط زرار مش شغال.");
        } else {
            libraryBody.setText("«" + section + "» لسه مش متفعّل.");
        }
    }

    private void addTextField(String label, String value, java.util.function.Consumer<String> onChange) {
        TextView head = new TextView(this);
        head.setText(label);
        head.setTextColor(MUTED);
        head.setTextSize(10);
        libraryControls.addView(head);
        android.widget.EditText field = new android.widget.EditText(this);
        field.setText(value);
        field.setTextColor(WHITE);
        field.setTextSize(11);
        field.setSingleLine(true);
        field.setBackground(round(INERT, 10));
        field.addTextChangedListener(new android.text.TextWatcher() {
            @Override public void beforeTextChanged(CharSequence c, int a, int b, int d) { }
            @Override public void onTextChanged(CharSequence c, int a, int b, int d) { }
            @Override public void afterTextChanged(android.text.Editable e) {
                onChange.accept(e.toString());
                if (cardOverlay != null) cardOverlay.invalidate();
            }
        });
        libraryControls.addView(field, new LinearLayout.LayoutParams(-1, dp(34)));
    }

    private void addPickRow(String label, Runnable action, String note) {
        Button b = new Button(this);
        b.setText(note == null || note.isEmpty() ? label : label + " · " + note);
        b.setAllCaps(false);
        b.setTextColor(WHITE);
        b.setTextSize(12);
        b.setBackground(round(INERT, 7));
        b.setOnClickListener(v -> action.run());
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, dp(32));
        lp.setMargins(0, dp(2), 0, dp(2));
        libraryControls.addView(b, lp);
    }

    private void chatAppend(String line) {
        if (chatLog == null) return;
        String previous = chatLog.getText() == null ? "" : chatLog.getText().toString();
        chatLog.setText(previous.isEmpty() ? line : previous + "\n\n" + line);
    }

    /**
     * The chat is a router, not an assistant: the verb decides the action, and anything it cannot
     * place gets one short question back instead of a guess.
     */
    private void routeChat(String raw) {
        final String text = raw == null ? "" : raw.trim();
        if (text.isEmpty()) {
            status("اكتب طلبك الأول.");
            return;
        }
        String lower = text.toLowerCase(Locale.ROOT);
        if (lower.contains("صورة") || lower.contains("صور") || lower.contains("ارسم")) {
            chatAppend("• " + text);
            chatAppend("بجيب الصورة…");
            generateImage(text);
            return;
        }
        if (lower.contains("سكريبت") || lower.contains("سيناريو")) {
            chatAppend("• " + text);
            runChatAction(1, text);
            return;
        }
        if (lower.contains("بوست") || lower.contains("منشور")) {
            chatAppend("• " + text);
            // A post in his voice is published as fact, so it needs a source in his own message.
            // Without one the app asks instead of writing a confident paragraph with numbers in it
            // that nobody checked.
            if (!hasSource(text)) {
                chatAppend("عندك مصدر للخبر ده؟ ابعته (لينك أو نص الخبر) وأنا أكتب البوست منه. "
                        + "من غير مصدر مش هكتب أرقام أو تفاصيل.");
                return;
            }
            runChatAction(2, text);
            return;
        }
        if (lower.contains("تراجع") || lower.contains("الغاء") || lower.contains("إلغاء")) {
            chatAppend("• " + text);
            undoEdits();
            return;
        }
        if (lower.contains("نشر") || lower.contains("انشر")) {
            chatAppend("• " + text);
            chatAppend("النشر من التطبيق لسه مش متاح. أقدر أعملك البوست جاهز وتنشره بنفسك.");
            return;
        }
        chatAppend("• " + text);
        if (runEditCommand(text)) return;
        chatAppend("عايز إيه بالظبط: صورة، سكريبت، بوست، ولا تعديل على الفيديو؟");
    }

    /**
     * The chat as a command surface: these verbs change the clip model, which is what the export
     * reads, so the answer is a list of what changed rather than advice.
     */
    private boolean runEditCommand(String text) {
        String lower = text.toLowerCase(Locale.ROOT);
        if (clips.isEmpty()) {
            chatAppend("التايم لاين فاضي. ضيف صورة أو فيديو الأول وأنا أعدله.");
            return true;
        }
        List<String> changes = new ArrayList<>();
        snapshotForUndo();
        if (lower.contains("سينمائي") || lower.contains("سينمائية") || lower.contains("درجة لون")) {
            for (int i = 0; i < clips.size(); i++) clipFilters.set(i, CINEMATIC_FILTER);
            changes.add("تدرج لوني سينمائي على " + clips.size() + " مقاطع");
        }
        if (lower.contains("زوم") || lower.contains("تكبير") || lower.contains("قرب")) {
            for (int i = 0; i < clips.size(); i++) {
                clipZooms.set(i, Math.min(3f, clipZooms.get(i) * 1.2f));
            }
            changes.add("زوم 1.2x على كل المقاطع");
        }
        if (lower.contains("سرّع") || lower.contains("اسرع") || lower.contains("أسرع")) {
            for (int i = 0; i < clips.size(); i++) clipDurations.set(i, Math.max(1000L, Math.round(secondsOf(i) * 0.8f)));
            changes.add("قصّرت كل مقطع 20% فبقى الإيقاع أسرع");
        }
        if (lower.contains("بطّئ") || lower.contains("ابطأ") || lower.contains("أبطأ") || lower.contains("هادي")) {
            for (int i = 0; i < clips.size(); i++) clipDurations.set(i, Math.min(30000L, Math.round(secondsOf(i) * 1.25f)));
            changes.add("طوّلت كل مقطع 25% فبقى الإيقاع أهدى");
        }
        if (lower.contains("قص") || lower.contains("اقطع")) {
            for (int i = 0; i < clips.size(); i++) clipDurations.set(i, Math.max(1000L, secondsOf(i) - 1000L));
            changes.add("قصيت ثانية من كل مقطع");
        }
        if (changes.isEmpty()) {
            undoDurations = undoStarts = null; undoZooms = null; undoFilters = null;
            return false;
        }
        renderClips();
        StringBuilder answer = new StringBuilder("عملت التعديلات دي:");
        for (String change : changes) answer.append("\n• ").append(change);
        answer.append("\n\nالتصدير هيمشي بالتعديلات دي. اكتب «التراجع» لو مش عايزها.");
        chatAppend(answer.toString());
        chatAppend("تحب أزوّد إيه كمان: انتقال أنعم، إيقاع أسرع، ولا درجة لون تانية؟");
        return true;
    }

    private long secondsOf(int index) {
        long value = clipDurations.get(index);
        return value > 0L ? value : 5000L;
    }

    /** The whole editable clip model, as one string, so undo and redo are a pair of stacks. */
    private String[] snapshot() {
        return new String[]{joinLongs(clipDurations), joinLongs(clipStarts),
                joinFloats(clipZooms), joinFloats(clipRotations), joinStrings(clipFilters),
                joinFloats(clipBrightness), joinFloats(clipContrast), joinFloats(clipSaturation)};
    }

    private void pushHistory() {
        history.push(snapshot());
        if (history.size() > 40) history.removeLast();
        redoStack.clear();
    }

    private void applySnapshot(String[] snap) {
        restoreLongs(clipDurations, snap[0]);
        restoreLongs(clipStarts, snap[1]);
        restoreFloats(clipZooms, snap[2]);
        restoreFloats(clipRotations, snap[3]);
        restoreStrings(clipFilters, snap[4]);
        if (snap.length > 7) {
            restoreFloats(clipBrightness, snap[5]);
            restoreFloats(clipContrast, snap[6]);
            restoreFloats(clipSaturation, snap[7]);
        }
        renderClips();
    }

    private void undoStep() {
        if (history.isEmpty()) { status("مفيش حاجة أتراجع عنها."); return; }
        redoStack.push(snapshot());
        applySnapshot(history.pop());
        status("تراجعت خطوة.");
    }

    private void redoStep() {
        if (redoStack.isEmpty()) { status("مفيش حاجة أرجّعها."); return; }
        history.push(snapshot());
        applySnapshot(redoStack.pop());
        status("رجّعت الخطوة.");
    }

    private static String joinLongs(List<Long> values) {
        StringBuilder b = new StringBuilder();
        for (Long v : values) b.append(v).append(',');
        return b.toString();
    }

    private static String joinFloats(List<Float> values) {
        StringBuilder b = new StringBuilder();
        for (Float v : values) b.append(v).append(',');
        return b.toString();
    }

    private static String joinStrings(List<String> values) {
        StringBuilder b = new StringBuilder();
        for (String v : values) b.append(v == null ? "" : v).append('\u0001');
        return b.toString();
    }

    private static void restoreLongs(List<Long> target, String raw) {
        target.clear();
        if (raw == null || raw.isEmpty()) return;
        for (String part : raw.split(",")) if (!part.isEmpty()) target.add(Long.parseLong(part));
    }

    private static void restoreFloats(List<Float> target, String raw) {
        target.clear();
        if (raw == null || raw.isEmpty()) return;
        for (String part : raw.split(",")) if (!part.isEmpty()) target.add(Float.parseFloat(part));
    }

    private static void restoreStrings(List<String> target, String raw) {
        target.clear();
        if (raw == null || raw.isEmpty()) return;
        for (String part : raw.split("\u0001")) target.add(part.isEmpty() ? null : part);
    }

    private void snapshotForUndo() {
        pushHistory();
    }

    private void undoEdits() {
        if (undoDurations == null) {
            chatAppend("مفيش تعديل أرجع عنه.");
            return;
        }
        clipDurations.clear(); clipDurations.addAll(undoDurations);
        clipStarts.clear(); clipStarts.addAll(undoStarts);
        clipZooms.clear(); clipZooms.addAll(undoZooms);
        clipFilters.clear(); clipFilters.addAll(undoFilters);
        undoDurations = null; undoStarts = null; undoZooms = null; undoFilters = null;
        renderClips();
        chatAppend("رجعت التايم لاين زي ما كان قبل آخر تعديل.");
    }

    /** A link, or the words he would use when handing over a source, counts; nothing else does. */
    private boolean hasSource(String text) {
        String lower = text.toLowerCase(Locale.ROOT);
        return lower.contains("http") || lower.contains("www.")
                || lower.contains("مصدر") || lower.contains("المصدر")
                || lower.contains("حسب") || lower.contains("نقلا");
    }

    private void runChatAction(final int kind, final String topic) {
        chatAppend("بكتب…");
        new Thread(() -> {
            String answer = null;
            String problem = null;
            try {
                answer = kind == 1 ? ChatRouter.script(this, topic) : ChatRouter.post(this, topic);
            } catch (Exception error) {
                problem = error.getMessage() == null || error.getMessage().trim().isEmpty()
                        ? "مقدرتش أكلم Gemini دلوقتي. جرّب تاني."
                        : error.getMessage();
            }
            final String result = answer;
            final String failure = problem;
            runOnUiThread(() -> {
                if (failure != null) {
                    chatAppend(failure);
                    return;
                }
                chatAppend(result == null || result.trim().isEmpty() ? "مفيش رد. جرّب تاني." : result.trim());
            });
        }).start();
    }

    private void pickSticker() {
        Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.setType("image/*");
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);
        startActivityForResult(intent, 3);
    }

    private void nudgeSticker(float dx, float dy, float dScale) {
        stickerX = Math.max(0f, Math.min(1f, stickerX + dx));
        stickerY = Math.max(0f, Math.min(1f, stickerY + dy));
        stickerScale = Math.max(0f, Math.min(0.9f, stickerScale + dScale));
        showSection("قوالب");
        if (cardOverlay != null) cardOverlay.invalidate();
        status("الملصق: مكان " + Math.round(stickerX * 100) + "% / " + Math.round(stickerY * 100)
                + "%، عرض " + Math.round(stickerScale * 100) + "%.");
    }

    private void pickAudio(int requestCode) {
        Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.setType("audio/*");
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);
        startActivityForResult(intent, requestCode);
    }

    private void adjustSelected(int which, float delta) {
        if (selectedClip < 0 || selectedClip >= clips.size()) {
            status("اختار مقطع من التايم لاين الأول.");
            return;
        }
        pushHistory();
        if (which == 0) clipBrightness.set(selectedClip, Math.max(-0.5f, Math.min(0.5f, clipBrightness.get(selectedClip) + delta)));
        if (which == 1) clipContrast.set(selectedClip, Math.max(0.5f, Math.min(2f, clipContrast.get(selectedClip) + delta)));
        if (which == 2) clipSaturation.set(selectedClip, Math.max(0f, Math.min(3f, clipSaturation.get(selectedClip) + delta)));
        status("الضبط اتطبق على المقطع، والتصدير هيطبقه.");
    }

    private void resetAdjust() {
        if (selectedClip < 0 || selectedClip >= clips.size()) return;
        pushHistory();
        clipBrightness.set(selectedClip, 0f);
        clipContrast.set(selectedClip, 1f);
        clipSaturation.set(selectedClip, 1f);
        status("رجّعت ضبط المقطع.");
    }

    private void rotateSelected(float delta) {
        if (selectedClip < 0 || selectedClip >= clips.size()) {
            status("اختار مقطع من التايم لاين الأول.");
            return;
        }
        pushHistory();
        float next = delta < -900f ? 0f
                : Math.max(-180f, Math.min(180f, clipRotations.get(selectedClip) + delta));
        clipRotations.set(selectedClip, next);
        status(next == 0f ? "رجّعت المقطع زي ما كان." : "دوران المقطع " + Math.round(next) + " درجة، والتصدير هيدوّره.");
    }

    private void setClipFilter(String filter) {
        if (selectedClip < 0 || selectedClip >= clips.size()) {
            status("اختار مقطع من التايم لاين الأول.");
            return;
        }
        pushHistory();
        clipFilters.set(selectedClip, filter);
        status(filter == null ? "اتشال الفلتر عن المقطع." : "الفلتر «" + filter + "» على المقطع، والتصدير هيطبقه.");
    }

    /** One filter string per clip: the chosen filter, then the rotation, both read by the export. */
    private String filterFor(int index) {
        StringBuilder chain = new StringBuilder();
        String base = index < clipFilters.size() ? clipFilters.get(index) : null;
        if (base != null && !base.isEmpty()) chain.append(base);
        if (index < clipBrightness.size()) {
            float b = clipBrightness.get(index), c = clipContrast.get(index), sat = clipSaturation.get(index);
            if (Math.abs(b) > 0.001f || Math.abs(c - 1f) > 0.001f || Math.abs(sat - 1f) > 0.001f) {
                if (chain.length() > 0) chain.append(',');
                chain.append("eq=brightness=").append(String.format(Locale.US, "%.3f", b))
                        .append(":contrast=").append(String.format(Locale.US, "%.3f", c))
                        .append(":saturation=").append(String.format(Locale.US, "%.3f", sat));
            }
        }
        float degrees = index < clipRotations.size() ? clipRotations.get(index) : 0f;
        if (Math.abs(degrees) > 0.5f) {
            if (chain.length() > 0) chain.append(',');
            chain.append("rotate=").append(String.format(Locale.US, "%.4f", degrees * Math.PI / 180.0))
                    .append(":fillcolor=white");
        }
        return chain.length() == 0 ? null : chain.toString();
    }

    private List<VideoExportRequest.ClipSpec> buildClipSpecs() {
        List<VideoExportRequest.ClipSpec> specs = new ArrayList<>(clips.size());
        for (int i = 0; i < clips.size(); i++) {
            specs.add(new VideoExportRequest.ClipSpec(
                    i < clipStarts.size() ? clipStarts.get(i) : 0L,
                    i < clipDurations.size() ? clipDurations.get(i) : 0L,
                    i < clipZooms.size() ? clipZooms.get(i) : 1f,
                    filterFor(i)));
        }
        return specs;
    }

    private void updateLibrary() {
        clipCount.setText(clips.size() + " مقطع");
        if (libraryControls != null && "وسائط".equals(currentSection)) renderMediaCards();
        if (clips.isEmpty()) {
            libraryBody.setText("مفيش وسائط لسه. اضغط «اختيار صور وفيديوهات» وتختار كذا ملف مرة واحدة.");
            return;
        }
        StringBuilder text = new StringBuilder();
        for (int i = 0; i < clips.size(); i++) {
            text.append(i + 1).append(". ").append(label(clips.get(i))).append('\n');
        }
        libraryBody.setText(text.toString().trim());
    }

    private LinearLayout buildPreviewColumn() {
        LinearLayout column = new LinearLayout(this);
        column.setOrientation(LinearLayout.VERTICAL);
        column.setGravity(Gravity.CENTER_HORIZONTAL);

        FrameLayout frame = new FrameLayout(this);
        previewFrame = frame;
        attachPinch(frame);
        frame.setBackgroundColor(Color.BLACK);
        previewVideo = new VideoView(this);
        frame.addView(previewVideo, new FrameLayout.LayoutParams(-1, -1));
        previewStill = new ImageView(this);
        previewStill.setScaleType(ImageView.ScaleType.FIT_CENTER);
        previewStill.setVisibility(View.GONE);
        frame.addView(previewStill, new FrameLayout.LayoutParams(-1, -1));
        cardOverlay = new CardOverlayView();
        frame.addView(cardOverlay, new FrameLayout.LayoutParams(-1, -1));

        Button play = new Button(this);
        play.setText("▶");
        play.setTextSize(16);
        play.setTextColor(WHITE);
        play.setBackground(round(Color.argb(170, 0, 0, 0), 40));
        play.setOnClickListener(v -> playFirst());
        FrameLayout.LayoutParams playParams = new FrameLayout.LayoutParams(dp(48), dp(48));
        playParams.gravity = Gravity.CENTER;
        frame.addView(play, playParams);

        timeReadout = new TextView(this);
        timeReadout.setTextColor(WHITE);
        timeReadout.setTextSize(12);
        timeReadout.setBackground(round(Color.argb(150, 0, 0, 0), 8));
        timeReadout.setPadding(dp(6), dp(2), dp(6), dp(2));
        FrameLayout.LayoutParams timeParams = new FrameLayout.LayoutParams(-2, -2);
        timeParams.gravity = Gravity.BOTTOM | Gravity.START;
        timeParams.setMargins(dp(6), 0, 0, dp(6));
        frame.addView(timeReadout, timeParams);

        column.addView(frame, new LinearLayout.LayoutParams(-1, 0, 1f));
        TextView captionView = new TextView(this);
        captionView.setText("المقطع 1  ·  صورة");
        captionView.setTextColor(MUTED);
        captionView.setTextSize(12);
        captionView.setGravity(Gravity.CENTER);
        column.addView(captionView, new LinearLayout.LayoutParams(-1, dp(18)));
        infoLine = new TextView(this);
        infoLine.setTextColor(MUTED);
        infoLine.setTextSize(12);
        infoLine.setGravity(Gravity.CENTER);
        column.addView(infoLine, new LinearLayout.LayoutParams(-1, dp(18)));
        updateInfoLine();
        return column;
    }

    private LinearLayout buildProperties() {
        LinearLayout panel = card();
        TextView head = new TextView(this);
        head.setText("الخصائص");
        head.setTextColor(WHITE);
        head.setTextSize(15);
        head.setGravity(Gravity.CENTER);
        panel.addView(head);

        // Only the four ratios live here, because they are the properties that reach the export
        // today. Anything that cannot change the file does not get a control.
        TextView ratioHead = new TextView(this);
        ratioHead.setText("مقاس الفيديو");
        ratioHead.setTextColor(MUTED);
        ratioHead.setTextSize(12);
        ratioHead.setGravity(Gravity.CENTER);
        panel.addView(ratioHead);
        final String[] ratioNames = {"9:16", "4:5", "3:4", "2:3", "1:1", "16:9", "21:9"};
        final int[][] ratioSizes = {
                {1080, 1920}, {1080, 1350}, {1080, 1440}, {1080, 1620},
                {1080, 1080}, {1920, 1080}, {2560, 1080}};
        LinearLayout ratios = new LinearLayout(this);
        ratios.setOrientation(LinearLayout.HORIZONTAL);
        for (int i = 0; i < ratioNames.length; i++) {
            Button b = new Button(this);
            b.setText(ratioNames[i]);
            b.setAllCaps(false);
            b.setTextColor(WHITE);
            b.setTextSize(13);
            b.setBackground(round(INERT, 8));
            final int w = ratioSizes[i][0], h = ratioSizes[i][1];
            b.setOnClickListener(v -> {
                outputW = w;
                outputH = h;
                updateInfoLine();
                status("المقاس بقى " + w + "×" + h + "، والتصدير هيكتب بالمقاس ده.");
            });
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, dp(30), 1f);
            lp.setMargins(dp(2), dp(2), dp(2), dp(2));
            ratios.addView(b, lp);
        }
        panel.addView(ratios);

        shareButton = new TextView(this);
        shareButton.setText("مشاركة الفيديو");
        shareButton.setTextColor(DARK);
        shareButton.setTextSize(14);
        shareButton.setGravity(Gravity.CENTER);
        shareButton.setBackground(round(GOLD, 8));
        shareButton.setVisibility(View.GONE);
        shareButton.setOnClickListener(v -> shareLastExport());
        panel.addView(shareButton, new LinearLayout.LayoutParams(-1, dp(34)));

        statusText = new TextView(this);
        statusText.setTextColor(MUTED);
        statusText.setTextSize(12);
        statusText.setPadding(0, dp(6), 0, 0);
        panel.addView(statusText);
        return panel;
    }

    private LinearLayout buildTimeline() {
        LinearLayout strip = new LinearLayout(this);
        strip.setOrientation(LinearLayout.VERTICAL);
        strip.setBackground(round(CHROME, 10));
        strip.setPadding(dp(8), dp(4), dp(8), dp(4));

        LinearLayout ruler = new LinearLayout(this);
        ruler.setOrientation(LinearLayout.HORIZONTAL);
        TextView zero = new TextView(this);
        zero.setText("00:00");
        zero.setTextColor(MUTED);
        zero.setTextSize(11);
        TextView end = new TextView(this);
        end.setText("00:05");
        end.setTextColor(MUTED);
        end.setTextSize(11);
        end.setGravity(Gravity.END);
        ruler.addView(zero, new LinearLayout.LayoutParams(-2, -2));
        ruler.addView(end, new LinearLayout.LayoutParams(0, -2, 1f));
        strip.addView(ruler);

        for (int i = 0; i < TRACKS.length; i++) {
            LinearLayout line = new LinearLayout(this);
            line.setOrientation(LinearLayout.HORIZONTAL);
            line.setGravity(Gravity.CENTER_VERTICAL);
            TextView name = new TextView(this);
            name.setText(TRACKS[i]);
            name.setTextColor(WHITE);
            name.setTextSize(11);
            name.setGravity(Gravity.CENTER);
            name.setBackground(round(INERT, 5));
            line.addView(name, new LinearLayout.LayoutParams(dp(46), dp(18)));
            if (i == 0) {
                clipRow = new LinearLayout(this);
                clipRow.setOrientation(LinearLayout.HORIZONTAL);
                LinearLayout.LayoutParams clipParams = new LinearLayout.LayoutParams(0, dp(18), 1f);
                clipParams.setMargins(dp(6), 0, 0, 0);
                line.addView(clipRow, clipParams);
            } else {
                View bar = new View(this);
                bar.setBackground(round(Color.rgb(32, 35, 44), 5));
                LinearLayout.LayoutParams barParams = new LinearLayout.LayoutParams(0, dp(12), 1f);
                barParams.setMargins(dp(6), 0, 0, 0);
                line.addView(bar, barParams);
            }
            LinearLayout.LayoutParams lineParams = new LinearLayout.LayoutParams(-1, dp(21));
            strip.addView(line, lineParams);
        }

        LinearLayout tools = new LinearLayout(this);
        tools.setOrientation(LinearLayout.HORIZONTAL);
        tools.setGravity(Gravity.CENTER_VERTICAL);
        Button undoButton = new Button(this);
        undoButton.setText("تراجع");
        undoButton.setAllCaps(false);
        undoButton.setTextColor(WHITE);
        undoButton.setTextSize(12);
        undoButton.setBackground(round(INERT, 8));
        undoButton.setOnClickListener(v -> undoStep());
        tools.addView(undoButton, new LinearLayout.LayoutParams(dp(64), dp(26)));
        Button redoButton = new Button(this);
        redoButton.setText("إعادة");
        redoButton.setAllCaps(false);
        redoButton.setTextColor(WHITE);
        redoButton.setTextSize(12);
        redoButton.setBackground(round(INERT, 8));
        redoButton.setOnClickListener(v -> redoStep());
        tools.addView(redoButton, new LinearLayout.LayoutParams(dp(64), dp(26)));
        Button deleteClip = new Button(this);
        deleteClip.setText("حذف المقطع");
        deleteClip.setAllCaps(false);
        deleteClip.setTextColor(DARK);
        deleteClip.setTextSize(10);
        deleteClip.setBackground(round(RED, 8));
        deleteClip.setOnClickListener(v -> deleteSelectedClip());
        tools.addView(deleteClip, new LinearLayout.LayoutParams(dp(110), dp(26)));
        Button moveLeft = new Button(this);
        moveLeft.setText("◀");
        moveLeft.setAllCaps(false);
        moveLeft.setTextColor(WHITE);
        moveLeft.setTextSize(11);
        moveLeft.setBackground(round(INERT, 8));
        moveLeft.setOnClickListener(v -> moveSelected(-1));
        tools.addView(moveLeft, new LinearLayout.LayoutParams(dp(44), dp(26)));
        Button moveRight = new Button(this);
        moveRight.setText("▶");
        moveRight.setAllCaps(false);
        moveRight.setTextColor(WHITE);
        moveRight.setTextSize(11);
        moveRight.setBackground(round(INERT, 8));
        moveRight.setOnClickListener(v -> moveSelected(1));
        tools.addView(moveRight, new LinearLayout.LayoutParams(dp(44), dp(26)));
        Button shorter = new Button(this);
        shorter.setText("− ثانية");
        shorter.setAllCaps(false);
        shorter.setTextColor(WHITE);
        shorter.setTextSize(10);
        shorter.setBackground(round(INERT, 8));
        shorter.setOnClickListener(v -> trimSelected(-1000L));
        tools.addView(shorter, new LinearLayout.LayoutParams(dp(72), dp(26)));
        Button startBack = new Button(this);
        startBack.setText("البداية −");
        startBack.setAllCaps(false);
        startBack.setTextColor(WHITE);
        startBack.setTextSize(10);
        startBack.setBackground(round(INERT, 8));
        startBack.setOnClickListener(v -> moveStart(-1000L));
        tools.addView(startBack, new LinearLayout.LayoutParams(dp(74), dp(26)));
        Button startForward = new Button(this);
        startForward.setText("البداية +");
        startForward.setAllCaps(false);
        startForward.setTextColor(WHITE);
        startForward.setTextSize(10);
        startForward.setBackground(round(INERT, 8));
        startForward.setOnClickListener(v -> moveStart(1000L));
        tools.addView(startForward, new LinearLayout.LayoutParams(dp(74), dp(26)));
        Button longer = new Button(this);
        longer.setText("+ ثانية");
        longer.setAllCaps(false);
        longer.setTextColor(WHITE);
        longer.setTextSize(10);
        longer.setBackground(round(INERT, 8));
        longer.setOnClickListener(v -> trimSelected(1000L));
        tools.addView(longer, new LinearLayout.LayoutParams(dp(72), dp(26)));
        strip.addView(tools);
        return strip;
    }

    private void openPicker() {
        Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.setType("*/*");
        intent.putExtra(Intent.EXTRA_MIME_TYPES, new String[]{"image/*", "video/*"});
        intent.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);
        startActivityForResult(intent, PICK_MEDIA);
    }

    @Override protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode == 3 && resultCode == RESULT_OK && data != null && data.getData() != null) {
            Uri picked = data.getData();
            try {
                getContentResolver().takePersistableUriPermission(picked, Intent.FLAG_GRANT_READ_URI_PERMISSION);
            } catch (SecurityException ignored) { }
            try (java.io.InputStream in = getContentResolver().openInputStream(picked)) {
                stickerBitmap = android.graphics.BitmapFactory.decodeStream(in);
            } catch (Exception error) {
                stickerBitmap = null;
            }
            if (stickerBitmap == null) {
                status("مقدرتش أقرا الصورة دي كملصق.");
                return;
            }
            stickerUri = picked;
            stickerX = 0.5f;
            stickerY = 0.5f;
            stickerScale = 0.28f;
            showSection("قوالب");
            if (cardOverlay != null) cardOverlay.invalidate();
            status("الملصق اتحط في النص. حركه أو كبره من «قوالب».");
            return;
        }
        if ((requestCode == 1 || requestCode == 2) && resultCode == RESULT_OK && data != null && data.getData() != null) {
            Uri picked = data.getData();
            try {
                getContentResolver().takePersistableUriPermission(picked, Intent.FLAG_GRANT_READ_URI_PERMISSION);
            } catch (SecurityException ignored) { }
            if (requestCode == 1) narrationUri = picked; else musicUri = picked;
            showSection("صوتيات");
            status(requestCode == 1 ? "التعليق الصوتي اتحدد." : "الموسيقى اتحددت.");
            return;
        }
        if (requestCode != PICK_MEDIA || resultCode != RESULT_OK || data == null) return;
        int flags = data.getFlags() & (Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);
        if (data.getClipData() != null) {
            for (int i = 0; i < data.getClipData().getItemCount(); i++) {
                addClip(data.getClipData().getItemAt(i).getUri(), flags);
            }
        } else if (data.getData() != null) {
            addClip(data.getData(), flags);
        }
        updateLibrary();
        updateTimeReadout();
        selectedClip = clips.size() - 1;
        renderClips();
        showClip(selectedClip);
        showFirst();
    }

    private void addClip(Uri uri, int flags) {
        if (uri == null || clips.contains(uri)) return;
        try {
            if ((flags & Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION) != 0) {
                getContentResolver().takePersistableUriPermission(uri, Intent.FLAG_GRANT_READ_URI_PERMISSION);
            }
        } catch (SecurityException ignored) { }
        clips.add(uri);
        clipDurations.add(0L);   // 0 means: use the shared image duration
        clipStarts.add(0L);
        clipZooms.add(1f);
        clipFilters.add(null);
        clipRotations.add(0f);
        clipBrightness.add(0f);
        clipContrast.add(1f);
        clipSaturation.add(1f);
    }

    /** Shows one clip in the preview. The clip that just landed is the one that must be shown. */
    private void showClip(int index) {
        if (clips.isEmpty() || index < 0 || index >= clips.size()) return;
        Uri uri = clips.get(index);
        String type = getContentResolver().getType(uri);
        boolean video = type != null && type.startsWith("video/");
        previewStill.setVisibility(video ? View.GONE : View.VISIBLE);
        previewVideo.setVisibility(video ? View.VISIBLE : View.GONE);
        if (video) {
            previewVideo.setVideoURI(uri);
            previewVideo.seekTo(1);
        } else {
            previewStill.setImageURI(uri);
        }
        cardOverlay.invalidate();
    }

    private void showFirst() { showClip(0); }

    private void playFirst() {
        if (clips.isEmpty()) {
            status("اختر مقطعًا أولًا.");
            return;
        }
        showFirst();
        if (previewVideo.getVisibility() == View.VISIBLE) previewVideo.start();
    }

    private void updateTimeReadout() {
        long totalMs = clips.size() * 5000L;
        long seconds = Math.max(0L, totalMs / 1000L);
        timeReadout.setText("00:00 / " + String.format(Locale.US, "%02d:%02d", seconds / 60, seconds % 60));
    }

    private void export() {
        if (exporting) return;
        if (clips.isEmpty()) {
            status("اختر صورة أو فيديو واحدًا على الأقل.");
            return;
        }
        File directory = getExternalFilesDir(Environment.DIRECTORY_MOVIES);
        if (directory == null) directory = getFilesDir();
        File outputDir = new File(directory, "WorldNews");
        if (!outputDir.exists() && !outputDir.mkdirs()) {
            status("تعذر تجهيز مجلد الفيديو على الهاتف.");
            return;
        }
        final File output = new File(outputDir, "world-news-" + System.currentTimeMillis() + ".mp4");
        // Exactly the request the studio screen builds: same formats, same pass, same audio chain.
        VideoExportRequest request = new VideoExportRequest(
                new ArrayList<>(clips), narrationUri, musicUri,
                headline.isEmpty() ? "أخبار العالم" : headline,
                lowerThird, ticker, output, outputW, outputH, defaultClipSeconds, 0.18f, breakingNews, paletteIndex,
                buildClipSpecs()).withSticker(stickerUri, stickerX, stickerY, stickerScale);

        exporting = true;
        status("جارٍ التصدير… 0%");
        final EditorCardOverlay fallbackOverlay = new EditorCardOverlay();
        final VideoExportEngineCoordinator running = new VideoExportEngineCoordinator(
                new FfmpegVideoExportEngine(this),
                new Media3VideoExportEngine(this, durationsUs -> fallbackOverlay));
        running.export(request, new VideoExportEngine.Listener() {
            @Override public void onProgress(int percent) {
                status("جارٍ التصدير… " + percent + "%");
            }

            @Override public void onCompleted(File file) {
                exporting = false;
                lastExportUri = publishToGallery(file);
                boolean fellBack = running.lastExportUsedFallback();
                String size = file == null ? ""
                        : String.format(Locale.US, "%.1f", file.length() / (1024f * 1024f)) + " ميجا";
                if (fellBack) {
                    status("اتصدّر بالطريقة القديمة (محرك Media3) لأن المسار الأساسي مقدرش يكمّل. "
                            + "الفيديو جاهز (" + size + ") لكنه ممكن يختلف عن المعاينة.");
                } else {
                    status(lastExportUri == null
                            ? "تم التصدير (" + size + ") لكن مقدرتش أحفظه في الاستوديو، الملف جوه مجلد التطبيق."
                            : "تم التصدير (" + size + ") وحفظته في الاستوديو، في مجلد World News.");
                }
                if (shareButton != null) shareButton.setVisibility(lastExportUri == null ? View.GONE : View.VISIBLE);
            }

            @Override public void onError(Exception error) {
                exporting = false;
                String message = error == null || error.getMessage() == null ? "خطأ غير معروف" : error.getMessage();
                status("فشل التصدير: " + message);
            }
        });
    }

    private void status(String text) {
        if (statusText == null) return;
        statusText.setTextColor(text.startsWith("فشل") ? RED : MUTED);
        statusText.setText(text);
    }

    private String label(Uri uri) {
        String type = getContentResolver().getType(uri);
        String kind = type != null && type.startsWith("video/") ? "فيديو" : "صورة";
        String last = uri.getLastPathSegment();
        String ext = "";
        if (last != null) {
            int dot = last.lastIndexOf('.');
            if (dot >= 0) ext = last.substring(dot + 1).toLowerCase(Locale.US);
        }
        return kind + (ext.isEmpty() ? "" : " · " + ext);
    }

    private LinearLayout card() {
        LinearLayout panel = new LinearLayout(this);
        panel.setOrientation(LinearLayout.VERTICAL);
        panel.setBackground(round(PANEL, 11));
        panel.setPadding(dp(6), dp(6), dp(6), dp(6));
        return panel;
    }

    private Button inert(String text, float size) {
        Button button = new Button(this);
        button.setText(text);
        button.setAllCaps(false);
        button.setTextSize(size);
        button.setTextColor(MUTED);
        button.setBackground(round(INERT, 7));
        return button;
    }

    private GradientDrawable round(int color, int radiusDp) {
        GradientDrawable drawable = new GradientDrawable();
        drawable.setColor(color);
        drawable.setCornerRadius(dp(radiusDp));
        drawable.setStroke(1, EDGE);
        return drawable;
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    private void trimSelected(long deltaMs) {
        if (selectedClip < 0 || selectedClip >= clips.size()) {
            status("اختار مقطع من التايم لاين الأول.");
            return;
        }
        pushHistory();
        long current = clipDurations.get(selectedClip);
        if (current <= 0L) current = 5000L;
        long next = Math.max(1000L, Math.min(30000L, current + deltaMs));
        clipDurations.set(selectedClip, next);
        renderClips();
        status("مدة المقطع " + (next / 1000L) + " ثانية، والتصدير هيقف عندها.");
    }

    private void moveStart(long deltaMs) {
        if (selectedClip < 0 || selectedClip >= clips.size()) {
            status("اختار مقطع من التايم لاين الأول.");
            return;
        }
        pushHistory();
        long next = Math.max(0L, Math.min(300000L, clipStarts.get(selectedClip) + deltaMs));
        clipStarts.set(selectedClip, next);
        status("المقطع بيبدأ من " + (next / 1000L) + " ثانية جوه الملف، والتصدير هياخد من هنا.");
    }

    private void attachPinch(View target) {
        final android.view.ScaleGestureDetector detector = new android.view.ScaleGestureDetector(this,
                new android.view.ScaleGestureDetector.SimpleOnScaleGestureListener() {
                    @Override public boolean onScale(android.view.ScaleGestureDetector d) {
                        if (selectedClip < 0 || selectedClip >= clips.size()) return false;
                        float next = Math.max(0.5f, Math.min(3f, clipZooms.get(selectedClip) * d.getScaleFactor()));
                        clipZooms.set(selectedClip, next);
                        updateInfoLine();
                        if (previewStill != null) {
                            previewStill.setScaleX(next);
                            previewStill.setScaleY(next);
                        }
                        if (cardOverlay != null) cardOverlay.invalidate();
                        return true;
                    }
                });
        target.setOnTouchListener((v, event) -> detector.onTouchEvent(event));
    }

    /**
     * Copies the finished file into the phone's video library through MediaStore, so it shows in the
     * gallery and in any file manager instead of only inside the app's private folder. Returns the
     * content URI, or null if the phone refused.
     */
    private Uri publishToGallery(File file) {
        if (file == null || !file.isFile()) return null;
        android.content.ContentValues values = new android.content.ContentValues();
        values.put(android.provider.MediaStore.Video.Media.DISPLAY_NAME, file.getName());
        values.put(android.provider.MediaStore.Video.Media.MIME_TYPE, "video/mp4");
        values.put(android.provider.MediaStore.Video.Media.RELATIVE_PATH,
                Environment.DIRECTORY_MOVIES + "/World News");
        values.put(android.provider.MediaStore.Video.Media.IS_PENDING, 1);
        Uri target = getContentResolver().insert(android.provider.MediaStore.Video.Media.EXTERNAL_CONTENT_URI, values);
        if (target == null) return null;
        try (java.io.InputStream in = new java.io.FileInputStream(file);
             java.io.OutputStream out = getContentResolver().openOutputStream(target)) {
            if (out == null) throw new java.io.IOException("no output stream");
            byte[] buffer = new byte[1 << 16];
            int read;
            while ((read = in.read(buffer)) > 0) out.write(buffer, 0, read);
        } catch (Exception error) {
            getContentResolver().delete(target, null, null);
            return null;
        }
        values.clear();
        values.put(android.provider.MediaStore.Video.Media.IS_PENDING, 0);
        getContentResolver().update(target, values, null, null);
        return target;
    }

    private void shareLastExport() {
        if (lastExportUri == null) {
            status("مفيش فيديو متصدّر لسه.");
            return;
        }
        Intent share = new Intent(Intent.ACTION_SEND);
        share.setType("video/mp4");
        share.putExtra(Intent.EXTRA_STREAM, lastExportUri);
        share.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        startActivity(Intent.createChooser(share, "مشاركة الفيديو"));
    }

    /** Asks the Worker for one image and drops it on the timeline as a clip. */
    private void generateImage(String prompt) {
        final String text = prompt == null ? "" : prompt.trim();
        if (text.isEmpty()) {
            status("اكتب وصف الصورة الأول.");
            return;
        }
        status("بجيب الصورة…");
        new Thread(() -> {
            String failure = null;
            File saved = null;
            java.net.HttpURLConnection connection = null;
            try {
                java.net.URL url = new java.net.URL("https://image-gen.sozanhnedy.workers.dev");
                connection = (java.net.HttpURLConnection) url.openConnection();
                connection.setRequestMethod("POST");
                connection.setConnectTimeout(60000);
                connection.setReadTimeout(60000);
                connection.setDoOutput(true);
                connection.setRequestProperty("Content-Type", "application/json; charset=utf-8");
                String body = "{\"prompt\":\"" + text.replace("\\", "\\\\").replace("\"", "\\\"")
                        + ", no text, no watermark\",\"steps\":4}";
                try (java.io.OutputStream out = connection.getOutputStream()) {
                    out.write(body.getBytes(java.nio.charset.StandardCharsets.UTF_8));
                }
                int code = connection.getResponseCode();
                if (code == 200) {
                    File dir = getCacheDir();
                    saved = new File(dir, "generated-" + System.currentTimeMillis() + ".jpg");
                    try (java.io.InputStream in = connection.getInputStream();
                         java.io.FileOutputStream out = new java.io.FileOutputStream(saved)) {
                        byte[] buffer = new byte[1 << 16];
                        int read;
                        while ((read = in.read(buffer)) > 0) out.write(buffer, 0, read);
                    }
                } else {
                    failure = readWorkerMessage(connection.getErrorStream());
                }
            } catch (Exception error) {
                failure = "مقدرتش أوصل لخدمة الصور. جرّب تاني بعد شوية.";
            } finally {
                if (connection != null) connection.disconnect();
            }
            final String problem = failure;
            final File result = saved;
            runOnUiThread(() -> {
                if (problem != null) {
                    status(problem);
                    return;
                }
                if (result == null || result.length() == 0) {
                    status("رجعت صورة فاضية، جرّب تاني.");
                    return;
                }
                Uri uri = Uri.fromFile(result);
                clips.add(uri);
                clipDurations.add(0L);
                clipStarts.add(0L);
                clipZooms.add(1f);
                clipFilters.add(null);
                selectedClip = clips.size() - 1;
                renderClips();
                updateLibrary();
                updateTimeReadout();
                showClip(selectedClip);
                status("الصورة اتضافت على التايم لاين كآخر مقطع، وهي معروضة في المعاينة.");
            });
        }).start();
    }

    /** The Worker answers with JSON carrying message_ar; that sentence is what he should see. */
    private String readWorkerMessage(java.io.InputStream stream) {
        if (stream == null) return "خدمة الصور رجعت خطأ. جرّب تاني.";
        try (java.io.InputStream in = stream) {
            java.io.ByteArrayOutputStream buffer = new java.io.ByteArrayOutputStream();
            byte[] chunk = new byte[4096];
            int read;
            while ((read = in.read(chunk)) > 0) buffer.write(chunk, 0, read);
            org.json.JSONObject json = new org.json.JSONObject(buffer.toString("UTF-8"));
            String message = json.optString("message_ar", "");
            return message.isEmpty() ? "خدمة الصور رجعت خطأ. جرّب تاني." : message;
        } catch (Exception error) {
            return "خدمة الصور رجعت خطأ. جرّب تاني.";
        }
    }

    private void updateInfoLine() {
        if (formatChip != null) formatChip.setText(outputW + "×" + outputH + "   30fps");
        if (infoLine == null) return;
        float zoom = (selectedClip >= 0 && selectedClip < clipZooms.size()) ? clipZooms.get(selectedClip) : 1f;
        infoLine.setText(outputW + "×" + outputH + "  ·  " + clips.size() + " مقاطع  ·  مقاس "
                + String.format(Locale.US, "%.1f", zoom) + "x");
    }

    /** The picked files and the generated image as visible cards, each one tap from the preview. */
    private void renderMediaCards() {
        if (libraryControls == null) return;
        while (libraryControls.getChildCount() > 0) {
            View child = libraryControls.getChildAt(0);
            if (child instanceof LinearLayout && child.getId() == MEDIA_GRID_ID) {
                libraryControls.removeViewAt(0);
            } else {
                break;
            }
        }
        LinearLayout grid = new LinearLayout(this);
        grid.setId(MEDIA_GRID_ID);
        grid.setOrientation(LinearLayout.HORIZONTAL);
        for (int i = 0; i < clips.size(); i++) {
            FrameLayout cardView = new FrameLayout(this);
            cardView.setBackground(round(i == selectedClip ? GOLD : INERT, 8));
            ImageView thumb = new ImageView(this);
            thumb.setScaleType(ImageView.ScaleType.CENTER_CROP);
            try {
                thumb.setImageURI(clips.get(i));
            } catch (Exception ignored) { }
            cardView.addView(thumb, new FrameLayout.LayoutParams(-1, -1));
            TextView label = new TextView(this);
            label.setText("مقطع " + (i + 1));
            label.setTextColor(WHITE);
            label.setTextSize(11);
            label.setGravity(Gravity.CENTER);
            label.setBackground(round(Color.argb(150, 0, 0, 0), 5));
            FrameLayout.LayoutParams lp = new FrameLayout.LayoutParams(-1, dp(18));
            lp.gravity = Gravity.BOTTOM;
            cardView.addView(label, lp);
            final int index = i;
            cardView.setOnClickListener(v -> {
                selectedClip = index;
                renderClips();
                renderMediaCards();
                showClip(index);
            });
            LinearLayout.LayoutParams cardParams = new LinearLayout.LayoutParams(dp(84), dp(84));
            cardParams.setMargins(dp(2), dp(2), dp(2), dp(2));
            grid.addView(cardView, cardParams);
        }
        libraryControls.addView(grid, 0);
    }

    private void renderClips() {
        if (clipRow == null) return;
        clipRow.removeAllViews();
        for (int i = 0; i < clips.size(); i++) {
            TextView block = new TextView(this);
            block.setText("مقطع " + (i + 1));
            block.setTextColor(WHITE);
            block.setTextSize(11);
            block.setGravity(Gravity.CENTER);
            block.setBackground(round(i == selectedClip ? GOLD : Color.rgb(64, 96, 150), 6));
            final int index = i;
            block.setOnClickListener(v -> {
                selectedClip = index;
                renderClips();
                status("المقطع " + (index + 1) + " متحدد. حذف أو ◀ ▶.");
            });
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, dp(16), 1f);
            lp.setMargins(dp(2), 0, dp(2), 0);
            clipRow.addView(block, lp);
        }
        updateInfoLine();
    }

    private void deleteSelectedClip() {
        if (selectedClip < 0 || selectedClip >= clips.size()) {
            status("اختار مقطع من التايم لاين الأول.");
            return;
        }
        pushHistory();
        clips.remove(selectedClip);
        if (selectedClip < clipDurations.size()) clipDurations.remove(selectedClip);
        if (selectedClip < clipStarts.size()) clipStarts.remove(selectedClip);
        if (selectedClip < clipBrightness.size()) clipBrightness.remove(selectedClip);
        if (selectedClip < clipContrast.size()) clipContrast.remove(selectedClip);
        if (selectedClip < clipSaturation.size()) clipSaturation.remove(selectedClip);
        if (selectedClip < clipZooms.size()) clipZooms.remove(selectedClip);
        if (selectedClip < clipFilters.size()) clipFilters.remove(selectedClip);
        selectedClip = -1;
        renderClips();
        updateLibrary();
        updateTimeReadout();
        status("اتحذف من التايم لاين، والتصدير هيطلع من غير.");
    }

    private void moveSelected(int direction) {
        int from = selectedClip;
        int to = from + direction;
        if (from < 0 || from >= clips.size() || to < 0 || to >= clips.size()) {
            status("اختار مقطع في النص الأول، أو مفيش مكان في الاتجاه ده.");
            return;
        }
        pushHistory();
        java.util.Collections.swap(clips, from, to);
        java.util.Collections.swap(clipDurations, from, to);
        java.util.Collections.swap(clipStarts, from, to);
        java.util.Collections.swap(clipZooms, from, to);
        java.util.Collections.swap(clipFilters, from, to);
        selectedClip = to;
        renderClips();
        status("المقطع بقى رقم " + (to + 1) + " في الترتيب، والتصدير هيمشي بالترتيب ده.");
    }

    /** The card over the playing video, from the same painter the export uses. */
    private final class CardOverlayView extends View {
        CardOverlayView() { super(EditorActivity.this); }
        @Override protected void onDraw(Canvas canvas) {
            // The card is drawn at the export's own size and fitted inside the frame, so the
            // preview shows the ratio that will come out of the export, not the shape of the panel.
            float scale = Math.min(getWidth() / (float) outputW, getHeight() / (float) outputH);
            float w = outputW * scale, h = outputH * scale;
            canvas.save();
            canvas.translate((getWidth() - w) / 2f, (getHeight() - h) / 2f);
            canvas.scale(scale, scale);
            CardPainter.paint(canvas, outputW, outputH, headline, caption, ticker, true,
                    CardPainter.NAVY_WHITE_RED, 0L, false);
            if (stickerBitmap != null && stickerScale > 0f && stickerBitmap.getWidth() > 0) {
                float sw = stickerScale * outputW;
                float sh = sw * stickerBitmap.getHeight() / stickerBitmap.getWidth();
                float cx = stickerX * outputW, cy = stickerY * outputH;
                canvas.drawBitmap(stickerBitmap, null,
                        new android.graphics.RectF(cx - sw / 2f, cy - sh / 2f, cx + sw / 2f, cy + sh / 2f),
                        new android.graphics.Paint(android.graphics.Paint.FILTER_BITMAP_FLAG));
            }
            canvas.restore();
        }
    }

    /** The same card for the Media3 fallback export path. */
    private final class EditorCardOverlay extends CanvasOverlay {
        EditorCardOverlay() { super(false); }
        @Override public void onDraw(Canvas canvas, long presentationTimeUs) {
            CardPainter.paint(canvas, canvas.getWidth(), canvas.getHeight(), headline, caption, ticker, true,
                    CardPainter.NAVY_WHITE_RED, presentationTimeUs, false);
        }
    }
}

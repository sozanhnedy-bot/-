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
 * timeline strip underneath with a ruler, four tracks, the tool row and the zoom.
 *
 * Step 1. Everything that cannot change the export yet is drawn inert and says so when tapped,
 * rather than looking live. The export button builds exactly the request the studio screen builds
 * and runs it through the same coordinator, so the working path is untouched.
 */
public final class EditorActivity extends Activity {

    private static final int PICK_MEDIA = 7301;
    private static final int BG = Color.rgb(16, 18, 24);
    private static final int CHROME = Color.rgb(22, 24, 31);
    private static final int PANEL = Color.rgb(26, 29, 37);
    private static final int EDGE = Color.rgb(46, 50, 60);
    private static final int INERT = Color.rgb(34, 37, 46);
    private static final int WHITE = Color.rgb(238, 240, 245);
    private static final int MUTED = Color.rgb(150, 156, 168);
    private static final int GOLD = Color.rgb(240, 190, 60);
    private static final int GREEN = Color.rgb(46, 204, 113);
    private static final int DARK = Color.rgb(20, 22, 28);
    private static final int RED = Color.rgb(226, 90, 90);

    private static final String[] SECTIONS = {"وسائط", "صوتيات", "نصوص", "تأثيرات", "انتقالات", "ملصقات", "قوالب"};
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
    private static final String[] TRACKS = {"فيديو", "نص", "صوت", "تأثيرات"};

    private final List<Uri> clips = new ArrayList<>();
    private VideoView previewVideo;
    private ImageView previewStill;
    private CardOverlayView cardOverlay;
    private TextView statusText, timeReadout, libraryBody, clipCount;
    private boolean exporting;
    /** The export size the presets write and the request reads. */
    private int outputW = 1080, outputH = 1920;
    private int selectedClip = -1;
    private LinearLayout clipRow;
    private TextView infoLine;

    private final String headline = "";
    private final String caption = "";
    private final String ticker = "آخر التطورات  |  أخبار العالم";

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
        columns.addView(buildLibrary(), new LinearLayout.LayoutParams(0, -1, 1.24f));
        columns.addView(buildPreviewColumn(), new LinearLayout.LayoutParams(0, -1, 2.30f));
        columns.addView(buildProperties(), new LinearLayout.LayoutParams(0, -1, 1.0f));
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

        TextView title = new TextView(this);
        title.setText("مشروعي - تريند وثائقي");
        title.setTextColor(WHITE);
        title.setTextSize(14);
        title.setGravity(Gravity.CENTER_VERTICAL);
        LinearLayout.LayoutParams titleParams = new LinearLayout.LayoutParams(0, -1, 1f);
        titleParams.setMargins(dp(8), 0, dp(8), 0);
        bar.addView(title, titleParams);

        TextView format = new TextView(this);
        format.setText("1080×1920   30fps");
        format.setTextColor(MUTED);
        format.setTextSize(11);
        format.setGravity(Gravity.CENTER);
        format.setBackground(round(INERT, 8));
        format.setPadding(dp(8), 0, dp(8), 0);
        bar.addView(format, new LinearLayout.LayoutParams(-2, dp(28)));

        Button export = new Button(this);
        export.setText("تصدير");
        export.setAllCaps(false);
        export.setTextColor(DARK);
        export.setTextSize(13);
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
        pick.setTextSize(11);
        pick.setBackground(round(GOLD, 9));
        pick.setOnClickListener(v -> openPicker());
        body.addView(pick, new LinearLayout.LayoutParams(-1, dp(32)));

        clipCount = new TextView(this);
        clipCount.setTextColor(GOLD);
        clipCount.setTextSize(11);
        body.addView(clipCount);

        ScrollView scroll = new ScrollView(this);
        LinearLayout content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        libraryBody = new TextView(this);
        libraryBody.setTextColor(MUTED);
        libraryBody.setTextSize(11);
        content.addView(libraryBody);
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
                name.setTextSize(11);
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
        if ("وسائط".equals(section)) {
            updateLibrary();
            return;
        }
        int index = -1;
        for (int i = 0; i < SECTIONS.length; i++) {
            if (SECTIONS[i].equals(section)) { index = i; break; }
        }
        if (index < 0) {
            libraryBody.setText("«" + section + "» مش موجود.");
            return;
        }
        StringBuilder text = new StringBuilder();
        for (String item : SECTION_ITEMS[index]) {
            text.append("• ").append(item).append('\n');
        }
        text.append('\n').append("«").append(section).append("» لسه مش متفعّل. محتاج مسار في التايم لاين الأول.");
        libraryBody.setText(text.toString().trim());
    }

    private void updateLibrary() {
        clipCount.setText(clips.size() + " مقطع");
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
        frame.setBackgroundColor(Color.BLACK);
        previewVideo = new VideoView(this);
        frame.addView(previewVideo, new FrameLayout.LayoutParams(-1, -1));
        previewStill = new ImageView(this);
        previewStill.setScaleType(ImageView.ScaleType.CENTER_CROP);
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
        timeReadout.setTextSize(10);
        timeReadout.setBackground(round(Color.argb(150, 0, 0, 0), 8));
        timeReadout.setPadding(dp(6), dp(2), dp(6), dp(2));
        FrameLayout.LayoutParams timeParams = new FrameLayout.LayoutParams(-2, -2);
        timeParams.gravity = Gravity.BOTTOM | Gravity.START;
        timeParams.setMargins(dp(6), 0, 0, dp(6));
        frame.addView(timeReadout, timeParams);

        column.addView(frame, new LinearLayout.LayoutParams(0, 0, 1f));
        TextView captionView = new TextView(this);
        captionView.setText("المقطع 1  ·  صورة");
        captionView.setTextColor(MUTED);
        captionView.setTextSize(10);
        captionView.setGravity(Gravity.CENTER);
        column.addView(captionView, new LinearLayout.LayoutParams(-1, dp(18)));
        infoLine = new TextView(this);
        infoLine.setTextColor(MUTED);
        infoLine.setTextSize(10);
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
        head.setTextSize(13);
        head.setGravity(Gravity.CENTER);
        panel.addView(head);

        // Only the four ratios live here, because they are the properties that reach the export
        // today. Anything that cannot change the file does not get a control.
        TextView ratioHead = new TextView(this);
        ratioHead.setText("مقاس الفيديو");
        ratioHead.setTextColor(MUTED);
        ratioHead.setTextSize(10);
        ratioHead.setGravity(Gravity.CENTER);
        panel.addView(ratioHead);
        final String[] ratioNames = {"9:16", "4:5", "1:1", "16:9"};
        final int[][] ratioSizes = {{1080, 1920}, {1080, 1350}, {1080, 1080}, {1920, 1080}};
        LinearLayout ratios = new LinearLayout(this);
        ratios.setOrientation(LinearLayout.HORIZONTAL);
        for (int i = 0; i < ratioNames.length; i++) {
            Button b = new Button(this);
            b.setText(ratioNames[i]);
            b.setAllCaps(false);
            b.setTextColor(WHITE);
            b.setTextSize(11);
            b.setBackground(round(PANEL, 8));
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

        statusText = new TextView(this);
        statusText.setTextColor(MUTED);
        statusText.setTextSize(10);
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
        zero.setTextSize(9);
        TextView end = new TextView(this);
        end.setText("00:05");
        end.setTextColor(MUTED);
        end.setTextSize(9);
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
            name.setTextSize(9);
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
        moveLeft.setBackground(round(PANEL, 8));
        moveLeft.setOnClickListener(v -> moveSelected(-1));
        tools.addView(moveLeft, new LinearLayout.LayoutParams(dp(44), dp(26)));
        Button moveRight = new Button(this);
        moveRight.setText("▶");
        moveRight.setAllCaps(false);
        moveRight.setTextColor(WHITE);
        moveRight.setTextSize(11);
        moveRight.setBackground(round(PANEL, 8));
        moveRight.setOnClickListener(v -> moveSelected(1));
        tools.addView(moveRight, new LinearLayout.LayoutParams(dp(44), dp(26)));
        TextView zoom = new TextView(this);
        zoom.setText("−   ──●──   +");
        zoom.setTextColor(MUTED);
        zoom.setTextSize(9);
        zoom.setGravity(Gravity.CENTER);
        zoom.setBackground(round(INERT, 6));
        tools.addView(zoom, new LinearLayout.LayoutParams(dp(92), dp(24)));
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
        renderClips();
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
    }

    private void showFirst() {
        if (clips.isEmpty()) return;
        Uri uri = clips.get(0);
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
                new ArrayList<>(clips), null, null,
                headline.isEmpty() ? "أخبار العالم" : headline,
                caption, ticker, output, outputW, outputH, 5, 0.18f, true, 1);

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
                boolean fellBack = running.lastExportUsedFallback();
                String size = file == null ? ""
                        : String.format(Locale.US, "%.1f", file.length() / (1024f * 1024f)) + " ميجا";
                if (fellBack) {
                    status("اتصدّر بالطريقة القديمة (محرك Media3) لأن المسار الأساسي مقدرش يكمّل. "
                            + "الفيديو جاهز (" + size + ") لكنه ممكن يختلف عن المعاينة.");
                } else {
                    status("تم التصدير (" + size + "). " + (file == null ? "" : file.getName()));
                }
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

    private void updateInfoLine() {
        if (infoLine == null) return;
        infoLine.setText(outputW + "×" + outputH + "  ·  " + clips.size() + " مقاطع  ·  مقاس 1.0x");
    }

    private void renderClips() {
        if (clipRow == null) return;
        clipRow.removeAllViews();
        for (int i = 0; i < clips.size(); i++) {
            TextView block = new TextView(this);
            block.setText("مقطع " + (i + 1));
            block.setTextColor(WHITE);
            block.setTextSize(9);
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
        clips.remove(selectedClip);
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
        java.util.Collections.swap(clips, from, to);
        selectedClip = to;
        renderClips();
        status("المقطع بقى رقم " + (to + 1) + " في الترتيب، والتصدير هيمشي بالترتيب ده.");
    }

    /** The card over the playing video, from the same painter the export uses. */
    private final class CardOverlayView extends View {
        CardOverlayView() { super(EditorActivity.this); }
        @Override protected void onDraw(Canvas canvas) {
            CardPainter.paint(canvas, getWidth(), getHeight(), headline, caption, ticker, true,
                    CardPainter.NAVY_WHITE_RED, 0L, false);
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

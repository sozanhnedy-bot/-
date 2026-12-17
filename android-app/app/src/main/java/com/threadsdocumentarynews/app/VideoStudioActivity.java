package com.threadsdocumentarynews.app;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.database.Cursor;
import android.graphics.Color;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.PorterDuff;
import android.graphics.PorterDuffXfermode;
import android.graphics.Path;
import android.graphics.RectF;
import android.graphics.Typeface;
import android.media.AudioAttributes;
import android.media.MediaMetadataRetriever;
import android.media.MediaPlayer;
import android.net.Uri;
import android.os.Bundle;
import android.os.Environment;
import android.provider.OpenableColumns;
import android.text.Layout;
import android.text.TextDirectionHeuristics;
import android.text.TextUtils;
import android.text.StaticLayout;
import android.view.Gravity;
import android.view.View;
import android.widget.ArrayAdapter;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.HorizontalScrollView;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.Spinner;
import android.widget.TextView;
import android.widget.VideoView;

import androidx.annotation.Nullable;
import androidx.media3.effect.CanvasOverlay;

import java.io.File;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.concurrent.CancellationException;

/** Local Android equivalent of the supplied media-studio workflow. */
public final class VideoStudioActivity extends Activity {
    public static final String EXTRA_TREND_TITLE = "com.threadsdocumentarynews.app.VIDEO_TITLE";
    public static final String EXTRA_SCRIPT_TEXT = "com.threadsdocumentarynews.app.VIDEO_SCRIPT";
    public static final String EXTRA_TREND_SOURCE = "com.threadsdocumentarynews.app.VIDEO_SOURCE";
    public static final String EXTRA_AUDIO_PATH = "com.threadsdocumentarynews.app.VIDEO_AUDIO_PATH";
    private static final int PICK_MEDIA = 5201;
    private static final int PICK_AUDIO = 5202;
    private static final int SAVE_VIDEO = 5203;
    private static final int PICK_MUSIC = 5204;
    private static final int PICK_BLEND_OVERLAY = 5205;
    private static final int GOLD = Color.rgb(255, 187, 54);
    private static final int BG = Color.rgb(8, 9, 13);
    private static final int CARD = Color.rgb(20, 21, 27);
    private static final int WHITE = Color.rgb(248, 247, 244);
    private static final int MUTED = Color.rgb(164, 164, 171);
    private static final int RED = Color.rgb(255, 130, 115);

    private final ArrayList<Uri> mediaUris = new ArrayList<>();
    private LinearLayout clipTrack;
    private int selectedMediaIndex = -1;
    private EditText titleInput;
    private EditText captionInput;
    private EditText tickerInput;
    private Spinner imageDurationSpinner;
    private Spinner formatSpinner;
    private Spinner templateModeSpinner;
    private Spinner colorPaletteSpinner;
    private Spinner resolutionSpinner;
    private TextView mediaList;
    private TextView audioName;
    private TextView musicName;
    private TextView status;
    private ProgressBar progress;
    private Button buildButton;
    private Button saveButton;
    private Button cancelExportButton;
    private Button testAudioButton;
    private Button testMusicButton;
    private Spinner musicVolumeSpinner;
    private Spinner blendModeSpinner;
    private Spinner blendTargetSpinner;
    private Spinner blendOpacitySpinner;
    private TextView blendOverlayName;
    private FrameLayout previewFrame;
    private VideoView videoView;
    private ImageView imageView;
    private Uri audioUri;
    private Uri musicUri;
    private Uri blendOverlayUri;
    private File outputFile;
    private boolean exporting;
    private MediaPlayer audioTester;

    @Override protected void onCreate(@Nullable Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        getWindow().setStatusBarColor(BG);
        getWindow().setNavigationBarColor(BG);
        getWindow().getDecorView().setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        setTitle("World News — استوديو الفيديو");

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(BG);
        LinearLayout header = new LinearLayout(this);
        header.setGravity(Gravity.CENTER_VERTICAL);
        header.setPadding(dp(14), dp(5), dp(14), dp(5));
        TextView title = text("استوديو الفيديو", 20, WHITE, true);
        title.setGravity(Gravity.RIGHT | Gravity.CENTER_VERTICAL);
        header.addView(title, new LinearLayout.LayoutParams(0, dp(50), 1f));
        Button topExport = button("تصدير MP4");
        topExport.setOnClickListener(v -> buildVideo());
        header.addView(topExport, params(-2, dp(42), 0, 0, 0, 0));
        root.addView(header, new LinearLayout.LayoutParams(-1, dp(56)));

        HorizontalScrollView toolScroll = new HorizontalScrollView(this);
        toolScroll.setHorizontalScrollBarEnabled(false);
        LinearLayout toolRail = new LinearLayout(this);
        toolRail.setPadding(dp(10), dp(4), dp(10), dp(8));
        String[][] tools = {
                {"وسائط", "media"}, {"صوت", "audio"}, {"نص", "text"},
                {"كابشنز", "captions"}, {"Blend", "blend"},
                {"قوالب حركة", "motion"}, {"تصدير", "export"}
        };
        for (String[] tool : tools) {
            Button item = secondaryButton(tool[0]);
            item.setPadding(dp(15), 0, dp(15), 0);
            LinearLayout.LayoutParams itemParams = params(-2, dp(40), 0, 0, 6, 0);
            toolRail.addView(item, itemParams);
            item.setOnClickListener(v -> activateTool(tool[1]));
        }
        toolScroll.addView(toolRail);
        root.addView(toolScroll, new LinearLayout.LayoutParams(-1, dp(50)));

        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        LinearLayout content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        content.setPadding(dp(16), dp(12), dp(16), dp(24));
        scroll.addView(content);
        root.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1));

        LinearLayout form = card();
        addText(form, "مشروع MP4 جديد", 20, WHITE, true, 0, 5);
        addText(form, "قالب أخبار احترافي: الصورة في الأعلى والخبر أسفلها. اختر الألوان من مساحة العمل ثم أضف الصور أو الفيديو والصوت الاختياري.", 13, MUTED, false, 0, 10);
        Button licenseButton = secondaryButton("تراخيص محرّك التصدير");
        form.addView(licenseButton, params(-1, dp(42), 0, 0, 0, 8));
        licenseButton.setOnClickListener(v -> showFfmpegLicenseNotice());
        addLabel(form, "نوع النشرة");
        templateModeSpinner = spinner(new String[]{"موشن عاجل — نبضات وشريط متحرك", "موشن إخباري — بطاقة وشريط متحرك"});
        form.addView(templateModeSpinner, params(-1, dp(48), 0, 4, 0, 8));
        addLabel(form, "ألوان القالب");
        colorPaletteSpinner = spinner(new String[]{
                "أحمر + أبيض + كحلي — مثل الصورة المرجعية",
                "كحلي + أبيض + أحمر",
                "أسود + أبيض + ذهبي",
                "أخضر + أبيض + كحلي"
        });
        colorPaletteSpinner.setSelection(0);
        form.addView(colorPaletteSpinner, params(-1, dp(48), 0, 4, 0, 8));
        addLabel(form, "عنوان الفيديو");
        titleInput = input("عنوان الخبر أو الترند");
        form.addView(titleInput, params(-1, dp(48), 0, 4, 0, 8));
        addLabel(form, "نص الخبر أو التعليق — اختياري");
        captionInput = input("عنوان فرعي قصير يظهر داخل الفيديو");
        captionInput.setGravity(Gravity.TOP | Gravity.RIGHT);
        captionInput.setMinLines(3);
        form.addView(captionInput, params(-1, -2, 0, 4, 0, 10));
        addLabel(form, "شريط الأخبار أسفل الفيديو");
        tickerInput = input("آخر التطورات | أخبار العالم");
        tickerInput.setText("آخر التطورات  |  أخبار العالم");
        form.addView(tickerInput, params(-1, dp(48), 0, 4, 0, 8));
        addText(form, "يتضمن التصدير تلاشيًا بين اللقطات وشريطًا متحركًا. مسار الخلفية اختياري، منخفض، ولا يتجاوز طول المونتاج ولا يتكرر تلقائيًا.", 12, MUTED, false, 0, 10);

        Button pickMedia = button("اختيار صور وفيديوهات");
        form.addView(pickMedia, params(-1, dp(50), 0, 0, 0, 6));
        pickMedia.setOnClickListener(v -> openMediaPicker());
        Button clearMedia = secondaryButton("مسح قائمة الوسائط");
        form.addView(clearMedia, params(-1, dp(44), 0, 0, 0, 6));
        clearMedia.setOnClickListener(v -> {
            mediaUris.clear();
            selectedMediaIndex = -1;
            updateMediaList();
            refreshBlendTargets();
            clearPreview();
            setStatus("تم مسح الوسائط المحددة.", MUTED);
        });
        mediaList = text("لم تُختر صور أو مقاطع بعد.", 13, MUTED, false);
        mediaList.setPadding(dp(12), dp(9), dp(12), dp(9));
        mediaList.setBackgroundColor(Color.rgb(27, 28, 35));
        form.addView(mediaList, params(-1, -2, 0, 0, 0, 10));

        addLabel(form, "Blend — طبقة صورة أو ملصق فوق المقطع");
        Button pickBlendOverlay = secondaryButton("اختيار صورة/ملصق للطبقة");
        form.addView(pickBlendOverlay, params(-1, dp(46), 0, 4, 0, 4));
        pickBlendOverlay.setOnClickListener(v -> openBlendOverlayPicker());
        blendOverlayName = text("لم تُضف طبقة مزج بعد.", 12, MUTED, false);
        form.addView(blendOverlayName, params(-1, -2, 0, 0, 0, 5));
        blendTargetSpinner = spinner(new String[]{"اختر المقطع بعد إضافة الوسائط"});
        form.addView(blendTargetSpinner, params(-1, dp(44), 0, 0, 0, 5));
        blendModeSpinner = spinner(new String[]{"Normal — عادي", "Multiply — أغمق", "Screen — أفتح", "Overlay — تباين"});
        form.addView(blendModeSpinner, params(-1, dp(44), 0, 0, 0, 5));
        blendOpacitySpinner = spinner(new String[]{"شفافية الطبقة 100%", "شفافية الطبقة 75%", "شفافية الطبقة 50%", "شفافية الطبقة 25%"});
        form.addView(blendOpacitySpinner, params(-1, dp(44), 0, 0, 0, 8));

        addLabel(form, "مدة عرض كل صورة");
        String[] durations = new String[29];
        for (int i = 0; i < durations.length; i++) durations[i] = (i + 2) + " ثانية";
        imageDurationSpinner = spinner(durations);
        imageDurationSpinner.setSelection(3); // 5 seconds, matching the supplied project.
        form.addView(imageDurationSpinner, params(-1, dp(48), 0, 4, 0, 8));
        addLabel(form, "اتجاه الفيديو");
        formatSpinner = spinner(new String[]{"رأسي 9:16", "أفقي 16:9"});
        form.addView(formatSpinner, params(-1, dp(48), 0, 4, 0, 10));
        addLabel(form, "دقة التصدير");
        resolutionSpinner = spinner(new String[]{"720p", "1080p"});
        resolutionSpinner.setSelection(1);
        form.addView(resolutionSpinner, params(-1, dp(48), 0, 4, 0, 10));

        Button pickAudio = button("اختيار تعليق الراوي (اختياري)");
        form.addView(pickAudio, params(-1, dp(50), 0, 0, 0, 6));
        pickAudio.setOnClickListener(v -> openAudioPicker());
        audioName = text("لم يُضف صوت بعد.", 13, MUTED, false);
        form.addView(audioName, params(-1, -2, 0, 0, 0, 6));
        testAudioButton = secondaryButton("اختبار الصوت المحدد");
        testAudioButton.setEnabled(false);
        form.addView(testAudioButton, params(-1, dp(46), 0, 0, 0, 0));
        testAudioButton.setOnClickListener(v -> testSelectedAudio());
        addLabel(form, "موسيقى خلفية أو مؤثر صوتي منفصل");
        Button pickMusic = secondaryButton("اختيار موسيقى أو مؤثر صوتي");
        form.addView(pickMusic, params(-1, dp(48), 0, dp(9), 0, 5));
        pickMusic.setOnClickListener(v -> openMusicPicker());
        musicName = text("اختياري — لا توجد موسيقى خلفية.", 13, MUTED, false);
        form.addView(musicName, params(-1, -2, 0, 0, 0, 5));
        musicVolumeSpinner = spinner(new String[]{"مستوى الخلفية 10%", "مستوى الخلفية 18%", "مستوى الخلفية 28%"});
        musicVolumeSpinner.setSelection(1);
        form.addView(musicVolumeSpinner, params(-1, dp(46), 0, 0, 0, 5));
        testMusicButton = secondaryButton("اختبار صوت الخلفية");
        testMusicButton.setEnabled(false);
        form.addView(testMusicButton, params(-1, dp(44), 0, 0, 0, 0));
        testMusicButton.setOnClickListener(v -> testSelectedMusic());
        LinearLayout previewCard = card();
        addText(previewCard, "اختبار ومعاينة الفيديو", 18, WHITE, true, 0, 5);
        addText(previewCard, "اختبر أول ملف محدد، ثم راجع الفيديو النهائي هنا بعد التصدير.", 13, MUTED, false, 0, 8);
        Button testVideo = secondaryButton("معاينة أول صورة أو فيديو محدد");
        previewCard.addView(testVideo, params(-1, dp(48), 0, 0, 0, 8));
        testVideo.setOnClickListener(v -> previewFirstMedia());
        previewFrame = new FrameLayout(this);
        previewFrame.setBackgroundColor(Color.BLACK);
        videoView = new VideoView(this);
        imageView = new ImageView(this);
        imageView.setScaleType(ImageView.ScaleType.FIT_CENTER);
        imageView.setVisibility(View.GONE);
        previewFrame.addView(videoView, new FrameLayout.LayoutParams(-1, dp(230)));
        previewFrame.addView(imageView, new FrameLayout.LayoutParams(-1, dp(230)));
        previewCard.addView(previewFrame, params(-1, dp(230), 0, 0, 0, 8));
        progress = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        progress.setMax(100);
        progress.setProgress(0);
        progress.setVisibility(View.GONE);
        previewCard.addView(progress, params(-1, dp(8), 0, 0, 0, 6));
        cancelExportButton = secondaryButton("إلغاء التصدير");
        cancelExportButton.setVisibility(View.GONE);
        previewCard.addView(cancelExportButton, params(-1, dp(44), 0, 0, 0, 6));
        cancelExportButton.setOnClickListener(v -> {
            if (exporting && exportEngine != null) {
                cancelExportButton.setEnabled(false);
                setStatus("جارٍ إلغاء التصدير وتنظيف الملف المؤقت…", MUTED);
                exportEngine.cancel();
            }
        });
        status = text("جاهز. اختر الوسائط لاختبارها أو إنشاء الفيديو.", 13, MUTED, false);
        previewCard.addView(status, params(-1, -2, 0, 0, 0, 8));
        buildButton = button("إنشاء الفيديو MP4");
        previewCard.addView(buildButton, params(-1, dp(54), 0, 0, 0, 6));
        buildButton.setOnClickListener(v -> buildVideo());
        saveButton = secondaryButton("حفظ MP4 على الجهاز");
        saveButton.setEnabled(false);
        previewCard.addView(saveButton, params(-1, dp(50), 0, 0, 0, 0));
        saveButton.setOnClickListener(v -> saveOutput());
        content.addView(previewCard, params(-1, -2, 0, 0, 0, 10));
        content.addView(buildTimelineCard(), params(-1, -2, 0, 0, 0, 10));
        content.addView(form, params(-1, -2, 0, 0, 0, 12));
        setContentView(root);
        String incomingTitle = getIntent().getStringExtra(EXTRA_TREND_TITLE);
        if (incomingTitle != null && !incomingTitle.trim().isEmpty()) titleInput.setText(incomingTitle.trim());
        String incomingScript = getIntent().getStringExtra(EXTRA_SCRIPT_TEXT);
        if (incomingScript != null && !incomingScript.trim().isEmpty()) captionInput.setText(defaultLowerThird(incomingScript));
        String incomingSource = getIntent().getStringExtra(EXTRA_TREND_SOURCE);
        String incomingAudioPath = getIntent().getStringExtra(EXTRA_AUDIO_PATH);
        if (incomingAudioPath != null && !incomingAudioPath.trim().isEmpty()) {
            File preparedAudio = new File(incomingAudioPath);
            if (preparedAudio.isFile() && preparedAudio.length() > 44) {
                audioUri = Uri.fromFile(preparedAudio);
                audioName.setText("تعليق صوتي من الكاتب" + (incomingSource == null ? "" : " · " + incomingSource));
                audioName.setTextColor(GOLD);
                testAudioButton.setEnabled(true);
            }
        }
        if (incomingTitle != null && !incomingTitle.trim().isEmpty()) {
            setStatus("وصل موضوع من الرادار" + (incomingSource == null ? "" : " — " + incomingSource) + ". اختر الوسائط لاختبارها ثم أنشئ MP4.", GOLD);
        }
    }

    private void openMediaPicker() {
        Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.setType("*/*");
        intent.putExtra(Intent.EXTRA_MIME_TYPES, new String[]{"image/*", "video/*"});
        intent.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);
        startActivityForResult(intent, PICK_MEDIA);
    }

    private void openAudioPicker() {
        Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.setType("audio/*");
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);
        startActivityForResult(intent, PICK_AUDIO);
    }

    private void openMusicPicker() {
        Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.setType("audio/*");
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);
        startActivityForResult(intent, PICK_MUSIC);
    }

    private void openBlendOverlayPicker() {
        Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.setType("image/*");
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);
        startActivityForResult(intent, PICK_BLEND_OVERLAY);
    }

    @Override protected void onActivityResult(int requestCode, int resultCode, @Nullable Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (resultCode != RESULT_OK || data == null) return;
        if (requestCode == PICK_MEDIA) {
            int flags = data.getFlags() & (Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);
            if (data.getClipData() != null) {
                for (int i = 0; i < data.getClipData().getItemCount(); i++) addPickedUri(data.getClipData().getItemAt(i).getUri(), flags);
            } else if (data.getData() != null) {
                addPickedUri(data.getData(), flags);
            }
            updateMediaList();
            refreshBlendTargets();
        } else if (requestCode == PICK_BLEND_OVERLAY && data.getData() != null) {
            Uri picked = data.getData();
            String mime = getContentResolver().getType(picked);
            if (mime != null && mime.startsWith("image/")) {
                blendOverlayUri = picked;
                persistReadPermission(picked, data.getFlags());
                blendOverlayName.setText("طبقة المزج: " + displayName(picked));
                blendOverlayName.setTextColor(GOLD);
                setStatus("اخترت طبقة المزج. حدّد المقطع ووضع المزج قبل التصدير.", GOLD);
            } else {
                setStatus("طبقة Blend تحتاج ملف صورة أو ملصق.", RED);
            }
        } else if (requestCode == PICK_AUDIO) {
            audioUri = data.getData();
            if (audioUri != null) {
                persistReadPermission(audioUri, data.getFlags());
                audioName.setText("الصوت المحدد: " + displayName(audioUri));
                audioName.setTextColor(GOLD);
                testAudioButton.setEnabled(true);
                setStatus("تم اختيار ملف الصوت. اضغط اختبار الصوت قبل إنشاء الفيديو.", GOLD);
            }
        } else if (requestCode == PICK_MUSIC) {
            musicUri = data.getData();
            if (musicUri != null) {
                persistReadPermission(musicUri, data.getFlags());
                musicName.setText("الخلفية: " + displayName(musicUri));
                musicName.setTextColor(GOLD);
                testMusicButton.setEnabled(true);
                setStatus("تم اختيار موسيقى/مؤثر خلفي. سيتم خفضه تلقائيًا ومزجه تحت صوت الراوي.", GOLD);
            }
        } else if (requestCode == SAVE_VIDEO && data.getData() != null) {
            copyOutputTo(data.getData());
        }
    }

    private void addPickedUri(Uri uri, int flags) {
        if (uri == null || mediaUris.contains(uri)) return;
        String type = getContentResolver().getType(uri);
        if (type == null || (!type.startsWith("image/") && !type.startsWith("video/"))) return;
        persistReadPermission(uri, flags);
        if (mediaUris.isEmpty()) selectedMediaIndex = 0;
        mediaUris.add(uri);
    }

    private void persistReadPermission(Uri uri, int flags) {
        try {
            if ((flags & Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION) != 0)
                getContentResolver().takePersistableUriPermission(uri, Intent.FLAG_GRANT_READ_URI_PERMISSION);
        } catch (SecurityException ignored) { }
    }

    private void refreshBlendTargets() {
        if (blendTargetSpinner == null) return;
        String[] targets;
        if (mediaUris.isEmpty()) {
            targets = new String[]{"اختر المقاطع أولًا"};
        } else {
            targets = new String[mediaUris.size()];
            for (int i = 0; i < mediaUris.size(); i++) {
                targets[i] = (i + 1) + " — " + displayName(mediaUris.get(i));
            }
        }
        ArrayAdapter<String> adapter = new ArrayAdapter<>(this, android.R.layout.simple_spinner_item, targets);
        adapter.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
        blendTargetSpinner.setAdapter(adapter);
        if (!mediaUris.isEmpty()) {
            int target = selectedMediaIndex >= 0 ? selectedMediaIndex : 0;
            blendTargetSpinner.setSelection(Math.min(target, mediaUris.size() - 1));
        }
    }

    private void updateMediaList() {
        if (mediaUris.isEmpty()) {
            mediaList.setText("لم تُختر صور أو مقاطع بعد.");
            mediaList.setTextColor(MUTED);
            if (clipTrack != null) clipTrack.removeAllViews();
            return;
        }
        StringBuilder names = new StringBuilder("الملفات المختارة بالترتيب:\n");
        for (int i = 0; i < mediaUris.size(); i++) {
            names.append(i + 1).append(". ").append(displayName(mediaUris.get(i))).append('\n');
        }
        mediaList.setText(names.toString().trim());
        mediaList.setTextColor(WHITE);
        if (clipTrack != null) {
            clipTrack.removeAllViews();
            for (int i = 0; i < mediaUris.size(); i++) {
                final int index = i;
                Button clip = secondaryButton((i == selectedMediaIndex ? "● " : "") + displayName(mediaUris.get(i)));
                clip.setTextColor(i == selectedMediaIndex ? Color.BLACK : WHITE);
                clip.setBackgroundColor(i == selectedMediaIndex ? GOLD : Color.rgb(47, 53, 75));
                clip.setMaxWidth(dp(180));
                clip.setSingleLine(true);
                clip.setEllipsize(TextUtils.TruncateAt.END);
                clipTrack.addView(clip, params(dp(150), dp(46), 0, 0, 7, 0));
                clip.setOnClickListener(v -> previewMediaAt(index));
            }
        }
    }

    private LinearLayout buildTimelineCard() {
        LinearLayout timeline = card();
        LinearLayout heading = new LinearLayout(this);
        heading.setGravity(Gravity.CENTER_VERTICAL);
        TextView label = text("المسارات", 17, WHITE, true);
        heading.addView(label, new LinearLayout.LayoutParams(0, dp(32), 1f));
        heading.addView(text("اسحب أفقيًا للتنقل بين المقاطع", 11, MUTED, false));
        timeline.addView(heading);
        addText(timeline, "V1  •  فيديو / صور", 12, MUTED, true, 5, 3);
        HorizontalScrollView clipsScroll = new HorizontalScrollView(this);
        clipsScroll.setHorizontalScrollBarEnabled(false);
        clipTrack = new LinearLayout(this);
        clipTrack.setOrientation(LinearLayout.HORIZONTAL);
        clipsScroll.addView(clipTrack);
        timeline.addView(clipsScroll, params(-1, dp(52), 0, 0, 0, 6));
        addTimelineLabel(timeline, "T1", "نص وكابشنز", "#6c58a5");
        addTimelineLabel(timeline, "A1", "موسيقى خلفية", "#155c91");
        addTimelineLabel(timeline, "A2", "تعليق الراوي", "#087f5b");
        updateMediaList();
        return timeline;
    }

    private void addTimelineLabel(LinearLayout parent, String track, String title, String color) {
        LinearLayout row = new LinearLayout(this);
        row.setGravity(Gravity.CENTER_VERTICAL);
        TextView trackName = text(track, 11, MUTED, true);
        trackName.setGravity(Gravity.CENTER);
        row.addView(trackName, params(dp(34), dp(28), 0, 0, 7, 0));
        TextView block = text(title, 12, WHITE, true);
        block.setSingleLine(true);
        block.setPadding(dp(10), 0, dp(10), 0);
        block.setBackgroundColor(Color.parseColor(color));
        row.addView(block, new LinearLayout.LayoutParams(0, dp(28), 1f));
        parent.addView(row, params(-1, dp(28), 0, 3, 0, 3));
    }

    private void activateTool(String tool) {
        switch (tool) {
            case "media": openMediaPicker(); break;
            case "audio": openAudioPicker(); break;
            case "text":
                titleInput.requestFocus();
                titleInput.setSelection(titleInput.length());
                break;
            case "captions":
                captionInput.requestFocus();
                captionInput.setSelection(captionInput.length());
                break;
            case "motion": templateModeSpinner.performClick(); break;
            case "export": buildVideo(); break;
            case "blend":
                if (blendOverlayUri == null) openBlendOverlayPicker();
                else blendModeSpinner.performClick();
                break;
            default: break;
        }
    }

    private void previewFirstMedia() {
        if (mediaUris.isEmpty()) {
            setStatus("اختر صورة أو فيديو أولًا لاختباره.", RED);
            return;
        }
        previewMediaAt(0);
    }

    private void previewMediaAt(int index) {
        if (index < 0 || index >= mediaUris.size()) return;
        selectedMediaIndex = index;
        updateMediaList();
        refreshBlendTargets();
        Uri uri = mediaUris.get(index);
        String type = getContentResolver().getType(uri);
        stopVideo();
        if (type != null && type.startsWith("image/")) {
            videoView.setVisibility(View.GONE);
            imageView.setVisibility(View.VISIBLE);
            imageView.setImageURI(uri);
            setStatus("معاينة الصورة الأولى من الملفات المحددة.", GOLD);
        } else {
            imageView.setVisibility(View.GONE);
            videoView.setVisibility(View.VISIBLE);
            videoView.setVideoURI(uri);
            videoView.setOnPreparedListener(mp -> {
                mp.setLooping(true);
                videoView.start();
                setStatus("معاينة الفيديو الأول من الملفات المحددة.", GOLD);
            });
            videoView.setOnErrorListener((mp, what, extra) -> {
                setStatus("تعذر تشغيل هذا المقطع على الجهاز. جرّب MP4 بترميز H.264.", RED);
                return true;
            });
        }
    }

    private void testSelectedAudio() {
        if (audioUri == null) {
            setStatus("اختر ملف صوت أولًا.", RED);
            return;
        }
        testAudioSource(audioUri, "تعليق الراوي");
    }

    private void testSelectedMusic() {
        if (musicUri == null) {
            setStatus("اختر موسيقى أو مؤثرًا صوتيًا أولًا.", RED);
            return;
        }
        testAudioSource(musicUri, "موسيقى الخلفية");
    }

    private void testAudioSource(Uri source, String label) {
        try {
            if (audioTester != null) { audioTester.release(); audioTester = null; }
            audioTester = new MediaPlayer();
            audioTester.setAudioAttributes(new AudioAttributes.Builder()
                    .setUsage(AudioAttributes.USAGE_MEDIA)
                    .setContentType(AudioAttributes.CONTENT_TYPE_MUSIC).build());
            audioTester.setDataSource(this, source);
            audioTester.setOnPreparedListener(mp -> {
                mp.setVolume(1f, 1f);
                mp.start();
                setStatus("نجح اختبار " + label + " وبدأ التشغيل. ارفع صوت الوسائط إذا لم تسمعه.", GOLD);
            });
            audioTester.setOnCompletionListener(mp -> setStatus("انتهى اختبار " + label + ".", GOLD));
            audioTester.setOnErrorListener((mp, what, extra) -> {
                setStatus("فشل تشغيل الصوت. رمز المشغل: " + what + "/" + extra, RED);
                return true;
            });
            audioTester.prepareAsync();
            setStatus("جارٍ تجهيز اختبار الصوت…", GOLD);
        } catch (Exception error) {
            setStatus("تعذر اختبار الصوت: " + safeMessage(error), RED);
        }
    }

    private VideoExportEngine exportEngine;

    private void buildVideo() {
        if (exporting) return;
        if (mediaUris.isEmpty()) {
            setStatus("اختر صورة أو فيديو واحدًا على الأقل.", RED);
            return;
        }
        stopVideo();
        if (audioTester != null) { audioTester.release(); audioTester = null; }
        buildButton.setEnabled(false);
        saveButton.setEnabled(false);
        progress.setProgress(0);
        progress.setVisibility(View.VISIBLE);
        cancelExportButton.setVisibility(View.VISIBLE);
        cancelExportButton.setEnabled(true);
        exporting = true;
        try {
            int imageSeconds = imageDurationSpinner.getSelectedItemPosition() + 2;
            boolean vertical = formatSpinner.getSelectedItemPosition() == 0;
            boolean output720p = resolutionSpinner.getSelectedItemPosition() == 0;
            boolean breakingNews = templateModeSpinner.getSelectedItemPosition() == 0;
            int width = vertical ? (output720p ? 720 : 1080) : (output720p ? 1280 : 1920);
            int height = vertical ? (output720p ? 1280 : 1920) : (output720p ? 720 : 1080);
            String headline = titleInput == null ? "" : compactText(titleInput.getText().toString(), 90);
            String lowerThird = captionInput == null ? "" : compactText(captionInput.getText().toString(), 120);
            String ticker = tickerInput == null ? "" : compactText(tickerInput.getText().toString(), 120);
            int colorPalette = colorPaletteSpinner == null ? 0 : colorPaletteSpinner.getSelectedItemPosition();
            int overlayTarget = blendTargetSpinner == null ? -1 : blendTargetSpinner.getSelectedItemPosition();
            VideoExportRequest.OverlayBlendMode blendMode = selectedBlendMode();
            int blendOpacity = selectedBlendOpacity();

            File directory = getExternalFilesDir(Environment.DIRECTORY_MOVIES);
            if (directory == null) directory = getFilesDir();
            File outputDir = new File(directory, "WorldNews");
            if (!outputDir.exists() && !outputDir.mkdirs()) {
                throw new IllegalStateException("تعذر تجهيز مجلد الفيديو على الهاتف.");
            }
            outputFile = new File(outputDir, "world-news-" + System.currentTimeMillis() + ".mp4");

            VideoExportRequest request = new VideoExportRequest(
                    mediaUris, audioUri, musicUri, headline, lowerThird, ticker,
                    outputFile, width, height, imageSeconds, selectedMusicGain(), breakingNews, colorPalette,
                    blendOverlayUri, overlayTarget, blendMode, blendOpacity);

            VideoExportEngine media3Fallback = new Media3VideoExportEngine(this, durationsUs ->
                    new NewsroomCanvasOverlay(headline, lowerThird, ticker, durationsUs, breakingNews, colorPalette));
            exportEngine = new VideoExportEngineCoordinator(
                    new FfmpegVideoExportEngine(this), media3Fallback);
            exportEngine.export(request, new VideoExportEngine.Listener() {
                @Override public void onProgress(int percent) {
                    if (isFinishing() || isDestroyed()) return;
                    progress.setProgress(percent);
                    status.setText("جارٍ إنشاء MP4 على الجهاز… " + percent + "%");
                }

                @Override public void onCompleted(File file) {
                    if (isFinishing() || isDestroyed()) return;
                    exporting = false;
                    progress.setProgress(100);
                    progress.setVisibility(View.GONE);
                    cancelExportButton.setVisibility(View.GONE);
                    buildButton.setEnabled(true);
                    saveButton.setEnabled(file != null && file.isFile() && file.length() > 0L);
                    if (saveButton.isEnabled()) {
                        outputFile = file;
                        setStatus("اكتمل إنشاء MP4 محليًا (" + humanSize(file.length()) + "). شغّل المعاينة أو احفظه على الجهاز.", GOLD);
                        playOutput();
                    } else {
                        setStatus("انتهى التصدير لكن ملف MP4 غير موجود.", RED);
                    }
                }

                @Override public void onError(Exception error) {
                    if (isFinishing() || isDestroyed()) return;
                    exporting = false;
                    progress.setVisibility(View.GONE);
                    cancelExportButton.setVisibility(View.GONE);
                    cancelExportButton.setEnabled(true);
                    buildButton.setEnabled(true);
                    saveButton.setEnabled(false);
                    if (error instanceof CancellationException) {
                        setStatus("تم إلغاء التصدير وتنظيف الملف المؤقت.", MUTED);
                    } else {
                        setStatus("فشل إنشاء MP4: " + safeMessage(error) + " — جرّب تقليل الملفات أو استخدام فيديو MP4/H.264.", RED);
                    }
                }
            });
            status.setText("بدأ إنشاء الفيديو على الجهاز…");
            status.setTextColor(GOLD);
        } catch (Exception error) {
            exporting = false;
            progress.setVisibility(View.GONE);
            cancelExportButton.setVisibility(View.GONE);
            cancelExportButton.setEnabled(true);
            buildButton.setEnabled(true);
            saveButton.setEnabled(false);
            setStatus("تعذر بدء إنشاء الفيديو: " + safeMessage(error), RED);
        }
    }

    private void playOutput() {
        if (outputFile == null || !outputFile.isFile()) return;
        imageView.setVisibility(View.GONE);
        videoView.setVisibility(View.VISIBLE);
        videoView.setVideoPath(outputFile.getAbsolutePath());
        videoView.setOnPreparedListener(mp -> {
            mp.setLooping(true);
            videoView.start();
        });
        videoView.setOnErrorListener((mp, what, extra) -> {
            setStatus("تم إنشاء الملف لكن تعذرت معاينته داخل التطبيق. احفظه وجرب مشغل الهاتف. الرمز: " + what + "/" + extra, RED);
            return true;
        });
    }

    private float selectedMusicGain() {
        int position = musicVolumeSpinner == null ? 1 : musicVolumeSpinner.getSelectedItemPosition();
        return position == 0 ? 0.10f : position == 2 ? 0.28f : 0.18f;
    }

    private VideoExportRequest.OverlayBlendMode selectedBlendMode() {
        int position = blendModeSpinner == null ? 0 : blendModeSpinner.getSelectedItemPosition();
        switch (position) {
            case 1: return VideoExportRequest.OverlayBlendMode.MULTIPLY;
            case 2: return VideoExportRequest.OverlayBlendMode.SCREEN;
            case 3: return VideoExportRequest.OverlayBlendMode.OVERLAY;
            default: return VideoExportRequest.OverlayBlendMode.NORMAL;
        }
    }

    private int selectedBlendOpacity() {
        int position = blendOpacitySpinner == null ? 0 : blendOpacitySpinner.getSelectedItemPosition();
        switch (position) {
            case 1: return 75;
            case 2: return 50;
            case 3: return 25;
            default: return 100;
        }
    }

    private long getMediaDurationMs(Uri uri) {
        MediaMetadataRetriever retriever = new MediaMetadataRetriever();
        try {
            retriever.setDataSource(this, uri);
            String duration = retriever.extractMetadata(MediaMetadataRetriever.METADATA_KEY_DURATION);
            return duration == null ? 0L : Math.max(0L, Long.parseLong(duration));
        } catch (Exception ignored) {
            return 0L;
        } finally {
            try { retriever.release(); } catch (Exception ignored) { }
        }
    }

    private static final class ShortPalette {
        final int background;
        final int card;
        final int ink;
        final int accent;
        final int footer;
        final int softPanel;

        private ShortPalette(int background, int card, int ink, int accent, int footer, int softPanel) {
            this.background = background;
            this.card = card;
            this.ink = ink;
            this.accent = accent;
            this.footer = footer;
            this.softPanel = softPanel;
        }

        static ShortPalette from(int index) {
            switch (index) {
                case 1: return new ShortPalette(Color.rgb(17, 43, 78), Color.WHITE, Color.rgb(16, 37, 67), Color.rgb(220, 28, 40), Color.rgb(16, 37, 67), Color.rgb(239, 243, 248));
                case 2: return new ShortPalette(Color.rgb(25, 26, 31), Color.rgb(250, 249, 246), Color.rgb(28, 31, 39), Color.rgb(230, 167, 45), Color.rgb(28, 31, 39), Color.rgb(239, 237, 232));
                case 3: return new ShortPalette(Color.rgb(7, 105, 84), Color.WHITE, Color.rgb(16, 55, 55), Color.rgb(244, 188, 54), Color.rgb(16, 55, 55), Color.rgb(232, 244, 238));
                default: return new ShortPalette(Color.rgb(220, 16, 27), Color.WHITE, Color.rgb(20, 35, 67), Color.rgb(220, 16, 27), Color.rgb(20, 35, 67), Color.rgb(245, 246, 249));
            }
        }
    }

    private final class NewsroomCanvasOverlay extends CanvasOverlay {
        private final String headline;
        private final String lowerThird;
        private final String ticker;
        private final List<Long> clipDurationsUs;
        private final boolean breakingNews;
        private final ShortPalette palette;
        private int canvasWidth;
        private int canvasHeight;
        private StaticLayout headlineLayout;
        private StaticLayout lowerThirdLayout;
        private final Paint shapePaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint tickerPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint blackPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint photoClearPaint = new Paint(Paint.ANTI_ALIAS_FLAG);

        NewsroomCanvasOverlay(String headline, String lowerThird, String ticker,
                List<Long> clipDurationsUs, boolean breakingNews, int paletteIndex) {
            super(false);
            this.headline = headline.isEmpty() ? "أخبار العالم" : headline;
            this.lowerThird = lowerThird;
            this.ticker = ticker.isEmpty() ? "آخر التطورات" : ticker;
            this.clipDurationsUs = new ArrayList<>(clipDurationsUs);
            this.breakingNews = breakingNews;
            this.palette = ShortPalette.from(paletteIndex);
            tickerPaint.setColor(palette.card);
            tickerPaint.setTypeface(Typeface.create("sans-serif", Typeface.BOLD));
            tickerPaint.setTextAlign(Paint.Align.LEFT);
            blackPaint.setColor(Color.BLACK);
            photoClearPaint.setXfermode(new PorterDuffXfermode(PorterDuff.Mode.CLEAR));
        }

        @Override public void setCanvasSize(int width, int height) {
            super.setCanvasSize(width, height);
            canvasWidth = width;
            canvasHeight = height;
            float shortSide = Math.min(width, height);
            headlineLayout = makeTextLayout(headline, shortSide * 0.052f, width * 0.74f, 3, palette.ink);
            lowerThirdLayout = makeTextLayout(lowerThird, shortSide * 0.029f, width * 0.74f, 2, palette.ink);
            tickerPaint.setTextSize(shortSide * 0.026f);
        }

        @Override public void onDraw(Canvas canvas, long presentationTimeUs) {
            int width = canvas.getWidth();
            int height = canvas.getHeight();
            if (width <= 0 || height <= 0) return;
            canvas.drawColor(Color.TRANSPARENT, PorterDuff.Mode.CLEAR);
            if (canvasWidth != width || canvasHeight != height || headlineLayout == null) setCanvasSize(width, height);
            float shortSide = Math.min(width, height);

            canvas.drawColor(palette.background);
            drawPulseCircles(canvas, presentationTimeUs, new RectF(0, 0, width, height), shortSide);
            RectF card = new RectF(width * 0.075f, height * 0.105f, width * 0.925f, height * 0.89f);
            shapePaint.setColor(Color.argb(58, 0, 0, 0));
            canvas.drawRoundRect(new RectF(card.left, card.top + shortSide * 0.018f, card.right, card.bottom + shortSide * 0.018f), shortSide * 0.045f, shortSide * 0.045f, shapePaint);
            shapePaint.setColor(palette.card);
            canvas.drawRoundRect(card, shortSide * 0.045f, shortSide * 0.045f, shapePaint);

            RectF brandBox = new RectF(width * 0.15f, height * 0.14f, width * 0.85f, height * 0.198f);
            shapePaint.setColor(palette.softPanel);
            canvas.drawRoundRect(brandBox, shortSide * 0.018f, shortSide * 0.018f, shapePaint);
            tickerPaint.setColor(palette.ink);
            tickerPaint.setTypeface(Typeface.create("sans-serif", Typeface.BOLD));
            tickerPaint.setTextAlign(Paint.Align.CENTER);
            tickerPaint.setTextSize(shortSide * 0.028f);
            canvas.drawText("WORLD NEWS  •  أخبار العالم", brandBox.centerX(), brandBox.centerY() + shortSide * 0.010f, tickerPaint);

            RectF photo = new RectF(width * 0.145f, height * 0.218f, width * 0.855f, height * 0.493f);
            canvas.drawRoundRect(photo, shortSide * 0.027f, shortSide * 0.027f, photoClearPaint);
            shapePaint.setColor(palette.accent);
            canvas.drawRoundRect(new RectF(photo.left, photo.top, photo.right, photo.top + shortSide * 0.010f), shortSide * 0.005f, shortSide * 0.005f, shapePaint);

            RectF badge = new RectF(width * 0.395f, height * 0.468f, width * 0.605f, height * 0.525f);
            shapePaint.setColor(Color.argb(38, 0, 0, 0));
            canvas.drawRoundRect(new RectF(badge.left, badge.top + shortSide * 0.006f, badge.right, badge.bottom + shortSide * 0.006f), shortSide * 0.03f, shortSide * 0.03f, shapePaint);
            shapePaint.setColor(palette.card);
            canvas.drawRoundRect(badge, shortSide * 0.03f, shortSide * 0.03f, shapePaint);
            tickerPaint.setColor(palette.ink);
            tickerPaint.setTextSize(shortSide * 0.033f);
            canvas.drawText(breakingNews ? "عاجل" : "الآن", badge.centerX(), badge.centerY() + shortSide * 0.011f, tickerPaint);

            drawCenteredLayout(canvas, headlineLayout, new RectF(width * 0.13f, height * 0.545f, width * 0.87f, height * 0.738f));
            if (!lowerThird.isEmpty()) {
                RectF captionBounds = new RectF(width * 0.15f, height * 0.742f, width * 0.85f, height * 0.822f);
                drawCenteredLayout(canvas, lowerThirdLayout, captionBounds);
            }

            float footerTop = height * 0.848f;
            Path cardClip = new Path();
            cardClip.addRoundRect(card, shortSide * 0.045f, shortSide * 0.045f, Path.Direction.CW);
            canvas.save();
            canvas.clipPath(cardClip);
            shapePaint.setColor(palette.footer);
            canvas.drawRect(card.left, footerTop, card.right, card.bottom, shapePaint);
            shapePaint.setColor(palette.accent);
            canvas.drawRect(card.left, footerTop, card.right, footerTop + shortSide * 0.007f, shapePaint);
            tickerPaint.setTextAlign(Paint.Align.LEFT);
            tickerPaint.setColor(palette.card);
            tickerPaint.setTextSize(shortSide * 0.026f);
            String movingText = "  " + ticker + "   •   WORLD NEWS   •   " + ticker + "  ";
            float textWidth = tickerPaint.measureText(movingText);
            canvas.save();
            canvas.clipRect(card.left, footerTop, card.right, card.bottom);
            if (textWidth > 0f) {
                float offset = VideoTransitionMath.tickerOffset(presentationTimeUs, textWidth, shortSide * 0.09f);
                float baseline = footerTop + (card.bottom - footerTop) * 0.68f;
                for (float x = card.right - offset; x > card.left - textWidth; x -= textWidth) canvas.drawText(movingText, x, baseline, tickerPaint);
            }
            canvas.restore();
            canvas.restore();

            long localTimeUs = 0L;
            long clipEndUs = 0L;
            boolean hasKnownDurations = false;
            for (Long clipDurationUs : clipDurationsUs) {
                long durationUs = clipDurationUs == null ? 0L : clipDurationUs;
                if (durationUs <= 0L) continue;
                hasKnownDurations = true;
                clipEndUs += durationUs;
                if (presentationTimeUs <= clipEndUs) {
                    localTimeUs = Math.max(0L, presentationTimeUs - (clipEndUs - durationUs));
                    int alpha = VideoTransitionMath.blackAlphaAt(localTimeUs, durationUs);
                    if (alpha > 0) {
                        blackPaint.setAlpha(alpha);
                        canvas.drawRect(0, 0, width, height, blackPaint);
                        blackPaint.setAlpha(255);
                    }
                    break;
                }
            }
            if (!hasKnownDurations) {
                int alpha = VideoTransitionMath.blackAlphaAt(presentationTimeUs, 0L);
                if (alpha > 0) {
                    blackPaint.setAlpha(alpha);
                    canvas.drawRect(0, 0, width, height, blackPaint);
                    blackPaint.setAlpha(255);
                }
            }
        }

        private void drawPulseCircles(Canvas canvas, long timeUs, RectF block, float shortSide) {
            Paint pulse = new Paint(Paint.ANTI_ALIAS_FLAG);
            pulse.setStyle(Paint.Style.STROKE);
            pulse.setStrokeWidth(Math.max(2f, shortSide * 0.004f));
            float time = (timeUs / 1_000_000f) % 2.6f;
            float[] centers = {widthOf(block) * 0.78f, widthOf(block) * 0.20f, widthOf(block) * 0.62f};
            float[] y = {block.top + shortSide * 0.27f, block.top + shortSide * 0.58f, block.top + shortSide * 0.53f};
            float[] phase = {0f, 0.8f, 1.5f};
            for (int i = 0; i < centers.length; i++) {
                float p = (time + phase[i]) % 2.6f;
                float radius = shortSide * (0.035f + 0.34f * p / 2.6f);
                pulse.setColor(Color.argb((int) (125f * (1f - p / 2.6f)), 255, 150, 150));
                canvas.drawCircle(centers[i], y[i], radius, pulse);
                pulse.setColor(Color.argb((int) (80f * (1f - p / 2.6f)), 255, 220, 180));
                canvas.drawCircle(centers[i], y[i], radius * 0.52f, pulse);
            }
        }

        private float widthOf(RectF value) { return value.right; }

        private StaticLayout makeTextLayout(String value, float textSize, float layoutWidth, int maxLines, int textColor) {
            android.text.TextPaint paint = new android.text.TextPaint(Paint.ANTI_ALIAS_FLAG);
            paint.setColor(textColor);
            paint.setTextSize(textSize);
            paint.setTypeface(Typeface.create("sans-serif", Typeface.BOLD));
            return StaticLayout.Builder.obtain(value, 0, value.length(), paint, Math.max(1, (int) layoutWidth))
                    .setAlignment(Layout.Alignment.ALIGN_CENTER)
                    .setTextDirection(TextDirectionHeuristics.RTL)
                    .setIncludePad(false)
                    .setMaxLines(maxLines)
                    .setEllipsize(TextUtils.TruncateAt.END)
                    .build();
        }

        private void drawCenteredLayout(Canvas canvas, StaticLayout layout, RectF bounds) {
            if (layout == null) return;
            float y = bounds.top + Math.max(0f, (bounds.height() - layout.getHeight()) / 2f);
            canvas.save();
            canvas.translate(bounds.left + (bounds.width() - layout.getWidth()) / 2f, y);
            layout.draw(canvas);
            canvas.restore();
        }
    }

    private String compactText(String raw, int maxLength) {
        if (raw == null) return "";
        String clean = raw.replaceAll("[\\r\\n\\t]+", " ").replaceAll("\\s+", " ").trim();
        return clean.length() <= maxLength ? clean : clean.substring(0, maxLength - 1).trim() + "…";
    }

    private String defaultLowerThird(String script) {
        String narration = script == null ? "" : script;
        String marker = "التعليق الصوتي الكامل:";
        int markerIndex = narration.indexOf(marker);
        if (markerIndex >= 0) narration = narration.substring(markerIndex + marker.length()).trim();
        String[] sentences = narration.split("[\\r\\n]+|(?<=[.!؟])\\s+", 2);
        return compactText(sentences.length == 0 ? narration : sentences[0], 100);
    }

    private void showFfmpegLicenseNotice() {
        String notice = "يستخدم التطبيق FFmpegKitNext 9.0.2 المبني محليًا لمعمارية arm64-v8a، "
                + "مع ترميز H.264 بواسطة libx264 وإعداد GPL مفعّل.\n\n"
                + "مكتبة FFmpeg ذات libx264 هنا مشمولة بمتطلبات GPL، وليس LGPL فقط. قبل توزيع APK "
                + "عام يجب مراجعة الالتزامات القانونية ومصدر المكتبة وإشعارات مكوناتها؛ لا توزّع هذه النسخة "
                + "قبل إتمام المراجعة. راجع android-app/FFMPEG_LICENSES.md. هذا تنبيه تعريفي وليس استشارة قانونية.";
        new AlertDialog.Builder(this)
                .setTitle("تراخيص محرّك الفيديو")
                .setMessage(notice)
                .setPositiveButton("حسنًا", null)
                .show();
    }

    private void saveOutput() {
        if (outputFile == null || !outputFile.isFile()) {
            setStatus("لا يوجد MP4 جاهز للحفظ.", RED);
            return;
        }
        Intent intent = new Intent(Intent.ACTION_CREATE_DOCUMENT);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.setType("video/mp4");
        intent.putExtra(Intent.EXTRA_TITLE, outputFile.getName());
        startActivityForResult(intent, SAVE_VIDEO);
    }

    private void copyOutputTo(Uri destination) {
        try (InputStream input = new java.io.FileInputStream(outputFile);
             OutputStream output = getContentResolver().openOutputStream(destination, "w")) {
            if (output == null) throw new IllegalStateException("لم يفتح الهاتف موقع حفظ الملف.");
            byte[] buffer = new byte[256 * 1024];
            int count;
            while ((count = input.read(buffer)) != -1) output.write(buffer, 0, count);
            output.flush();
            setStatus("تم حفظ الفيديو على الجهاز بنجاح: " + outputFile.getName(), GOLD);
        } catch (Exception error) {
            setStatus("فشل حفظ الفيديو: " + safeMessage(error), RED);
        }
    }

    private void clearPreview() {
        stopVideo();
        imageView.setImageDrawable(null);
        imageView.setVisibility(View.GONE);
    }

    private void stopVideo() {
        if (videoView != null) {
            try { videoView.stopPlayback(); } catch (Exception ignored) { }
        }
    }

    private String displayName(Uri uri) {
        try (Cursor cursor = getContentResolver().query(uri, null, null, null, null)) {
            if (cursor != null && cursor.moveToFirst()) {
                int index = cursor.getColumnIndex(OpenableColumns.DISPLAY_NAME);
                if (index >= 0) return cursor.getString(index);
            }
        } catch (Exception ignored) { }
        String last = uri.getLastPathSegment();
        return last == null ? "ملف وسائط" : last;
    }

    private String humanSize(long bytes) {
        if (bytes < 1024L * 1024L) return (bytes / 1024L) + " كيلوبايت";
        return String.format(java.util.Locale.US, "%.1f ميغابايت", bytes / (1024.0 * 1024.0));
    }

    private String safeMessage(Exception error) {
        String message = error.getMessage();
        if (message == null || message.trim().isEmpty()) return error.getClass().getSimpleName();
        return message.replaceAll("(?i)(bearer\\s+)[A-Za-z0-9._-]+", "$1[محذوف]").substring(0, Math.min(350, message.length()));
    }

    private void setStatus(String message, int color) {
        if (status != null) {
            status.setText(message);
            status.setTextColor(color);
        }
    }

    private LinearLayout card() {
        LinearLayout layout = new LinearLayout(this);
        layout.setOrientation(LinearLayout.VERTICAL);
        layout.setPadding(dp(15), dp(15), dp(15), dp(15));
        layout.setBackgroundColor(CARD);
        return layout;
    }

    private void addLabel(LinearLayout parent, String label) {
        TextView view = text(label, 14, WHITE, true);
        parent.addView(view, params(-1, -2, 0, 4, 0, 2));
    }

    private void addText(LinearLayout parent, String value, int size, int color, boolean bold, int top, int bottom) {
        parent.addView(text(value, size, color, bold), params(-1, -2, 0, top, 0, bottom));
    }

    private TextView text(String value, int size, int color, boolean bold) {
        TextView view = new TextView(this);
        view.setText(value);
        view.setTextSize(size);
        view.setTextColor(color);
        view.setGravity(Gravity.RIGHT | Gravity.CENTER_VERTICAL);
        if (bold) view.setTypeface(null, android.graphics.Typeface.BOLD);
        view.setLineSpacing(dp(2), 1f);
        return view;
    }

    private EditText input(String hint) {
        EditText field = new EditText(this);
        field.setSingleLine(true);
        field.setTextColor(WHITE);
        field.setHintTextColor(MUTED);
        field.setHint(hint);
        field.setTextSize(15);
        field.setPadding(dp(12), dp(9), dp(12), dp(9));
        field.setBackgroundColor(Color.rgb(27, 28, 35));
        field.setTextDirection(View.TEXT_DIRECTION_RTL);
        return field;
    }

    private Spinner spinner(String[] values) {
        Spinner spinner = new Spinner(this);
        ArrayAdapter<String> adapter = new ArrayAdapter<String>(this, android.R.layout.simple_spinner_item, values) {
            @Override public View getView(int position, View convertView, android.view.ViewGroup parent) {
                TextView view = (TextView) super.getView(position, convertView, parent);
                view.setTextColor(WHITE);
                view.setPadding(dp(12), dp(7), dp(12), dp(7));
                return view;
            }
            @Override public View getDropDownView(int position, View convertView, android.view.ViewGroup parent) {
                TextView view = (TextView) super.getDropDownView(position, convertView, parent);
                view.setTextColor(WHITE);
                view.setBackgroundColor(CARD);
                view.setPadding(dp(12), dp(10), dp(12), dp(10));
                return view;
            }
        };
        adapter.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
        spinner.setAdapter(adapter);
        return spinner;
    }

    private Button button(String label) {
        Button button = secondaryButton(label);
        button.setBackgroundColor(GOLD);
        button.setTextColor(Color.rgb(20, 16, 8));
        button.setTypeface(null, android.graphics.Typeface.BOLD);
        return button;
    }

    private Button secondaryButton(String label) {
        Button button = new Button(this);
        button.setText(label);
        button.setTextColor(WHITE);
        button.setAllCaps(false);
        button.setTextSize(14);
        button.setBackgroundColor(Color.rgb(39, 40, 49));
        return button;
    }

    private LinearLayout.LayoutParams params(int width, int height, int left, int top, int right, int bottom) {
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(width, height);
        params.setMargins(dp(left), dp(top), dp(right), dp(bottom));
        return params;
    }

    private int dp(int value) { return Math.round(value * getResources().getDisplayMetrics().density); }

    @Override protected void onDestroy() {
        if (exporting && exportEngine != null) {
            try { exportEngine.cancel(); } catch (Exception ignored) { }
        }
        stopVideo();
        if (audioTester != null) { audioTester.release(); audioTester = null; }
        super.onDestroy();
    }
}

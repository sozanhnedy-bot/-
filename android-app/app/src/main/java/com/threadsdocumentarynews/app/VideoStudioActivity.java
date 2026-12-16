package com.threadsdocumentarynews.app;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.database.Cursor;
import android.graphics.Color;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.PorterDuff;
import android.graphics.PorterDuffXfermode;
import android.graphics.LinearGradient;
import android.graphics.Path;
import android.graphics.Shader;
import android.graphics.RectF;
import android.graphics.Typeface;
import android.media.AudioAttributes;
import android.media.MediaMetadataRetriever;
import android.media.MediaPlayer;
import android.net.Uri;
import android.os.Build;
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
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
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
    private static final int GOLD = Color.rgb(255, 187, 54);
    private static final int BG = Color.rgb(8, 9, 13);
    private static final int CARD = Color.rgb(20, 21, 27);
    private static final int WHITE = Color.rgb(248, 247, 244);
    private static final int MUTED = Color.rgb(164, 164, 171);
    private static final int RED = Color.rgb(255, 130, 115);

    private final ArrayList<Uri> mediaUris = new ArrayList<>();
    private EditText titleInput;
    private EditText captionInput;
    private EditText tickerInput;
    private Spinner imageDurationSpinner;
    private Spinner formatSpinner;
    private Spinner templateModeSpinner;
    private Spinner colorPaletteSpinner;
    private Spinner resolutionSpinner;
    private TextView mediaList;
    private LinearLayout mediaListBox;
    private final ExecutorService thumbnails = Executors.newSingleThreadExecutor();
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
    private FrameLayout previewFrame;
    private VideoView videoView;
    private ImageView imageView;
    private Uri audioUri;
    private Uri musicUri;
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
        TextView header = text("استوديو الفيديو", 21, WHITE, true);
        header.setGravity(Gravity.RIGHT | Gravity.CENTER_VERTICAL);
        header.setPadding(dp(20), dp(12), dp(20), dp(12));
        root.addView(header, new LinearLayout.LayoutParams(-1, dp(58)));

        // The landscape editor shell opens from here while it is still a first version: the studio
        // below stays exactly as it is, and this button is the only way in until the shell can do
        // everything the studio can.
        Button editorButton = secondaryButton("المحرر الأفقي (نسخة أولية)");
        LinearLayout.LayoutParams editorParams = new LinearLayout.LayoutParams(-1, dp(44));
        editorParams.setMargins(dp(16), 0, dp(16), dp(6));
        root.addView(editorButton, editorParams);
        editorButton.setOnClickListener(v -> startActivity(new Intent(this, EditorActivity.class)));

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
        templateModeSpinner = spinner(new String[]{"أخبار عاجلة", "أخبار عادية"});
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
        Button fromFeed = button("اختر خبرًا من موقعي");
        fromFeed.setOnClickListener(v -> loadFeedTopics(fromFeed));
        form.addView(fromFeed, params(-1, dp(46), 0, 0, 0, 8));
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
            updateMediaList();
            clearPreview();
            setStatus("تم مسح الوسائط المحددة.", MUTED);
        });
        mediaList = text("لم تُختر صور أو مقاطع بعد.", 13, MUTED, false);
        mediaList.setPadding(dp(12), dp(9), dp(12), dp(9));
        mediaList.setBackgroundColor(Color.rgb(27, 28, 35));
        form.addView(mediaList, params(-1, -2, 0, 0, 0, 6));
        mediaListBox = new LinearLayout(this);
        mediaListBox.setOrientation(LinearLayout.VERTICAL);
        form.addView(mediaListBox, params(-1, -2, 0, 0, 0, 10));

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
        content.addView(form, params(-1, -2, 0, 0, 0, 12));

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
        content.addView(previewCard, params(-1, -2, 0, 0, 0, 0));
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
        if (uri == null) return;
        String name = displayName(uri);
        if (mediaUris.contains(uri)) {
            setStatus("«" + name + "» موجود في القائمة بالفعل.", MUTED);
            return;
        }
        String type = getContentResolver().getType(uri);
        // Some providers (WhatsApp, Drive, several Samsung pickers) report no MIME type or
        // application/octet-stream for a perfectly good photo, so fall back to the extension
        // and say why when a file really cannot be used, instead of dropping it silently.
        boolean usable = (type != null && (type.startsWith("image/") || type.startsWith("video/")))
                || looksLikeImage(name) || looksLikeVideo(name);
        if (!usable) {
            setStatus("لم يُقبل الملف «" + name + "»: نوعه " + (type == null ? "غير معروف" : type)
                    + " وامتداده غير مدعوم. اختر صورة أو فيديو.", RED);
            return;
        }
        persistReadPermission(uri, flags);
        String rejection = unreadableReason(uri, name);
        if (rejection != null) {
            setStatus(rejection, RED);
            return;
        }
        mediaUris.add(uri);
    }

    /**
     * Reads the file once and returns null when it can be used, or a sentence that names the file,
     * the format and the reason. A file is never dropped silently.
     */
    private String unreadableReason(Uri uri, String name) {
        String ext = extensionOf(name);
        if (looksLikeImage(name) || (getContentResolver().getType(uri) != null
                && getContentResolver().getType(uri).startsWith("image/"))) {
            if ((ext.equals("heic") || ext.equals("heif")) && Build.VERSION.SDK_INT < 28) {
                return "«" + name + "» بصيغة HEIC، وأندرويد " + Build.VERSION.SDK_INT
                        + " مش بيفك الصيغة دي. المشكلة في نسخة النظام على الجهاز مش في التطبيق: HEIC محتاج أندرويد 9 أو أحدث.";
            }
            if (ext.equals("avif") && Build.VERSION.SDK_INT < 31) {
                return "«" + name + "» بصيغة AVIF، وأندرويد " + Build.VERSION.SDK_INT
                        + " مش بيفكها. المشكلة في نسخة النظام: AVIF محتاج أندرويد 12 أو أحدث.";
            }
            BitmapFactory.Options bounds = new BitmapFactory.Options();
            bounds.inJustDecodeBounds = true;
            try (InputStream in = getContentResolver().openInputStream(uri)) {
                BitmapFactory.decodeStream(in, null, bounds);
            } catch (Exception exc) {
                return "تعذر فتح «" + name + "»: " + exc.getClass().getSimpleName() + ". جرّب تختاره من مكان تاني على الجهاز.";
            }
            if (bounds.outWidth <= 0 || bounds.outHeight <= 0) {
                return "تعذر قراءة «" + name + "» كصورة" + (ext.isEmpty() ? "" : " (" + ext + ")")
                        + ". الملف تالف أو صيغته مش مدعومة على هذا الجهاز.";
            }
            return null;
        }
        if (looksLikeVideo(name) || (getContentResolver().getType(uri) != null
                && getContentResolver().getType(uri).startsWith("video/"))) {
            MediaMetadataRetriever retriever = new MediaMetadataRetriever();
            try {
                retriever.setDataSource(this, uri);
                String duration = retriever.extractMetadata(MediaMetadataRetriever.METADATA_KEY_DURATION);
                if (duration == null || Long.parseLong(duration) <= 0L) {
                    return "«" + name + "» اتفتح لكن من غير مدة معروفة، فمش ممكن يستخدم في الفيديو.";
                }
                return null;
            } catch (Exception exc) {
                return "تعذر قراءة «" + name + "»" + (ext.isEmpty() ? "" : " (" + ext + ")")
                        + ": " + exc.getClass().getSimpleName() + ". الملف تالف أو ترميزه مش مدعوم.";
            } finally {
                try { retriever.release(); } catch (Exception ignored) { }
            }
        }
        return null;
    }

    /** "تنزيل (3).png" is the name the browser gave the download, not a label worth showing. */
    private String friendlyName(Uri uri, int position) {
        String raw = displayName(uri);
        String ext = extensionOf(raw);
        String kind = looksLikeVideo(raw) ? "فيديو" : "صورة";
        return kind + " " + (position + 1) + (ext.isEmpty() ? "" : " · " + ext);
    }

    private static String extensionOf(String name) {
        if (name == null) return "";
        int dot = name.lastIndexOf('.');
        return dot < 0 ? "" : name.substring(dot + 1).toLowerCase(java.util.Locale.US);
    }

    private static boolean looksLikeImage(String name) {
        String ext = extensionOf(name);
        return ext.equals("jpg") || ext.equals("jpeg") || ext.equals("png") || ext.equals("webp")
                || ext.equals("heic") || ext.equals("heif") || ext.equals("bmp") || ext.equals("gif")
                || ext.equals("avif") || ext.equals("tif") || ext.equals("tiff");
    }

    private static boolean looksLikeVideo(String name) {
        String ext = extensionOf(name);
        return ext.equals("mp4") || ext.equals("mov") || ext.equals("m4v") || ext.equals("3gp")
                || ext.equals("mkv") || ext.equals("webm") || ext.equals("avi") || ext.equals("ts");
    }

    private void persistReadPermission(Uri uri, int flags) {
        try {
            if ((flags & Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION) != 0)
                getContentResolver().takePersistableUriPermission(uri, Intent.FLAG_GRANT_READ_URI_PERMISSION);
        } catch (SecurityException ignored) { }
    }

    private void updateMediaList() {
        if (mediaUris.isEmpty()) {
            mediaList.setText("لم تُختر صور أو مقاطع بعد.");
            mediaList.setTextColor(MUTED);
            return;
        }
        StringBuilder names = new StringBuilder("الملفات المختارة بالترتيب:\n");
        for (int i = 0; i < mediaUris.size(); i++) {
            names.append(i + 1).append(". ").append(friendlyName(mediaUris.get(i), i)).append('\n');
        }
        mediaList.setText(names.toString().trim());
        mediaList.setTextColor(WHITE);
        if (mediaListBox == null) return;
        mediaListBox.removeAllViews();
        for (int i = 0; i < mediaUris.size(); i++) {
            mediaListBox.addView(mediaRow(i, mediaUris.get(i)));
        }
    }

    /** One chosen file: a thumbnail, its name and position, and the three things he can do to it. */
    private View mediaRow(final int position, final Uri uri) {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setPadding(dp(8), dp(6), dp(8), dp(6));
        row.setBackground(roundRect(CARD, Color.rgb(52, 54, 63), 12));

        ImageView thumb = new ImageView(this);
        thumb.setScaleType(ImageView.ScaleType.CENTER_CROP);
        thumb.setBackgroundColor(Color.rgb(27, 28, 35));
        row.addView(thumb, new LinearLayout.LayoutParams(dp(44), dp(44)));

        TextView label = new TextView(this);
        label.setText((position + 1) + ". " + friendlyName(uri, position));
        label.setTextColor(WHITE);
        label.setTextSize(12);
        label.setMaxLines(2);
        LinearLayout.LayoutParams labelParams = new LinearLayout.LayoutParams(0, -2, 1f);
        labelParams.setMargins(dp(8), 0, dp(8), 0);
        row.addView(label, labelParams);

        Button up = tinyButton("▲");
        up.setEnabled(position > 0);
        up.setOnClickListener(v -> moveMedia(position, position - 1));
        row.addView(up);
        Button down = tinyButton("▼");
        down.setEnabled(position < mediaUris.size() - 1);
        down.setOnClickListener(v -> moveMedia(position, position + 1));
        row.addView(down);
        Button remove = tinyButton("✕");
        remove.setOnClickListener(v -> {
            if (position < mediaUris.size()) {
                String name = displayName(mediaUris.get(position));
                mediaUris.remove(position);
                updateMediaList();
                setStatus("تم حذف «" + name + "» من القائمة.", MUTED);
            }
        });
        row.addView(remove);

        loadThumbnail(uri, thumb);
        return row;
    }

    private Button tinyButton(String label) {
        Button button = new Button(this);
        button.setText(label);
        button.setTextSize(13);
        button.setTextColor(WHITE);
        button.setBackground(roundRect(Color.rgb(31, 33, 41), Color.rgb(52, 54, 63), 8));
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(dp(34), dp(34));
        params.setMargins(dp(2), 0, dp(2), 0);
        button.setLayoutParams(params);
        return button;
    }

    private void moveMedia(int from, int to) {
        if (from < 0 || to < 0 || from >= mediaUris.size() || to >= mediaUris.size()) return;
        Uri moved = mediaUris.remove(from);
        mediaUris.add(to, moved);
        updateMediaList();
        setStatus("تم تغيير الترتيب: «" + displayName(moved) + "» بقى رقم " + (to + 1) + ".", MUTED);
    }

    /** Thumbnails are decoded off the UI thread and downsampled, so a large HEIC cannot stall the screen. */
    private void loadThumbnail(final Uri uri, final ImageView target) {
        thumbnails.execute(() -> {
            Bitmap bitmap = null;
            try (InputStream in = getContentResolver().openInputStream(uri)) {
                BitmapFactory.Options bounds = new BitmapFactory.Options();
                bounds.inJustDecodeBounds = true;
                BitmapFactory.decodeStream(in, null, bounds);
                int sample = 1;
                int longest = Math.max(bounds.outWidth, bounds.outHeight);
                while (longest / sample > 160) sample *= 2;
                BitmapFactory.Options options = new BitmapFactory.Options();
                options.inSampleSize = sample;
                try (InputStream again = getContentResolver().openInputStream(uri)) {
                    bitmap = BitmapFactory.decodeStream(again, null, options);
                }
            } catch (Exception ignored) {
                bitmap = null;
            }
            final Bitmap loaded = bitmap;
            runOnUiThread(() -> { if (loaded != null) target.setImageBitmap(loaded); });
        });
    }

    private void previewFirstMedia() {
        if (mediaUris.isEmpty()) {
            setStatus("اختر صورة أو فيديو أولًا لاختباره.", RED);
            return;
        }
        Uri uri = mediaUris.get(0);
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

    /** The bundled FFmpeg AAR carries arm64-v8a only, so say so instead of failing deep inside the engine. */
    private static boolean hasFfmpegAbi() {
        for (String abi : android.os.Build.SUPPORTED_ABIS) {
            if ("arm64-v8a".equals(abi)) return true;
        }
        return false;
    }

    private VideoExportEngine exportEngine;

    private void buildVideo() {
        if (exporting) return;
        if (mediaUris.isEmpty()) {
            setStatus("اختر صورة أو فيديو واحدًا على الأقل.", RED);
            return;
        }
        if (!hasFfmpegAbi()) {
            setStatus("التصدير غير ممكن على هذا الجهاز: محرّك FFmpeg في هذا البناء يعمل على arm64-v8a فقط، "
                    + "ومعمارية هاتفك " + android.os.Build.SUPPORTED_ABIS[0] + ".", RED);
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

            File directory = getExternalFilesDir(Environment.DIRECTORY_MOVIES);
            if (directory == null) directory = getFilesDir();
            File outputDir = new File(directory, "WorldNews");
            if (!outputDir.exists() && !outputDir.mkdirs()) {
                throw new IllegalStateException("تعذر تجهيز مجلد الفيديو على الهاتف.");
            }
            outputFile = new File(outputDir, "world-news-" + System.currentTimeMillis() + ".mp4");

            VideoExportRequest request = new VideoExportRequest(
                    mediaUris, audioUri, musicUri, headline, lowerThird, ticker,
                    outputFile, width, height, imageSeconds, selectedMusicGain(), breakingNews, colorPalette);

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
        private CardLayout cardLayout;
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
            CardLayout base = CardLayout.of(width, height);
            headlineLayout = makeTextLayout(headline, base.headlineSize, base.textWidth(),
                    base.headlineMaxLines, palette.ink);
            lowerThirdLayout = makeTextLayout(lowerThird, base.captionSize, base.textWidth(),
                    base.captionMaxLines, palette.ink);
            cardLayout = CardLayout.of(width, height, headlineLayout.getHeight(),
                    lowerThird.isEmpty() ? 0f : lowerThirdLayout.getHeight());
            tickerPaint.setTextSize(cardLayout.tickerSize);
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
            RectF card = new RectF(cardLayout.cardLeft, cardLayout.cardTop, cardLayout.cardRight, cardLayout.cardBottom);
            shapePaint.setColor(Color.argb(58, 0, 0, 0));
            canvas.drawRoundRect(new RectF(card.left, card.top + shortSide * 0.018f, card.right, card.bottom + shortSide * 0.018f), cardLayout.corner, cardLayout.corner, shapePaint);
            shapePaint.setColor(palette.card);
            canvas.drawRoundRect(card, cardLayout.corner, cardLayout.corner, shapePaint);

            RectF brandBox = new RectF(cardLayout.brandLeft, cardLayout.brandTop, cardLayout.brandRight, cardLayout.brandBottom);
            shapePaint.setColor(palette.softPanel);
            canvas.drawRoundRect(brandBox, shortSide * 0.018f, shortSide * 0.018f, shapePaint);
            tickerPaint.setColor(palette.ink);
            tickerPaint.setTypeface(Typeface.create("sans-serif", Typeface.BOLD));
            tickerPaint.setTextAlign(Paint.Align.CENTER);
            tickerPaint.setTextSize(cardLayout.brandSize);
            canvas.drawText("WORLD NEWS  •  أخبار العالم", brandBox.centerX(), brandBox.centerY() + cardLayout.brandSize * 0.36f, tickerPaint);

            RectF photo = new RectF(cardLayout.photoLeft, cardLayout.photoTop, cardLayout.photoRight, cardLayout.photoBottom);
            canvas.drawRoundRect(photo, shortSide * 0.027f, shortSide * 0.027f, photoClearPaint);
            shapePaint.setColor(palette.accent);
            canvas.drawRoundRect(new RectF(photo.left, photo.top, photo.right, photo.top + shortSide * 0.010f), shortSide * 0.005f, shortSide * 0.005f, shapePaint);

            RectF badge = new RectF(cardLayout.badgeLeft, cardLayout.badgeTop, cardLayout.badgeRight, cardLayout.badgeBottom);
            shapePaint.setColor(Color.argb(38, 0, 0, 0));
            canvas.drawRoundRect(new RectF(badge.left, badge.top + shortSide * 0.006f, badge.right, badge.bottom + shortSide * 0.006f), shortSide * 0.028f, shortSide * 0.028f, shapePaint);
            shapePaint.setColor(palette.card);
            canvas.drawRoundRect(badge, shortSide * 0.028f, shortSide * 0.028f, shapePaint);
            tickerPaint.setColor(palette.ink);
            tickerPaint.setTextSize(cardLayout.badgeSize);
            canvas.drawText(breakingNews ? "عاجل" : "الآن", badge.centerX(), badge.centerY() + cardLayout.badgeSize * 0.36f, tickerPaint);

            float captionHeight = lowerThird.isEmpty() ? 0f : lowerThirdLayout.getHeight();
            float blockHeight = headlineLayout.getHeight() + (captionHeight > 0f ? captionHeight + cardLayout.textGap : 0f);
            float headlineTop = cardLayout.textAnchoredTop ? cardLayout.textTop : cardLayout.textBottom - blockHeight;
            drawCenteredLayout(canvas, headlineLayout, new RectF(cardLayout.textLeft, headlineTop,
                    cardLayout.textRight, headlineTop + headlineLayout.getHeight()));
            if (captionHeight > 0f) {
                float captionTop = headlineTop + headlineLayout.getHeight() + cardLayout.textGap;
                if (cardLayout.textAnchoredTop) {
                    captionTop = Math.max(captionTop, cardLayout.captionBottom - captionHeight);
                }
                drawCenteredLayout(canvas, lowerThirdLayout, new RectF(cardLayout.textLeft, captionTop,
                        cardLayout.textRight, captionTop + captionHeight));
            }

            float footerTop = cardLayout.footerTop;
            Path cardClip = new Path();
            cardClip.addRoundRect(card, cardLayout.corner, cardLayout.corner, Path.Direction.CW);
            canvas.save();
            canvas.clipPath(cardClip);
            shapePaint.setColor(palette.footer);
            canvas.drawRect(card.left, footerTop, card.right, card.bottom, shapePaint);
            shapePaint.setColor(palette.accent);
            canvas.drawRect(card.left, footerTop, card.right, footerTop + shortSide * 0.007f, shapePaint);
            tickerPaint.setTextAlign(Paint.Align.LEFT);
            tickerPaint.setColor(palette.card);
            tickerPaint.setTextSize(cardLayout.tickerSize);
            String movingText = ticker + "   •   WORLD NEWS   •   ";
            float textWidth = tickerPaint.measureText(movingText);
            float period = textWidth + cardLayout.tickerGap;
            if (period > 0f) {
                float offset = VideoTransitionMath.tickerOffset(presentationTimeUs, period, shortSide * 0.09f);
                float baseline = footerTop + (card.bottom - footerTop) * 0.62f;
                RectF footerRect = new RectF(card.left, footerTop, card.right, card.bottom);
                int layer = canvas.saveLayer(footerRect, null);
                for (float x = card.right - offset; x > card.left - period; x -= period) canvas.drawText(movingText, x, baseline, tickerPaint);
                // A word that reaches the edge dissolves instead of being sliced mid-letter.
                Paint fade = new Paint();
                fade.setShader(new LinearGradient(footerRect.left, 0f, footerRect.right, 0f,
                        new int[]{0x00FFFFFF, 0xFFFFFFFF, 0xFFFFFFFF, 0x00FFFFFF},
                        new float[]{0f, cardLayout.tickerFade, 1f - cardLayout.tickerFade, 1f}, Shader.TileMode.CLAMP));
                fade.setXfermode(new PorterDuffXfermode(PorterDuff.Mode.DST_IN));
                canvas.drawRect(footerRect, fade);
                canvas.restoreToCount(layer);
            }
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

    /** Pulls the newest items from his own site feed, so a story becomes a card with no backend involved. */
    private void loadFeedTopics(Button trigger) {
        trigger.setEnabled(false);
        setStatus("جارٍ تحميل أحدث الأخبار من موقعك…", MUTED);
        new Thread(() -> {
            final java.util.List<String> titles = new java.util.ArrayList<>();
            final java.util.List<String> sources = new java.util.ArrayList<>();
            String problem = null;
            java.net.HttpURLConnection connection = null;
            try {
                java.net.URL url = new java.net.URL(
                        "https://sozanhnedy-bot.github.io/-/data/news.json?v=" + System.currentTimeMillis());
                connection = (java.net.HttpURLConnection) url.openConnection();
                connection.setConnectTimeout(15000);
                connection.setReadTimeout(20000);
                connection.setRequestProperty("Accept", "application/json");
                java.io.InputStream stream = connection.getInputStream();
                java.io.ByteArrayOutputStream buffer = new java.io.ByteArrayOutputStream();
                byte[] chunk = new byte[8192];
                int read;
                while ((read = stream.read(chunk)) > 0) buffer.write(chunk, 0, read);
                stream.close();
                org.json.JSONObject snapshot = new org.json.JSONObject(
                        new String(buffer.toByteArray(), java.nio.charset.StandardCharsets.UTF_8));
                org.json.JSONArray items = snapshot.optJSONArray("items");
                if (items != null) {
                    for (int i = 0; i < items.length() && titles.size() < 15; i++) {
                        org.json.JSONObject item = items.optJSONObject(i);
                        if (item == null) continue;
                        String title = item.optString("title", "").trim();
                        if (title.isEmpty()) continue;
                        titles.add(title);
                        sources.add(item.optString("source_name", "").trim());
                    }
                }
            } catch (Exception failure) {
                problem = failure.getMessage() == null ? failure.getClass().getSimpleName() : failure.getMessage();
            } finally {
                if (connection != null) connection.disconnect();
            }
            final String reason = problem;
            runOnUiThread(() -> {
                trigger.setEnabled(true);
                if (titles.isEmpty()) {
                    setStatus(reason == null ? "لم يرجع الموقع أي خبر الآن." : "تعذر تحميل الأخبار: " + reason, RED);
                    return;
                }
                String[] labels = new String[titles.size()];
                for (int i = 0; i < titles.size(); i++) {
                    String source = sources.get(i);
                    labels[i] = source.isEmpty() ? titles.get(i) : titles.get(i) + "\n— " + source;
                }
                new AlertDialog.Builder(this)
                        .setTitle("اختر خبرًا من موقعك")
                        .setItems(labels, (dialog, which) -> {
                            titleInput.setText(titles.get(which));
                            String source = sources.get(which);
                            captionInput.setText(source.isEmpty() ? "" : "المصدر: " + source);
                            setStatus("تم ملء الكارت بالخبر. أضف صورك ثم اضغط تصدير.", GOLD);
                        })
                        .show();
            });
        }).start();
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

    /** A rounded card background, the same shape the rest of the studio uses. */
    private android.graphics.drawable.Drawable roundRect(int fill, int stroke, int radiusDp) {
        android.graphics.drawable.GradientDrawable shape = new android.graphics.drawable.GradientDrawable();
        shape.setColor(fill);
        shape.setCornerRadius(dp(radiusDp));
        shape.setStroke(Math.max(1, dp(1)), stroke);
        return shape;
    }


    @Override protected void onDestroy() {
        if (exporting && exportEngine != null) {
            try { exportEngine.cancel(); } catch (Exception ignored) { }
        }
        stopVideo();
        thumbnails.shutdownNow();
        if (audioTester != null) { audioTester.release(); audioTester = null; }
        super.onDestroy();
    }
}

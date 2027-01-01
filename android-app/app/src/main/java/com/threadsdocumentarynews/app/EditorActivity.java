package com.threadsdocumentarynews.app;

import android.app.Activity;
import android.content.Intent;
import android.content.pm.ActivityInfo;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.LayerDrawable;
import android.view.MotionEvent;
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

    /** A video order is drawn as moving pictures, scene by scene, at 30 frames a second. */
    private static final boolean ANIMATED_EXPORT = true;

    private static final int PICK_MEDIA = 7301;
    private static final int BG = 0xFF0D0F14;
    private static final int CHROME = 0xFF171B23;
    private static final int PANEL = 0xFF1E232D;
    private static final int EDGE = 0xFF2C333F;
    private static final int INERT = 0xFF242A35;
    private static final int ACCENT = 0xFF2F8BFF;
    private static final int WHITE = 0xFFF2F2F2;
    private static final int MUTED = 0xFF9A9A9A;
    /** The line he asked for around the frame, and the shade outside it. The three values are far
     *  apart on purpose: a hairline eight levels from the background is invisible on a phone, which
     *  is what he said about the first attempt. */
    private static final int FRAME_EDGE = 0xFF9AA4B6;
    private static final int OUTSIDE = 0xFF05070A;
    private static final int CANVAS = 0xFF242B36;
    private static final int GOLD = ACCENT;
    private static final int GREEN = ACCENT;
    private static final int DARK = 0xFF0A0A0A;
    private static final int RED = Color.rgb(226, 90, 90);

    // The stock library is gone from the app: its section, its search field, its result grid and the
    // call to the worker's /stock route. A picture now comes from his own words or from his own
    // phone, and nothing else arrives on his timeline.
    // The chat is not in this list: it is a screen of its own now, not a sheet inside the editor.
    // The order is reachability: the sheet draws about three of these before the chevron, so the
    // three that matter most - media, stock pictures, templates - are the three that are on screen.
    private static final String[] SECTIONS = {"وسائط", "صور جاهزة", "قوالب", "نصوص", "صوتيات", "تأثيرات",
            "فلاتر", "ضبط", "انتقالات", "مشروع", "إعدادات"};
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

    private View playheadView;
    private Button playButtonRef;
    private LinearLayout chatImages;
    /** The last picture that landed in the conversation, so an avatar order can use it as the face. */
    private Uri lastChatImageUri;

    /**
     * The avatar route on the Worker. The pipeline is proven end to end, but the served route is
     * not deployed yet, so this stays false and the order keeps answering honestly. Flipping it on
     * is one line, and only once the route answers and the multipart field names are confirmed.
     */
    private static final boolean AVATAR_ROUTE_LIVE = false;
    private static final String WORKER_BASE = "https://image-gen.sozanhnedy.workers.dev";
    private static final String AVATAR_JOB_PREF = "avatar_job";
    /** A stable id for the chat's send button, so it can be found by name rather than by pixels. */
    private static final int ID_CHAT_SEND = 0x0A1B2C3D;
    /** True on the chat screen: the chat stands alone, and the editor is a screen he opens from it. */
    private boolean chatOnly;

    // A template picked on the chat screen, waiting for the editor that opens next.
    private static final String TEMPLATE_PENDING_PREF = "templatePending";
    private static final String TEMPLATE_PALETTE_PREF = "templatePalette";
    private static final String TEMPLATE_BREAKING_PREF = "templateBreaking";

    /** Takes the template the chat screen picked, once, so the editor exports the card he asked for. */
    private void adoptPendingTemplate() {
        // The card catalog is the single source of the style and the templates, so it is loaded
        // before anything draws a card - and before the early return, or a video order that never
        // adopted a chat template exported with the old card painter instead of the chosen template.
        CardCatalog.get(getApplicationContext());
        android.content.SharedPreferences prefs = getSharedPreferences("world_news", MODE_PRIVATE);
        if (!prefs.getBoolean(TEMPLATE_PENDING_PREF, false)) return;
        paletteIndex = prefs.getInt(TEMPLATE_PALETTE_PREF, paletteIndex);
        CardCatalog.select(prefs.getString(TEMPLATE_ID_PREF, CardCatalog.selectedId));
        breakingNews = prefs.getBoolean(TEMPLATE_BREAKING_PREF, breakingNews);
        cardVisible = true;
        prefs.edit().remove(TEMPLATE_PENDING_PREF).apply();
        android.util.Log.i("WorldNewsEditor", "template adopted: palette=" + paletteIndex
                + " breaking=" + breakingNews + " card=" + cardVisible);
    }
    /** Pictures made on the chat screen, waiting for the editor to take them as clips. */
    private static final java.util.List<Uri> pendingChatImages = new java.util.ArrayList<>();
    /**
     * What the rewrite model said when it refused the subject. It is kept so the refusal can be shown
     * in its own words: the app never decides that a subject was unsuitable, and it never swaps one
     * picture for another he did not ask for.
     */
    private String imageRewriteRefusal;

    /** The clip used as a second full-frame layer, and how it is mixed over the timeline. */
    private int blendLayerClip = -1;
    private String blendMode = null;
    /** The job this screen is already polling, so coming back to the app cannot start a second poll. */
    private String avatarPollingJob;
    /** A voice note recorded in the chat, used as the audio for an avatar order. */
    private Uri chatAudioUri;
    private TextView transportTime;
    private boolean cardSelected;
    private TextView timeStartLabel;
    private TextView timeEndLabel;
    private long playheadMs;
    private boolean playing;
    private final android.os.Handler tickHandler =
            new android.os.Handler(android.os.Looper.getMainLooper());
    private final Runnable tickRunnable = new Runnable() {
        @Override public void run() {
            if (!playing) return;
            long total = totalTimelineMs();
            if (previewVideo != null && previewVideo.getVisibility() == View.VISIBLE
                    && previewVideo.isPlaying()) {
                playheadMs = Math.min(total, previewVideo.getCurrentPosition());
            } else {
                playheadMs = Math.min(total, playheadMs + 33L);
            }
            paintPlayhead();
            if (playheadMs >= total) {
                playing = false;
                if (playButtonRef != null) playButtonRef.setText("▶");
                return;
            }
            tickHandler.postDelayed(this, 33);
        }
    };
    private final List<Uri> clips = new ArrayList<>();
    /** One entry per clip, in the same order as clips. These are the values the export reads. */
    private final List<Long> clipDurations = new ArrayList<>();
    private final List<Long> clipStarts = new ArrayList<>();
    private final List<Float> clipZooms = new ArrayList<>();
    private final List<String> clipFilters = new ArrayList<>();
    private final List<String> clipCaptions = new ArrayList<>();
    /** The picture's credit line, per clip. A stock photo without it leaves under his name. */
    private final List<String> clipCredits = new ArrayList<>();
    private final List<String> clipHeadlines = new ArrayList<>();
    private Uri narrationUri, musicUri;
    private Uri stickerUri;
    private android.graphics.Bitmap stickerBitmap;
    private float stickerX = 0.5f, stickerY = 0.5f, stickerScale = 0f;
    private static final String TEMPLATE_ID_PREF = "template_id";
    private int paletteIndex = 1;
    // «عاجل» is a claim about the story, not a decoration. It used to default to true, so an Eid
    // video went out with a red «عاجل» badge on every scene. It is off unless he asks for it.
    private boolean breakingNews = false;
    private LinearLayout libraryControls;
    /** The row a selected tool's options appear in, in place of a sheet over the editor. */
    private android.widget.HorizontalScrollView optionsRow;
    private LinearLayout optionsHost;
    private TextView optionsBody;
    /** True while a section is being built into the options row instead of into the sheet. */
    private boolean optionsInRow;
    /** True while the stage is expanded: the chrome hides and the picture takes the screen. */
    private boolean fullscreenStage;
    private int stageHeightPx;
    private Button fullscreenButtonRef;
    private LinearLayout rootColumn;
    private android.view.View topBarView;
    private android.view.View timelineView;
    private android.view.View toolRowWrap;
    /** The bottom tool row. Its contents follow the selection; see refreshTools. */
    private LinearLayout toolBarRow;
    private FrameLayout sheetScrim;
    private LinearLayout sheetBody;
    private TextView chatLog;
    /** The chat so far, as lines, so the desk reads the conversation and not just the last order. */
    private final java.util.ArrayList<String> chatHistory = new java.util.ArrayList<>();
    /** What the conversation has settled, carried into every turn the desk reads. */
    private final ChatState chatState = new ChatState();
    /** The last skill the desk loaded, so the agent that runs next works from it. */
    private String loadedSkillName = "";
    private String loadedSkillBody = "";
    /** True on the turn where the desk asked for a video, so the chain runs once and not twice. */
    private boolean videoTurn;
    /** The sentence the desk is answering, so a tool call with an empty task still has a subject. */
    private String lastOrderText = "";
    /** The chat screen's thread: one bubble per message, instead of one growing text block. */
    private LinearLayout chatThread;
    /** The chat pinned under the preview, and the frame that holds it. */
    private FrameLayout chatPanelHost;
    private LinearLayout chatPanelColumn;
    /** The centred hint shown while the thread is empty, hidden by the first message. */
    private TextView chatEmptyHint;
    /** The one live progress card: agent, step, percent. One order, one bar. */
    private LinearLayout chatProgressCard;
    /** The empty-chat hint and the version line, hidden as soon as the chat has a message. */
    private LinearLayout chatHintColumn;
    private TextView chatProgressLabel;
    private android.widget.ProgressBar chatProgressBar;
    private ScrollView sheetScroll;
    private LinearLayout propBody;
    private float musicGain = 0.18f;
    private long transitionMs = 400L;
    /** The crossfade after each clip, so one join can differ from the rest. */
    private final java.util.List<Long> clipTransitions = new java.util.ArrayList<>();
    // A new project opens on an empty stage: «مش لازم يبقى ثابت، مش عايزه... أنا عايز الشاشة
    // فاضية». The card is something he adds, never something that is there until he removes it.
    private boolean cardVisible = false;
    /** Whether the tool row is showing its far end, so the chevron knows which way to page. */
    private boolean atRowEnd = false;
    /** The same, for the sheet's section strip. */
    private boolean railAtEnd = false;
    private float timelineZoom = 1f;
    private boolean videoLocked, textLocked, audioLocked, effectsLocked;
    private boolean musicMuted;
    private Uri savedNarration;
    private float musicGainBeforeMute = 0.18f;
    private String currentSection = "وسائط";
    private static final int MEDIA_GRID_ID = 0x7f0f0001;
    private static final String[] RATIO_NAMES = {"9:16", "4:5", "3:4", "2:3", "1:1", "16:9", "21:9"};
    private static final int[][] RATIO_SIZES = {
            {1080, 1920}, {1080, 1350}, {1080, 1440}, {1080, 1620},
            {1080, 1080}, {1920, 1080}, {2560, 1080}};
    private String libraryTab = "الوسائط";
    private String mediaFilter = "الكل";
    private final java.util.ArrayDeque<String[]> history = new java.util.ArrayDeque<>();
    private final java.util.ArrayDeque<String[]> redoStack = new java.util.ArrayDeque<>();
    private final List<Float> clipRotations = new ArrayList<>();
    private final List<Float> clipBrightness = new ArrayList<>();
    private final List<Float> clipContrast = new ArrayList<>();
    private final List<Float> clipSaturation = new ArrayList<>();
    private final List<Float> clipSharpen = new ArrayList<>();
    private final List<Float> clipVignette = new ArrayList<>();
    private final List<Float> clipWarmth = new ArrayList<>();
    private int defaultClipSeconds = 5;
    /** Where he dragged each picture to, as a fraction of the window. 0,0 is centred. */
    private final List<Float> clipPanX = new ArrayList<>();
    private final List<Float> clipPanY = new ArrayList<>();
    private float dragLastX, dragLastY;
    /** One finger on the corner handle resizes, so the picture can be scaled without a second finger. */
    private boolean resizingHandle;
    private float resizeStartDistance, resizeStartZoom;
    /** The picture's rect on the stage, so the selection chrome can be drawn around it. */
    private float pictureLeft, pictureTop, pictureWidth, pictureHeight;
    private List<Long> undoDurations, undoStarts;
    private List<Float> undoZooms;
    private List<String> undoFilters;
    private FrameLayout previewFrame;
    private LinearLayout previewHolder;
    private android.widget.HorizontalScrollView timelineScroller;
    private LinearLayout timelineContent;
    private View timelineStripArea;
    private TextView timelineAddTile;
    private String lowerThird = "";
    private VideoView previewVideo;
    private FrameLayout playerWindow;
    /** The «التراكب» row above the main strip: it exists only when something is on that layer. */
    private LinearLayout overlayRow;
    /** The clip's own width over height, so the stage never stretches it. */
    private float videoAspect = 16f / 9f;
    private ImageView previewStill;
    private CardOverlayView cardOverlay;
    private TextView statusText, timeReadout, libraryBody, clipCount, previewCaption;
    private TextView ratioChipRef;
    /** The ruler above the clips. Draws its own labels and ticks; see RulerView. */
    private RulerView rulerView;
    /** The fixed picture every filter tile previews, so the tiles never render his clip. */
    private android.graphics.Bitmap filterSample;
    private boolean exporting;
    private Uri lastExportUri;
    private TextView shareButton;
    /** The export size the presets write and the request reads. */
    private int outputW = 1920, outputH = 1080;
    private int selectedClip = -1;
    private LinearLayout clipRow;
    private TextView infoLine, formatChip;

    /** Empty until he types: a fresh project must not arrive with someone else's headline on it. */
    private String headline = "";
    private String caption = "";
    // One phrase. The brand is already in the card's header, and the ticker's own bullet is the
    // separator between repetitions, so «|» here only made each loop look like a copy-paste.
    private String ticker = "";

    /** A job that was still running when he left the app is picked up again when he comes back. */
    @Override protected void onResume() {
        super.onResume();
        resumeAvatarJobIfAny();
    }

    @Override protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setRequestedOrientation(ActivityInfo.SCREEN_ORIENTATION_PORTRAIT);
        getWindow().setStatusBarColor(BG);
        getWindow().setNavigationBarColor(BG);
        getWindow().getDecorView().setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        setTitle("مشروعي - تريند وثائقي");
        chatOnly = getIntent() != null && getIntent().getBooleanExtra("chatOnly", false);
        android.util.Log.i("WorldNewsEditor", "editor extras: chatOnly=" + chatOnly
                + " section=" + (getIntent() == null ? null : getIntent().getStringExtra("section"))
                + " order=" + (getIntent() == null ? null : getIntent().getStringExtra("order")));
        adoptPendingTemplate();
        buildUi();
        if (!chatOnly) adoptPendingChatImages();
        android.util.Log.i("WorldNewsEditor", "build info: " + buildInfoLine());
    }

    /**
     * The commit and build time stamped into the APK by the workflow, plus when this copy was
     * installed. versionName has not moved for days, so this line is the only way to answer «which
     * build am I running» on the phone itself.
     */
    private String buildInfoLine() {
        String sha = "";
        String built = "";
        try (java.io.InputStream in = getAssets().open("build-info.txt")) {
            java.io.ByteArrayOutputStream buffer = new java.io.ByteArrayOutputStream();
            byte[] chunk = new byte[1024];
            int read;
            while ((read = in.read(chunk)) > 0) buffer.write(chunk, 0, read);
            String text = new String(buffer.toByteArray(), java.nio.charset.StandardCharsets.UTF_8);
            for (String line : text.split("\n")) {
                String trimmed = line.trim();
                if (trimmed.startsWith("sha=")) sha = trimmed.substring(4).trim();
                if (trimmed.startsWith("built=")) built = trimmed.substring(6).trim();
            }
        } catch (Throwable ignored) {
            // A build without the stamp; the install time below still tells him something.
        }
        String installed = "";
        try {
            android.content.pm.PackageInfo info = getPackageManager().getPackageInfo(getPackageName(), 0);
            installed = android.text.format.DateFormat.format("dd/MM HH:mm", new java.util.Date(info.lastUpdateTime)).toString();
        } catch (Throwable ignored) {
            // Leave it empty rather than invent a date.
        }
        if (sha.isEmpty()) return "بصمة البناء: مش متسجلة في النسخة دي · اتحطت: " + installed;
        return "بصمة البناء: " + sha + " · " + built + " · اتحطت: " + installed;
    }

    /**
     * The chat as its own screen: a message thread that fills the width and the height, an input at
     * the bottom, and one way out to the editor. No rail, no sheet, no column in the middle - the
     * shape he asked for three times.
     */
    /** Opens or closes the chat panel under the preview. */
    private void toggleChatPanel() {
        if (chatPanelHost == null) return;
        boolean showing = chatPanelHost.getVisibility() == View.VISIBLE;
        chatPanelHost.setVisibility(showing ? View.GONE : View.VISIBLE);
        android.util.Log.i("WorldNewsEditor", "chat panel: " + (showing ? "closed" : "open"));
        if (!showing && chatFieldRef != null) {
            // The field is what he came for; the keyboard comes with it.
            chatFieldRef.requestFocus();
            android.view.inputmethod.InputMethodManager keyboard =
                    (android.view.inputmethod.InputMethodManager) getSystemService(INPUT_METHOD_SERVICE);
            if (keyboard != null) keyboard.showSoftInput(chatFieldRef, 0);
        }
    }

    /**
     * The chat as a panel in the editor: the same thread, the same field, the same two buttons as
     * the full screen, in a shorter column so the timeline stays on screen under it.
     */
    private LinearLayout buildChatPanel() {
        LinearLayout column = new LinearLayout(this);
        column.setOrientation(LinearLayout.VERTICAL);
        column.setBackgroundColor(CHROME);
        column.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        column.setPadding(dp(8), dp(6), dp(8), dp(6));

        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        bar.setGravity(Gravity.CENTER_VERTICAL);
        TextView title = new TextView(this);
        title.setText("الشات");
        title.setTextColor(WHITE);
        title.setTextSize(16);
        bar.addView(title, new LinearLayout.LayoutParams(0, -2, 1f));
        TextView close = new TextView(this);
        close.setText("✕");
        close.setTextColor(MUTED);
        close.setTextSize(16);
        close.setGravity(Gravity.CENTER);
        close.setContentDescription("اقفل الشات");
        close.setOnClickListener(v -> toggleChatPanel());
        bar.addView(close, new LinearLayout.LayoutParams(dp(40), dp(36)));
        column.addView(bar, new LinearLayout.LayoutParams(-1, -2));

        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        LinearLayout thread = new LinearLayout(this);
        thread.setOrientation(LinearLayout.VERTICAL);
        thread.setPadding(0, dp(6), 0, dp(6));
        chatThread = thread;
        scroll.addView(thread, new LinearLayout.LayoutParams(-1, -2));
        column.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1f));

        LinearLayout inputRow = new LinearLayout(this);
        inputRow.setOrientation(LinearLayout.HORIZONTAL);
        inputRow.setGravity(Gravity.CENTER_VERTICAL);
        final android.widget.EditText field = new android.widget.EditText(this);
        chatFieldRef = field;
        field.setHint("اكتب طلبك…");
        field.setTextColor(WHITE);
        field.setHintTextColor(MUTED);
        field.setTextSize(15);
        field.setSingleLine(true);
        field.setImeOptions(android.view.inputmethod.EditorInfo.IME_ACTION_SEND);
        field.setOnEditorActionListener((view, actionId, event) -> {
            boolean send = actionId == android.view.inputmethod.EditorInfo.IME_ACTION_SEND
                    || (event != null && event.getKeyCode() == android.view.KeyEvent.KEYCODE_ENTER
                    && event.getAction() == android.view.KeyEvent.ACTION_DOWN);
            if (send) {
                routeChat(field.getText().toString());
                return true;
            }
            return false;
        });
        field.setBackground(round(INERT, 20));
        field.setPadding(dp(14), 0, dp(14), 0);
        inputRow.addView(field, new LinearLayout.LayoutParams(0, dp(46), 1f));
        Button send = new Button(this);
        send.setText("ابعت");
        send.setAllCaps(false);
        send.setTextColor(DARK);
        send.setTextSize(15);
        send.setBackground(round(GOLD, 20));
        send.setOnClickListener(v -> routeChat(field.getText().toString()));
        send.setContentDescription("ابعت");
        LinearLayout.LayoutParams sendParams = new LinearLayout.LayoutParams(dp(76), dp(46));
        sendParams.setMargins(dp(6), 0, 0, 0);
        inputRow.addView(send, sendParams);
        TextView mic = new TextView(this);
        mic.setText("\uD83C\uDFA4");
        mic.setTextColor(WHITE);
        mic.setTextSize(17);
        mic.setGravity(Gravity.CENTER);
        mic.setBackground(round(INERT, 23));
        mic.setContentDescription("اتكلم");
        mic.setOnClickListener(v -> startVoiceOrder());
        LinearLayout.LayoutParams micParams = new LinearLayout.LayoutParams(dp(46), dp(46));
        micParams.setMargins(dp(6), 0, 0, 0);
        inputRow.addView(mic, micParams);
        column.addView(inputRow, new LinearLayout.LayoutParams(-1, -2));

        replayChatIntoThread();
        return column;
    }

    /**
     * Puts the stored messages back on a thread that was just built. Both the full screen and the
     * panel call it, so moving between them keeps the conversation instead of starting blank.
     */
    private void replayChatIntoThread() {
        if (chatThread == null) return;
        try {
            ensureChatMemory();
        } catch (Throwable ignored) {
            return;
        }
        if (chatHistory.isEmpty()) return;
        chatThread.removeAllViews();
        for (String item : chatHistory) {
            if (item == null || item.trim().isEmpty()) continue;
            String line = item.trim();
            boolean mine = false;
            if (line.startsWith("أنا: ")) {
                mine = true;
                line = line.substring(5);
            } else if (line.startsWith("أنت: ")) {
                line = line.substring(5);
            }
            if (!line.trim().isEmpty()) addBubble(line, mine);
        }
        android.util.Log.i("WorldNewsEditor", "chat replay: " + chatHistory.size() + " lines");
    }

    private void buildChatScreen() {
        FrameLayout screen = new FrameLayout(this);
        screen.setBackgroundColor(BG);

        LinearLayout column = new LinearLayout(this);
        column.setOrientation(LinearLayout.VERTICAL);
        column.setPadding(dp(10), dp(10), dp(10), dp(8));

        // The screen's name carries the weight; the way out to the editor is small and outlined on
        // the opposite side, so the eye lands on «الشات» first and not on a button.
        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        bar.setGravity(Gravity.CENTER_VERTICAL);
        TextView title = new TextView(this);
        title.setText("الشات");
        title.setTextColor(WHITE);
        title.setTextSize(22);
        bar.addView(title, new LinearLayout.LayoutParams(0, -2, 1f));
        TextView editorButton = new TextView(this);
        editorButton.setText("المحرر");
        editorButton.setTextColor(MUTED);
        editorButton.setTextSize(13);
        editorButton.setGravity(Gravity.CENTER);
        GradientDrawable editorEdge = round(0x00000000, 9);
        editorEdge.setStroke(dp(1), 0x66FFFFFF);
        editorButton.setBackground(editorEdge);
        editorButton.setContentDescription("افتح المحرر");
        editorButton.setOnClickListener(v -> startActivity(new Intent(this, EditorActivity.class)));
        bar.addView(editorButton, new LinearLayout.LayoutParams(dp(92), dp(40)));

        // The launcher lands on this chat and never shows the home screen, so the tools grid - the
        // radar and the portal included - had no way in from here. This is that way in: the home
        // screen opens as a plain intent, which is exactly the case that does not bounce back.
        TextView toolsButton = new TextView(this);
        toolsButton.setText("الأدوات");
        toolsButton.setTextColor(MUTED);
        toolsButton.setTextSize(13);
        toolsButton.setGravity(Gravity.CENTER);
        GradientDrawable toolsEdge = round(0x00000000, 9);
        toolsEdge.setStroke(dp(1), 0x66FFFFFF);
        toolsButton.setBackground(toolsEdge);
        toolsButton.setContentDescription("افتح الأدوات");
        toolsButton.setOnClickListener(v -> {
            Intent home = new Intent(this, HomeActivity.class);
            home.addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP);
            startActivity(home);
            finish();
        });
        LinearLayout.LayoutParams toolsParams = new LinearLayout.LayoutParams(dp(92), dp(40));
        toolsParams.setMargins(0, 0, dp(6), 0);
        bar.addView(toolsButton, toolsParams);

        // The panel sits beside «المحرر» and is drawn the same way: same outline, same height,
        // same muted label. The launcher lands straight on this screen, so the tools grid on the
        // home screen is never drawn for a normal tap and this button is the only way into it.
        TextView panelButton = new TextView(this);
        panelButton.setText("لوحة التحكم");
        panelButton.setTextColor(MUTED);
        panelButton.setTextSize(13);
        panelButton.setGravity(Gravity.CENTER);
        panelButton.setSingleLine(true);
        panelButton.setContentDescription("افتح لوحة التحكم");
        GradientDrawable panelEdge = round(0x00000000, 9);
        panelEdge.setStroke(dp(1), 0x66FFFFFF);
        panelButton.setBackground(panelEdge);
        panelButton.setOnClickListener(v -> openControlPanelFromChat());
        LinearLayout.LayoutParams panelParams = new LinearLayout.LayoutParams(dp(104), dp(40));
        panelParams.setMargins(0, 0, dp(8), 0);
        bar.addView(panelButton, panelParams);
        column.addView(bar, new LinearLayout.LayoutParams(-1, -2));

        // The thread fills everything between the title and the field, and the hint sits in the
        // middle of that area rather than hanging under the title like a caption.
        FrameLayout threadArea = new FrameLayout(this);
        ScrollView scroll = new ScrollView(this);
        sheetScroll = scroll;
        scroll.setFillViewport(true);
        LinearLayout thread = new LinearLayout(this);
        thread.setOrientation(LinearLayout.VERTICAL);
        thread.setPadding(0, dp(10), 0, dp(10));
        chatThread = thread;
        scroll.addView(thread, new LinearLayout.LayoutParams(-1, -2));
        threadArea.addView(scroll, new FrameLayout.LayoutParams(-1, -1));

        chatEmptyHint = new TextView(this);
        chatEmptyHint.setText("اكتب اللي عايزه بأي صيغة، وأنا أنفّذه.\nفيديو · صورة · سكريبت · بوست");
        chatEmptyHint.setTextColor(MUTED);
        chatEmptyHint.setTextSize(15);
        chatEmptyHint.setGravity(Gravity.CENTER);
        // The version sits under the hint on the first screen: he has been asked «which build is on
        // your phone» with no way to answer, and a guess is what made the last two rounds confusing.
        TextView chatVersion = new TextView(this);
        chatVersion.setText("الإصدار " + versionLine());
        chatVersion.setTextColor(0x88FFFFFF);
        chatVersion.setTextSize(12);
        chatVersion.setGravity(Gravity.CENTER);
        LinearLayout hintColumn = new LinearLayout(this);
        hintColumn.setOrientation(LinearLayout.VERTICAL);
        hintColumn.setGravity(Gravity.CENTER);
        hintColumn.addView(chatEmptyHint, new LinearLayout.LayoutParams(-1, -2));
        LinearLayout.LayoutParams versionParams = new LinearLayout.LayoutParams(-1, -2);
        versionParams.setMargins(0, dp(10), 0, 0);
        hintColumn.addView(chatVersion, versionParams);
        FrameLayout.LayoutParams hintParams = new FrameLayout.LayoutParams(-1, -2);
        hintParams.gravity = Gravity.CENTER;
        hintParams.setMargins(dp(28), 0, dp(28), 0);
        threadArea.addView(hintColumn, hintParams);
        // Held so the whole column goes when the first message arrives: the version line is for the
        // empty screen, and left on screen it printed itself across the middle of a written post.
        chatHintColumn = hintColumn;
        column.addView(threadArea, new LinearLayout.LayoutParams(-1, 0, 1f));

        LinearLayout inputRow = new LinearLayout(this);
        inputRow.setOrientation(LinearLayout.HORIZONTAL);
        inputRow.setGravity(Gravity.CENTER_VERTICAL);
        final android.widget.EditText field = new android.widget.EditText(this);
        chatFieldRef = field;
        field.setHint("اكتب رسالتك…");
        field.setTextColor(WHITE);
        field.setHintTextColor(MUTED);
        field.setTextSize(16);
        field.setSingleLine(true);
        field.setMaxLines(1);
        field.setImeOptions(android.view.inputmethod.EditorInfo.IME_ACTION_SEND);
        field.setOnEditorActionListener((view, actionId, event) -> {
            boolean send = actionId == android.view.inputmethod.EditorInfo.IME_ACTION_SEND
                    || (event != null && event.getKeyCode() == android.view.KeyEvent.KEYCODE_ENTER
                    && event.getAction() == android.view.KeyEvent.ACTION_DOWN);
            if (send) {
                routeChat(field.getText().toString());
                return true;
            }
            return false;
        });
        field.setBackground(round(INERT, 22));
        field.setPadding(dp(16), 0, dp(16), 0);
        inputRow.addView(field, new LinearLayout.LayoutParams(0, dp(52), 1f));

        Button send = new Button(this);
        send.setText("ابعت");
        send.setAllCaps(false);
        send.setTextColor(DARK);
        send.setTextSize(16);
        send.setBackground(round(GOLD, 22));
        send.setOnClickListener(v -> routeChat(field.getText().toString()));
        send.setId(ID_CHAT_SEND);
        send.setContentDescription("ابعت");
        LinearLayout.LayoutParams sendParams = new LinearLayout.LayoutParams(dp(84), dp(52));
        sendParams.setMargins(dp(6), 0, 0, 0);
        inputRow.addView(send, sendParams);

        // A round button, not a grey square with an emoji in it.
        TextView mic = new TextView(this);
        mic.setText("\uD83C\uDFA4");
        mic.setTextColor(WHITE);
        mic.setTextSize(18);
        mic.setGravity(Gravity.CENTER);
        GradientDrawable micCircle = round(INERT, 26);
        mic.setBackground(micCircle);
        mic.setContentDescription("اتكلم");
        mic.setOnClickListener(v -> startVoiceOrder());
        LinearLayout.LayoutParams micParams = new LinearLayout.LayoutParams(dp(52), dp(52));
        micParams.setMargins(dp(6), 0, 0, 0);
        inputRow.addView(mic, micParams);

        column.addView(inputRow, new LinearLayout.LayoutParams(-1, -2));

        // Four chips under the field. They write a ready sentence into it - they never limit what
        // he may type, and the field still takes any phrasing he likes.
        LinearLayout quick = new LinearLayout(this);
        quick.setOrientation(LinearLayout.HORIZONTAL);
        quick.setGravity(Gravity.RIGHT);
        String[][] presets = {
                {"فيديو", "اعمل فيديو عن "},
                {"صورة", "اعمل صورة عن "},
                {"سكريبت", "اكتب سكريبت عن "},
                {"بوست", "اكتب بوست عن "}
        };
        TextView callChip = new TextView(this);
        callChip.setText("مكالمة");
        callChip.setTextColor(WHITE);
        callChip.setTextSize(13);
        callChip.setGravity(Gravity.CENTER);
        callChip.setBackground(round(INERT, 16));
        callChip.setPadding(dp(12), dp(7), dp(12), dp(7));
        callChip.setContentDescription("ابدأ مكالمة صوتية");
        callChip.setOnClickListener(v -> startVoiceCall());
        LinearLayout.LayoutParams callParams = new LinearLayout.LayoutParams(-2, -2);
        callParams.setMargins(dp(6), 0, 0, 0);
        quick.addView(callChip, callParams);

        // The voice sits next to the call, where he looks for it. It used to live only in the
        // editor's «صوتيات» tab, so a call screen offered no voice at all.
        voiceChip = new TextView(this);
        voiceChip.setText("صوت الرد · " + VoiceChoice.chosen(this));
        voiceChip.setTextColor(WHITE);
        voiceChip.setTextSize(13);
        voiceChip.setGravity(Gravity.CENTER);
        GradientDrawable voiceEdge = round(0x00000000, 12);
        voiceEdge.setStroke(dp(1), 0x55FFFFFF);
        voiceChip.setBackground(voiceEdge);
        voiceChip.setPadding(dp(12), dp(6), dp(12), dp(6));
        voiceChip.setContentDescription("اختار صوت الرد");
        voiceChip.setOnClickListener(v -> chooseCallVoice());
        LinearLayout.LayoutParams voiceParams = new LinearLayout.LayoutParams(-2, -2);
        voiceParams.setMargins(dp(6), 0, 0, 0);
        quick.addView(voiceChip, voiceParams);

        // «ترندات» sits in the chat's own row: he looked for the radar and did not find it behind
        // «الأدوات», and moving the tile inside that grid was not enough.
        TextView radarChip = new TextView(this);
        radarChip.setText("ترندات");
        radarChip.setTextColor(WHITE);
        radarChip.setTextSize(13);
        radarChip.setGravity(Gravity.CENTER);
        radarChip.setBackground(round(INERT, 16));
        radarChip.setPadding(dp(12), dp(7), dp(12), dp(7));
        radarChip.setContentDescription("افتح الرادار");
        radarChip.setOnClickListener(v -> {
            try {
                startActivity(new Intent(this, RadarActivity.class));
                chatAppend("الرادار: بفتحه لك.");
            } catch (Throwable error) {
                chatAppend("الرادار: مقدرتش أفتحه (" + error.getClass().getSimpleName() + ").");
            }
        });
        LinearLayout.LayoutParams radarParams = new LinearLayout.LayoutParams(-2, -2);
        radarParams.setMargins(dp(6), 0, 0, 0);
        quick.addView(radarChip, radarParams);

        // One tap says whether our voice works, without sending a whole message first.
        TextView voiceTest = new TextView(this);
        voiceTest.setText("اختبار الصوت");
        voiceTest.setTextColor(WHITE);
        voiceTest.setTextSize(13);
        voiceTest.setGravity(Gravity.CENTER);
        GradientDrawable testEdge = round(0x00000000, 12);
        testEdge.setStroke(dp(1), 0x55FFFFFF);
        voiceTest.setBackground(testEdge);
        voiceTest.setPadding(dp(12), dp(6), dp(12), dp(6));
        voiceTest.setContentDescription("اختبار الصوت");
        voiceTest.setOnClickListener(v -> runVoiceTest());
        LinearLayout.LayoutParams testParams = new LinearLayout.LayoutParams(-2, -2);
        testParams.setMargins(dp(6), 0, 0, 0);
        quick.addView(voiceTest, testParams);
        for (String[] preset : presets) {
            TextView chip = new TextView(this);
            chip.setText(preset[0]);
            chip.setTextColor(WHITE);
            chip.setTextSize(13);
            chip.setGravity(Gravity.CENTER);
            GradientDrawable chipEdge = round(0x00000000, 12);
            chipEdge.setStroke(dp(1), 0x55FFFFFF);
            chip.setBackground(chipEdge);
            chip.setPadding(dp(14), dp(6), dp(14), dp(6));
            chip.setContentDescription("اكتب طلب " + preset[0]);
            chip.setOnClickListener(v -> {
                field.setText(preset[1]);
                field.setSelection(field.getText().length());
                field.requestFocus();
            });
            LinearLayout.LayoutParams chipParams = new LinearLayout.LayoutParams(-2, -2);
            chipParams.setMargins(0, dp(8), dp(6), 0);
            quick.addView(chip, chipParams);
        }
        column.addView(quick, new LinearLayout.LayoutParams(-1, -2));

        screen.addView(column, new FrameLayout.LayoutParams(-1, -1));
        setContentView(screen);

        String order = getIntent() == null ? null : getIntent().getStringExtra("order");
        if (order != null && !order.trim().isEmpty()) {
            routeChat(order.trim());
        }
    }


    /** Leaves the editor for the chat screen: one screen out, one screen back. */
    private void openChatScreen() {
        startActivity(new Intent(this, EditorActivity.class).putExtra("chatOnly", true));
        finish();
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

    /** The control panel, opened from the chat's own top bar. */
    private void openControlPanelFromChat() {
        try {
            startActivity(new Intent(this, ControlPanelActivity.class));
        } catch (Exception error) {
            android.widget.Toast.makeText(this, "مقدرتش أفتح لوحة التحكم. جرّب تاني بعد شوية.",
                    android.widget.Toast.LENGTH_LONG).show();
        }
    }

    /** Pictures made on the chat screen become the editor's last clips the moment it opens. */
    private void adoptPendingChatImages() {
        if (pendingChatImages.isEmpty()) return;
        java.util.List<Uri> waiting = new java.util.ArrayList<>(pendingChatImages);
        pendingChatImages.clear();
        for (Uri uri : waiting) addClipToTimeline(uri);
        selectedClip = clips.size() - 1;
        renderClips();
        updateLibrary();
        updateTimeReadout();
        showClip(selectedClip);
        chatAppend("• " + waiting.size() + " صورة من الشات بقت على التايم لاين.");
    }

    private void buildUi() {
        if (chatOnly) {
            buildChatScreen();
            return;
        }
        // Landscape, like the reference: a narrow rail of tools, the preview as the largest thing on
        // the screen, and the timeline across the bottom. Nothing is docked over the picture. A rail
        // entry opens its section as a sheet that closes back to this clean state.
        FrameLayout screen = new FrameLayout(this);
        screen.setBackgroundColor(BG);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(BG);
        root.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        rootColumn = root;
        topBarView = buildTopBar();
        root.addView(topBarView, new LinearLayout.LayoutParams(-1, dp(52)));

        // Portrait, preview first: the picture owns the top of the screen, the timeline sits under
        // it, and the tools are a row along the bottom. There is no side rail any more - a column of
        // labels down one edge read as a debug panel, which is what he rejected.
        LinearLayout body = new LinearLayout(this);
        body.setOrientation(LinearLayout.VERTICAL);
        body.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        body.setPadding(dp(6), dp(4), dp(6), dp(4));
        // The stage is as tall as the frame it draws and no taller: the holder used to be 60% of the
        // screen with a 16:9 frame inside it, so the black above and below was two empty rooms that
        // did nothing. Wrapping the holder to the frame removes both.
        body.addView(buildPreviewColumn(), new LinearLayout.LayoutParams(-1, -1));
        // The stage takes a share of the screen rather than hugging the frame: a 16:9 picture on a
        // 9:20 phone leaves half the height to something, and a stage that hugs the picture pushes
        // all of it into the timeline, which then reads as a tall empty strip.
        root.addView(body, new LinearLayout.LayoutParams(-1, 0, 1f));

        // The strip was taking nearly a fifth of the screen for one row of clips.
        // The timeline hugs its own content too: a weight taller than the ruler and the strip left a
        // band of empty chrome between the strip and the tool row that cost about 5% of the screen.
        // The chat sits under the preview, where the sheet used to hide it: the tool row's «الشات»
        // cell opens this panel instead of a sheet, so an order and its answer stay in view while
        // the timeline is still on screen. Hidden until he asks for it.
        chatPanelHost = new FrameLayout(this);
        chatPanelHost.setVisibility(View.GONE);
        chatPanelColumn = buildChatPanel();
        chatPanelHost.addView(chatPanelColumn, new FrameLayout.LayoutParams(-1, -1));
        root.addView(chatPanelHost, new LinearLayout.LayoutParams(-1, dp(250)));

        timelineView = buildTimeline();
        // The strip takes the leftover height, not the tool row: a taller strip is more usable
        // timeline, a taller tool row is empty chrome with the cells floating in the middle of it.
        root.addView(timelineView, new LinearLayout.LayoutParams(-1, -2));
        // Two full-width rows, exactly as the reference has them: sound, then text.
        // Two rows, at the height his picture gives them: shorter than the preview, taller than a
        // chip, with the same gap between them.
        // Air between the three rows. He asked for them spread out and a 3dp gap reads as one block
        // of buttons, which is exactly what he complained about twice.
        // The three full-width add rows are gone. CapCut has no such rows: sound, text and the card
        // are cells in the tool row, which is where they are now. The strip keeps the full width
        // they used to take, and the tool row is the only thing between the timeline and the edge.
        // CapCut's rule: the selected tool's options replace the row in place, with the timeline and
        // the picture still on screen. This is that row - hidden until a tool is chosen, and the only
        // thing that appears over the editor besides the media sheet.
        optionsRow = new android.widget.HorizontalScrollView(this);
        optionsRow.setHorizontalScrollBarEnabled(false);
        optionsRow.setBackgroundColor(CHROME);
        optionsHost = new LinearLayout(this);
        optionsHost.setOrientation(LinearLayout.HORIZONTAL);
        optionsHost.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        optionsHost.setPadding(dp(4), dp(2), dp(4), dp(2));
        optionsBody = new TextView(this);
        optionsBody.setTextColor(MUTED);
        optionsBody.setTextSize(11);
        optionsBody.setGravity(Gravity.CENTER_VERTICAL);
        optionsBody.setPadding(dp(6), 0, dp(6), 0);
        optionsHost.addView(optionsBody, new LinearLayout.LayoutParams(-2, -2));
        optionsRow.addView(optionsHost, new android.widget.FrameLayout.LayoutParams(-2, -1));
        optionsRow.setVisibility(View.GONE);
        root.addView(optionsRow, new LinearLayout.LayoutParams(-1, 0, 0.085f));
        // Everything left over goes to the tool row, so there is no unused band anywhere: the bottom
        // bar is the generous one, which is where a thumb rests anyway.
        toolRowWrap = buildToolBar();
        root.addView(toolRowWrap, new LinearLayout.LayoutParams(-1, -2));
        screen.addView(root, new FrameLayout.LayoutParams(-1, -1));

        sheetScrim = new FrameLayout(this);
        sheetScrim.setBackgroundColor(Color.argb(210, 0, 0, 0));
        sheetScrim.setVisibility(View.GONE);
        sheetScrim.setOnClickListener(v -> closeSheet());
        sheetBody = new LinearLayout(this);
        sheetBody.setOrientation(LinearLayout.VERTICAL);
        FrameLayout.LayoutParams sheetParams = new FrameLayout.LayoutParams(dp(340), -1);
        sheetParams.gravity = Gravity.START;
        sheetParams.setMargins(dp(6), dp(6), dp(6), dp(6));
        sheetScrim.addView(sheetBody, sheetParams);
        screen.addView(sheetScrim, new FrameLayout.LayoutParams(-1, -1));

        // Nothing in the editor takes focus on open: a focused field would slide the keyboard up
        // over half a landscape screen before the person has done anything.
        screen.setFocusableInTouchMode(true);
        screen.requestFocus();
        setContentView(screen);
        screen.post(() -> {
            // The sheet ran to the bottom of the screen and the tool row was drawn over its last
            // rows: the narration mute could be tapped and never seen. The sheet now ends above
            // the tool row and the navigation bar.
            if (sheetBody != null && toolRowWrap != null) {
                FrameLayout.LayoutParams sheetLp =
                        (FrameLayout.LayoutParams) sheetBody.getLayoutParams();
                if (sheetLp != null) {
                    int tools = toolRowWrap.getHeight() > 0 ? toolRowWrap.getHeight() : dp(96);
                    sheetLp.bottomMargin = tools + dp(8) + systemNavInset();
                    sheetBody.setLayoutParams(sheetLp);
                }
            }
            android.view.View focused = getCurrentFocus();
            if (focused != null) focused.clearFocus();
        });
        // The home screen opens the editor on a named section; with no extra it opens on وسائط,
        // which is what it always did.
        // Clips chosen in the picker land on the timeline before anything else is drawn, so the
        // person arrives in the editor with their selection already in the track.
        String[] pickedClips = getIntent() == null ? null : getIntent().getStringArrayExtra("clips");
        if (pickedClips != null && pickedClips.length > 0) {
            screen.post(() -> {
                for (String raw : pickedClips) {
                    try {
                        addClipToTimeline(Uri.parse(raw));
                    } catch (Exception ignored) {
                        // One unreadable uri must not lose the rest of the selection.
                    }
                }
                updateLibrary();
                updateTimeReadout();
                selectedClip = clips.size() - 1;
                renderClips();
                if (selectedClip >= 0) showClip(selectedClip);
                showFirst();
                status("المقاطع اتضافت على التايم لاين (" + pickedClips.length + ").");
            });
        }
        // A clip this app writes itself, for a harness that has no way to hand one in: the file is
        // then owned by the app, in its own cache, so nothing about storage or ownership is in the
        // way of the question "does the preview play".
        if (getIntent() != null && getIntent().getBooleanExtra("starter", false)) {
            // A join needs two clips, so the harness can ask for more than one sample.
            final int starterCount = Math.max(1, Math.min(6, getIntent().getIntExtra("starterCount", 1)));
            for (int i = 0; i < starterCount; i++) screen.post(this::addStarterClip);
        }
        // A logo the app draws and keeps itself: the acceptance test for «التراكب» needs one image
        // pinned above the picture to the last frame, and a file the app owns is the only kind the
        // player and the exporter are both guaranteed to read.
        if (getIntent() != null && getIntent().getBooleanExtra("logo", false)) {
            screen.post(this::installHarnessLogo);
        }
        // The same project with the card on, added without a tap: the harness photographs the stage
        // twice, empty and with the card, and no navigation sits between the two frames.
        if (getIntent() != null && getIntent().getBooleanExtra("card", false)) {
            screen.post(() -> {
                cardVisible = true;
                if (cardOverlay != null) cardOverlay.invalidate();
                renderClips();
            });
        }
        // The emulator has no microphone, so the harness hands over the sentence the recogniser
        // would have returned, through the same door it uses. What this cannot prove is that his
        // phone's microphone hears him; that is his to test.
        String spokenOrder = getIntent() == null ? null : getIntent().getStringExtra("voiceOrder");
        if (spokenOrder != null && !spokenOrder.trim().isEmpty() && claimHarnessOrder(spokenOrder)) {
            final String spoken = spokenOrder;
            screen.post(() -> {
                openSheet("الشات");
                handleRecognisedSpeech(spoken);
            });
        }
        if (getIntent() != null && getIntent().getBooleanExtra("voiceListen", false)) {
            screen.post(this::startVoiceOrder);
        }
        // A call driven from a device with no microphone: each sentence goes through the same door
        // the recogniser uses, one after the other, so the loop itself is what is under test.
        String skillName = getIntent() == null ? null : getIntent().getStringExtra("skillName");
        if (skillName != null && !skillName.trim().isEmpty()) {
            final String wanted = skillName;
            screen.post(() -> {
                openSheet("الشات");
                loadSkillByName(wanted, true);
            });
        }
        String callOrders = getIntent() == null ? null : getIntent().getStringExtra("callOrders");
        if (callOrders != null && !callOrders.trim().isEmpty()) {
            for (String part : callOrders.split("\\|")) {
                if (!part.trim().isEmpty()) callScript.add(part.trim());
            }
            screen.post(this::runCallScript);
        }
        String wantedSection = getIntent() == null ? null : getIntent().getStringExtra("section");
        String wantedOrder = getIntent() == null ? null : getIntent().getStringExtra("order");
        boolean hasOrder = wantedOrder != null && !wantedOrder.trim().isEmpty();
        if ((wantedSection != null && !wantedSection.isEmpty()) || hasOrder) {
            // An order with no section still has to run: it opens the chat sheet itself rather than
            // being dropped, so a caller that only knows the order is never silently ignored.
            final String section = (wantedSection == null || wantedSection.isEmpty()) ? "الشات" : wantedSection;
            screen.post(() -> {
                // openSheet, not showSection: the sheet's views are built by the first open, so
                // showSection returned early when nothing had been opened yet and the order was
                // dropped without a word.
                openSheet(section);
                // An order typed on the home screen runs here, with no project open: the chat is
                // the front door, and an order can create a piece from nothing.
                if (hasOrder && chatFieldRef != null) {
                    chatFieldRef.setText(wantedOrder);
                    routeChat(wantedOrder);
                }
            });
        }
        renderClips();
        status("جاهز. اختر وسائط ثم اضغط تصدير.");
    }

    /** A full-width row that opens a sheet: «إضافة صوت» and «إضافة نص» in the reference. */
    private LinearLayout buildAddRow(String label, String section) {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setBackground(round(INERT, 8));
        row.setPadding(dp(10), 0, dp(10), 0);
        row.setOnClickListener(v -> openSheet(section));

        TextView plus = new TextView(this);
        plus.setText("\uFF0B");
        plus.setTextSize(15);
        plus.setTextColor(WHITE);
        plus.setGravity(Gravity.CENTER);
        row.addView(plus, new LinearLayout.LayoutParams(dp(28), -2));

        TextView text = new TextView(this);
        text.setText(label);
        text.setTextSize(13);
        text.setTextColor(WHITE);
        text.setGravity(Gravity.CENTER_VERTICAL);
        row.addView(text, new LinearLayout.LayoutParams(0, -1, 1f));

        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, -2);
        params.setMargins(dp(6), dp(2), dp(6), dp(2));
        row.setLayoutParams(params);
        return row;
    }

    /**
     * The tools, along the bottom. Each one opens its own sheet over the editor, which is the shape
     * he described: press a tool at the bottom and a window opens over the picture.
     */
    private android.view.View buildToolBar() {
        // One row that scrolls sideways, and whose contents follow what is selected - the shape
        // CapCut's own screenshots show: clip tools when a clip is selected, the general tools when
        // nothing is. The chevron on the leading edge is the hint that the row continues.
        android.widget.FrameLayout wrap = new android.widget.FrameLayout(this);
        // The row hugs its cells now instead of taking a weight, so it needs a floor: a match-parent
        // scroller inside a wrap-content parent can measure to nothing on the first pass.
        wrap.setMinimumHeight(dp(76));
        android.widget.HorizontalScrollView scroller = new android.widget.HorizontalScrollView(this);
        scroller.setHorizontalScrollBarEnabled(false);
        toolBarRow = new LinearLayout(this);
        toolBarRow.setOrientation(LinearLayout.HORIZONTAL);
        toolBarRow.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        toolBarRow.setBackground(round(CHROME, 12));
        toolBarRow.setPadding(dp(4), dp(3), dp(4), dp(3));
        scroller.addView(toolBarRow, new android.widget.FrameLayout.LayoutParams(-2, -1));
        wrap.addView(scroller, new android.widget.FrameLayout.LayoutParams(-1, -1));

        // The row is RTL, so its leading edge is the RIGHT one. The chevron used to be pinned LEFT,
        // which is the trailing edge here: it sat over the last cell, and the row opened scrolled so
        // far that «صوتيات» was cut and the chevron was off the screen entirely.
        scroller.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        // A real gutter, not padding inside the scroller: padding scrolls with the content, so cells
        // still travelled under the chevron and it was half covered at rest. The scroller now ends
        // 18dp before the chevron and nothing can pass it.
        android.widget.FrameLayout.LayoutParams scrollerParams =
                new android.widget.FrameLayout.LayoutParams(-1, -1);
        // The chevron is 24dp wide and sits at the right edge; an 18dp margin left the last cell
        // under it by 6dp, which is the clipping he saw. Clear the chevron entirely.
        scrollerParams.rightMargin = dp(28);
        wrap.removeView(scroller);
        wrap.addView(scroller, scrollerParams);
        final TextView hint = new TextView(this);
        hint.setText("\u2039");
        hint.setTextColor(GOLD);
        hint.setTextSize(18);
        hint.setGravity(Gravity.CENTER);
        hint.setBackground(round(CHROME, 10));
        android.widget.FrameLayout.LayoutParams hintParams =
                new android.widget.FrameLayout.LayoutParams(dp(24), dp(36));
        hintParams.gravity = Gravity.RIGHT | Gravity.CENTER_VERTICAL;
        // The chevron now does something: it takes the row back to its first cell. It was decoration,
        // and swiping the row back did not work reliably - so once the row sat at its tail there was
        // no way to reach «احفظ» and «قص» at all, for him or for the harness.
        hint.setContentDescription("باقي الأدوات");
        // Two-way, and it says which way it goes. It only ever took the row back to its first cell,
        // so from the first cell the rest of the row was reachable by a swipe and nothing said so.
        // Now it pages to the far end and, from there, back: the same control in both directions.
        hint.setOnClickListener(v -> {
            if (atRowEnd) {
                scroller.fullScroll(View.FOCUS_RIGHT);
                hint.setText("\u2039");
            } else {
                scroller.fullScroll(View.FOCUS_LEFT);
                hint.setText("\u203A");
            }
            atRowEnd = !atRowEnd;
        });
        wrap.addView(hint, hintParams);
        // The cells are added after this method returns, so a scroll reset posted here ran against an
        // empty row and the row opened at its tail. Reset once the layout has actually happened.
        // fullScroll(FOCUS_RIGHT), not scrollTo(0, 0): in this right-to-left row scrollX 0 is the
        // TAIL, and a frame proved it - the row opened on الكارت and نصوص instead of احتفاظ and قص.
        // The row is meant to open on its first cell.
        scroller.postDelayed(() -> scroller.fullScroll(View.FOCUS_RIGHT), 150);

        refreshTools();
        return wrap;
    }

    /**
     * Fills the tool row for whatever is selected. A selected clip gets the clip tools; with nothing
     * selected the row holds the general ones. Every cell opens something that exists.
     */
    private void refreshTools() {
        if (toolBarRow == null) return;
        toolBarRow.removeAllViews();
        boolean clipSelected = selectedClip >= 0 && selectedClip < clips.size();
        String[][] cells;
        String[] targets;
        if (clipSelected) {
            // The row scrolls and its right end is off-screen, so the cell that has to be reachable
            // without scrolling sits first: saving the project.
            // Order is reachability, not tradition. The row shows about five cells at his width,
            // so the five he reaches for while editing are the five that are on screen without a
            // swipe: save, media, the card, the trim, the text. «الكارت» used to be last, which put
            // it off the edge - he opens the editor, cannot find the card, and stops.
            cells = new String[][]{
                    {"\u21AA", "احفظ"},
                    {"\u25A6", "إنشاء وسائط"},
                    {"\u25A9", "الكارت"},
                    {"\u2702", "قص"},
                    {"T", "نصوص"},
                    {"\u266A", "صوتيات"},
                    {"\u25A4", "قوالب"},
                    {"\u25D0", "فلاتر"}, {"\u2692", "ضبط"},
                    {"\u21C4", "انتقالات"},
                    {"\u25A8", "الخلفية"}};
            targets = new String[]{"مشروع", "وسائط", "الكارت", "قص", "نصوص", "صوتيات", "قوالب",
                    "تأثيرات", "ضبط", "انتقالات", "الخلفية"};
        } else {
            // «نصوص», «صوتيات» and «الكارت» used to be three full-width rows above this one. They are
            // cells here now, in the same order CapCut gives them: text, audio, then the card.
            // Same rule as the clip row: what he needs before anything else sits on the visible
            // edge, and the rest is a page away behind a chevron that says so.
            cells = new String[][]{
                    {"\u21AA", "احفظ"},
                    {"\u25A6", "إنشاء وسائط"},
                    {"\u25A9", "الكارت"},
                    {"T", "نصوص"},
                    {"\u266A", "صوتيات"},
                    {"\u25A4", "ملصقات"},
                    {"\u2726", "أفكار مدعوم بالذكاء الاصطناعي"},
                    {"\u25AD", "نسبة العرض إلى الارتفاع"}, {"\u25A8", "الخلفية"}};
            targets = new String[]{"مشروع", "وسائط", "الكارت", "نصوص", "صوتيات", "التراكب", "الشات",
                    "ضبط", "الخلفية"};
        }
        for (int t = 0; t < cells.length; t++) {
            final String section = targets[t];
            LinearLayout cell = new LinearLayout(this);
            cell.setOrientation(LinearLayout.VERTICAL);
            cell.setGravity(Gravity.CENTER);
            cell.setPadding(dp(6), 0, dp(6), 0);
            cell.setOnClickListener(v -> {
                // «قوالب» opens the sheet rather than the one-row strip: its content is a row of
                // card thumbnails 84dp tall, and the options row is 40dp - the chips were clipped to
                // three grey boxes, which is what the first frame of the strip showed.
                if ("وسائط".equals(section) || "صور جاهزة".equals(section) || "المزيد".equals(section)
                        || "مشروع".equals(section) || "قوالب".equals(section)) {
                    openSheet(section);
                } else if ("الشات".equals(section)) {
                    toggleChatPanel();
                } else {
                    showOptionsInRow(section);
                }
            });

            ToolIcon icon = new ToolIcon(t % 5);
            LinearLayout.LayoutParams iconParams = new LinearLayout.LayoutParams(dp(24), dp(24));
            iconParams.setMargins(0, dp(4), 0, dp(2));
            cell.addView(icon, iconParams);

            TextView label = new TextView(this);
            label.setText(cells[t][1]);
            label.setTextSize(11);
            label.setTextColor(MUTED);
            label.setGravity(Gravity.CENTER);
            label.setMaxLines(2);
            cell.addView(label, new LinearLayout.LayoutParams(-1, -2));

            toolBarRow.addView(cell, new LinearLayout.LayoutParams(dp(74), -1));
        }
    }

    /**
     * The bottom tools' icons, drawn as thin outlines rather than borrowed from the font: his set is
     * line art, and the glyphs that stood in for it read as placeholders.
     */
    private final class ToolIcon extends View {
        private final int kind;
        // Allocated once and reused. Every draw used to make a Paint and up to two Paths per icon, so
        // scrolling the tool row allocated a few dozen objects per frame and handed the collector a
        // reason to run mid-scroll - which is what a 69ms median frame looks like from the inside.
        private final android.graphics.Paint line =
                new android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG);
        private final android.graphics.Path path = new android.graphics.Path();
        private final android.graphics.RectF rect = new android.graphics.RectF();
        ToolIcon(int kind) { super(EditorActivity.this); this.kind = kind; }

        @Override protected void onDraw(Canvas canvas) {
            float w = getWidth(), h = getHeight();
            float s = Math.min(w, h);
            if (s <= 0) return;
            float cx = w / 2f, cy = h / 2f, r = s * 0.30f;
            line.reset();
            line.setStyle(android.graphics.Paint.Style.STROKE);
            line.setStrokeWidth(Math.max(dp(1), s * 0.05f));
            line.setStrokeCap(android.graphics.Paint.Cap.ROUND);
            line.setStrokeJoin(android.graphics.Paint.Join.ROUND);
            line.setColor(0xFFE9EFF7);
            if (kind == 0) {
                // A sticker: a square with one corner folded over.
                path.reset();
                path.moveTo(cx - r, cy - r);
                path.lineTo(cx + r * 0.15f, cy - r);
                path.lineTo(cx + r, cy - r * 0.15f);
                path.lineTo(cx + r, cy + r);
                path.lineTo(cx - r, cy + r);
                path.close();
                canvas.drawPath(path, line);
            } else if (kind == 1) {
                // Create media: a frame with a mountain in it.
                rect.set(cx - r, cy - r * 0.78f, cx + r, cy + r * 0.78f);
                canvas.drawRoundRect(rect, s * 0.07f, s * 0.07f, line);
                canvas.drawLine(cx - r * 0.45f, cy + r * 0.42f, cx + r * 0.02f, cy - r * 0.18f, line);
                canvas.drawLine(cx + r * 0.02f, cy - r * 0.18f, cx + r * 0.45f, cy + r * 0.42f, line);
            } else if (kind == 2) {
                // Ideas: a four-point star.
                path.reset();
                path.moveTo(cx, cy - r);
                path.lineTo(cx + r * 0.26f, cy - r * 0.26f);
                path.lineTo(cx + r, cy);
                path.lineTo(cx + r * 0.26f, cy + r * 0.26f);
                path.lineTo(cx, cy + r);
                path.lineTo(cx - r * 0.26f, cy + r * 0.26f);
                path.lineTo(cx - r, cy);
                path.lineTo(cx - r * 0.26f, cy - r * 0.26f);
                path.close();
                canvas.drawPath(path, line);
            } else if (kind == 3) {
                // Aspect ratio: a wide frame with its corner marks.
                rect.set(cx - r, cy - r * 0.6f, cx + r, cy + r * 0.6f);
                canvas.drawRect(rect, line);
                canvas.drawLine(cx - r * 0.4f, cy - r * 0.6f, cx - r * 0.4f, cy - r * 0.18f, line);
                canvas.drawLine(cx - r * 0.4f, cy - r * 0.6f, cx + r * 0.1f, cy - r * 0.6f, line);
            } else {
                // Background: a disc with one half open, the way his picture draws it.
                canvas.drawCircle(cx, cy, r, line);
                canvas.drawLine(cx - r, cy, cx + r, cy, line);
            }
        }
    }

    private LinearLayout buildRail() {
        LinearLayout rail = new LinearLayout(this);
        rail.setOrientation(LinearLayout.VERTICAL);
        rail.setBackground(round(CHROME, 11));
        rail.setPadding(dp(2), dp(2), dp(2), dp(2));
        // Each entry is an icon with its label underneath, sized to be readable and tapped without
        // aiming. Twelve boxes of text in a column read as a debug panel, which is what he saw.
        String[] icons = {"\u25A6", "\u2726", "\u2699", "\u266A", "\u270E", "\u25D0",
                "\u25D1", "\u2692", "\u21C4", "\u25A4", "\u2630", "\u2699"};
        for (int i = 0; i < SECTIONS.length; i++) {
            final String name = SECTIONS[i];
            LinearLayout cell = new LinearLayout(this);
            cell.setOrientation(LinearLayout.VERTICAL);
            cell.setGravity(Gravity.CENTER);
            cell.setBackground(round(INERT, 8));
            cell.setOnClickListener(v -> openSheet(name));

            TextView icon = new TextView(this);
            icon.setText(i < icons.length ? icons[i] : "\u25CF");
            icon.setTextSize(15);
            icon.setTextColor(WHITE);
            icon.setGravity(Gravity.CENTER);
            cell.addView(icon, new LinearLayout.LayoutParams(-1, 0, 1f));

            TextView label = new TextView(this);
            label.setText(name);
            label.setTextSize(9);
            label.setTextColor(MUTED);
            label.setGravity(Gravity.CENTER);
            label.setMaxLines(1);
            cell.addView(label, new LinearLayout.LayoutParams(-1, -2));

            LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, 0, 1f);
            params.setMargins(dp(1), dp(1), dp(1), dp(1));
            rail.addView(cell, params);
        }
        return rail;
    }

    /**
     * A tool cell opens its options in the row above the tool row, not in a sheet over the picture.
     * The section builders write to `libraryControls` and `libraryBody`, so those two are pointed at
     * the row for the duration of the call and put back afterwards - the sheet still owns its own.
     */
    private void showOptionsInRow(String section) {
        if (optionsRow == null || optionsHost == null) {
            openSheet(section);
            return;
        }
        LinearLayout savedControls = libraryControls;
        TextView savedBody = libraryBody;
        libraryControls = optionsHost;
        libraryBody = optionsBody;
        optionsInRow = true;
        optionsHost.removeAllViews();
        if (optionsBody != null) {
            optionsBody.setText("");
            optionsHost.addView(optionsBody, new LinearLayout.LayoutParams(-2, -2));
        }
        optionsRow.setVisibility(View.VISIBLE);
        // The split that matters: how long the row itself takes to build, separate from everything
        // adb and the tap add on top of it. Two seconds for a tap reads as a broken button, and this
        // line says whether the two seconds are ours or the measurement's.
        long started = android.os.SystemClock.uptimeMillis();
        showSection(section);
        android.util.Log.i("WorldNewsEditor", "options row built: " + section + " in "
                + (android.os.SystemClock.uptimeMillis() - started) + "ms");
        optionsInRow = false;
        libraryControls = savedControls;
        libraryBody = savedBody;
    }

    /**
     * The panel's own geometry, logged after it has been laid out, so the next person reads numbers
     * instead of measuring a screenshot. The section strip under the timeline fills libraryControls
     * through showSection; the sheet with the close button is a different view and its numbers are
     * not these.
     */
    private void logPanelLayout(String why) {
        final android.view.View anchor = libraryControls != null ? libraryControls : libraryBody;
        if (anchor == null) {
            android.util.Log.i("WorldNewsEditor", "panel layout: no anchor (" + why + ")");
            return;
        }
        anchor.postDelayed(() -> {
            StringBuilder sb = new StringBuilder("panel layout: ").append(why)
                    .append(" section=").append(currentSection)
                    .append(" screenH=").append(getWindow().getDecorView().getHeight())
                    .append(" navInset=").append(systemNavInset())
                    .append(" toolsTop=").append(toolRowWrap == null ? -1 : toolRowWrap.getTop())
                    .append(" toolsH=").append(toolRowWrap == null ? -1 : toolRowWrap.getHeight());
            android.view.View v = anchor;
            int depth = 0;
            while (v != null && depth < 8) {
                sb.append(" | ").append(depth).append(":").append(v.getClass().getSimpleName())
                        .append(" top=").append(v.getTop()).append(" bottom=").append(v.getBottom())
                        .append(" h=").append(v.getHeight());
                if (v instanceof android.widget.ScrollView) {
                    android.widget.ScrollView sv = (android.widget.ScrollView) v;
                    sb.append(" scrollY=").append(sv.getScrollY());
                    if (sv.getChildCount() > 0) sb.append(" contentH=").append(sv.getChildAt(0).getHeight());
                }
                if (!(v.getParent() instanceof android.view.View)) break;
                v = (android.view.View) v.getParent();
                depth++;
            }
            android.util.Log.i("WorldNewsEditor", sb.toString());
        }, 800L);
    }

    private void openSheet(String section) {
        if (sheetBody == null || sheetScrim == null) return;
        sheetBody.removeAllViews();
        Button close = new Button(this);
        close.setText("✕  إغلاق");
        close.setAllCaps(false);
        close.setTextColor(WHITE);
        close.setTextSize(14);
        close.setBackground(round(INERT, 8));
        close.setOnClickListener(v -> closeSheet());
        LinearLayout.LayoutParams closeParams = new LinearLayout.LayoutParams(-1, dp(30));
        closeParams.setMargins(dp(4), dp(4), dp(4), dp(4));
        sheetBody.addView(close, closeParams);
        if ("ضبط".equals(section) || "فلاتر".equals(section)) {
            sheetBody.addView(buildProperties(), new LinearLayout.LayoutParams(-1, -1));
        } else {
            sheetBody.addView(buildLibrary(section), new LinearLayout.LayoutParams(-1, -1));
        }
        sheetScrim.setVisibility(View.VISIBLE);
        // The measured numbers, not a guess: the last row of the audio section sat under the
        // tool row and two layout attempts changed nothing visible.
        sheetScrim.postDelayed(() -> android.util.Log.i("WorldNewsEditor", "sheet layout: tools="
                + (toolRowWrap == null ? -1 : toolRowWrap.getHeight())
                + " sheetBottom=" + (sheetBody == null ? -1 : sheetBody.getBottom())
                + " sheetH=" + (sheetBody == null ? -1 : sheetBody.getHeight())
                + " scrimH=" + sheetScrim.getHeight()), 700L);
    }

    /**
     * Back closes what is open before it leaves the screen. Without this, BACK with a sheet open
     * finished the activity and dropped the user on the home screen, which read as the editor
     * crashing and cost the harness a relaunch every time it closed a sheet.
     */
    @Override public void onBackPressed() {
        if (sheetScrim != null && sheetScrim.getVisibility() == View.VISIBLE) {
            closeSheet();
            return;
        }
        if (optionsRow != null && optionsRow.getVisibility() == View.VISIBLE) {
            optionsRow.setVisibility(View.GONE);
            return;
        }
        super.onBackPressed();
    }

    private void closeSheet() {
        if (sheetScrim == null) return;
        sheetScrim.setVisibility(View.GONE);
        if (sheetBody != null) sheetBody.removeAllViews();
    }

    private LinearLayout buildTopBar() {
        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        bar.setGravity(Gravity.CENTER_VERTICAL);
        bar.setBackgroundColor(CHROME);
        bar.setPadding(dp(8), 0, dp(8), 0);

        // His picture's top bar is four things and nothing else: close, search, the output size,
        // and the export pill. Everything that used to crowd it - a back arrow, the old studio,
        // undo and redo - made the row wider than the screen and pushed «تصدير» past the left
        // edge, where it could not be seen or tapped at all. Undo and redo moved down into the
        // transport row, which is where his picture has them.
        Button close = inert("\u2715", 16);
        close.setContentDescription("رجوع للشات");
        close.setOnClickListener(v -> openChatScreen());
        bar.addView(close, new LinearLayout.LayoutParams(dp(38), dp(36)));

        // The magnifier and the ratio chip are off the top bar. CapCut adds media from the «+» on the
        // strip and keeps the ratio in the canvas menu, so both live there now: the «+» opens the
        // picker, and the ratio sits in the overflow beside the settings and the build stamp.
        Button overflow = inert("\u22EE", 18);
        overflow.setContentDescription("المزيد: النسبة والإعدادات وبصمة البناء");
        overflow.setOnClickListener(v -> openSheet("المزيد"));
        LinearLayout.LayoutParams overflowParams = new LinearLayout.LayoutParams(dp(38), dp(36));
        overflowParams.setMargins(0, 0, dp(4), 0);
        bar.addView(overflow, overflowParams);

        TextView format = new TextView(this);
        formatChip = format;
        ratioChipRef = format;
        format.setText(outputW + "\u00D7" + outputH);
        format.setVisibility(View.GONE);

        // The empty middle pushes the pill to the far edge of the row instead of letting a long
        // title squeeze it out.
        TextView topSpacer = new TextView(this);
        bar.addView(topSpacer, new LinearLayout.LayoutParams(0, 1, 1f));

        Button export = new Button(this);
        export.setText("تصدير");
        export.setAllCaps(false);
        export.setTextColor(DARK);
        export.setTextSize(16);
        export.setBackground(glowBg(ACCENT, 9));
        export.setOnClickListener(v -> export());
        pressFx(export);
        LinearLayout.LayoutParams exportParams = new LinearLayout.LayoutParams(dp(94), dp(40));
        exportParams.setMargins(dp(10), 0, 0, 0);
        bar.addView(export, exportParams);
        return bar;
    }

    /**
     * The template strip: eight cards he can see and compare at once, the four palettes crossed with
     * breaking on and off. Each chip is drawn by FfmpegVideoExportEngine.renderCardStill - the same
     * code that writes the exported file - at export size and then scaled down, so the chip is the
     * export's own pixels rather than a drawing of them. Tapping one applies it.
     */
    private android.view.View buildTemplateStrip() {
        android.widget.HorizontalScrollView scroll = new android.widget.HorizontalScrollView(this);
        scroll.setHorizontalScrollBarEnabled(false);
        // Two rows of four, not one long row: "several templates at once" only means anything if
        // he can see them at once, and a single row at his width showed two chips and a scroll.
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.VERTICAL);
        row.setPadding(0, dp(2), 0, dp(2));
        LinearLayout currentRow = null;
        // The names follow what the painter actually draws, palette by palette: 0 red on white with
        // a navy footer, 1 navy with a red accent, 2 near-black on white, 3 green with gold. The old
        // list said أسود for 1 and أزرق for 3, so «أسود + أبيض» drew navy and «أزرق» drew green -
        // a mismatch the strip's own frame made obvious.
        final String[] names = {"أحمر + أبيض + كحلي", "كحلي + أحمر", "أسود + أبيض", "أخضر + أبيض"};
        // The templates come first: each one is a different card, not a colour on the same card.
        final CardCatalog catalog = CardCatalog.get(this);
        final LinearLayout templateRow = new LinearLayout(this);
        templateRow.setOrientation(LinearLayout.HORIZONTAL);
        templateRow.setPadding(0, 0, 0, dp(6));
        row.addView(templateRow, new LinearLayout.LayoutParams(-2, -2));
        final int tplW = dp(96), tplH = dp(96);
        final java.util.List<ImageView> templateChips = new java.util.ArrayList<>();
        for (final CardTemplate template : catalog.templates) {
            LinearLayout cell = new LinearLayout(this);
            cell.setOrientation(LinearLayout.VERTICAL);
            cell.setGravity(Gravity.CENTER_HORIZONTAL);
            cell.setPadding(dp(3), dp(3), dp(3), dp(3));
            cell.setBackground(round(CardCatalog.selectedId.equals(template.id) ? GOLD : INERT, 9));
            ImageView thumb = new ImageView(this);
            thumb.setScaleType(ImageView.ScaleType.FIT_CENTER);
            cell.addView(thumb, new LinearLayout.LayoutParams(tplW, tplH));
            TextView label = new TextView(this);
            label.setText(template.name);
            label.setTextSize(10);
            label.setTextColor(MUTED);
            label.setGravity(Gravity.CENTER);
            label.setMaxLines(1);
            cell.addView(label, new LinearLayout.LayoutParams(tplW, -2));
            cell.setOnClickListener(v -> {
                CardCatalog.select(template.id);
                getSharedPreferences("world_news", MODE_PRIVATE).edit()
                        .putString(TEMPLATE_ID_PREF, template.id).apply();
                status("القالب بقى «" + template.name + "».");
                android.util.Log.i("WorldNewsEditor", "template selected: " + template.id);
                if (cardOverlay != null) cardOverlay.invalidate();
                showSection("قوالب");
            });
            templateChips.add(thumb);
            templateRow.addView(cell, new LinearLayout.LayoutParams(-2, -2));
        }
        final ImageView[] chips = new ImageView[8];
        // Three across, and the width is measured from the pixels rather than guessed: four at 96dp
        // still ran off the sheet's left edge (the frame showed the first column cut in half), and
        // the sheet's content is about 340dp wide. Three at 108 is 324 and fits with room.
        final int chipW = dp(100), chipH = dp(56);
        final int perRow = 3;
        for (int i = 0; i < 8; i++) {
            final int palette = i / 2;
            final boolean breaking = (i % 2) == 1;
            LinearLayout column = new LinearLayout(this);
            column.setOrientation(LinearLayout.VERTICAL);
            column.setGravity(Gravity.CENTER_HORIZONTAL);
            column.setPadding(dp(3), dp(3), dp(3), dp(3));
            column.setBackground(round(paletteIndex == palette && breakingNews == breaking ? GOLD : INERT, 9));
            ImageView chip = new ImageView(this);
            chip.setScaleType(ImageView.ScaleType.FIT_CENTER);
            column.addView(chip, new LinearLayout.LayoutParams(chipW, chipH));
            TextView label = new TextView(this);
            label.setText(names[palette] + (breaking ? " · عاجل" : ""));
            label.setTextSize(10);
            label.setTextColor(MUTED);
            label.setGravity(Gravity.CENTER);
            label.setMaxLines(2);
            column.addView(label, new LinearLayout.LayoutParams(chipW, -2));
            column.setOnClickListener(v -> {
                paletteIndex = palette;
                breakingNews = breaking;
                status("القالب بقى «" + names[palette] + (breaking ? " · عاجل" : "") + "».");
                if (cardOverlay != null) cardOverlay.invalidate();
                showSection("قوالب");
            });
            chips[i] = chip;
            if (i % perRow == 0) {
                currentRow = new LinearLayout(this);
                currentRow.setOrientation(LinearLayout.HORIZONTAL);
                row.addView(currentRow, new LinearLayout.LayoutParams(-2, -2));
            }
            currentRow.addView(column, new LinearLayout.LayoutParams(-2, -2));
        }
        scroll.addView(row);
        // One at a time on a worker: eight full-size cards at once would be eight 1920x1080
        // bitmaps in memory, and the export size is the only size that draws the card honestly.
        final int width = outputW, height = outputH;
        final String head = headline, lower = lowerThird, tick = ticker;
        new Thread(() -> {
            // The five real templates first, each drawn by the same painter the export uses.
            String restore = CardCatalog.selectedId;
            for (int i = 0; i < catalog.templates.size(); i++) {
                final int index = i;
                CardTemplate template = catalog.templates.get(i);
                try {
                    CardCatalog.select(template.id);
                    ArrayList<Uri> placeholder = new ArrayList<>(clips);
                    if (placeholder.isEmpty()) {
                        placeholder.add(Uri.fromFile(new File(getCacheDir(), "template-preview.png")));
                    }
                    VideoExportRequest preview = new VideoExportRequest(
                            placeholder, null, null, head, lower, tick,
                            new File(getCacheDir(), "template-preview.mp4"), width, height,
                            defaultClipSeconds, musicGain, "breaking".equals(template.id), 1);
                    android.graphics.Bitmap still =
                            FfmpegVideoExportEngine.renderCardStill(preview, lower, head, "");
                    final android.graphics.Bitmap small =
                            android.graphics.Bitmap.createScaledBitmap(still, tplW, tplH, true);
                    still.recycle();
                    runOnUiThread(() -> {
                        if (index < templateChips.size()) templateChips.get(index).setImageBitmap(small);
                    });
                } catch (Throwable error) {
                    android.util.Log.i("WorldNewsEditor", "template thumb " + index + " failed: " + error);
                }
            }
            CardCatalog.select(restore);
            for (int i = 0; i < 8; i++) {
                final int index = i;
                try {
                    ArrayList<Uri> placeholder = new ArrayList<>(clips);
                    if (placeholder.isEmpty()) {
                        placeholder.add(Uri.fromFile(new File(getCacheDir(), "template-preview.png")));
                    }
                    VideoExportRequest preview = new VideoExportRequest(
                            placeholder, null, null, head, lower, tick,
                            new File(getCacheDir(), "template-preview.mp4"), width, height,
                            defaultClipSeconds, musicGain, (i % 2) == 1, i / 2);
                    android.graphics.Bitmap still =
                            FfmpegVideoExportEngine.renderCardStill(preview, lower, head, "");
                    final android.graphics.Bitmap small =
                            android.graphics.Bitmap.createScaledBitmap(still, chipW, chipH, true);
                    still.recycle();
                    runOnUiThread(() -> {
                        if (chips[index] != null) chips[index].setImageBitmap(small);
                    });
                } catch (Throwable error) {
                    android.util.Log.i("WorldNewsEditor", "template chip " + index + " failed: " + error);
                }
            }
        }).start();
        return scroll;
    }

    private LinearLayout buildLibrary(String wanted) {
        LinearLayout panel = card();
        panel.setOrientation(LinearLayout.VERTICAL);

        // The twelve sections used to sit in a vertical rail down the side of the sheet, and that rail
        // took 64dp off the chat and off every other tool - the «الزراير كلها مع بعضيها» he keeps
        // pointing at. They are one scrolling row along the top now, so the content gets the width.
        // The single strip under the timeline is the rebuild; this only stops the rail eating the page.
        android.widget.HorizontalScrollView railScroll = new android.widget.HorizontalScrollView(this);
        railScroll.setHorizontalScrollBarEnabled(false);
        LinearLayout strip = new LinearLayout(this);
        strip.setOrientation(LinearLayout.HORIZONTAL);
        strip.setBackground(round(CHROME, 9));
        for (String section : SECTIONS) {
            // 12sp, not 10, and the height wraps the text instead of boxing it. The label was set in
            // SP and the box in dp, so a phone with a larger system font grew the text inside a box
            // that could not grow and clipped it to a line of dots - his screenshot, exactly.
            Button icon = inert(section, 12);
            icon.setIncludeFontPadding(true);
            icon.setMinHeight(dp(34));
            icon.setPadding(dp(4), dp(6), dp(4), dp(6));
            final String name = section;
            icon.setOnClickListener(v -> showSection(name));
            LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(dp(92), -2);
            p.setMargins(dp(3), dp(3), dp(3), dp(3));
            strip.addView(icon, p);
        }
        railScroll.addView(strip);
        // The row is clipped at its end, so the cut-off chip is deliberate and the chevron says
        // there is more: he asked for an edge hint, and a bare «صو» reads as a broken word.
        LinearLayout railRow = new LinearLayout(this);
        railRow.setOrientation(LinearLayout.HORIZONTAL);
        railRow.setGravity(android.view.Gravity.CENTER_VERTICAL);
        railRow.addView(railScroll, new LinearLayout.LayoutParams(0, dp(38), 1f));
        // It was decoration: a chevron with no click, so the sections past the third were
        // unreachable except by a swipe nobody knew to make - «صور جاهزة» sat tenth of eleven and
        // he would have gone looking for stock pictures and stopped at «نصوص».
        final TextView railHint = new TextView(this);
        railHint.setText("\u2039");
        railHint.setTextColor(GOLD);
        railHint.setTextSize(18);
        railHint.setGravity(android.view.Gravity.CENTER);
        railHint.setBackground(round(CHROME, 8));
        railHint.setContentDescription("باقي الأقسام");
        railHint.setOnClickListener(v -> {
            if (railAtEnd) {
                railScroll.fullScroll(View.FOCUS_RIGHT);
                railHint.setText("\u2039");
            } else {
                railScroll.fullScroll(View.FOCUS_LEFT);
                railHint.setText("\u203A");
            }
            railAtEnd = !railAtEnd;
        });
        railRow.addView(railHint, new LinearLayout.LayoutParams(dp(26), dp(38)));
        panel.addView(railRow, new LinearLayout.LayoutParams(-1, dp(38)));

        LinearLayout body = new LinearLayout(this);
        body.setOrientation(LinearLayout.VERTICAL);
        body.setPadding(dp(6), 0, dp(6), 0);
        // A TextView, not a Button: as a Button the label «اختيار صور وفيديوهات» came out on the
        // screen as «اخترا، صدّ، فحددها» - clipped mid-word by the framework's own line breaking in a
        // 32dp box. A plain pill draws the string it is given.
        TextView pick = new TextView(this);
        pick.setText("اختيار صور وفيديوهات");
        pick.setTextColor(DARK);
        pick.setTextSize(15);
        pick.setGravity(android.view.Gravity.CENTER);
        pick.setSingleLine(true);
        pick.setEllipsize(android.text.TextUtils.TruncateAt.END);
        pick.setBackground(round(GOLD, 9));
        pick.setOnClickListener(v -> openPicker());
        LinearLayout.LayoutParams pickParams = new LinearLayout.LayoutParams(-1, dp(36));
        // A gap under the pill, and the scroller is inset below it: the chat's first visible line
        // was being cut flush against the pill's lower edge, which reads as text running under a
        // control. The inset clips the text at a boundary of its own instead.
        pickParams.setMargins(0, 0, 0, dp(8));
        body.addView(pick, pickParams);

        clipCount = new TextView(this);
        clipCount.setTextColor(GOLD);
        clipCount.setTextSize(14);
        body.addView(clipCount);

        ScrollView scroll = new ScrollView(this);
        sheetScroll = scroll;
        // The last row sat under the tab bar and the navigation bar: it could be reached by a
        // tap and never seen. The list gets the height of both as padding, so the last row
        // scrolls clear of them instead of hiding behind them.
        scroll.setPadding(0, dp(4), 0, bottomInset());
        scroll.setClipToPadding(false);
        LinearLayout content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        libraryBody = new TextView(this);
        libraryBody.setTextColor(MUTED);
        libraryBody.setTextSize(14);
        content.addView(libraryBody);
        libraryControls = new LinearLayout(this);
        libraryControls.setOrientation(LinearLayout.VERTICAL);
        content.addView(libraryControls);
        scroll.addView(content);
        body.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1f));
        panel.addView(body, new LinearLayout.LayoutParams(-1, 0, 1f));
        showSection(wanted);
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
                name.setTextSize(14);
                name.setGravity(Gravity.CENTER);
                tile.addView(name, new FrameLayout.LayoutParams(-1, -1));
                TextView badge = new TextView(this);
                badge.setText(PRESET_LENGTHS[row + col]);
                badge.setTextColor(WHITE);
                badge.setTextSize(12);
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
        // One line per open, so the time between a tap and the sheet being there is a number the
        // harness can read instead of an impression.
        android.util.Log.i("WorldNewsEditor", "sheet opened: " + section + " at "
                + android.os.SystemClock.uptimeMillis());
        logPanelLayout("open");
        currentSection = section;
        libraryControls.removeAllViews();
        libraryBody.setText("");
        if ("وسائط".equals(section)) {
            // The grid used to be added before the tabs, so the tabs and chips landed underneath
            // the thumbnails and the count sat on the picture's edge. Tabs, then chips, then grid.
            LinearLayout tabsRow = new LinearLayout(this);
            tabsRow.setOrientation(LinearLayout.HORIZONTAL);
            final String[] tabs = {"الوسائط", "صور AI"};
            for (String tabName : tabs) {
                Button tabButton = new Button(this);
                tabButton.setText(tabName);
                tabButton.setAllCaps(false);
                boolean tabOn = tabName.equals(libraryTab);
                tabButton.setTextColor(tabOn ? ACCENT : MUTED);
                tabButton.setTextSize(14);
                tabButton.setBackground(round(tabOn ? INERT : 0x00000000, 8));
                tabButton.setOnClickListener(v -> { libraryTab = tabName; showSection("وسائط"); });
                // Height wraps the text: a fixed dp(28) box clipped an Arabic label the moment the
                // system font was larger than the emulator's.
                tabButton.setIncludeFontPadding(true);
                tabButton.setMinHeight(dp(34));
                tabButton.setPadding(dp(6), dp(6), dp(6), dp(6));
                LinearLayout.LayoutParams tabParams = new LinearLayout.LayoutParams(0, -2, 1f);
                tabParams.setMargins(dp(2), 0, dp(2), dp(2));
                tabsRow.addView(tabButton, tabParams);
            }
            libraryControls.addView(tabsRow);

            LinearLayout chipsRow = new LinearLayout(this);
            chipsRow.setOrientation(LinearLayout.HORIZONTAL);
            final String[] chips = {"الكل", "فيديو", "صور"};
            for (String chipName : chips) {
                Button chipButton = new Button(this);
                chipButton.setText(chipName);
                chipButton.setAllCaps(false);
                boolean chipOn = chipName.equals(mediaFilter);
                chipButton.setTextColor(chipOn ? ACCENT : MUTED);
                chipButton.setTextSize(13);
                chipButton.setBackground(round(chipOn ? INERT : 0x00000000, 7));
                chipButton.setOnClickListener(v -> { mediaFilter = chipName; showSection("وسائط"); });
                chipButton.setIncludeFontPadding(true);
                chipButton.setMinHeight(dp(32));
                chipButton.setPadding(dp(6), dp(5), dp(6), dp(5));
                LinearLayout.LayoutParams chipParams = new LinearLayout.LayoutParams(0, -2, 1f);
                chipParams.setMargins(dp(2), dp(2), dp(2), dp(2));
                chipsRow.addView(chipButton, chipParams);
            }
            libraryControls.addView(chipsRow);
            // The heading belongs over the pictures it names, not under them.
            TextView mediaHead = new TextView(this);
            mediaHead.setText("صورك ومقاطعك من الموبايل");
            mediaHead.setTextColor(MUTED);
            mediaHead.setTextSize(14);
            libraryControls.addView(mediaHead);
            updateLibrary();

            // A picture is made in the chat now: this sheet adds pictures, it does not invent them,
            // and there is nothing here that could be mistaken for the generator.
        } else if ("الشات".equals(section)) {
            // One chat, in the editor, not a thinner copy in a sheet.
            closeSheet();
            toggleChatPanel();
            return;
        } else if ("الشات-قديم".equals(section)) {
            libraryBody.setText("اكتب اللي عايزه: صورة، سكريبت، ولا بوست. النشر من التطبيق لسه مش متاح.");
            chatLog = new TextView(this);
            chatLog.setTextColor(WHITE);
            chatLog.setTextSize(14);
            chatLog.setLineSpacing(dp(3), 1f);
            chatLog.setTextIsSelectable(true);
            libraryControls.addView(chatLog);
            chatImages = new LinearLayout(this);
            chatImages.setOrientation(LinearLayout.VERTICAL);
            libraryControls.addView(chatImages);
            final android.widget.EditText chatField = new android.widget.EditText(this);
            chatFieldRef = chatField;
            chatField.setHint("اعمل لي سكريبت عن…");
            chatField.setTextColor(WHITE);
            chatField.setHintTextColor(MUTED);
            chatField.setTextSize(15);
            // Enter sends the order. The field used to be multi-line with no IME action, so the only
            // way to send was to tap a button that sat under the keyboard - which is what the emulator
            // harness could never hit, and what a person with the keyboard open cannot see either.
            chatField.setSingleLine(true);
            chatField.setMaxLines(1);
            chatField.setImeOptions(android.view.inputmethod.EditorInfo.IME_ACTION_SEND);
            chatField.setOnEditorActionListener((view, actionId, event) -> {
                boolean send = actionId == android.view.inputmethod.EditorInfo.IME_ACTION_SEND
                        || (event != null && event.getKeyCode() == android.view.KeyEvent.KEYCODE_ENTER
                        && event.getAction() == android.view.KeyEvent.ACTION_DOWN);
                if (send) {
                    routeChat(chatField.getText().toString());
                    return true;
                }
                return false;
            });
            chatField.setBackground(round(INERT, 10));
            libraryControls.addView(chatField, new LinearLayout.LayoutParams(-1, dp(52)));
            // The send button carries its own name and id. A control that can only be found by
            // guessing at pixels is a control a user with TalkBack cannot reach either, and the
            // emulator harness lost four runs to tapping the keyboard where this button sits.
            Button sendButton = addPickRow("ابعت", () -> routeChat(chatField.getText().toString()), "");
            // He talks, he does not type. The system recogniser with ar-EG needs no service of ours;
            // when it is not available the app says so in Arabic and leaves the field ready.
            addPickRow("\uD83C\uDFA4 اتكلم", this::startVoiceOrder, "");
            TextView buildFoot = new TextView(this);
            buildFoot.setText(buildInfoLine());
            buildFoot.setTextColor(MUTED);
            buildFoot.setTextSize(11);
            libraryControls.addView(buildFoot);
            sendButton.setId(ID_CHAT_SEND);
            sendButton.setContentDescription("ابعت");
        } else if ("أدوات AI".equals(section)) {
            showSection("الشات");
        } else if ("فلاتر".equals(section)) {
            showSection("تأثيرات");
        } else if ("ضبط".equals(section)) {
            libraryBody.setText("ضبط المقطع المتحدد: الإضاءة والتضاد والتشبع. كل رقم بيتكتب في التصدير.");
            // One bar per channel, with its number on the label. The buttons stepped the value and
            // told nobody where it stood; a slider shows it and moves it in one gesture.
            addGradeSlider("الإضاءة", 0, -0.5f, 0.5f, 0f);
            addGradeSlider("التضاد", 1, 0.5f, 2f, 1f);
            addGradeSlider("التشبع", 2, 0f, 3f, 1f);
            addPickRow("رجّع الضبط", () -> resetAdjust(), "");
        } else if ("صور جاهزة".equals(section)) {
            // Ready-made pictures from the internet: a different thing from a picture he describes,
            // in a different screen, under a name that says so. The generation field is not in this
            // sheet and is not one tap from it - the chat makes pictures, this one fetches them.
            libraryBody.setText("صور جاهزة من الإنترنت (Pixabay). دي صور موجودة بالفعل، مش متولّدة من وصفك: "
                    + "اكتب كلمة، شوف اللي يرجع، واختار واحدة تبقى مقطع.");
            final android.widget.EditText stockField = new android.widget.EditText(this);
            stockField.setHint("اكتب الموضوع: شارع في القاهرة بالليل");
            stockField.setTextColor(WHITE);
            stockField.setHintTextColor(MUTED);
            stockField.setTextSize(14);
            stockField.setSingleLine(true);
            stockField.setBackground(round(INERT, 10));
            libraryControls.addView(stockField, new LinearLayout.LayoutParams(-1, dp(36)));
            addPickRow("ابحث", () -> searchStock(stockField.getText().toString()), "");
        } else if ("إعدادات".equals(section)) {
            libraryBody.setText("المقاس الافتراضي ومدة المقطع الافتراضية. الفيديوهات بتتحفظ في الاستوديو، مجلد World News.");
            addPickRow("مدة المقطع الافتراضية +", () -> { defaultClipSeconds = Math.min(15, defaultClipSeconds + 1); showSection("إعدادات"); }, "");
            addPickRow("مدة المقطع الافتراضية −", () -> { defaultClipSeconds = Math.max(2, defaultClipSeconds - 1); showSection("إعدادات"); }, "");
            addPickRow("المدة الافتراضية: " + defaultClipSeconds + " ثانية", () -> { }, "");
            addPickRow(buildInfoLine(), () -> { }, "");
        } else if ("نصوص".equals(section)) {
            normaliseClipLists();
            libraryBody.setText("النص اللي بيتكتب هنا هو اللي بيطلع في الفيديو.");
            addTextField("العنوان", headline, v -> headline = v);
            addTextField("السطر التحتي", lowerThird, v -> lowerThird = v);
            addTextField("الشريط السفلي", ticker, v -> ticker = v);
            if (selectedClip >= 0 && selectedClip < clips.size()) {
                final int index = selectedClip;
                addTextField("كابشن المقطع " + (index + 1), clipCaptions.get(index), v -> {
                    clipCaptions.set(index, v);
                    if (cardOverlay != null) cardOverlay.invalidate();
                });
                addTextField("عنوان المقطع " + (index + 1), clipHeadlines.get(index), v -> clipHeadlines.set(index, v));
            }
        } else if ("صوتيات".equals(section)) {
            libraryBody.setText("التعليق الصوتي والموسيقى من ملفات الهاتف، ونفس المسار اللي في الاستوديو.");
            addPickRow("اختار التعليق الصوتي", () -> pickAudio(1), narrationUri == null ? "مفيش تعليق" : "التعليق متحدد");
            addPickRow("صوت الرد", this::chooseCallVoice, VoiceChoice.chosen(this));
            final Button muteNarration = addPickRow("كتم التعليق الصوتي", () -> {
            }, narrationUri == null && savedNarration == null ? "مفيش تعليق"
                    : (savedNarration != null ? "التعليق مقفول" : "التعليق شغال"));
            // The row answers the tap itself: the panel is not rebuilt, so the label has to change
            // here or he taps twice and the screen never tells him which way it went.
            muteNarration.setOnClickListener(v -> {
                toggleTrackMute(3);
                muteNarration.setText("كتم التعليق الصوتي · " + (narrationUri == null && savedNarration == null
                        ? "مفيش تعليق" : (savedNarration != null ? "التعليق مقفول" : "التعليق شغال")));
            });
            addPickRow("اختار الموسيقى", () -> pickAudio(2), musicUri == null ? "مفيش موسيقى" : "الموسيقى متحددة");
        } else if ("تأثيرات".equals(section)) {
            libraryBody.setText("اختار فلتر للمقطع المحدد.");
            // Tiles, not a list of words: each one shows what the filter does, on a fixed sample
            // picture rather than on his own clip - he asked for exactly that, and CapCut's own
            // listing screenshots do the same. The row scrolls sideways.
            libraryControls.addView(buildFilterRow(), new LinearLayout.LayoutParams(-1, dp(118)));
            // A real second layer, not another filter on the same frame: the selected clip is mixed
            // over the whole piece with one of ffmpeg's blend modes, and the export says which.
            addPickRow("دمج: المقطع ده طبقة", () -> {
                if (selectedClip < 0 || selectedClip >= clips.size()) {
                    status("اختار المقطع اللي هيبقى طبقة الأول.");
                    return;
                }
                blendLayerClip = selectedClip;
                if (blendMode == null) blendMode = "screen";
                status("المقطع " + (selectedClip + 1) + " بقى طبقة دمج بطور " + blendMode + ".");
            }, "");
            addPickRow("دمج سكري (screen)", () -> setBlendMode("screen"), "");
            addPickRow("دمج تراكب (overlay)", () -> setBlendMode("overlay"), "");
            addPickRow("دمج ضرب (multiply)", () -> setBlendMode("multiply"), "");
            addPickRow("دمج ضوء ناعم (softlight)", () -> setBlendMode("softlight"), "");
            addPickRow("إلغاء الدمج", () -> {
                blendLayerClip = -1;
                blendMode = null;
                status("الدمج اتلغى، التصدير رجع لطبقة واحدة.");
            }, "");
            addPickRow("دوران +15°", () -> rotateSelected(15f), "");
            addPickRow("دوران −15°", () -> rotateSelected(-15f), "");
            addPickRow("دوران صفر", () -> rotateSelected(-999f), "");
        } else if ("انتقالات".equals(section)) {
            libraryBody.setText("طول الانتقال بين المقاطع. بيطبق في التصدير على طول.");
            // Two sets: the selected clip's own join, then the one length for the whole film.
            addPickRow("انتقال المقطع المحدد: بدون", () -> setTransitionAfter(0L), "");
            addPickRow("انتقال المقطع المحدد: 0.2 ث", () -> setTransitionAfter(200L), "");
            addPickRow("انتقال المقطع المحدد: 0.4 ث", () -> setTransitionAfter(400L), "");
            addPickRow("انتقال المقطع المحدد: 0.6 ث", () -> setTransitionAfter(600L), "");
            addPickRow("انتقال المقطع المحدد: 0.8 ث", () -> setTransitionAfter(800L), "");
            addPickRow("كل الانتقالات: بدون", () -> setTransition(0L), "");
            addPickRow("كل الانتقالات: 0.2 ث", () -> setTransition(200L), "");
            addPickRow("كل الانتقالات: 0.4 ث", () -> setTransition(400L), "");
            addPickRow("كل الانتقالات: 0.6 ث", () -> setTransition(600L), "");
            addPickRow("كل الانتقالات: 0.8 ث", () -> setTransition(800L), "");
        } else if ("قوالب".equals(section)) {
            libraryBody.setText("اختار القالب من الكروت نفسها: كل كارت متعمول بنفس الكود اللي بيصدّر، "
                    + "بالألوان ونفس شكل الخبر اللي هتشوفه في الفيديو.");
            libraryControls.addView(buildTemplateStrip());
            libraryBody.setText("الملصق بيتحط على الكارت في مكان ومقاس ثابتين على النسبة، فلو غيرت المقاس يفضل مكانه صح.");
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
        } else if ("المزيد".equals(section)) {
            // Everything that has no place on a CapCut surface but cannot disappear: the ratio the
            // export writes, the app settings, and the build stamp he uses to tell us which build he
            // is running.
            libraryBody.setText("النسبة والإعدادات وبصمة البناء. النسبة بتتغير من هنا وبتتكتب في التصدير.");
            addPickRow("النسبة: " + outputW + "×" + outputH, () -> { cycleRatio(); showSection("المزيد"); }, "");
            addPickRow("إعدادات التطبيق", () -> showSection("إعدادات"), "");
            addPickRow(buildInfoLine(), () -> { }, "");
        } else if ("مشروع".equals(section)) {
            libraryBody.setText("المشروع كله في ملف واحد: المقاطع وإعداداتها والكارت والمقاس. الملف بيتحفظ في التنزيلات، ومش بيتشال لما التطبيق يتشال.");
            addPickRow("احفظ المشروع في التنزيلات", this::saveProject, "");
            addPickRow("افتح آخر مشروع محفوظ", this::openProject, "");
        } else if ("الكارت".equals(section)) {
            cardVisible = true;
            cardSelected = true;
            selectedClip = -1;
            renderClips();
            if (cardOverlay != null) cardOverlay.invalidate();
            libraryBody.setText("كارت «أخبار العالم» على التايم لاين. اضغط مطوّلاً على الكارت في الشريط لحذفه.");
            addPickRow("العنوان", () -> status("اكتب العنوان من الشات، أو من خانة النص. مفيش عنوان جاهز."), "");
            addPickRow("حذف الكارت من التايم لاين", () -> {
                cardVisible = false;
                cardSelected = false;
                renderClips();
                if (cardOverlay != null) cardOverlay.invalidate();
                status("الكارت اتشال من التايم لاين والتصدير.");
            }, "");
        } else if ("الخلفية".equals(section)) {
            libraryBody.setText("خلفية الفيديو، والتراكب فوقها.");
            addPickRow("الاستوديو القديم", () -> startActivity(new Intent(EditorActivity.this, PortalActivity.class)), "");
            addPickRow("التراكب: صورة فوق الفيديو", () -> showSection("التراكب"), "");
            // These two set the flag but used to leave the overlay as it was, so the card stayed on
            // the stage until something else repainted it. They go through the switch that repaints.
            addPickRow("خلفية سادة", () -> {
                if (cardVisible) toggleCardVisible();
                else status("الكارت مقفول بالفعل: الخلفية هي المقطع نفسه.");
            }, "");
            addPickRow("رجّع الكارت", () -> {
                if (!cardVisible) toggleCardVisible();
                else status("الكارت ظاهر بالفعل.");
            }, "");
        } else if ("التراكب".equals(section)) {
            // A layer over the clip: an image laid on the video, moved and scaled by hand. The export
            // composites it on the same canvas as the card, so what is placed here is what comes out.
            libraryBody.setText(stickerUri == null
                    ? "التراكب: حط صورة فوق الفيديو، وحرّكها وكبّرها."
                    : "التراكب متحدد. حرّكه وكبّره من الأزرار، وبيطلع في التصدير بنفس المكان.");
            addPickRow(stickerUri == null ? "اختار صورة للتراكب" : "التراكب متحدد · اختار غيره",
                    () -> pickSticker(), "");
            if (stickerUri != null) {
                addPickRow("أكبر", () -> nudgeSticker(0f, 0f, 0.05f), "");
                addPickRow("أصغر", () -> nudgeSticker(0f, 0f, -0.05f), "");
                addPickRow("يمين", () -> nudgeSticker(0.05f, 0f, 0f), "");
                addPickRow("شمال", () -> nudgeSticker(-0.05f, 0f, 0f), "");
                addPickRow("فوق", () -> nudgeSticker(0f, -0.05f, 0f), "");
                addPickRow("تحت", () -> nudgeSticker(0f, 0.05f, 0f), "");
                addPickRow("شيل التراكب", () -> {
                    stickerUri = null;
                    stickerScale = 0f;
                    if (stickerBitmap != null) { stickerBitmap.recycle(); stickerBitmap = null; }
                    showSection("التراكب");
                    if (cardOverlay != null) cardOverlay.invalidate();
                }, "");
            }
            if (stickerUri == null) {
                libraryBody.setText("التراكب دلوقتي بيشتغل بصورة فوق الفيديو. تراكب فيديو على فيديو محتاج شغل في المحرك ولسه مش في البناء ده.");
            }
        } else if ("قص".equals(section)) {
            libraryBody.setText("المقطع المتحدد: الطول والبداية والترتيب. اضغط مطوّلاً على أي مقطع في الشريط.");
            addPickRow("أطول ثانية", () -> trimSelected(1000L), "");
            addPickRow("أقصر ثانية", () -> trimSelected(-1000L), "");
            addPickRow("البداية بعد ثانية", () -> moveStart(1000L), "");
            addPickRow("البداية قبل ثانية", () -> moveStart(-1000L), "");
            addPickRow("قدّم المقطع", () -> moveSelected(1), "");
            addPickRow("أخّر المقطع", () -> moveSelected(-1), "");
            addPickRow("حذف المقطع", () -> deleteSelectedClip(), "");
            addPickRow(cardVisible ? "حذف الكارت من التايم لاين" : "رجّع الكارت للتايم لاين", () -> {
                cardVisible = !cardVisible;
                cardSelected = cardVisible;
                renderClips();
                if (cardOverlay != null) cardOverlay.invalidate();
                status(cardVisible ? "الكارت رجع على التايم لاين." : "الكارت اتشال من التايم لاين والتصدير.");
            }, "");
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
        head.setTextSize(12);
        libraryControls.addView(head);
        android.widget.EditText field = new android.widget.EditText(this);
        field.setText(value);
        field.setTextColor(WHITE);
        field.setTextSize(13);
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

    private Button addPickRow(String label, Runnable action, String note) {
        Button b = new Button(this);
        b.setText(note == null || note.isEmpty() ? label : label + " · " + note);
        b.setAllCaps(false);
        b.setTextColor(WHITE);
        b.setTextSize(14);
        b.setBackground(round(INERT, 7));
        b.setContentDescription(label);
        // The harness cannot always see a sheet, so every row says its own name in the log.
        android.util.Log.i("WorldNewsEditor", "pick row: " + label);
        b.setOnClickListener(v -> action.run());
        // 44dp: the Android minimum for a touch target, and enough height for Arabic ascenders
        // and descenders at 13sp, which a 32dp row clipped.
        b.setSingleLine(false);
        b.setMaxLines(2);
        b.setEllipsize(null);
        b.setPadding(dp(6), dp(2), dp(6), dp(2));
        LinearLayout.LayoutParams lp = optionsInRow
                ? new LinearLayout.LayoutParams(-2, dp(40))
                : new LinearLayout.LayoutParams(-1, dp(44));
        lp.setMargins(dp(2), dp(2), dp(2), dp(2));
        if (optionsInRow) b.setMinWidth(dp(64));
        libraryControls.addView(b, lp);
        return b;
    }

    /** The chat input, kept at field level so an order or a transcript can reach it from anywhere. */
    private android.widget.EditText chatFieldRef;

    private android.speech.SpeechRecognizer voice;
    private boolean voiceBusy;
    private boolean callActive;
    private android.speech.tts.TextToSpeech callVoice;
    private android.media.MediaPlayer callPlayer;
    /** The chat's «صوت الرد» chip, so its label follows the choice without reopening the chat. */
    private TextView voiceChip;
    /** True from the moment the call starts saying something until the audio finishes. */
    private boolean callSpeaking;
    /** The last sentence the app said out loud, so the same words coming back can be recognised. */
    private String lastSpokenText = "";
    private int echoHits;
    /** A voice order waiting for his «أيوه» before anything runs. */
    private String pendingVoiceOrder;
    /** The harness says its lines without audio, so a test line cannot be swallowed by guard one. */
    private boolean harnessQuiet;
    private String lastAnswerText = "";
    private String callAnswerBefore = "";
    private int callTurnId;
    private long callAnswerDeadline;
    private final java.util.ArrayDeque<String> callScript = new java.util.ArrayDeque<>();

    /**
     * Records one order by voice and runs it exactly like a typed one. Every failure path ends with
     * a sentence he can act on and the field still usable - no silent stop, no fake "listening".
     */
    private void startVoiceOrder() {
        if (callSpeaking) {
            // Nothing listens while the app is talking: the microphone would hear the app itself,
            // and the call would answer words he never said.
            android.util.Log.i("WorldNewsEditor", "voice call: ignored listening while speaking");
            return;
        }
        if (voiceBusy) {
            return;
        }
        if (checkSelfPermission(android.Manifest.permission.RECORD_AUDIO)
                != android.content.pm.PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{android.Manifest.permission.RECORD_AUDIO}, 71);
            status("لما توافق على المايك، اضغط «اتكلم» تاني.");
            android.util.Log.i("WorldNewsEditor", "voice refused: no microphone permission");
            return;
        }
        if (!android.speech.SpeechRecognizer.isRecognitionAvailable(this)) {
            status("التعرف على الكلام مش متاح على الجهاز ده. اكتب طلبك في الخانة.");
            android.util.Log.i("WorldNewsEditor", "voice refused: no recogniser on this device");
            return;
        }
        if (voice == null) {
            voice = android.speech.SpeechRecognizer.createSpeechRecognizer(this);
            voice.setRecognitionListener(new android.speech.RecognitionListener() {
                @Override public void onReadyForSpeech(Bundle params) { }
                @Override public void onBeginningOfSpeech() { }
                @Override public void onRmsChanged(float rms) { }
                @Override public void onBufferReceived(byte[] buffer) { }
                @Override public void onEndOfSpeech() { }
                @Override public void onEvent(int type, Bundle params) { }

                @Override public void onError(int error) {
                    voiceBusy = false;
                    status(voiceErrorInArabic(error));
                    if (chatFieldRef != null) chatFieldRef.requestFocus();
                }

                @Override public void onResults(Bundle results) {
                    voiceBusy = false;
                    java.util.ArrayList<String> heard = results == null ? null
                            : results.getStringArrayList(android.speech.SpeechRecognizer.RESULTS_RECOGNITION);
                    String text = heard == null || heard.isEmpty() ? "" : heard.get(0).trim();
                    handleRecognisedSpeech(text);
                }

                @Override public void onPartialResults(Bundle partial) { }
            });
        }
        Intent recogniser = new Intent(android.speech.RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
        recogniser.putExtra(android.speech.RecognizerIntent.EXTRA_LANGUAGE_MODEL,
                android.speech.RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
        recogniser.putExtra(android.speech.RecognizerIntent.EXTRA_LANGUAGE, "ar-EG");
        recogniser.putExtra(android.speech.RecognizerIntent.EXTRA_PARTIAL_RESULTS, false);
        voiceBusy = true;
        status("بسمعك… اتكلم.");
        android.util.Log.i("WorldNewsEditor", "voice listening: ar-EG");
        voice.startListening(recogniser);
    }

    /**
     * One spoken order per sentence. The activity is recreated on a configuration change, and the
     * harness extra came with the intent, so the same sentence ran twice and the second run killed
     * the first one's picture mid-fetch. A sentence that ran in the last minute does not run again.
     */
    private boolean claimHarnessOrder(String spoken) {
        android.content.SharedPreferences prefs = getSharedPreferences("world_news", MODE_PRIVATE);
        long last = prefs.getLong("voice_order_last_at", 0L);
        String previous = prefs.getString("voice_order_last_text", "");
        long now = System.currentTimeMillis();
        if (spoken.equals(previous) && now - last < 60000L) {
            android.util.Log.i("WorldNewsEditor", "voice order: already ran this sentence, not again");
            return false;
        }
        prefs.edit().putString("voice_order_last_text", spoken).putLong("voice_order_last_at", now).apply();
        return true;
    }

    /** Runs something on the main thread a moment later: the call's own clock. */
    private void later(Runnable work, long delayMs) {
        new android.os.Handler(android.os.Looper.getMainLooper()).postDelayed(work, delayMs);
    }

    /** The harness's call: start the call, then hand it its sentences one at a time. */
    private void runCallScript() {
        openSheet("الشات");
        startVoiceCall();
        android.util.Log.i("WorldNewsEditor", "voice call: scripted turns=" + callScript.size());
        later(this::nextCallTurn, 1500);
    }

    private void nextCallTurn() {
        if (!callActive) return;
        String next = callScript.poll();
        if (next == null) {
            android.util.Log.i("WorldNewsEditor", "voice call: script finished");
            return;
        }
        handleRecognisedSpeech(next);
        // The harness gives each turn the time a real call would: the order has to finish and be
        // spoken back before the next sentence arrives, or the next turn cancels its answer.
        later(this::nextCallTurn, 14000);
    }

    /**
     * «مكالمة»: a hands-free call. He talks, the order runs, the answer is spoken back, and it
     * listens again until he says «اقفل» or presses the button. The microphone path is the same one
     * a single order takes, so a call cannot behave differently from a spoken order.
     */
    private void startVoiceCall() {
        if (callActive) {
            endVoiceCall("قفلت المكالمة.");
            return;
        }
        if (checkSelfPermission(android.Manifest.permission.RECORD_AUDIO)
                != android.content.pm.PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{android.Manifest.permission.RECORD_AUDIO}, 71);
            status("لما توافق على المايك، اضغط «مكالمة» تاني.");
            android.util.Log.i("WorldNewsEditor", "voice call refused: no microphone permission");
            return;
        }
        callActive = true;
        chatAppend("مكالمة صوتية: اتكلم وأنا أنفّذ وأرد عليك. قول «اقفل» عشان تخلص.");
        android.util.Log.i("WorldNewsEditor", "voice call: started");
        if (callVoice == null) {
            callVoice = new android.speech.tts.TextToSpeech(this, status -> {
                if (status == android.speech.tts.TextToSpeech.SUCCESS && callVoice != null) {
                    callVoice.setLanguage(new Locale("ar", "EG"));
                    android.util.Log.i("WorldNewsEditor", "voice call: tts ready");
                } else {
                    android.util.Log.i("WorldNewsEditor", "voice call: tts unavailable");
                }
            });
        }
        startVoiceOrder();
    }

    private void endVoiceCall(String why) {
        callActive = false;
        callScript.clear();
        if (voice != null) {
            try { voice.cancel(); } catch (Throwable ignored) { }
        }
        if (callVoice != null) {
            try { callVoice.stop(); } catch (Throwable ignored) { }
        }
        if (callPlayer != null) {
            try { callPlayer.stop(); } catch (Throwable ignored) { }
        }
        status(why);
        android.util.Log.i("WorldNewsEditor", "voice call: ended — " + why);
    }

    /** The voices he can pick: the list shows them, and the choice is saved for the next call. */
    private void chooseCallVoice() {
        String current = VoiceChoice.chosen(this);
        int checked = 0;
        for (int i = 0; i < VoiceChoice.VOICES.length; i++) {
            if (VoiceChoice.VOICES[i].equals(current)) checked = i;
        }
        new android.app.AlertDialog.Builder(this)
                .setTitle("صوت الرد")
                .setSingleChoiceItems(VoiceChoice.LABELS, checked, (dialog, which) -> {
                    int index = Math.max(0, Math.min(which, VoiceChoice.VOICES.length - 1));
                    String voice = VoiceChoice.VOICES[index];
                    VoiceChoice.choose(this, voice);
                    android.util.Log.i("WorldNewsEditor", "voice picker: chosen=" + voice);
                    dialog.dismiss();
                    if (voiceChip != null) voiceChip.setText("صوت الرد · " + voice);
                    chatAppend("صوت الرد بقى: " + voice);
                    previewVoice(voice);
                })
                .setNegativeButton("إلغاء", null)
                .show();
    }

    /** One line in the chosen voice, through the same read a call uses. */
    private void previewVoice(String voice) {
        Thread worker = new Thread(() -> {
            long started = System.currentTimeMillis();
            try {
                String path = GeminiSpeech.generateConversationalBlocking(getApplicationContext(),
                        VoiceChoice.SAMPLE_SENTENCE, voice);
                android.util.Log.i("WorldNewsEditor", "voice picker: preview ready voice=" + voice
                        + " ms=" + (System.currentTimeMillis() - started) + " file=" + path);
            } catch (Throwable error) {
                android.util.Log.i("WorldNewsEditor", "voice picker: preview failed voice=" + voice
                        + " " + error.getClass().getSimpleName()
                        + (error.getMessage() == null ? "" : (": " + error.getMessage())));
            }
        }, "voice-preview");
        worker.setDaemon(true);
        worker.start();
    }

    /** After an answer, the call says it and listens again - once it has finished saying it. */
    private void continueVoiceCall() {
        if (!callActive) return;
        speakAnswer(lastAnswerText == null ? "" : lastAnswerText);
    }

    /**
     * The call speaks in the voice he chose, not the phone's: Gemini TTS in Charon, the same voice
     * and language the videos use. The device's own TextToSpeech stays as the fallback so a call
     * never goes silent with no network, and the log always says which one spoke.
     */
    private void speakAnswer(String answer) {
        final String spoken = voiceClip(answer);
        if (spoken.isEmpty()) {
            later(this::startVoiceOrder, 400);
            return;
        }
        if (harnessQuiet) {
            lastSpokenText = spoken;
            callSpeaking = false;
            android.util.Log.i("WorldNewsEditor", "voice call: quiet harness, line not spoken");
            return;
        }
        final long started = System.currentTimeMillis();
        callSpeaking = true;
        lastSpokenText = spoken;
        android.util.Log.i("WorldNewsEditor", "voice call: speaking chars=" + spoken.length()
                + " voice=" + NarrationVoice.VOICE);
        Thread worker = new Thread(() -> {
            String path = null;
            String failure = "";
            try {
                // The voice he picked, read as a person talking rather than as a newsreader.
                path = GeminiSpeech.generateConversationalBlocking(getApplicationContext(), spoken,
                        VoiceChoice.chosen(this));
            } catch (Throwable error) {
                failure = error.getClass().getSimpleName();
                android.util.Log.i("WorldNewsEditor", "voice call: gemini tts failed - " + failure
                        + (error.getMessage() == null ? "" : (": " + error.getMessage())));
            }
            final String audio = path;
            final String why = failure;
            runOnUiThread(() -> {
                if (audio != null && playVoiceFile(audio, started)) return;
                speakWithDevice(spoken, why, started);
            });
        }, "call-voice");
        worker.setDaemon(true);
        worker.start();
    }

    /**
     * The answer as it will be said: cut at a complete sentence, never mid-word. The call used to
     * stop dead at 220 characters, which is the cut he heard as the reply being interrupted.
     */
    static String voiceClip(String answer) {
        if (answer == null) return "";
        String text = answer.trim();
        if (text.length() <= 1200) return text;
        int cut = -1;
        for (int i = 0; i < 1200; i++) {
            char c = text.charAt(i);
            if (c == '.' || c == '!' || c == '?' || c == '\u061F' || c == '\u06D4' || c == '\n') cut = i;
        }
        return cut > 200 ? text.substring(0, cut + 1).trim() : text.substring(0, 1200).trim();
    }

    private boolean playVoiceFile(String path, long started) {
        try {
            if (callPlayer == null) callPlayer = new android.media.MediaPlayer();
            callPlayer.reset();
            // Speech attributes, not the default music stream guessing: the volume line below is
            // what tells a muted phone apart from a call that never got a file to play.
            callPlayer.setAudioAttributes(new android.media.AudioAttributes.Builder()
                    .setUsage(android.media.AudioAttributes.USAGE_ASSISTANT)
                    .setContentType(android.media.AudioAttributes.CONTENT_TYPE_SPEECH)
                    .build());
            callPlayer.setVolume(1f, 1f);
            android.media.AudioManager audio = (android.media.AudioManager) getSystemService(AUDIO_SERVICE);
            if (audio != null) {
                android.util.Log.i("WorldNewsEditor", "voice call: stream volume="
                        + audio.getStreamVolume(android.media.AudioManager.STREAM_MUSIC) + "/"
                        + audio.getStreamMaxVolume(android.media.AudioManager.STREAM_MUSIC));
            }
            callPlayer.setDataSource(path);
            callPlayer.setOnCompletionListener(mp -> voiceDone("gemini", started));
            callPlayer.setOnErrorListener((mp, what, extra) -> {
                android.util.Log.i("WorldNewsEditor", "voice call: playback error " + what + "/" + extra);
                chatAppend("الصوت مش متاح: الملف اتحفظ بس مش بيتشغل (" + what + "/" + extra + ").");
                voiceDone("gemini-unplayed", started);
                return true;
            });
            callPlayer.prepare();
            callPlayer.start();
            android.util.Log.i("WorldNewsEditor", "voice call: spoken by gemini voice="
                    + NarrationVoice.VOICE + " file=" + path);
            return true;
        } catch (Throwable error) {
            android.util.Log.i("WorldNewsEditor", "voice call: gemini file did not play - "
                    + error.getClass().getSimpleName());
            chatAppend("الصوت مش متاح: الملف مش بيتفتح (" + error.getClass().getSimpleName() + ").");
            return false;
        }
    }

    /** «اختبار الصوت»: one short sentence through the same read a call uses, then it is played. */
    private void runVoiceTest() {
        final String voice = VoiceChoice.chosen(this);
        chatAppend("اختبار الصوت: بجرب صوت " + voice + "…");
        android.util.Log.i("WorldNewsEditor", "voice test: start voice=" + voice);
        Thread worker = new Thread(() -> {
            final long started = System.currentTimeMillis();
            try {
                final String path = GeminiSpeech.generateConversationalBlocking(
                        getApplicationContext(), "أهلاً بيك، ده اختبار الصوت.", voice);
                android.util.Log.i("WorldNewsEditor", "voice test: gemini ready voice=" + voice
                        + " ms=" + (System.currentTimeMillis() - started));
                runOnUiThread(() -> {
                    boolean played = playVoiceFile(path, System.currentTimeMillis());
                    chatAppend(played
                            ? "اختبار الصوت: نجح — صوت Gemini اشتغل (" + voice + ")."
                            : "اختبار الصوت: فشل — الملف اتولد بس مش بيتشغل.");
                });
            } catch (Throwable error) {
                final String reason = error.getMessage() == null
                        ? error.getClass().getSimpleName() : error.getMessage();
                android.util.Log.i("WorldNewsEditor", "voice test: failed " + reason);
                runOnUiThread(() -> chatAppend("اختبار الصوت: فشل — " + reason));
            }
        }, "voice-test");
        worker.setDaemon(true);
        worker.start();
    }

    private void speakWithDevice(String text, String why, long started) {
        if (callVoice == null) {
            android.util.Log.i("WorldNewsEditor", "voice call: spoken by nobody gemini="
                    + (why.isEmpty() ? "unavailable" : why));
            // Silence with no sentence is the worst answer: say it, and say why.
            chatAppend("الصوت مش متاح: "
                    + (why.isEmpty() ? "مفيش محرك صوت على الجهاز" : why)
                    + " — الجواب مكتوب فوق.");
            voiceDone("nobody", started);
            return;
        }
        // He heard the phone's voice and nothing said why: name the reason on screen.
        chatAppend("الصوت مش متاح — بستخدم صوت الجهاز. السبب: "
                + (why.isEmpty() ? "مفيش رد من Gemini" : why));
        callVoice.speak(text, android.speech.tts.TextToSpeech.QUEUE_FLUSH, null, "call");
        android.util.Log.i("WorldNewsEditor", "voice call: spoken by device chars=" + text.length()
                + " gemini=" + (why.isEmpty() ? "unavailable" : why));
        later(() -> voiceDone("device", started), 1200L + text.length() * 70L);
    }

    private void voiceDone(String who, long started) {
        callSpeaking = false;
        android.util.Log.i("WorldNewsEditor", "voice call: spoken by " + who
                + " ms=" + (System.currentTimeMillis() - started));
        if (!callActive) return;
        later(this::startVoiceOrder, 300);
    }

    /** True when what was heard is the app's own sentence coming back, not him talking. */
    static boolean echoes(String said, String heard) {
        String a = bareWords(said);
        String b = bareWords(heard);
        if (a.isEmpty() || b.isEmpty()) return false;
        // «لأ» lives inside «الأحمر»: a short answer must never be read as the app's sentence.
        if (b.length() < 8) return false;
        if (a.length() >= 12 && (a.contains(b) || b.contains(a))) return true;
        String[] wanted = a.split(" ");
        String[] got = b.split(" ");
        if (wanted.length < 4 || got.length < 4) return false;
        int hits = 0;
        for (String word : wanted) {
            for (String heardWord : got) {
                if (word.equals(heardWord)) { hits++; break; }
            }
        }
        return hits * 10 >= wanted.length * 6;
    }

    private static String bareWords(String text) {
        if (text == null) return "";
        StringBuilder out = new StringBuilder(text.length());
        for (int i = 0; i < text.length(); i++) {
            char c = text.charAt(i);
            if (Character.isLetterOrDigit(c)) out.append(Character.toLowerCase(c));
            else out.append(' ');
        }
        return out.toString().trim().replaceAll("\\s+", " ");
    }

    /** «أيوه» and its friends: the only answer that lets a voice order run. */
    static boolean saysYes(String text) {
        String bare = bareWords(text);
        if (bare.isEmpty()) return false;
        String[] yes = {"ايوه", "أيوه", "ايوة", "أيوة", "نعم", "تمام", "ماشي", "اكد", "أكد",
                "ينفع", "اوكي", "أوكي", "ok", "yes", "اه", "آه"};
        for (String word : yes) {
            if (bare.equals(bareWords(word))) return true;
        }
        return false;
    }

    /** The harness opens the in-app player on a real video id. */
    void harnessPlayVideo(String id) {
        try {
            startActivity(new Intent(this, VideoPlayerActivity.class)
                    .putExtra(VideoPlayerActivity.EXTRA_ID, id));
        } catch (Throwable error) {
            android.util.Log.i("WorldNewsEditor", "harness video: failed to open — "
                    + error.getClass().getSimpleName());
        }
    }

    /** One sample per candidate voice, so the picker is built on what this model actually plays. */
    void harnessVoiceSamples() {
        Thread worker = new Thread(() -> {
            File external = getExternalFilesDir(null);
            int ok = 0;
            for (String voice : VoiceChoice.VOICES) {
                long started = System.currentTimeMillis();
                // The free tier answers 429 when six calls arrive at once; a real call speaks one
                // line at a time, so the harness waits like a conversation does.
                try {
                    Thread.sleep(20_000L);
                } catch (InterruptedException ignored) {
                    Thread.currentThread().interrupt();
                }
                try {
                    String path = GeminiSpeech.generateConversationalBlocking(
                            getApplicationContext(), VoiceChoice.SAMPLE_SENTENCE, voice);
                    File target = new File(external, "voice-sample-" + voice + ".wav");
                    copyFile(new File(path), target);
                    ok++;
                    android.util.Log.i("WorldNewsEditor", "voice sample: voice=" + voice + " ok bytes="
                            + target.length() + " ms=" + (System.currentTimeMillis() - started));
                } catch (Throwable error) {
                    android.util.Log.i("WorldNewsEditor", "voice sample: voice=" + voice + " failed "
                            + error.getClass().getSimpleName()
                            + (error.getMessage() == null ? "" : (": " + error.getMessage()))
                            + " ms=" + (System.currentTimeMillis() - started));
                }
            }
            android.util.Log.i("WorldNewsEditor", "voice samples: done ok=" + ok
                    + " of " + VoiceChoice.VOICES.length);
        }, "voice-samples");
        worker.setDaemon(true);
        worker.start();
    }

    private static void copyFile(File from, File to) throws java.io.IOException {
        java.io.FileInputStream in = new java.io.FileInputStream(from);
        java.io.FileOutputStream out = new java.io.FileOutputStream(to);
        byte[] buffer = new byte[8192];
        int got;
        while ((got = in.read(buffer)) > 0) out.write(buffer, 0, got);
        in.close();
        out.close();
    }

    /** The harness runs the three guards in order and logs what each one did. */
    void harnessVoiceGuard() {
        harnessQuiet = true;
        Thread worker = new Thread(() -> {
            android.util.Log.i("WorldNewsEditor", "guard test: start");
            callActive = true;
            callSpeaking = true;
            handleRecognisedSpeech("اكتب سكريبت عن البحر الأحمر");
            android.util.Log.i("WorldNewsEditor", "guard test: one="
                    + (pendingVoiceOrder == null ? "no-order" : "ORDER-MADE"));
            callSpeaking = false;
            lastSpokenText = "دي جملة قالها التطبيق والميك ممكن يلقطها";
            handleRecognisedSpeech("دي جملة قالها التطبيق والميك ممكن يلقطها");
            handleRecognisedSpeech("دي جملة قالها التطبيق والميك ممكن يلقطها");
            android.util.Log.i("WorldNewsEditor", "guard test: two="
                    + (callActive ? "still-open" : "call-closed"));
            callActive = true;
            echoHits = 0;
            pendingVoiceOrder = null;
            lastSpokenText = "";
            handleRecognisedSpeech("اكتب سكريبت عن البحر الأحمر");
            android.util.Log.i("WorldNewsEditor", "guard test: three="
                    + (pendingVoiceOrder == null ? "no-question" : "ASKED"));
            // The question is being said out loud; a real call listens only after it finishes.
            callSpeaking = false;
            handleRecognisedSpeech("لأ");
            android.util.Log.i("WorldNewsEditor", "guard test: four="
                    + (pendingVoiceOrder == null ? "cancelled" : "STILL-PENDING") + " call=" + callActive);
            callActive = false;
            android.util.Log.i("WorldNewsEditor", "guard test: done");
        }, "voice-guard");
        worker.setDaemon(true);
        worker.start();
    }

    /** The harness speaks one sentence through the call's own path, so the WAV is that voice. */
    void harnessSpeak(String text) {
        speakAnswer(text);
    }

    /** True when the sentence ends the call instead of being an order. */
    private static boolean endsCall(String text) {
        if (text == null) return false;
        String bare = text.trim();
        String[] endings = {"اقفل", "أقفل", "انهي المكالمة", "إنهاء المكالمة", "اقفل المكالمة",
                "كفاية", "خلص", "سلام"};
        for (String ending : endings) {
            if (bare.equals(ending) || bare.endsWith(" " + ending)) return true;
        }
        return false;
    }

    /**
     * Loads one skill from the library by its name, the way the model's load_skill call does. The
     * body is what the next order is written against, so a skill that is loaded and never read is
     * the same as no skill at all.
     */
    private boolean loadSkillByName(String wanted, boolean say) {
        if (wanted == null || wanted.trim().isEmpty()) return false;
        String body = Skills.body(getApplicationContext(), wanted.trim());
        if (body == null) {
            android.util.Log.i("WorldNewsEditor", "skill missing: " + wanted);
            if (say) chatAppend("مفيش مهارة بالاسم ده. اطلب «المهارات» وأنا أعرض المتاح.");
            return false;
        }
        loadedSkillName = wanted.trim();
        loadedSkillBody = body;
        android.util.Log.i("WorldNewsEditor", "skill loaded: " + loadedSkillName
                + " chars=" + body.length());
        if (say) chatAppend("استخدمت قواعد «" + loadedSkillName + "» في الكتابة.");
        return true;
    }

    /**
     * An order loads the skill its own words point at, before anything is written: «اكتب بوست…»
     * finds news-post through its «when» words, so the rules are in place without him naming it.
     */
    private void autoLoadSkillFor(String order) {
        if (order == null || order.trim().isEmpty()) return;
        if (loadedSkillBody != null && !loadedSkillBody.isEmpty()) return;
        Skills.Skill skill = Skills.match(getApplicationContext(), order);
        if (skill == null) {
            android.util.Log.i("WorldNewsEditor", "skill matched: none");
            return;
        }
        android.util.Log.i("WorldNewsEditor", "skill matched: " + skill.getName());
        loadSkillByName(skill.getName(), false);
    }

    /**
     * The loaded skill's rules in front of the topic the model is asked about. This is the line
     * between a skill that was loaded and a skill that was applied.
     */
    private String withLoadedSkill(String topic) {
        if (loadedSkillBody == null || loadedSkillBody.trim().isEmpty()) return topic;
        String body = loadedSkillBody.length() > 2200 ? loadedSkillBody.substring(0, 2200) : loadedSkillBody;
        android.util.Log.i("WorldNewsEditor", "skill applied: " + loadedSkillName
                + " chars=" + body.length());
        return topic + "\n\nاتبع قواعد المهارة «" + loadedSkillName + "»:\n" + body;
    }

    /**
     * The one door a spoken sentence comes through: the recogniser's result, and the harness that
     * stands in for it on an emulator with no microphone. A spoken order and a typed one take the
     * same path from here, which is what the emulator can prove and the phone's microphone cannot.
     */
    private void handleRecognisedSpeech(String spoken) {
        String text = spoken == null ? "" : spoken.trim();
        android.util.Log.i("WorldNewsEditor", "voice order: chars=" + text.length()
                + " call=" + callActive + " text=" + text);
        // Guard one: the app never hears itself. While it speaks, every word is dropped - not
        // stored, not routed, not sent - and the drop is logged so the barrier is visible.
        if (callSpeaking) {
            android.util.Log.i("WorldNewsEditor", "voice call: ignored while speaking chars=" + text.length());
            return;
        }
        // Guard two: the phone's recogniser can hand back the sentence the app just said. Two of
        // those in a row end the call instead of feeding it its own words.
        if (callActive && !text.isEmpty() && echoes(lastSpokenText, text)) {
            echoHits++;
            android.util.Log.i("WorldNewsEditor", "voice call: heard its own voice " + echoHits
                    + " of 2, ignored");
            if (echoHits >= 2) endVoiceCall("المكالمة قفلت نفسها: كانت بترد على صوتها.");
            return;
        }
        if (!text.isEmpty()) echoHits = 0;
        if (text.isEmpty()) {
            status("مسمعتش حاجة. جرّب تاني أو اكتب طلبك.");
            if (callActive) continueVoiceCall();
            return;
        }
        if (downloadsLastImage(text)) {
            saveLastChatImage();
            if (callActive) continueVoiceCall();
            return;
        }
        if (callActive && endsCall(text)) {
            endVoiceCall("المكالمة اتقفلت.");
            return;
        }
        // Guard three: a voice order is said back and confirmed first. A misheard sentence that
        // runs on its own is work he never asked for, and in a call the phone hears everything.
        if (callActive && pendingVoiceOrder != null) {
            String pending = pendingVoiceOrder;
            pendingVoiceOrder = null;
            if (saysYes(text)) {
                android.util.Log.i("WorldNewsEditor", "voice call: confirmed, running the order he asked for");
                text = pending;
            } else {
                android.util.Log.i("WorldNewsEditor", "voice call: order cancelled, heard=" + text);
                speakAnswer("تمام، لغيت الطلب.");
                return;
            }
        } else if (callActive && namesAction(text)) {
            pendingVoiceOrder = text;
            android.util.Log.i("WorldNewsEditor", "voice call: asked to confirm chars=" + text.length());
            speakAnswer("أقول إنك عايز: " + text + ". أنفّذه؟");
            return;
        }
        if (chatFieldRef != null) {
            chatFieldRef.setText(text);
            // In a call the keyboard must stay down: the field took focus, the keyboard covered
            // the sheet, and the call is hands-free by definition.
            if (callActive) {
                chatFieldRef.clearFocus();
                android.view.inputmethod.InputMethodManager keyboard =
                        (android.view.inputmethod.InputMethodManager)
                                getSystemService(INPUT_METHOD_SERVICE);
                if (keyboard != null) keyboard.hideSoftInputFromWindow(chatFieldRef.getWindowToken(), 0);
            }
        }
        if (callActive) {
            // The call answers with the order's result, not with the «بجيب…» line it prints on the
            // way: the answer is the first new line that lands after this turn, and the call keeps
            // listening once it has said it. A slow order gets forty-five seconds.
            callAnswerBefore = lastAnswerText;
            callAnswerDeadline = System.currentTimeMillis() + 45000L;
            callTurnId++;
        }
        routeChat(text);
        if (callActive) {
            final int turn = callTurnId;
            later(() -> awaitCallAnswer(turn), 900);
        }
    }

    /** Waits for the order's own answer, then speaks it and listens again. */
    private void awaitCallAnswer(int turn) {
        // Two turns can leave two polls pending; only the newest one may speak, or the call says
        // the same answer twice in a row.
        if (!callActive || turn != callTurnId) return;
        // «بكتب البوست…» is the order saying it started, not the answer: every working line ends
        // with an ellipsis, and the result does not.
        String candidate = lastAnswerText == null ? "" : lastAnswerText;
        boolean arrived = !candidate.equals(callAnswerBefore) && !candidate.endsWith("…");
        boolean timedOut = System.currentTimeMillis() > callAnswerDeadline;
        if (!arrived && !timedOut) {
            final int current = turn;
            later(() -> awaitCallAnswer(current), 900);
            return;
        }
        android.util.Log.i("WorldNewsEditor", "voice call: answer ready arrived=" + arrived);
        continueVoiceCall();
    }

    /** Every recogniser error says what happened, in Arabic, and points at the field. */
    private String voiceErrorInArabic(int error) {
        switch (error) {
            case android.speech.SpeechRecognizer.ERROR_NO_MATCH:
            case android.speech.SpeechRecognizer.ERROR_SPEECH_TIMEOUT:
                return "مسمعتش كلام واضح. جرّب تاني أو اكتب طلبك.";
            case android.speech.SpeechRecognizer.ERROR_NETWORK:
            case android.speech.SpeechRecognizer.ERROR_NETWORK_TIMEOUT:
                return "مفيش نت للتعرف على الكلام. اكتب طلبك دلوقتي، والكلام هيرجع لما النت يرجع.";
            case android.speech.SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS:
                return "التطبيق مش مسموح له بالمايك. اسمح له من الإعدادات أو اكتب طلبك.";
            case android.speech.SpeechRecognizer.ERROR_RECOGNIZER_BUSY:
                return "المستمع مشغول. استنى ثانية واضغط «اتكلم» تاني.";
            case android.speech.SpeechRecognizer.ERROR_CLIENT:
                return "الاستماع اتقطع. اضغط «اتكلم» تاني أو اكتب طلبك.";
            default:
                return "التعرف على الكلام ماشتغلش على الجهاز ده. اكتب طلبك في الخانة.";
        }
    }

    /** Sets the blend mode, and says so in the status line the export screen already shows. */
    private void setBlendMode(String mode) {
        blendMode = mode;
        if (blendLayerClip < 0) {
            status("طور الدمج " + mode + ". اختار المقطع اللي هيبقى طبقة من فوق.");
            return;
        }
        status("الدمج بقى " + mode + " على المقطع " + (blendLayerClip + 1) + ".");
    }

    /** A card in the thread: full width, the chat's own surface, its own edges. */
    private void chatCard(android.view.View card) {
        if (chatThread == null || card == null) return;
        if (chatEmptyHint != null) chatEmptyHint.setVisibility(View.GONE);
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.VERTICAL);
        row.setPadding(0, dp(4), 0, dp(4));
        row.addView(card, new LinearLayout.LayoutParams(-1, -2));
        chatThread.addView(row, new LinearLayout.LayoutParams(-1, -2));
        if (sheetScroll != null) sheetScroll.post(() -> sheetScroll.fullScroll(View.FOCUS_DOWN));
    }

    private LinearLayout cardShell() {
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        GradientDrawable bg = round(INERT, 14);
        bg.setStroke(dp(1), 0x33FFFFFF);
        card.setBackground(bg);
        card.setPadding(dp(12), dp(10), dp(12), dp(10));
        return card;
    }

    private TextView cardTitle(String text) {
        TextView title = new TextView(this);
        title.setText(text);
        title.setTextColor(WHITE);
        title.setTextSize(15);
        title.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        title.setGravity(Gravity.RIGHT);
        return title;
    }

    private TextView chipButton(String label, int bg, int ink, android.view.View.OnClickListener action) {
        TextView chip = new TextView(this);
        chip.setText(label);
        chip.setTextColor(ink);
        chip.setTextSize(13);
        chip.setGravity(Gravity.CENTER);
        chip.setBackground(round(bg, 12));
        chip.setPadding(dp(16), dp(8), dp(16), dp(8));
        chip.setOnClickListener(action);
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-2, -2);
        params.setMargins(dp(6), 0, 0, 0);
        chip.setLayoutParams(params);
        return chip;
    }

    /**
     * The script as a card: one row per scene with its number, its headline and its line. A row is
     * tappable, and tapping it writes the edit order into the field - so a scene is changed by
     * touching it or by typing, never by remembering a syntax.
     */
    private void addScriptCard(java.util.List<VideoScene> scenes) {
        if (scenes == null || scenes.isEmpty() || chatThread == null) return;
        LinearLayout card = cardShell();
        card.addView(cardTitle("السكريبت · " + scenes.size() + " مشاهد"), new LinearLayout.LayoutParams(-1, -2));
        TextView hint = new TextView(this);
        hint.setText("اضغط على مشهد لتعديله، أو اكتب تعديلك تحت.");
        hint.setTextColor(MUTED);
        hint.setTextSize(12);
        hint.setGravity(Gravity.RIGHT);
        LinearLayout.LayoutParams hintParams = new LinearLayout.LayoutParams(-1, -2);
        hintParams.setMargins(0, dp(2), 0, dp(6));
        card.addView(hint, hintParams);
        for (int i = 0; i < scenes.size(); i++) {
            final int number = i + 1;
            final VideoScene scene = scenes.get(i);
            LinearLayout row = new LinearLayout(this);
            row.setOrientation(LinearLayout.HORIZONTAL);
            row.setGravity(Gravity.CENTER_VERTICAL);
            row.setPadding(dp(6), dp(7), dp(6), dp(7));
            row.setBackground(round(0x14FFFFFF, 10));
            TextView badge = new TextView(this);
            badge.setText(String.valueOf(number));
            badge.setTextColor(WHITE);
            badge.setTextSize(13);
            badge.setGravity(Gravity.CENTER);
            badge.setBackground(round(RED, 10));
            row.addView(badge, new LinearLayout.LayoutParams(dp(26), dp(26)));
            LinearLayout words = new LinearLayout(this);
            words.setOrientation(LinearLayout.VERTICAL);
            TextView headline = new TextView(this);
            headline.setText(scene.headline);
            headline.setTextColor(WHITE);
            headline.setTextSize(15);
            headline.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
            words.addView(headline, new LinearLayout.LayoutParams(-1, -2));
            if (!scene.caption.isEmpty()) {
                TextView caption = new TextView(this);
                caption.setText(scene.caption);
                caption.setTextColor(MUTED);
                caption.setTextSize(12);
                words.addView(caption, new LinearLayout.LayoutParams(-1, -2));
            }
            LinearLayout.LayoutParams wordsParams = new LinearLayout.LayoutParams(0, -2, 1f);
            wordsParams.setMargins(dp(8), 0, dp(8), 0);
            row.addView(words, wordsParams);
            row.setOnClickListener(v -> {
                if (chatFieldRef == null) return;
                chatFieldRef.setText("عدّل المشهد " + number + ": ");
                chatFieldRef.setSelection(chatFieldRef.getText().length());
                chatFieldRef.requestFocus();
            });
            LinearLayout.LayoutParams rowParams = new LinearLayout.LayoutParams(-1, -2);
            rowParams.setMargins(0, dp(3), 0, dp(3));
            card.addView(row, rowParams);
        }
        chatCard(card);
    }

    /** One live bar for the whole order: which agent is working, what step, and how far. */
    private void chatProgress(String agent, String step, int percent) {
        if (chatThread == null) return;
        if (chatProgressCard == null || chatProgressCard.getParent() == null) {
            LinearLayout card = cardShell();
            chatProgressLabel = new TextView(this);
            chatProgressLabel.setTextColor(WHITE);
            chatProgressLabel.setTextSize(14);
            chatProgressLabel.setGravity(Gravity.RIGHT);
            card.addView(chatProgressLabel, new LinearLayout.LayoutParams(-1, -2));
            chatProgressBar = new android.widget.ProgressBar(this, null,
                    android.R.attr.progressBarStyleHorizontal);
            chatProgressBar.setMax(100);
            LinearLayout.LayoutParams barParams = new LinearLayout.LayoutParams(-1, dp(6));
            barParams.setMargins(0, dp(9), 0, dp(2));
            card.addView(chatProgressBar, barParams);
            chatProgressCard = card;
            chatCard(card);
        }
        if (chatProgressLabel == null || chatProgressBar == null) return;
        chatProgressLabel.setText(agent + " · " + step + (percent >= 0 ? " · " + percent + "%" : ""));
        if (percent < 0) {
            chatProgressBar.setIndeterminate(true);
        } else {
            chatProgressBar.setIndeterminate(false);
            chatProgressBar.setProgress(Math.max(0, Math.min(100, percent)));
        }
        try {
            chatProgressBar.setProgressTintList(android.content.res.ColorStateList.valueOf(RED));
        } catch (Throwable ignored) { }
    }

    /** The finished file as a card: a frame of it, its length and size, and what he can do next. */
    private void addVideoCard(File file) {
        if (file == null || chatThread == null) return;
        LinearLayout card = cardShell();
        card.addView(cardTitle("الفيديو جاهز"), new LinearLayout.LayoutParams(-1, -2));
        android.widget.ImageView thumb = new android.widget.ImageView(this);
        thumb.setScaleType(android.widget.ImageView.ScaleType.CENTER_CROP);
        thumb.setBackgroundColor(DARK);
        String meta = "";
        try {
            android.media.MediaMetadataRetriever reader = new android.media.MediaMetadataRetriever();
            reader.setDataSource(file.getAbsolutePath());
            android.graphics.Bitmap frame = reader.getFrameAtTime(1_000_000L,
                    android.media.MediaMetadataRetriever.OPTION_CLOSEST_SYNC);
            if (frame != null) thumb.setImageBitmap(frame);
            String ms = reader.extractMetadata(android.media.MediaMetadataRetriever.METADATA_KEY_DURATION);
            String w = reader.extractMetadata(android.media.MediaMetadataRetriever.METADATA_KEY_VIDEO_WIDTH);
            String h = reader.extractMetadata(android.media.MediaMetadataRetriever.METADATA_KEY_VIDEO_HEIGHT);
            reader.release();
            long durationMs = ms == null ? 0L : Long.parseLong(ms);
            meta = String.format(Locale.US, "%d.%d ثانية · %sx%s · %.1f ميجا",
                    durationMs / 1000, (durationMs % 1000) / 100,
                    w == null ? "-" : w, h == null ? "-" : h,
                    file.length() / (1024f * 1024f));
        } catch (Throwable error) {
            meta = String.format(Locale.US, "%.1f ميجا", file.length() / (1024f * 1024f));
        }
        LinearLayout.LayoutParams thumbParams = new LinearLayout.LayoutParams(-1, dp(150));
        thumbParams.setMargins(0, dp(8), 0, dp(8));
        card.addView(thumb, thumbParams);
        TextView metaLine = new TextView(this);
        metaLine.setText(meta);
        metaLine.setTextColor(MUTED);
        metaLine.setTextSize(12);
        metaLine.setGravity(Gravity.RIGHT);
        card.addView(metaLine, new LinearLayout.LayoutParams(-1, -2));
        LinearLayout actions = new LinearLayout(this);
        actions.setOrientation(LinearLayout.HORIZONTAL);
        actions.setGravity(Gravity.RIGHT);
        actions.addView(chipButton("تشغيل", RED, WHITE, v -> openLastExport()));
        actions.addView(chipButton("تنزيل", INERT, WHITE, v -> shareLastExport()));
        actions.addView(chipButton("نشر", INERT, WHITE,
                v -> chatAppend("النشر من التطبيق لسه مش متاح. الملف جاهز تنشره بنفسك.")));
        LinearLayout.LayoutParams actionsParams = new LinearLayout.LayoutParams(-1, -2);
        actionsParams.setMargins(0, dp(9), 0, 0);
        card.addView(actions, actionsParams);
        chatCard(card);
    }

    /** Opens the last export in whatever player the phone has. */
    private void openLastExport() {
        if (lastExportUri == null) {
            chatAppend("مفيش فيديو جاهز دلوقتي.");
            return;
        }
        try {
            Intent view = new Intent(Intent.ACTION_VIEW);
            view.setDataAndType(lastExportUri, "video/mp4");
            view.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            startActivity(view);
        } catch (Throwable error) {
            chatAppend("مقدرتش أفتح الفيديو على الجهاز (" + error.getClass().getSimpleName() + ").");
        }
    }

    // The answer is painted while the model writes it: one bubble that grows, at most one paint
    // every 40 ms, because a paint per character is what makes a chat freeze.
    private TextView streamingBubble;
    private final StringBuilder streamingText = new StringBuilder();
    private boolean streamPaintPending;
    private long streamStartedAt;
    private long streamFirstChunkAt;
    private int streamPaints;
    /** Shown the instant he sends: the wait is the model's, and it should look like writing. */
    private static final String PLACEHOLDER = "\u2026";
    private boolean streamingToLog;
    private String streamLogPrefix = "";
    private final android.os.Handler streamHandler =
            new android.os.Handler(android.os.Looper.getMainLooper());

    /** The empty bubble the answer will be written into. Called on the UI thread. */
    private void chatStreamStart() {
        streamLogPrefix = chatLog == null || chatLog.getText() == null ? "" : chatLog.getText().toString();
        if (chatThread == null) {
            // No bubble thread here: the answer streams into the text log instead, so it still
            // appears while it is written rather than after the whole turn.
            streamingToLog = true;
            streamingBubble = null;
            synchronized (streamingText) {
                streamingText.setLength(0);
            }
            streamPaints = 0;
            streamPaintPending = false;
            streamFirstChunkAt = 0;
            streamStartedAt = android.os.SystemClock.uptimeMillis();
            if (chatLog != null) {
                chatLog.setText(streamLogPrefix.isEmpty() ? PLACEHOLDER : streamLogPrefix + "\n\n" + PLACEHOLDER);
            }
            android.util.Log.i("WorldNewsEditor", "chat stream: no bubble thread, streaming into the log");
            return;
        }
        if (chatEmptyHint != null) chatEmptyHint.setVisibility(View.GONE);
        if (chatHintColumn != null) chatHintColumn.setVisibility(View.GONE);
        TextView bubble = new TextView(this);
        bubble.setTextColor(WHITE);
        bubble.setTextSize(15);
        bubble.setLineSpacing(dp(4), 1f);
        bubble.setTextIsSelectable(true);
        bubble.setTextDirection(View.TEXT_DIRECTION_RTL);
        bubble.setBackground(round(INERT, 16));
        bubble.setPadding(dp(12), dp(9), dp(12), dp(9));
        bubble.setMaxWidth((int) (getResources().getDisplayMetrics().widthPixels * 0.80f));
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.RIGHT);
        row.setPadding(0, dp(3), 0, dp(3));
        row.addView(bubble, new LinearLayout.LayoutParams(0, -2, 1f));
        chatThread.addView(row, new LinearLayout.LayoutParams(-1, -2));
        bubble.setText(PLACEHOLDER);
        streamingBubble = bubble;
        synchronized (streamingText) {
            streamingText.setLength(0);
        }
        streamPaints = 0;
        streamPaintPending = false;
        streamFirstChunkAt = 0;
        streamStartedAt = android.os.SystemClock.uptimeMillis();
    }

    /** One piece of the answer, from the model's thread. Painted on the UI thread, throttled. */
    private void chatStreamAccept(String piece) {
        if (piece == null || piece.isEmpty()) return;
        synchronized (streamingText) {
            streamingText.append(piece);
        }
        if (streamFirstChunkAt == 0) streamFirstChunkAt = android.os.SystemClock.uptimeMillis();
        if (streamPaintPending) return;
        streamPaintPending = true;
        streamHandler.postDelayed(this::chatStreamPaint, 40L);
    }

    private void chatStreamPaint() {
        streamPaintPending = false;
        if (streamingToLog) {
            String streamed;
            synchronized (streamingText) {
                streamed = streamingText.toString();
            }
            if (chatLog != null && !streamed.isEmpty()) {
                chatLog.setText(streamLogPrefix.isEmpty() ? streamed : streamLogPrefix + "\n\n" + streamed);
                streamPaints++;
                if (sheetScroll != null) sheetScroll.post(() -> sheetScroll.fullScroll(View.FOCUS_DOWN));
            }
            return;
        }
        if (streamingBubble == null) return;
        String text;
        synchronized (streamingText) {
            text = streamingText.toString();
        }
        streamingBubble.setText(text);
        streamPaints++;
        if (sheetScroll != null) sheetScroll.post(() -> sheetScroll.fullScroll(View.FOCUS_DOWN));
    }

    /** Ends the streamed bubble and returns what it showed, so the caller never adds it twice. */
    private String chatStreamFinish() {
        if (streamingToLog) {
            streamingToLog = false;
            chatStreamPaint();
            String logged;
            synchronized (streamingText) {
                logged = streamingText.toString().trim();
            }
            long logTook = android.os.SystemClock.uptimeMillis() - streamStartedAt;
            long logFirst = streamFirstChunkAt == 0 ? -1 : streamFirstChunkAt - streamStartedAt;
            android.util.Log.i("WorldNewsEditor", "chat stream: first=" + logFirst + "ms total=" + logTook
                    + "ms paints=" + streamPaints + " chars=" + logged.length() + " (log)");
            return logged;
        }
        if (streamingBubble == null) return "";
        chatStreamPaint();
        String text;
        synchronized (streamingText) {
            text = streamingText.toString().trim();
        }
        long took = android.os.SystemClock.uptimeMillis() - streamStartedAt;
        long first = streamFirstChunkAt == 0 ? -1 : streamFirstChunkAt - streamStartedAt;
        android.util.Log.i("WorldNewsEditor", "chat stream: first=" + first + "ms total=" + took
                + "ms paints=" + streamPaints + " chars=" + text.length());
        TextView bubble = streamingBubble;
        streamingBubble = null;
        if (text.isEmpty()) {
            // Nothing was said: a tool call only, or an empty answer. The bubble goes away.
            android.view.View row = bubble == null ? null : (android.view.View) bubble.getParent();
            android.view.ViewGroup thread = row == null ? null : (android.view.ViewGroup) row.getParent();
            if (row != null && thread != null) thread.removeView(row);
            return "";
        }
        lastAnswerText = text;
        return text;
    }

    /** The finished line replaced what was streamed, when the cleanup changed the words. */
    private void chatStreamReplace(String line) {
        if (streamingBubble == null || line == null) return;
        streamingBubble.setText(line);
    }

    private void ensureChatMemory() {
        loadChatMemory();
    }

    private void chatAppend(String line) {
        if (line != null && !line.trim().isEmpty()) lastAnswerText = line.trim();
        rememberChat(line == null ? "" : "أنت: " + line);
        if (chatThread != null) {
            addBubble(line, false);
            return;
        }
        if (chatLog == null) return;
        String previous = chatLog.getText() == null ? "" : chatLog.getText().toString();
        chatLog.setText(previous.isEmpty() ? line : previous + "\n\n" + line);
        // The keyboard covers the lower half of the sheet, so the end of an answer must be scrolled
        // clear of it: the last line he reads should never be the one hidden behind the keys.
        if (sheetScroll != null) {
            sheetScroll.post(() -> sheetScroll.fullScroll(android.view.View.FOCUS_DOWN));
        }
    }

    /** His own line: same bubble, his side, filled. */
    private void chatAppendMine(String line) {
        rememberChat(line == null ? "" : "أنا: " + line);
        if (chatThread != null) {
            addBubble(line, true);
            return;
        }
        chatAppend(line);
    }

    /**
     * One message, one bubble. His on the left in the accent colour, answers on the right in a
     * quiet panel - the Arabic chat convention, since the reading edge is the right. A long answer
     * keeps its own line breaks, so a five-line script reads as five lines and not as a wall.
     */
    private void addBubble(String line, boolean mine) {
        if (line == null || line.trim().isEmpty()) return;
        if (chatEmptyHint != null) chatEmptyHint.setVisibility(View.GONE);
        if (chatHintColumn != null) chatHintColumn.setVisibility(View.GONE);
        TextView bubble = new TextView(this);
        bubble.setText(line.trim());
        bubble.setTextColor(mine ? DARK : WHITE);
        bubble.setTextSize(15);
        bubble.setLineSpacing(dp(4), 1f);
        bubble.setTextIsSelectable(true);
        bubble.setTextDirection(View.TEXT_DIRECTION_RTL);
        bubble.setBackground(round(mine ? GOLD : INERT, 16));
        bubble.setPadding(dp(12), dp(9), dp(12), dp(9));
        int maxWidth = (int) (getResources().getDisplayMetrics().widthPixels * 0.80f);
        bubble.setMaxWidth(maxWidth);
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(mine ? Gravity.LEFT : Gravity.RIGHT);
        row.setPadding(0, dp(3), 0, dp(3));
        // Weighted at zero width, so the bubble takes the column's width and wraps instead of
        // measuring itself wider than the sheet and running off the left edge.
        row.addView(bubble, new LinearLayout.LayoutParams(0, -2, 1f));
        chatThread.addView(row, new LinearLayout.LayoutParams(-1, -2));
        if (sheetScroll != null) sheetScroll.post(() -> sheetScroll.fullScroll(View.FOCUS_DOWN));
    }

    /**
     * The chat is a router, not an assistant: the verb decides the action, and anything it cannot
     * place gets one short question back instead of a guess.
     */
    /**
     * A template named in the order selects it from the catalog. The names are the catalog's own,
     * so a new template in catalog-style.json is picked up here by its name without a code change
     * for the five that exist now.
     */
    /** True when the order itself named a card template, so the video is drawn with it. */
    private boolean templateNamedInOrder = false;
    /** True when the order asked for «عاجل»: the badge and the breaking card, not the collage. */
    private boolean breakingFromOrder = false;

    private void applyTemplateFromOrder(String text) {
        templateNamedInOrder = false;
        breakingFromOrder = asksForBreaking(text);
        if (text == null) return;
        CardCatalog catalog = CardCatalog.get(getApplicationContext());
        if (catalog == null || catalog.templates.isEmpty()) return;
        // Only the words after «قالب» name a template. A bare name match picked «فيديو» out of
        // «فيديو عاجل» every time, so all five orders exported the video template.
        for (CardTemplate template : catalog.templates) {
            String name = template.name == null ? "" : template.name.trim();
            if (name.isEmpty()) continue;
            if (text.contains("قالب " + name) || text.contains("قالب" + name)) {
                CardCatalog.select(template.id);
                templateNamedInOrder = true;
                android.util.Log.i("WorldNewsEditor", "template from the order: " + template.id
                        + " name=\"" + name + "\"");
                return;
            }
        }
        // No «قالب» in the sentence: a name that is not the generic word for a video still counts.
        for (CardTemplate template : catalog.templates) {
            String name = template.name == null ? "" : template.name.trim();
            if (name.isEmpty() || "فيديو".equals(name)) continue;
            if (text.contains(name)) {
                CardCatalog.select(template.id);
                templateNamedInOrder = true;
                android.util.Log.i("WorldNewsEditor", "template from the order: " + template.id
                        + " name=\"" + name + "\"");
                return;
            }
        }
    }

    /** The badge only when the order itself is a breaking-news order. */
    private static boolean asksForBreaking(String text) {
        if (text == null) return false;
        return text.contains("عاجل") || text.toLowerCase(Locale.ROOT).contains("breaking");
    }

    /** One order from the chat: what to make, and the parameters that came with it. */
    private static final class ChatOrder {
        static final String IMAGE = "image";
        static final String SCRIPT = "script";
        static final String POST = "post";
        static final String UNDO = "undo";
        static final String PUBLISH = "publish";
        static final String AVATAR = "avatar";
        static final String VIDEO = "video";
        static final String UNKNOWN = "unknown";

        final String kind;
        final String text;
        final int width, height, seconds;
        /** Files this order needs, with their role: the face to animate and the voice to say it. */
        final Uri face;
        final Uri audio;

        ChatOrder(String kind, String text, int width, int height, int seconds, Uri face, Uri audio) {
            this.kind = kind;
            this.text = text;
            this.width = width;
            this.height = height;
            this.seconds = seconds;
            this.face = face;
            this.audio = audio;
        }
    }

    private static int[] ratioIn(String text) {
        String[] known = {"16:9", "9:16", "1:1", "4:5", "21:9"};
        for (String ratio : known) {
            if (text.contains(ratio)) {
                String[] parts = ratio.split(":");
                return new int[]{Integer.parseInt(parts[0]), Integer.parseInt(parts[1])};
            }
        }
        return new int[]{0, 0};
    }

    private static int secondsIn(String text) {
        java.util.regex.Matcher matcher = java.util.regex.Pattern
                .compile("(\\d{1,2})\\s*(ثانية|ثواني|s\\b|sec)").matcher(text);
        if (matcher.find()) {
            try {
                return Math.max(1, Math.min(60, Integer.parseInt(matcher.group(1))));
            } catch (NumberFormatException ignored) { }
        }
        return 0;
    }

    private void runOrder(ChatOrder order) {
        // The chat is the one door: a template named in his sentence picks that template from the
        // catalog, so every template he has is reachable from the same order path.
        applyTemplateFromOrder(order.text);
        switch (order.kind) {
            case ChatOrder.IMAGE:
                breakingNews = asksForBreaking(order.text);
                chatAppend("بجيب الصورة…");
                generateImage(order.text);
                return;
            case ChatOrder.VIDEO:
                startVideoOrder(order);
                return;
            case ChatOrder.SCRIPT:
                startScriptOrder(order.text);
                return;
            case ChatOrder.POST:
                // Never refused for want of a source: the post is written, and the missing source is
                // put at the top of it where he can see it and decide. The app does not invent one.
                startPostOrder(order.text, hasSource(order.text));
                return;
            case ChatOrder.UNDO:
                undoEdits();
                return;
            case ChatOrder.AVATAR:
                if (order.face == null) {
                    chatAppend("الأفاتار محتاج صورة وش الأول. اعمل صورة هنا في الشات وأنا آخدها كوش.");
                    return;
                }
                if (order.audio == null) {
                    chatAppend("وصلت صورة الوش. ناقص الصوت اللي هيتقال.");
                    return;
                }
                if (!AVATAR_ROUTE_LIVE) {
                    chatAppend("خدمة الأفاتار لسه مش متاحة من التطبيق، فمش هينفع أطلع الفيديو ده دلوقتي. "
                            + "الطلب محفوظ في الشات زي ما هو.");
                    return;
                }
                startAvatarOrder(order);
                return;
            case ChatOrder.PUBLISH:
                chatAppend("النشر من التطبيق لسه مش متاح. أقدر أعملك البوست جاهز وتنشره بنفسك.");
                return;
            default:
                if (runEditCommand(order.text)) return;
                askModel(order.text);
        }
    }

    /**
     * One local read of the order, then the tool runs on the original sentence.
     *
     * Nothing here asks the model which tool to use. A picture order becomes a picture, a post
     * order becomes a written post, a video order becomes a rendered file, and a sentence that
     * asks for nothing to be made is answered in words by the desk.
     */
    /** True for a sentence that opens with a picture verb: «ارسم»، «اعمل صورة»، «صمم صورة». */
    private static boolean plainlyAsksForPicture(String text) {
        String t = text == null ? "" : text.trim();
        if (t.isEmpty()) return false;
        String flat = t.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replaceAll("\\s+", " ");
        String[] openers = {"ارسم", "اعمل صورة", "اعمل لي صورة", "اعمللى صورة", "صمم صورة",
                "صمم لي صورة", "عايز صورة", "عاوز صورة", "عايز صور", "عاوز صور", "صور لي",
                "draw", "make an image", "make a picture"};
        for (String opener : openers) {
            if (flat.startsWith(opener)) return true;
        }
        return false;
    }

    private void dispatchOrder(final String text) {
        // The desk decides what the sentence wants. The keyword read below is only a hint in the
        // prompt and a last resort, so a plain sentence no longer dies on a menu question.
        final String hint = OrderClassifier.kind(text);
        android.util.Log.i("WorldNewsEditor", "order hint: " + hint + " text=" + text);
        // A sentence that starts with a picture verb is an order, not a subject to discuss: it is
        // drawn now and appears in the chat, which is what he asked for.
        if (plainlyAsksForPicture(text)) {
            android.util.Log.i("WorldNewsEditor", "order: a plain picture order, drawing now");
            runOrder(new ChatOrder(ChatOrder.IMAGE, text, 0, 0, 0, null, null));
            return;
        }
        autoLoadSkillFor(text);
        chatState.addUser(text);
        runAgent(text, hint);
    }

    /** «تنزيل»، «نزّل الصورة»، «حمّل الصورة» - the word for taking the last picture he was shown. */
    private static boolean downloadsLastImage(String text) {
        String t = text == null ? "" : text.trim();
        if (t.isEmpty()) return false;
        String flat = t.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
                .replace("ى", "ي").replace("ـ", "").replaceAll("\\s+", " ");
        if (flat.equals("تنزيل") || flat.equals("نزل") || flat.equals("تحميل")
                || flat.equals("نزلها") || flat.equals("download")) return true;
        return flat.contains("نزل الصورة") || flat.contains("نزل لي الصورة")
                || flat.contains("نزل اخر صورة") || flat.contains("نزل آخر صورة")
                || flat.contains("نزل صوره") || flat.contains("تنزيل الصورة")
                || flat.contains("حمل الصورة") || flat.contains("حمل لي الصورة")
                || flat.contains("نزل اخر صوره");
    }

    /** Saves the last picture the chat showed; with none before it, one sentence says so. */
    private void saveLastChatImage() {
        if (lastChatImageUri == null) {
            chatAppend("مفيش صورة قبل كده. اطلب صورة الأول وأنا أنزّلها لك على الموبايل.");
            status("مفيش صورة قبل كده.");
            return;
        }
        File picture = new File(lastChatImageUri.getPath());
        if (!picture.isFile()) {
            chatAppend("الصورة اللي فاتت مش موجودة على الجهاز. اطلب صورة جديدة وأنا أنزّلها.");
            return;
        }
        android.util.Log.i("WorldNewsEditor", "chat download: last picture " + picture.getName()
                + " " + picture.length() + " bytes");
        saveOutput(picture, "image/jpeg", null,
                "صورة-" + System.currentTimeMillis() + ".jpg");
    }

    private void routeChat(String raw) {
        String text = raw == null ? "" : raw.trim();
        if (text.isEmpty()) {
            status("اكتب طلبك الأول.");
            return;
        }
        android.util.Log.i("WorldNewsEditor", "chat order: " + text);
        ensureChatMemory();
        chatAppendMine(text);
        // «تنزيل» is not a new order: it is the word for taking the picture he just saw.
        if (downloadsLastImage(text)) { saveLastChatImage(); return; }
        // While a video script is on the table, the next line is either an approval or an edit of
        // that script - not a new order. A line that names a video starts over.
        if (pendingVideoScenes != null && !text.toLowerCase(Locale.ROOT).contains("فيديو")) {
            handlePlanReply(text);
            return;
        }
        // The app decides what the sentence is asking for; the model only writes the words that go
        // inside it. A model asked to choose the tool is a model that answers «تمام، إحنا جاهزين»
        // to a video order.
        dispatchOrder(text);
    }

    /**
     * The chat picks a template: «قالب أحمر وعاجل» sets the palette and the breaking flag, which are
     * the two values the exported card reads, and answers with the one it picked. It only claims an
     * order that names a template AND a colour or «عاجل», so a sentence that merely contains the
     * word قالب still goes to the model like any other.
     */
    private boolean setTemplate(String color, boolean breaking) {
        String lower = color == null ? "" : color.toLowerCase(Locale.ROOT);
        int palette = -1;
        // Same order the painter draws: 0 red, 1 navy, 2 black, 3 green. The old mapping sent
        // «أسود» to 1, which is navy, and «أزرق» to 3, which is green.
        if (lower.contains("أحمر") || lower.contains("احمر")) palette = 0;
        else if (lower.contains("كحلي") || lower.contains("أزرق") || lower.contains("ازرق")) palette = 1;
        else if (lower.contains("أسود") || lower.contains("اسود")) palette = 2;
        else if (lower.contains("أخضر") || lower.contains("اخضر")) palette = 3;
        if (palette < 0 && !breaking) {
            chatAppend("القالب محتاج لون: أحمر، كحلي، أسود، أو أخضر.");
            return false;
        }
        if (palette >= 0) paletteIndex = palette;
        if (breaking) breakingNews = true;
        final String[] names = {"أحمر + أبيض + كحلي", "كحلي + أحمر", "أسود + أبيض", "أخضر + أبيض"};
        final String chosen = (palette >= 0 ? names[palette] : names[paletteIndex])
                + (breakingNews ? " · عاجل" : "");
        // A template is the card: asking for one turns the card on, otherwise the export is the
        // bare picture and the palette he named appears nowhere in the file.
        cardVisible = true;
        // The chat screen and the editor are two activities, so a template picked on the chat screen
        // would die with that screen. Hand it to the editor that opens next, once.
        if (chatOnly) {
            getSharedPreferences("world_news", MODE_PRIVATE).edit()
                    .putBoolean(TEMPLATE_PENDING_PREF, true)
                    .putInt(TEMPLATE_PALETTE_PREF, paletteIndex)
                    .putBoolean(TEMPLATE_BREAKING_PREF, breakingNews)
                    .apply();
        }
        android.util.Log.i("WorldNewsEditor", "template from chat: " + chosen
                + " palette=" + paletteIndex + " breaking=" + breakingNews + " card=" + cardVisible);
        chatAppend("القالب اتظبط على «" + chosen + "»، والكارت في التصدير هو اللي شايفه في «قوالب».");
        if (cardOverlay != null) cardOverlay.invalidate();
        status("القالب بقى «" + chosen + "».");
        return true;
    }


    /**
     * The chat as a command surface: these verbs change the clip model, which is what the export
     * reads, so the answer is a list of what changed rather than advice.
     */
    /**
     * Everything the verb router does not recognise goes to the model, so the chat answers him
     * instead of asking him to pick from a menu. The model names a tool on its first line and the
     * same line is read here, so an answer and an action are one round trip.
     */
    private void askModel(final String order) {
        chatAppend("بفكر…");
        new Thread(() -> {
            String raw = null;
            try {
                raw = ChatRouter.answer(getApplicationContext(), order);
            } catch (Throwable error) {
                String reason = error.getMessage();
                if (reason == null || reason.trim().isEmpty()) reason = error.getClass().getSimpleName();
                final String why = reason;
                runOnUiThread(() -> chatAppend("مش قادر أوصل للموديل دلوقتي (" + why + "). "
                        + "اللي أقدر أعمله من غير موديل: صورة، سكريبت، بوست، أو تعديل على الفيديو."));
            }
            if (raw == null) return;
            String body = raw.trim();
            String tool = "";
            int newline = body.indexOf('\n');
            String first = newline < 0 ? body : body.substring(0, newline);
            if (first.toUpperCase(Locale.ROOT).startsWith("TOOL:")) {
                tool = first.substring(5).trim().toUpperCase(Locale.ROOT);
                body = newline < 0 ? "" : body.substring(newline + 1).trim();
            }
            final String answer = body.isEmpty() ? raw.trim() : body;
            final String action = tool;
            runOnUiThread(() -> {
                chatAppend(answer);
                if ("IMAGE".equals(action)) {
                    generateImage(order);
                } else if ("SCRIPT".equals(action)) {
                    runChatAction(1, order);
                } else if ("EDIT".equals(action)) {
                    runEditCommand(order);
                } else if ("POST".equals(action)) {
                    runChatAction(hasSource(order) ? 2 : 3, order);
                }
            });
        }).start();
    }

    /**
     * The debug harness hands one line to the chat exactly as if he had typed it, so a whole
     * conversation can be driven on the emulator - adb cannot type Arabic.
     */
    /** The debug harness opens the chat screen, so the conversation is what the camera sees. */
    public void harnessOpenChat() {
        runOnUiThread(() -> {
            try {
                openSheet("الشات");
            } catch (Throwable error) {
                android.util.Log.i("WorldNewsEditor", "harness chat screen: " + error);
            }
        });
    }

    public void harnessChat(String line) {
        if (line == null || line.trim().isEmpty()) return;
        android.util.Log.i("WorldNewsEditor", "harness chat: " + line.trim());
        runOnUiThread(() -> routeChat(line));
    }

    /** The chat as the desk reads it: the last lines, with who said them. */
    private static final String CHAT_MEMORY_PREF = "chat_memory";
    private static final int CHAT_MEMORY_LINES = 20;
    private boolean chatMemoryLoaded;

    /**
     * The conversation is kept on the phone, not in the model's head: closing the app used to end
     * the desk's memory of what was agreed. It is written on every turn and read back on open, so
     * the next message still knows what the last one was about.
     */
    private void rememberChat(String line) {
        if (line == null || line.trim().isEmpty()) return;
        chatHistory.add(line.trim());
        while (chatHistory.size() > CHAT_MEMORY_LINES) chatHistory.remove(0);
        saveChatMemory();
    }

    private void saveChatMemory() {
        try {
            StringBuilder joined = new StringBuilder();
            for (String item : chatHistory) {
                if (item == null || item.trim().isEmpty()) continue;
                if (joined.length() > 0) joined.append('\u0001');
                joined.append(item.replace('\u0001', ' ').replace('\n', ' ').trim());
            }
            getSharedPreferences("world_news", MODE_PRIVATE).edit()
                    .putString(CHAT_MEMORY_PREF, joined.toString()).apply();
        } catch (Throwable error) {
            android.util.Log.i("WorldNewsEditor", "chat memory save failed: " + error);
        }
    }

    /** Called once, when the chat is first built: the last conversation is on the phone. */
    private void loadChatMemory() {
        if (chatMemoryLoaded) return;
        chatMemoryLoaded = true;
        try {
            String stored = getSharedPreferences("world_news", MODE_PRIVATE)
                    .getString(CHAT_MEMORY_PREF, "");
            if (stored == null || stored.isEmpty()) {
                android.util.Log.i("WorldNewsEditor", "chat memory: nothing stored");
                return;
            }
            for (String item : stored.split("\u0001")) {
                if (item == null || item.trim().isEmpty()) continue;
                chatHistory.add(item.trim());
            }
            while (chatHistory.size() > CHAT_MEMORY_LINES) chatHistory.remove(0);
            android.util.Log.i("WorldNewsEditor", "chat memory: loaded " + chatHistory.size()
                    + " lines from the phone");
        } catch (Throwable error) {
            android.util.Log.i("WorldNewsEditor", "chat memory load failed: " + error);
        }
    }

    private java.util.List<String> chatHistorySnapshot() {
        return new java.util.ArrayList<>(chatHistory);
    }

    /**
     * The chat as an orchestrator: his sentence goes to the desk as it is, the desk answers and
     * names the agents to run, and they run in that order with one status line each. There is no
     * verb list and no whitelist any more - any subject, any phrasing - and a sentence that names
     * no action is answered in words with nothing running behind it.
     */
    private void runAgent(final String order, final String hint) {
        lastOrderText = order;
        chatProgressCard = null;
        final String state = chatState.block();
        chatStreamStart();
        new Thread(() -> {
            ChatAgent.Turn turn = null;
            String failure = null;
            // One retry, as the desk is meant to: a single failed turn is not a failed order.
            for (int attempt = 1; attempt <= 2; attempt++) {
                try {
                    turn = ChatAgent.replyStream(getApplicationContext(), order, chatHistorySnapshot(),
                            state, this::chatStreamAccept);
                    failure = null;
                    break;
                } catch (Throwable error) {
                    failure = error.getMessage() == null || error.getMessage().trim().isEmpty()
                            ? error.getClass().getSimpleName() : error.getMessage();
                    android.util.Log.i("WorldNewsEditor", "agent turn attempt " + attempt + " failed: " + failure);
                }
            }
            // Whatever the model asked to run, runs. The gate that dropped its calls unless the
            // sentence carried a verb from a fixed list turned «عايز فيديو عن كذا» into words with
            // nothing behind them, and a chat that promises work is worse than one that asks.
            final boolean explicitOrder = !OrderClassifier.CHAT.equals(hint) || namesAction(order);
            ChatAgent.Turn cleaned = turn;
            if (cleaned != null && !cleaned.getCalls().isEmpty()) {
                android.util.Log.i("WorldNewsEditor", "agent turn: " + cleaned.getCalls().size()
                        + " calls kept (hint=" + hint + ")");
            }
            if (cleaned != null && (cleaned.getText() == null || cleaned.getText().trim().isEmpty())) {
                // The desk owes him a line. It answered with calls only, or with nothing at all.
                try {
                    String spoken = ChatAgent.replyText(getApplicationContext(), order, state);
                    cleaned = new ChatAgent.Turn(spoken, cleaned.getCalls());
                } catch (Throwable error) {
                    android.util.Log.i("WorldNewsEditor", "agent text reply failed: "
                            + (error.getMessage() == null ? error.getClass().getSimpleName() : error.getMessage()));
                }
            }
            final ChatAgent.Turn result = cleaned;
            final String why = failure;
            runOnUiThread(() -> {
                if (why != null) {
                    android.util.Log.i("WorldNewsEditor", "agent turn failed: " + why);
                    chatStreamFinish();
                    // One line, in his voice. No error text, no apology paragraph.
                    chatAppend("مش قادر أوصل للموديل دلوقتي. جرّب تاني بعد شوية.");
                    return;
                }
                String line = result.getText() == null ? "" : result.getText().trim();
                java.util.List<ChatAgent.Call> work = new java.util.ArrayList<>();
                for (ChatAgent.Call c : result.getCalls()) {
                    if (c.getName() != null && !"load_skill".equals(c.getName())) work.add(c);
                }
                boolean chainRan = false;
                if (work.isEmpty() && explicitOrder) {
                    // The desk read a card and stopped: a named order still produces, so the chain
                    // runs here instead of the chat promising work that never starts. The sentence alone
                    // is not the subject: the last few lines of the chat are, or the writer invents one.
                    StringBuilder recentTalk = new StringBuilder();
                    java.util.List<String> talk = chatHistorySnapshot();
                    for (int i = Math.max(0, talk.size() - 4); i < talk.size(); i++) {
                        String piece = talk.get(i) == null ? "" : talk.get(i).trim();
                        if (piece.isEmpty() || piece.contains(order)) continue;
                        recentTalk.append(piece).append(" | ");
                    }
                    String subject = order;
                    if (recentTalk.length() > 0) {
                        subject = order + "\n\u0627\u0644\u0645\u0648\u0636\u0648\u0639 \u0627\u0644\u0644\u064a \u0628\u0646\u062a\u0643\u0644\u0645 \u0639\u0646\u0647: " + recentTalk;
                    } else if (chatState.topic != null && !chatState.topic.isEmpty()) {
                        subject = order + "\n\u0627\u0644\u0645\u0648\u0636\u0648\u0639: " + chatState.topic;
                    }
                    if (chatState.topic != null && !chatState.topic.isEmpty()
                            && (order.split("\\s+").length < 4 || order.contains("اعملها")
                            || order.contains("اعمله") || order.contains("كمّلها"))) {
                        subject = chatState.topic;
                    }
                    work.add(new ChatAgent.Call("writer",
                            java.util.Collections.singletonMap("task", subject)));
                    chainRan = true;
                    android.util.Log.i("WorldNewsEditor",
                            "agent turn: order with no work call - the chain runs here");
                }
                line = readableReply(line, work.isEmpty());
                if (chainRan) line = "ماشي، بشتغل عليه دلوقتي.";
                String streamed = chatStreamFinish();
                if (!line.isEmpty()) {
                    if (streamed.isEmpty()) {
                        chatAppend(line);
                    } else if (!streamed.equals(line)) {
                        chatStreamReplace(line);
                        rememberChat("أنت: " + line);
                    }
                    chatState.addDesk(line);
                }
                java.util.List<ChatAgent.Call> calls = work;
                android.util.Log.i("WorldNewsEditor", "agent turn: calls=" + calls.size()
                        + " text=" + (line.isEmpty() ? "-" : line));
                if (calls.isEmpty()) {
                    // The desk answered in words. When the sentence asked for work, the work still
                    // happens: the writer takes the order and the chain runs, and the chat says so.
                    // A chat that talks about the video instead of making it is the failure he
                    // keeps reporting.
                    // The desk answered in words, so nothing runs. Conversation is the default:
                    // a message produces text unless he asks for something, and the app never
                    // infers an order from a sentence that is just him talking. A verb in the
                    // sentence is not an order; the desk decides, and the desk already answered.
                    android.util.Log.i("WorldNewsEditor",
                            "agent turn: words only, nothing runs (hint=" + hint + ")");
                    if (explicitOrder) {
                        // He asked for work and nothing ran: say it rather than leave him waiting.
                        chatAppend("مقدرتش أبدأ التنفيذ: الرد جه كلام من غير أداة. جرّب تقولها بصيغة "
                                + "أوضح زي «اعمل فيديو عن …».");
                    }
                    return;
                }
                videoTurn = false;
                if (chainRan && namesVideo(order)) videoTurn = true;
                for (ChatAgent.Call call : calls) {
                    if ("render".equals(call.getName()) || "artist".equals(call.getName())) videoTurn = true;
                }
                for (ChatAgent.Call call : calls) runTool(call);
            });
        }).start();
    }

    /**
     * The desk's line as he should see it: no tool-call syntax, and no promise of work when no
     * agent was called. «[writer.script(topic=...)]» is the machine showing its wiring, and
     * «هبدأ أجهزه فوراً» with nothing running is a promise the app cannot keep.
     */
    private static String readableReply(String raw, boolean nothingRan) {
        if (raw == null) return "";
        String text = raw
                .replaceAll("\\[[a-zA-Z_]+\\.[a-zA-Z_]+\\([^\\]]*\\)\\]", " ")
                .replaceAll("\\[[a-zA-Z_]+\\.[a-zA-Z_]+\\]", " ")
                .replaceAll("\\[\\s*[a-zA-Z_]+\\s*\\([^\\]]*\\)\\s*\\]", " ");
        text = text.replaceAll("[ \\t]+", " ").replaceAll("\\n{3,}", "\\n\\n").trim();
        if (nothingRan) {
            String lowered = text;
            String[] promises = {"هبدأ", "هجهز", "هعمل", "هكتب", "هبعت", "هجهّز", "بجهز",
                    "بدأت", "جارٍ التنفيذ", "هبدأ فوراً", "هبدأ فورا"};
            for (String promise : promises) {
                if (lowered.contains(promise)) {
                    android.util.Log.i("WorldNewsEditor",
                            "agent turn: promise with nothing running, replaced");
                    return "مفيش حاجة اتنفذت دلوقتي. قوللي أعمل إيه بالظبط وأنا أنفّذه.";
                }
            }
        }
        return text;
    }

    /** True when the picture carries a mark in a corner: a stamp, a logo, a burned-in URL. */
    private boolean pictureMarked(java.io.File picture) {
        if (picture == null || !picture.isFile()) return false;
        try {
            android.graphics.BitmapFactory.Options options =
                    new android.graphics.BitmapFactory.Options();
            options.inSampleSize = 2;
            android.graphics.Bitmap bitmap = android.graphics.BitmapFactory.decodeFile(
                    picture.getAbsolutePath(), options);
            if (bitmap == null) return false;
            int w = bitmap.getWidth();
            int h = bitmap.getHeight();
            int[] px = new int[w * h];
            bitmap.getPixels(px, 0, w, 0, 0, w, h);
            bitmap.recycle();
            boolean marked = PictureGate.marked(px, w, h);
            android.util.Log.i("WorldNewsEditor", "picture gate: " + picture.getName() + " "
                    + w + "x" + h + " marked=" + marked);
            return marked;
        } catch (Throwable error) {
            android.util.Log.i("WorldNewsEditor", "picture gate failed: "
                    + (error.getMessage() == null ? error.getClass().getSimpleName() : error.getMessage()));
            return false;
        }
    }

    /** One agent call, run where the app can do it: the editor, the image service, the renderer. */
    private void runTool(ChatAgent.Call call) {
        String name = call.getName() == null ? "" : call.getName();
        java.util.Map<String, String> args = call.getArgs();
        String task = argOf(args, "task");
        chatState.noteTool(name, task);
        Agents.Spec spec = Agents.byId(name);
        if (spec != null && !task.isEmpty()) chatAppend(spec.getLabel() + ": " + shortTask(task));
        android.util.Log.i("WorldNewsEditor", "agent call: " + name + " task=" + task
                + " videoTurn=" + videoTurn);
        switch (name) {
            case "writer": {
                String subject = task.isEmpty() ? lastOrderText : task;
                // The desk decides; this only stops a video order landing as plain text when the
                // desk called the writer and forgot the render step.
                boolean asVideo = videoTurn || namesVideo(subject);
                runOrder(new ChatOrder(asVideo ? ChatOrder.VIDEO : ChatOrder.SCRIPT,
                        subject, 0, 0, 0, null, null));
                return;
            }
            case "artist":
                // In a video turn the chain draws every scene itself; calling it twice would pay
                // for the same pictures again.
                if (videoTurn) return;
                runOrder(new ChatOrder(ChatOrder.IMAGE, task.isEmpty() ? lastOrderText : task,
                        0, 0, 0, null, null));
                return;
            case "editor":
                if (videoTurn) return;
                if (!runEditCommand(task.isEmpty() ? lastOrderText : task)) {
                    chatAppend("المحرر: مفيش حاجة على التايم لاين أعدّلها. ضيف صورة أو فيديو الأول.");
                }
                return;
            case "voice":
                chatAppend("الصوت: التعليق بيتسجّل مع الفيديو نفسه. اطلب فيديو وأنا أحطه عليه.");
                return;
            case "render":
                if (videoTurn) return;
                if (pendingVideoScenes != null) renderPendingPlan();
                else chatAppend("الرندر: مفيش سكريبت مستني. اطلب فيديو الأول وأنا أرندر.");
                return;
            case "publisher":
                chatAppend("الناشر: النشر من التطبيق لسه مقفول. السكريبت والبوست جاهزين تنشرهم بنفسك.");
                return;
            case "radar":
                openRadar();
                return;
            case "list_skills": {
                String index = Skills.index(getApplicationContext());
                chatAppend(index.isEmpty() ? "مفيش مهارات محمّلة في البناء ده."
                        : "المهارات المتاحة:\n" + index.trim());
                return;
            }
            case "load_skill": {
                loadSkillByName(argOf(args, "name"), true);
                return;
            }
            case "set_template":
                setTemplate(argOf(args, "color"), "true".equalsIgnoreCase(argOf(args, "breaking")));
                return;
            case "open_library":
                if (sheetScrim != null) openSheet("صور جاهزة");
                else chatAppend("المكتبة: افتح المحرر الأول وأنا أفتحها.");
                return;
            case "publish_post":
                chatAppend("الناشر: قناة «" + argOf(args, "platform")
                        + "» لسه مش موصولة بالتوكن، فمفيش نشر من هنا. النص جاهز تنشره بنفسك.");
                return;
            case "update_site":
                chatAppend("الناشر: تحديث الموقع لسه مش موصول بالتوكن. التغيير محفوظ في الشات.");
                return;
            default:
                android.util.Log.i("WorldNewsEditor", "agent call unknown: " + name);
        }
    }

    /** True when the sentence asks for work rather than for an answer. */
    private static boolean namesAction(String text) {
        String lower = text == null ? "" : text.toLowerCase(Locale.ROOT);
        String[] verbs = {"اعمل", "أعمل", "اكتب", "اكتبي", "سوي", "سوّي", "جهّز", "جهز", "صمم", "صمّم",
                "رندر", "اطلع", "طلع", "حضّر", "حضر", "نفّذ", "نفذ",
                "create", "make", "write", "render", "design", "produce"};
        for (String verb : verbs) {
            if (lower.contains(verb)) return true;
        }
        return false;
    }

    /** True when the sentence itself says video, so a writer-only turn still renders one. */
    private static boolean namesVideo(String text) {
        String lower = text == null ? "" : text.toLowerCase(Locale.ROOT);
        return lower.contains("فيديو") || lower.contains("موشن") || lower.contains("ريل")
                || lower.contains("reel") || lower.contains("motion") || lower.contains("video");
    }

    private static String argOf(java.util.Map<String, String> args, String key) {
        if (args == null) return "";
        String value = args.get(key);
        return value == null ? "" : value.trim();
    }

    /** The task in one short line, so the status line stays a status line. */
    private static String shortTask(String task) {
        String text = task == null ? "" : task.trim();
        if (text.length() > 60) text = text.substring(0, 60) + "…";
        return text;
    }

    /** The radar lives in its own screen; the chat reaches it without going through the launcher. */
    private void openRadar() {
        try {
            startActivity(new Intent(this, RadarActivity.class));
            chatAppend("الرادار: بفتحه لك.");
        } catch (Throwable error) {
            chatAppend("الرادار: مقدرتش أفتحه (" + error.getClass().getSimpleName() + ").");
        }
    }

    private boolean runEditCommand(String text) {
        String lower = text.toLowerCase(Locale.ROOT);
        // The verbs are detected BEFORE the timeline is looked at. The old order returned true for
        // every sentence whenever the timeline was empty, so a plain question - "write a short
        // script about Cairo at night" - got «التايم لاين فاضي» and never reached the model. That
        // is the chat not answering him, in one line of code.
        boolean wantsCinematic = lower.contains("سينمائي") || lower.contains("سينمائية") || lower.contains("درجة لون");
        boolean wantsZoom = lower.contains("زوم") || lower.contains("تكبير") || lower.contains("قرب");
        boolean wantsFaster = lower.contains("سرّع") || lower.contains("اسرع") || lower.contains("أسرع");
        boolean wantsSlower = lower.contains("بطّئ") || lower.contains("ابطأ") || lower.contains("أبطأ") || lower.contains("هادي");
        boolean wantsTrim = lower.contains("قص") || lower.contains("اقطع");
        if (!wantsCinematic && !wantsZoom && !wantsFaster && !wantsSlower && !wantsTrim) return false;
        if (clips.isEmpty()) {
            chatAppend("التايم لاين فاضي. ضيف صورة أو فيديو الأول وأنا أعدله.");
            return true;
        }
        List<String> changes = new ArrayList<>();
        snapshotForUndo();
        if (wantsCinematic) {
            for (int i = 0; i < clips.size(); i++) clipFilters.set(i, CINEMATIC_FILTER);
            changes.add("تدرج لوني سينمائي على " + clips.size() + " مقاطع");
        }
        if (wantsZoom) {
            for (int i = 0; i < clips.size(); i++) {
                clipZooms.set(i, Math.min(3f, clipZooms.get(i) * 1.2f));
            }
            changes.add("زوم 1.2x على كل المقاطع");
        }
        if (wantsFaster) {
            for (int i = 0; i < clips.size(); i++) clipDurations.set(i, Math.max(1000L, Math.round(secondsOf(i) * 0.8f)));
            changes.add("قصّرت كل مقطع 20% فبقى الإيقاع أسرع");
        }
        if (wantsSlower) {
            for (int i = 0; i < clips.size(); i++) clipDurations.set(i, Math.min(30000L, Math.round(secondsOf(i) * 1.25f)));
            changes.add("طوّلت كل مقطع 25% فبقى الإيقاع أهدى");
        }
        if (wantsTrim) {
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
                joinFloats(clipBrightness), joinFloats(clipContrast), joinFloats(clipSaturation),
                joinFloats(clipSharpen), joinFloats(clipVignette), joinFloats(clipWarmth)};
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
        if (snap.length > 10) {
            restoreFloats(clipBrightness, snap[5]);
            restoreFloats(clipContrast, snap[6]);
            restoreFloats(clipSaturation, snap[7]);
            restoreFloats(clipSharpen, snap[8]);
            restoreFloats(clipVignette, snap[9]);
            restoreFloats(clipWarmth, snap[10]);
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

    /** kind 1 is a script, 2 a post with a source in his message, 3 a post without one. */
    private void runChatAction(final int kind, final String topic) {
        chatAppend("بكتب…");
        new Thread(() -> {
            String answer = null;
            String problem = null;
            try {
                answer = kind == 1 ? ChatRouter.script(this, topic)
                        : kind == 2 ? ChatRouter.post(this, topic)
                        : ChatRouter.postFromHisWords(this, topic);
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
                String written = result == null ? "" : result.trim();
                chatAppend(written.isEmpty() ? "مفيش رد. جرّب تاني." : written);
                if (!written.isEmpty() && (kind == 2 || kind == 3)) {
                    // The post goes onto the card as well as into the chat: a written post that
                    // cannot be seen on the card is a post he has to retype. First line is the
                    // headline, the rest is the caption, and the card comes back if it was off.
                    fillCardFromPost(written);
                }
                if (!written.isEmpty()) {
                    // A post or a script he can save and share, not a paragraph stuck in the chat.
                    chatOutputActions(null, "text/plain", written,
                            (kind == 1 ? "سكريبت-" : "بوست-") + System.currentTimeMillis() + ".txt");
                }
            });
        }).start();
    }

    /**
     * «اعمل لي سكريبت»: a real script document. The words come from the model (ChatRouter.script),
     * the shape and every number come from the Arabic rules in the skills library (ar-doc-script):
     * six to eight beats for half a minute, a hook of seven words or fewer, on-screen text of four
     * words or fewer, and only the camera moves the collage can actually do. It is saved as a file,
     * not left as a paragraph in the chat.
     */
    private void startScriptOrder(final String order) {
        final int seconds = secondsIn(order) > 0 ? secondsIn(order) : 30;
        chatAppend("بكتب السكريبت…");
        new Thread(() -> {
            String topic = scriptTopic(order);
            final int beatsWanted = beatsFor(seconds);
            java.util.List<String> lines = new java.util.ArrayList<>();
            String failure = null;
            // Ask again until there are more lines than beats: the model answers in five lines
            // sometimes, and five beats leave a requested half minute short. The length he asked
            // for is met before the file is written, not explained away in the totals afterwards.
            for (int attempt = 1; attempt <= 3 && lines.size() <= beatsWanted; attempt++) {
                // The shape the skill asks for is asked for in the same breath: one short sentence
                // a line, so the beats land at ten to twelve words and the count lands at six to
                // eight for half a minute, which is what the timing rules are built on.
                String ask = topic + " — كل سطر جملة واحدة قصيرة من ١٠ لـ ١٢ كلمة وتنتهي بنقطة";
                if (attempt > 1) ask += " — زاوية تانية عن الموضوع، من غير تكرار للسطور اللي قبله";
                try {
                    for (String line : scriptLines(ChatRouter.script(getApplicationContext(), ask))) {
                        String repaired = repairSplitWords(line);
                        if (!repaired.isEmpty() && !lines.contains(repaired)) lines.add(repaired);
                    }
                    failure = null;
                } catch (Throwable error) {
                    failure = error.getMessage() == null ? error.getClass().getSimpleName() : error.getMessage();
                    android.util.Log.i("WorldNewsEditor", "script order: draft attempt " + attempt
                            + " failed: " + failure);
                }
            }
            final boolean fromModel = lines.size() >= 3;
            final java.util.List<String> finalLines = fromModel ? lines : null;
            final String why = failure == null ? "" : failure;
            final int[] usedBeats = new int[1];
            final String document = buildScriptDocument(topic, seconds, beatsWanted, finalLines, usedBeats);
            final File saved = saveScriptDocument(document);
            final java.util.List<VideoScene> card = scriptCardBeats(document);
            android.util.Log.i("WorldNewsEditor", "script order: beats=" + usedBeats[0]
                    + " wanted=" + beatsWanted + " lines=" + lines.size()
                    + " seconds=" + seconds + " model=" + fromModel
                    + " saved=" + (saved == null ? "none" : saved.getName()));
            runOnUiThread(() -> {
                chatAppend(document);
                if (!fromModel) {
                    chatAppend("الموديل مش راد دلوقتي (" + why + "). السطور اللي بين قوسين تكتبها بنفسك، والباقي جاهز.");
                }
                if (saved != null) {
                    chatAppend("السكريبت محفوظ: " + saved.getName() + " — في مجلد World News.");
                    chatOutputActions(saved, "text/markdown", document, saved.getName());
                }
                if (card != null && !card.isEmpty()) addScriptCard(card);
            });
        }).start();
    }

    /**
     * The model sometimes returns a prefix letter as its own word («ب صرية» instead of «بصرية»).
     * A single letter that is only ever a prefix is joined back to the word after it, so the script
     * does not carry a broken word onto the screen.
     */
    private static String repairSplitWords(String line) {
        if (line == null) return "";
        String[] words = line.trim().split("\\s+");
        StringBuilder out = new StringBuilder();
        for (int i = 0; i < words.length; i++) {
            String word = words[i];
            boolean prefix = word.length() == 1 && "بلكفو".indexOf(word.charAt(0)) >= 0;
            if (prefix && i + 1 < words.length) {
                if (out.length() > 0) out.append(' ');
                out.append(word).append(words[i + 1]);
                i++;
                continue;
            }
            if (out.length() > 0) out.append(' ');
            out.append(word);
        }
        return out.toString();
    }

    /**
     * «اكتب بوست»: the words come from the model (ChatRouter.post), the shape and the numbers from
     * the Arabic news skill (ar-news-write): a headline of four to seven words with no full stop, a
     * first sentence of twelve to twenty words that carries the event, paragraphs of two to four
     * sentences, and none of the phrases that decorate an idea instead of saying it. Saved as a
     * file, and the missing source sits at the top where he can see it.
     */
    private void startPostOrder(final String order, final boolean hasSource) {
        chatAppend("بكتب البوست…");
        new Thread(() -> {
            String topic = scriptTopic(order);
            String draft = null;
            String failure = null;
            for (int attempt = 1; attempt <= 2 && draft == null; attempt++) {
                try {
                    // The sentence length the skill asks for is asked for in the same breath: the
                    // model's own sentences ran to twenty-one words, which is one over the rule.
                    draft = ChatRouter.post(getApplicationContext(), withLoadedSkill(
                            topic + " — كل جملة من ١٢ لـ ٢٠ كلمة، والعنوان من ٤ لـ ٧ كلمات"));
                } catch (Throwable error) {
                    failure = error.getMessage() == null ? error.getClass().getSimpleName() : error.getMessage();
                    android.util.Log.i("WorldNewsEditor", "post order: attempt " + attempt + " failed: " + failure);
                }
            }
            final String why = failure == null ? "" : failure;
            final String document = draft == null ? null : buildPostDocument(topic, draft, hasSource);
            final File saved = document == null ? null : saveScriptDocument(document, "post-");
            final java.util.List<VideoScene> card = document == null ? null : scriptCardBeats(document);
            android.util.Log.i("WorldNewsEditor", "post order: model=" + (draft != null)
                    + " chars=" + (document == null ? 0 : document.length())
                    + " saved=" + (saved == null ? "none" : saved.getName()));
            runOnUiThread(() -> {
                if (document == null) {
                    chatAppend("الموديل مش راد دلوقتي (" + why + "). جرّب تاني بعد شوية.");
                    return;
                }
                chatAppend(document);
                if (saved != null) {
                    chatAppend("البوست محفوظ: " + saved.getName() + " — في مجلد World News.");
                    chatOutputActions(saved, "text/markdown", document, saved.getName());
                }
                if (card != null && !card.isEmpty()) addScriptCard(card);
            });
        }).start();
    }

    /** The post, reshaped to the Arabic news rules, with its counts printed under it. */
    private String buildPostDocument(String topic, String draft, boolean hasSource) {
        String[] fields = postFields(draft);
        String headline = fields[0];
        String body = fields[1];
        String caption = fields[2];
        String tags = fields[3];
        if (body.isEmpty()) body = draft.trim();
        headline = cleanPostLine(headline);
        body = cleanPostBody(body);
        caption = cleanPostLine(caption);
        // The headline is four to seven words and carries no full stop.
        headline = trimWords(headline.replaceAll("[.]+$", ""), 7);
        if (headline.isEmpty()) headline = trimWords(topic, 7);
        StringBuilder out = new StringBuilder();
        if (!hasSource) {
            out.append("مصدر الخبر: مكتوب هنا. مفيش مصدر في الأمر، والتطبيق مش بيألّف واحد.\n\n");
        }
        out.append(headline).append("\n\n");
        out.append(body).append("\n\n");
        if (!caption.isEmpty()) out.append("كابشن: ").append(caption).append("\n\n");
        if (!tags.isEmpty()) out.append(tags).append("\n\n");
        int sentences = 0;
        int longest = 0;
        for (String sentence : body.split("[.؟!]")) {
            int words = wordCount(sentence);
            if (words < 2) continue;
            sentences++;
            if (words > longest) longest = words;
        }
        out.append("عنوان: ").append(wordCount(headline)).append(" كلمات · نص: ")
                .append(wordCount(body)).append(" كلمة في ").append(sentences)
                .append(sentences == 1 ? " جملة" : " جمل").append(" · أطول جملة ").append(longest).append(" كلمة\n");
        out.append("القاعدة: العنوان ٤–٧ كلمات، الجملة ١٢–٢٠ كلمة، ومن غير جمل الزينة (ar-news-write).\n");
        return arabicDigits(out.toString());
    }

    /** One field out of the model's labelled answer. */
    private static String sectionOf(String draft, String label) {
        if (draft == null) return "";
        String[] lines = draft.split("\n");
        StringBuilder out = new StringBuilder();
        boolean inside = false;
        for (String raw : lines) {
            String line = raw.trim();
            if (line.startsWith(label + ":")) {
                inside = true;
                String rest = line.substring(label.length() + 1).trim();
                if (!rest.isEmpty()) out.append(rest);
                continue;
            }
            if (inside) {
                if (line.isEmpty()) break;
                if (line.endsWith(":")) break;
                if (out.length() > 0) out.append(' ');
                out.append(line);
            }
        }
        return out.toString().trim();
    }

    /**
     * A sentence over the skill's twenty words is split at the comma nearest its middle, and the
     * second half gets its own full stop. The model ran to twenty-two words twice; a comma is where
     * an Arabic sentence is meant to break, so the meaning survives and the rule holds.
     */
    private static String splitLongSentences(String body, int limit) {
        if (body == null || body.isEmpty()) return "";
        StringBuilder out = new StringBuilder();
        String[] sentences = body.split("(?<=[.؟!])");
        for (String sentence : sentences) {
            String piece = sentence.trim();
            if (piece.isEmpty()) continue;
            while (wordCount(piece) > limit) {
                String[] words = piece.split("\\s+");
                int best = -1;
                int middle = words.length / 2;
                for (int i = 3; i < words.length - 3; i++) {
                    if (!words[i].endsWith("،")) continue;
                    if (best < 0 || Math.abs(i - middle) < Math.abs(best - middle)) best = i;
                }
                if (best < 0) break;
                StringBuilder first = new StringBuilder();
                StringBuilder second = new StringBuilder();
                for (int i = 0; i < words.length; i++) {
                    if (i <= best) {
                        if (first.length() > 0) first.append(' ');
                        first.append(i == best ? words[i].replaceAll("،$", ".") : words[i]);
                    } else {
                        if (second.length() > 0) second.append(' ');
                        second.append(words[i]);
                    }
                }
                if (out.length() > 0) out.append(' ');
                out.append(first);
                piece = second.toString().trim();
                if (wordCount(piece) <= limit) break;
            }
            if (piece.isEmpty()) continue;
            if (out.length() > 0) out.append(' ');
            out.append(piece);
        }
        return out.toString();
    }

    /**
     * The four parts of the model's answer, split wherever the labels appear: the model often puts
     * «العنوان:» and «النص:» on one line, and reading line by line then swallowed the label into
     * the headline and repeated the caption and the hashtags inside the body.
     */
    private static String[] postFields(String draft) {
        String[] out = {"", "", "", ""};
        if (draft == null) return out;
        String text = draft.trim();
        String[] labels = {"العنوان", "النص", "الكابشن", "الهاشتاجات"};
        int[] start = new int[labels.length];
        int[] end = new int[labels.length];
        for (int i = 0; i < labels.length; i++) {
            int at = text.indexOf(labels[i] + ":");
            if (at < 0) at = text.indexOf(labels[i] + " :");
            start[i] = at;
            end[i] = at < 0 ? -1 : at + labels[i].length() + 1;
        }
        for (int i = 0; i < labels.length; i++) {
            if (start[i] < 0) continue;
            int stop = text.length();
            for (int j = 0; j < labels.length; j++) {
                if (j != i && start[j] > end[i] && start[j] < stop) stop = start[j];
            }
            out[i] = text.substring(end[i], stop).trim();
        }
        return out;
    }

    /** The phrases the skill names as decoration: they go, the sentence stays standing. */
    private static String cleanPostLine(String line) {
        String text = line == null ? "" : line;
        String[] decoration = {"في الحقيقة", "في جوهره", "والأهم من كده", "المفارقة إن",
                "يلعب دور محوري", "يشكل علامة فارقة", "في ظل التطورات المتسارعة"};
        for (String phrase : decoration) text = text.replace(phrase, "");
        return text.replaceAll("\\s{2,}", " ").replaceAll("^[،\\s]+", "").trim();
    }

    /** Paragraphs of one idea, sentences of a readable length, and no long dash. */
    private static String cleanPostBody(String body) {
        if (body == null) return "";
        String text = body.replace("—", "،").replace(" - ", "، ");
        text = cleanPostLine(text);
        text = splitLongSentences(text, 20);
        StringBuilder out = new StringBuilder();
        for (String paragraph : text.split("\n")) {
            String clean = paragraph.trim();
            if (clean.isEmpty()) continue;
            if (out.length() > 0) out.append("\n\n");
            out.append(clean);
        }
        return out.toString();
    }

    /** The subject alone: the order's words about the script itself come off. */
    private static String scriptTopic(String order) {
        String topic = extractTopic(order);
        if (topic == null || topic.trim().isEmpty()) topic = order == null ? "" : order;
        topic = topic.trim();
        String[] noise = {"سكريبت", "سكربت", "وثائقي", "وثائقية", "عن", "حول", "بخصوص"};
        boolean changed = true;
        while (changed) {
            changed = false;
            for (String word : noise) {
                if (topic.startsWith(word + " ")) {
                    topic = topic.substring(word.length()).trim();
                    changed = true;
                }
            }
        }
        return topic.trim();
    }

    /** Six to eight beats for half a minute, scaled for any length he asks for. */
    private static int beatsFor(int seconds) {
        int beats = Math.round(seconds / 4.5f);
        return Math.max(4, Math.min(12, beats));
    }

    /** The model's draft as lines: no headings, no numbering, no empty lines. */
    private static java.util.List<String> scriptLines(String draft) {
        java.util.List<String> lines = new java.util.ArrayList<>();
        if (draft == null) return lines;
        for (String raw : draft.split("\n")) {
            String line = raw.trim();
            if (line.isEmpty()) continue;
            line = line.replaceFirst("^[-*•\u2022]+\\s*", "");
            line = line.replaceFirst("^\\d+[.)\\-]\\s*", "");
            line = line.replace("#", "").trim();
            if (line.length() < 2) continue;
            lines.add(line);
        }
        return lines;
    }

    private static int wordCount(String text) {
        if (text == null) return 0;
        String trimmed = text.trim();
        return trimmed.isEmpty() ? 0 : trimmed.split("\\s+").length;
    }

    private static String trimWords(String text, int limit) {
        if (text == null) return "";
        String[] words = text.trim().split("\\s+");
        StringBuilder out = new StringBuilder();
        for (int i = 0; i < words.length && i < limit; i++) {
            if (words[i].isEmpty()) continue;
            if (out.length() > 0) out.append(' ');
            out.append(words[i]);
        }
        return out.toString();
    }

    /**
     * The script itself, in the shape ar-doc-script asks for, with every number counted. The model
     * writes the lines; this decides how many beats there are, how long each one runs, which words
     * sit on the screen, and which camera move carries it. A narration line is always a whole
     * sentence: a line the model left open is closed at its last full stop, or left out.
     */
    private String buildScriptDocument(String topic, int seconds, int beatsWanted,
                                       java.util.List<String> lines, int[] usedOut) {
        String[] cameras = {"دفع داخل", "بان", "بارالاكس", "سحب خارج", "تلت"};
        int budget = Math.round(seconds * 2.4f);
        int perBeat = Math.max(8, Math.round(budget / (float) beatsWanted));
        // The beats are the lines that fill the length he asked for: whole sentences are never cut,
        // so the count comes from how many of them fit the word budget (2.4 words a second).
        java.util.List<String> narrations = new java.util.ArrayList<>();
        if (lines != null) {
            for (int i = 0; i < lines.size(); i++) {
                String sentence = wholeSentence(lines.get(i), i == 0 ? 7 : perBeat, i == 0);
                if (!sentence.isEmpty()) narrations.add(sentence);
            }
        }
        int beats = beatsWanted;
        if (!narrations.isEmpty()) {
            int words = 0;
            int take = 0;
            for (String narration : narrations) {
                int count = wordCount(narration);
                if (take >= 3 && words + count > budget * 1.15f) break;
                words += count;
                take++;
                if (words >= budget * 0.9f) break;
            }
            beats = Math.max(3, take);
        }
        if (usedOut != null && usedOut.length > 0) usedOut[0] = beats;
        StringBuilder out = new StringBuilder();
        out.append("سكريبت وثائقي — ").append(topic).append("\n\n");
        out.append("المدة: ").append(seconds).append(" ثانية · ").append(beats).append(" بيتات");
        out.append(" · القوس: خطاف ← تكلفة ← نتيجة · معدل السرد: ٢٫٤ كلمة/ثانية\n");
        out.append("النص على الشاشة ٤ كلمات أو أقل، والخطاف ٧ كلمات أو أقل، وكل سطر جملة كاملة.\n\n");
        int used = 0;
        int open = 0;
        for (int i = 0; i < beats; i++) {
            boolean hook = i == 0;
            String narration = i < narrations.size() ? narrations.get(i) : "";
            boolean missing = narration.isEmpty();
            if (missing) {
                // A line with no full stop in it is not printed as if it were a sentence.
                open++;
                narration = "«اكتب السرد هنا»";
            }
            String onScreen = missing ? "«اكتب»" : trimWords(narration, 4);
            String camera = i == beats - 1 ? "ثابت" : cameras[i % cameras.length];
            float beatSeconds = Math.round((wordCount(narration) / 2.4f) * 10f) / 10f;
            out.append("بيت ").append(i + 1).append(" (").append(beatSeconds).append(" ث)");
            if (hook) out.append(" — خطاف");
            else if (i == beats - 1) out.append(" — النتيجة");
            out.append("\n");
            out.append("السرد: «").append(narration).append("» (")
                    .append(wordCount(narration)).append(" كلمات)\n");
            out.append("على الشاشة: «").append(onScreen).append("» (")
                    .append(wordCount(onScreen)).append(" كلمات)\n");
            out.append("الكاميرا: ").append(camera).append("\n\n");
            used += wordCount(narration);
        }
        float realSeconds = Math.round((used / 2.4f) * 10f) / 10f;
        float rate = realSeconds > 0 ? Math.round((used / realSeconds) * 10f) / 10f : 2.4f;
        out.append("مجموع الكلام: ").append(used).append(" كلمة · المطلوب ").append(seconds)
                .append(" ثانية · الفعلي ").append(realSeconds).append(" ثانية (")
                .append(rate).append(" كلمة/ثانية).\n");
        if (open > 0) {
            out.append("فيه ").append(open).append(" بيت من غير سرد كامل — السطر اللي بين قوسين تكتبه بنفسك.\n");
        }
        out.append("كل الحركات فوق من اللي الكولاج يعرف يعملها.\n");
        return arabicDigits(out.toString());
    }

    /**
     * One whole sentence out of a line. A cut at a word count leaves a sentence hanging («… اللي
     * يعبر عن»), so the line is cut at its own full stops instead: the sentences that fit the
     * budget are kept, and the fragment after the last full stop is dropped. The hook takes the
     * shortest complete sentence it can find, because it has seven words to do its work in.
     */
    private static String wholeSentence(String line, int budget, boolean hook) {
        java.util.List<String> sentences = sentencesIn(line);
        if (sentences.isEmpty()) {
            // A line the model left without a full stop: it is either a sentence missing its stop
            // or one the model cut off. The dangling word at the end says which.
            String closed = closeSentence(line);
            if (closed.isEmpty()) return "";
            sentences = new java.util.ArrayList<>();
            sentences.add(closed);
        }
        if (hook) {
            String best = "";
            for (String sentence : sentences) {
                int words = wordCount(sentence);
                if (words <= budget && (best.isEmpty() || words < wordCount(best))) best = sentence;
            }
            if (!best.isEmpty()) return best;
            // No sentence short enough: the hook is the opening of the first one, cut at a comma
            // and closed, so it is still seven words and still a sentence.
            return openClause(sentences.get(0), budget);
        }
        StringBuilder chosen = new StringBuilder();
        for (String sentence : sentences) {
            int words = wordCount(sentence);
            if (chosen.length() == 0) {
                chosen.append(sentence);
                if (words > budget) break;
            } else if (wordCount(chosen.toString()) + words <= budget + 2) {
                chosen.append(' ').append(sentence);
            } else {
                break;
            }
        }
        return chosen.toString();
    }

    /**
     * The opening of a long sentence, cut at a comma so it still reads as a sentence, and closed.
     * This is only used for the hook, which has seven words to work in.
     */
    private static String openClause(String sentence, int budget) {
        if (sentence == null) return "";
        String[] clauses = sentence.trim().split("\\s*،\\s*");
        StringBuilder out = new StringBuilder();
        for (String clause : clauses) {
            int words = wordCount(clause);
            if (out.length() == 0) {
                if (words > budget) {
                    String cut = trimWords(clause, budget);
                    String[] pieces = cut.split("\\s+");
                    String[] particles = {"من", "في", "إلى", "على", "عن", "لأكثر", "مع", "أن", "إن"};
                    int keep = pieces.length;
                    while (keep > 3) {
                        boolean particle = false;
                        for (String particleWord : particles) {
                            if (pieces[keep - 1].equals(particleWord)) { particle = true; break; }
                        }
                        if (!particle) break;
                        keep--;
                    }
                    StringBuilder trimmed = new StringBuilder();
                    for (int k = 0; k < keep; k++) {
                        if (trimmed.length() > 0) trimmed.append(' ');
                        trimmed.append(pieces[k]);
                    }
                    return trimmed + ".";
                }
                out.append(clause);
            } else if (wordCount(out.toString()) + words <= budget) {
                out.append("، ").append(clause);
            } else {
                break;
            }
        }
        String text = out.toString().trim();
        if (text.isEmpty()) return "";
        return text.replaceAll("[.،]+$", "") + ".";
    }

    /**
     * A line with no full stop in it, closed. A line that stops on a preposition or a connector was
     * cut off mid-sentence, so its trailing clauses come off until the line ends on something that
     * can end a sentence; then it gets its full stop.
     */
    private static String closeSentence(String line) {
        if (line == null) return "";
        String text = line.trim().replaceAll("[،,\\s]+$", "");
        if (text.isEmpty()) return "";
        String[] dangling = {"عن", "في", "من", "إلى", "الى", "على", "اللي", "التي", "الذي",
                "أن", "إن", "مع", "بين", "حتى", "كل", "زي", "ده", "دي", "أو", "و", "بس"};
        String[] clauses = text.split("\\s*،\\s*");
        int keep = clauses.length;
        for (int round = 0; round < 3 && keep > 1; round++) {
            String[] words = clauses[keep - 1].trim().split("\\s+");
            String last = words.length == 0 ? "" : words[words.length - 1];
            boolean cut = false;
            for (String word : dangling) {
                if (last.equals(word)) { cut = true; break; }
            }
            if (!cut) break;
            keep--;
        }
        StringBuilder out = new StringBuilder();
        for (int i = 0; i < keep; i++) {
            if (out.length() > 0) out.append("، ");
            out.append(clauses[i].trim());
        }
        String closed = out.toString().trim();
        if (wordCount(closed) < 4) return "";
        return closed + ".";
    }

    /** The complete sentences in a line; the tail after the last full stop is not one. */
    private static java.util.List<String> sentencesIn(String line) {
        java.util.List<String> sentences = new java.util.ArrayList<>();
        if (line == null) return sentences;
        StringBuilder current = new StringBuilder();
        for (int i = 0; i < line.length(); i++) {
            char c = line.charAt(i);
            current.append(c);
            if (c == '.' || c == '؟' || c == '!' || c == '…' || c == '۔') {
                String sentence = current.toString().trim();
                if (wordCount(sentence) >= 2) sentences.add(sentence);
                current.setLength(0);
            }
        }
        return sentences;
    }

    /**
     * Arabic-Indic digits. A Latin number inside an Arabic line reorders the whole line under RTL,
     * which put «(5.0 ث)» in front of «بيت 4» on the screen.
     */
    private static String arabicDigits(String text) {
        if (text == null) return "";
        StringBuilder out = new StringBuilder(text.length());
        for (int i = 0; i < text.length(); i++) {
            char c = text.charAt(i);
            if (c >= '0' && c <= '9') {
                out.append((char) ('\u0660' + (c - '0')));
            } else if (c == '.' && i > 0 && i + 1 < text.length()
                    && Character.isDigit(text.charAt(i - 1)) && Character.isDigit(text.charAt(i + 1))) {
                // A decimal point inside a number: 5.0 becomes ٥٫٠. A full stop that ends a
                // sentence stays a full stop.
                out.append('\u066B');
            } else {
                out.append(c);
            }
        }
        return out.toString();
    }

    /** The same beats as card rows: the on-screen words as the headline, the narration under it. */
    private java.util.List<VideoScene> scriptCardBeats(String document) {
        java.util.List<VideoScene> scenes = new java.util.ArrayList<>();
        for (String block : document.split("\\n\\n")) {
            String headline = null, caption = null;
            for (String row : block.split("\\n")) {
                if (row.startsWith("السرد: «")) {
                    caption = between(row, "«", "»");
                } else if (row.startsWith("على الشاشة: «")) {
                    headline = between(row, "«", "»");
                }
            }
            if (headline != null && caption != null) scenes.add(new VideoScene(headline, caption, null));
        }
        return scenes;
    }

    private static String between(String text, String open, String close) {
        int from = text.indexOf(open);
        if (from < 0) return "";
        from += open.length();
        int to = text.indexOf(close, from);
        return to < 0 ? text.substring(from) : text.substring(from, to);
    }

    /** The script as a file in World News, so it can be opened and shared like the video. */
    private File saveScriptDocument(String document) {
        return saveScriptDocument(document, "script-");
    }

    private File saveScriptDocument(String document, String prefix) {
        try {
            File folder = getExternalFilesDir(Environment.DIRECTORY_DOCUMENTS);
            if (folder == null) folder = getFilesDir();
            File out = new File(folder, prefix + System.currentTimeMillis() + ".md");
            try (java.io.FileOutputStream stream = new java.io.FileOutputStream(out)) {
                stream.write(document.getBytes("UTF-8"));
            }
            // A second copy in the app's own files: the Documents folder sits under Android/data,
            // which a test harness cannot read, and the file he keeps is the proof of the order.
            try (java.io.FileOutputStream stream =
                         new java.io.FileOutputStream(new File(getFilesDir(), out.getName()))) {
                stream.write(document.getBytes("UTF-8"));
            }
            android.content.ContentValues values = new android.content.ContentValues();
            values.put(android.provider.MediaStore.MediaColumns.DISPLAY_NAME, out.getName());
            values.put(android.provider.MediaStore.MediaColumns.MIME_TYPE, "text/markdown");
            values.put(android.provider.MediaStore.MediaColumns.RELATIVE_PATH,
                    Environment.DIRECTORY_DOWNLOADS + "/World News");
            Uri target = getContentResolver()
                    .insert(android.provider.MediaStore.Downloads.EXTERNAL_CONTENT_URI, values);
            if (target != null) {
                try (java.io.InputStream in = new java.io.FileInputStream(out);
                     java.io.OutputStream sink = getContentResolver().openOutputStream(target)) {
                    if (sink != null) {
                        byte[] buffer = new byte[1 << 16];
                        int read;
                        while ((read = in.read(buffer)) > 0) sink.write(buffer, 0, read);
                    }
                }
            }
            return out;
        } catch (Throwable error) {
            android.util.Log.i("WorldNewsEditor", "script save failed: " + error);
            return null;
        }
    }

    /**
     * A written post lands on the card: first line as the headline, the rest as the caption, and the
     * card is switched on. Without this the post existed only in the chat and the card stayed blank.
     */
    private void fillCardFromPost(String written) {
        String[] lines = written.split("\n");
        String head = "";
        StringBuilder rest = new StringBuilder();
        for (String line : lines) {
            String clean = line.trim();
            if (clean.isEmpty()) continue;
            if (head.isEmpty()) {
                head = clean;
                continue;
            }
            if (rest.length() > 0) rest.append(' ');
            rest.append(clean);
        }
        // The «no source attached» banner is a notice, not a headline: the card used to go out with
        // «تنبيه: مفيش مصدر مرفق بالطلب» as its title instead of the news itself.
        if (head.startsWith("تنبيه") || head.contains("مفيش مصدر")) {
            head = "";
            rest.setLength(0);
            for (String line : lines) {
                String clean = line.trim();
                if (clean.isEmpty() || clean.startsWith("تنبيه") || clean.contains("مفيش مصدر")) continue;
                if (head.isEmpty()) {
                    head = clean;
                    continue;
                }
                if (rest.length() > 0) rest.append(' ');
                rest.append(clean);
            }
        }
        if (head.isEmpty()) return;
        if (head.length() > 60) head = head.substring(0, 60).trim();
        String body = rest.toString();
        if (body.length() > 180) body = body.substring(0, 180).trim();
        headline = head;
        caption = body;
        if (!cardVisible) {
            cardVisible = true;
            cardSelected = true;
        }
        renderClips();
        updateTimeReadout();
        android.util.Log.i("WorldNewsEditor", "card filled from the post: headline=\"" + head
                + "\" caption=" + body.length() + " chars");
    }

    /** The library's answer as a list, whether it sends results or a single photo. */
    private static org.json.JSONArray stockResults(String json) {
        try {
            org.json.JSONObject root = new org.json.JSONObject(json);
            org.json.JSONArray list = root.optJSONArray("results");
            if (list != null) return list;
            org.json.JSONObject single = root.optJSONObject("photo");
            if (single != null) {
                org.json.JSONArray one = new org.json.JSONArray();
                one.put(single);
                return one;
            }
        } catch (Exception ignored) {
        }
        return null;
    }

    /** Five candidates from the Worker's stock endpoint, each one tap from the timeline. */
    private void searchStock(final String rawQuery) {
        final String query = rawQuery == null ? "" : rawQuery.trim();
        if (query.isEmpty()) {
            status("اكتب موضوع الصورة الأول.");
            return;
        }
        libraryBody.setText("بجيب صور…");
        new Thread(() -> {
            String problem = null;
            org.json.JSONArray results = null;
            java.net.HttpURLConnection connection = null;
            try {
                // The library answers a GET with the query in the URL. A POST with a JSON body is
                // refused upstream every time - that is why «صور جاهزة» came back empty for days.
                java.net.URL url = new java.net.URL("https://image-gen.sozanhnedy.workers.dev/stock?q="
                        + java.net.URLEncoder.encode(query, "UTF-8") + "&count=5");
                connection = (java.net.HttpURLConnection) url.openConnection();
                connection.setRequestMethod("GET");
                connection.setConnectTimeout(20000);
                connection.setReadTimeout(30000);
                int code = connection.getResponseCode();
                if (code == 200) {
                    results = stockResults(readAll(connection.getInputStream()));
                } else {
                    problem = readWorkerMessage(connection.getErrorStream());
                }
            } catch (Exception error) {
                problem = "مقدرتش أوصل لمكتبة الصور. جرّب تاني بعد شوية.";
            } finally {
                if (connection != null) connection.disconnect();
            }
            final String failure = problem;
            final org.json.JSONArray found = results;
            runOnUiThread(() -> {
                if (failure != null) {
                    libraryBody.setText(failure);
                    return;
                }
                if (found == null || found.length() == 0) {
                    libraryBody.setText("مفيش نتايج للكلمة دي. جرّب كلمة تانية.");
                    return;
                }
                libraryBody.setText(found.length() + " صورة. دوس على واحدة تبقى مقطع.");
                for (int i = 0; i < found.length(); i++) {
                    org.json.JSONObject item = found.optJSONObject(i);
                    if (item == null) continue;
                    addStockRow(item);
                }
            });
        }).start();
    }

    private void addStockRow(final org.json.JSONObject item) {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        ImageView thumb = new ImageView(this);
        thumb.setScaleType(ImageView.ScaleType.CENTER_CROP);
        thumb.setBackground(round(INERT, 8));
        row.addView(thumb, new LinearLayout.LayoutParams(dp(88), dp(64)));
        LinearLayout column = new LinearLayout(this);
        column.setOrientation(LinearLayout.VERTICAL);
        TextView credit = new TextView(this);
        credit.setText(item.optString("credit_line", ""));
        credit.setTextColor(MUTED);
        credit.setTextSize(13);
        column.addView(credit);
        TextView use = new TextView(this);
        use.setText("استخدم الصورة");
        use.setTextColor(WHITE);
        use.setTextSize(14);
        use.setGravity(Gravity.CENTER);
        use.setBackground(round(GOLD, 8));
        column.addView(use, new LinearLayout.LayoutParams(-1, dp(30)));
        row.addView(column, new LinearLayout.LayoutParams(0, -2, 1f));
        libraryControls.addView(row);

        final String imageUrl = item.optString("image_url", "");
        final String pageUrl = item.optString("page_url", "");
        use.setOnClickListener(v -> downloadStockImage(imageUrl, item.optString("credit_line", "")));
        credit.setOnClickListener(v -> openPage(pageUrl));
        loadThumb(thumb, item.optString("thumb_url", imageUrl));
    }

    /**
     * The generation allowance is out, so the chat offers real stock pictures he can tap instead of
     * stopping at a refusal. Offered, never applied: a picture he did not ask for is worse than none.
     */
    private void offerStockChoices(final String englishPrompt) {
        final String query = stockQueryFor(englishPrompt);
        if (query.isEmpty()) return;
        new Thread(() -> {
            org.json.JSONArray results = null;
            java.net.HttpURLConnection connection = null;
            try {
                java.net.URL url = new java.net.URL("https://image-gen.sozanhnedy.workers.dev/stock?q="
                        + java.net.URLEncoder.encode(query, "UTF-8") + "&count=3");
                connection = (java.net.HttpURLConnection) url.openConnection();
                connection.setRequestMethod("GET");
                connection.setConnectTimeout(20000);
                connection.setReadTimeout(30000);
                if (connection.getResponseCode() == 200) {
                    results = stockResults(readAll(connection.getInputStream()));
                }
            } catch (Exception error) {
                results = null;
            } finally {
                if (connection != null) connection.disconnect();
            }
            final org.json.JSONArray found = results;
            runOnUiThread(() -> {
                if (found == null || found.length() == 0) {
                    android.util.Log.i("WorldNewsEditor", "stock offer: nothing came back for \"" + query + "\"");
                    return;
                }
                android.util.Log.i("WorldNewsEditor", "stock offer: " + found.length()
                        + " pictures for \"" + query + "\"");
                addStockChoices(found);
            });
        }).start();
    }

    /** The order in the words a stock search understands: the English description, without the
     *  boilerplate the generation prompt carries, and no longer than six words. */
    private static String stockQueryFor(String englishPrompt) {
        String query = englishPrompt == null ? "" : englishPrompt.trim();
        int cut = query.indexOf(", photorealistic");
        if (cut > 0) query = query.substring(0, cut);
        String[] words = query.split("\\s+");
        if (words.length > 6) {
            StringBuilder kept = new StringBuilder();
            for (int i = 0; i < 6; i++) {
                if (i > 0) kept.append(' ');
                kept.append(words[i]);
            }
            query = kept.toString();
        }
        return query.trim();
    }

    /** Up to three tappable stock pictures, in the chat, right under the honest line. */
    private void addStockChoices(final org.json.JSONArray items) {
        if (chatThread == null) return;
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.RIGHT);
        row.setPadding(0, dp(4), 0, dp(4));
        for (int i = 0; i < items.length() && i < 3; i++) {
            final org.json.JSONObject item = items.optJSONObject(i);
            if (item == null) continue;
            ImageView thumb = new ImageView(this);
            thumb.setScaleType(ImageView.ScaleType.CENTER_CROP);
            thumb.setBackground(round(INERT, 8));
            LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(0, dp(96), 1f);
            params.setMargins(dp(4), 0, dp(4), 0);
            row.addView(thumb, params);
            final String imageUrl = item.optString("image_url", "");
            final String creditLine = item.optString("credit_line", "");
            thumb.setOnClickListener(v -> downloadStockImage(imageUrl, creditLine));
            loadThumb(thumb, item.optString("thumb_url", imageUrl));
        }
        chatThread.addView(row, new LinearLayout.LayoutParams(-1, -2));
        if (sheetScroll != null) sheetScroll.post(() -> sheetScroll.fullScroll(View.FOCUS_DOWN));
    }

    private void downloadStockImage(final String imageUrl, final String creditLine) {
        if (imageUrl == null || imageUrl.isEmpty()) {
            status("الصورة دي ملهاش رابط.");
            return;
        }
        status("بجيب الصورة…");
        new Thread(() -> {
            File saved = null;
            java.net.HttpURLConnection connection = null;
            try {
                connection = (java.net.HttpURLConnection) new java.net.URL(imageUrl).openConnection();
                connection.setConnectTimeout(60000);
                connection.setReadTimeout(60000);
                saved = new File(getCacheDir(), "stock-" + System.currentTimeMillis() + ".jpg");
                try (java.io.InputStream in = connection.getInputStream();
                     java.io.FileOutputStream out = new java.io.FileOutputStream(saved)) {
                    byte[] buffer = new byte[1 << 16];
                    int read;
                    while ((read = in.read(buffer)) > 0) out.write(buffer, 0, read);
                }
            } catch (Exception error) {
                saved = null;
            } finally {
                if (connection != null) connection.disconnect();
            }
            final File result = saved;
            runOnUiThread(() -> {
                if (result == null || result.length() == 0) {
                    status("مقدرتش أنزّل الصورة. جرّب واحدة تانية.");
                    return;
                }
                addClipToTimeline(Uri.fromFile(result));
                selectedClip = clips.size() - 1;
                renderClips();
                updateLibrary();
                updateTimeReadout();
                showClip(selectedClip);
                if (selectedClip < clipCredits.size()) {
                    clipCredits.set(selectedClip, creditLine == null ? "" : creditLine);
                }
                android.util.Log.i("WorldNewsEditor", "stock credit: clip " + selectedClip
                        + " credit=\"" + (creditLine == null ? "" : creditLine) + "\"");
                status("الصورة بقت مقطع. الحقوق: " + creditLine);
            });
        }).start();
    }

    private void openPage(String pageUrl) {
        if (pageUrl == null || pageUrl.isEmpty()) return;
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(pageUrl)));
        } catch (Exception ignored) { }
    }

    private void loadThumb(final ImageView target, final String url) {
        new Thread(() -> {
            java.net.HttpURLConnection connection = null;
            android.graphics.Bitmap bitmap = null;
            try {
                connection = (java.net.HttpURLConnection) new java.net.URL(url).openConnection();
                connection.setConnectTimeout(30000);
                connection.setReadTimeout(30000);
                try (java.io.InputStream in = connection.getInputStream()) {
                    bitmap = android.graphics.BitmapFactory.decodeStream(in);
                }
            } catch (Exception ignored) {
            } finally {
                if (connection != null) connection.disconnect();
            }
            final android.graphics.Bitmap loaded = bitmap;
            if (loaded != null) runOnUiThread(() -> target.setImageBitmap(loaded));
        }).start();
    }

    private static String readAll(java.io.InputStream stream) throws java.io.IOException {
        java.io.ByteArrayOutputStream buffer = new java.io.ByteArrayOutputStream();
        byte[] chunk = new byte[8192];
        int read;
        while ((read = stream.read(chunk)) > 0) buffer.write(chunk, 0, read);
        return buffer.toString("UTF-8");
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

    /**
     * A slider for one grade channel, showing the selected clip's own value. The label carries the
     * number, so the bar and the export can be checked against each other by eye.
     */
    private void addGradeSlider(final String label, final int which,
                                final float min, final float max, final float fallback) {
        android.util.Log.i("WorldNewsEditor", "grade slider: " + label);
        final TextView title = new TextView(this);
        title.setTextColor(WHITE);
        title.setTextSize(13);
        title.setPadding(dp(6), dp(4), dp(6), 0);
        float value = fallback;
        if (selectedClip >= 0 && selectedClip < clips.size()) {
            if (which == 0) value = clipBrightness.get(selectedClip);
            if (which == 1) value = clipContrast.get(selectedClip);
            if (which == 2) value = clipSaturation.get(selectedClip);
        }
        title.setText(label + ": " + String.format(java.util.Locale.US, "%.2f", value));
        SeekBar bar = new SeekBar(this);
        bar.setMax(100);
        bar.setProgress(progressOf(value, min, max));
        final boolean[] pushed = {false};
        bar.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            @Override
            public void onProgressChanged(SeekBar seekBar, int progress, boolean fromUser) {
                if (!fromUser) return;
                float next = min + (max - min) * (progress / 100f);
                title.setText(label + ": " + String.format(java.util.Locale.US, "%.2f", next));
                setGradeValue(which, next, pushed[0]);
                pushed[0] = true;
            }

            @Override
            public void onStartTrackingTouch(SeekBar seekBar) {
                pushed[0] = false;
            }

            @Override
            public void onStopTrackingTouch(SeekBar seekBar) {
                pushed[0] = false;
            }
        });
        libraryControls.addView(title, new LinearLayout.LayoutParams(-1, -2));
        libraryControls.addView(bar, new LinearLayout.LayoutParams(-1, dp(40)));
    }

    private static int progressOf(float value, float min, float max) {
        if (max <= min) return 0;
        float share = (value - min) / (max - min);
        return Math.max(0, Math.min(100, Math.round(share * 100f)));
    }

    /** One grade channel on the selected clip; the first move of a drag is what gets undone. */
    private void setGradeValue(int which, float value, boolean alreadyPushed) {
        if (videoLocked) {
            status("مسار الفيديو مقفول. افتحه من علامة القفل في التايم لاين.");
            return;
        }
        if (selectedClip < 0 || selectedClip >= clips.size()) {
            status("اختار مقطع من التايم لاين الأول.");
            return;
        }
        if (!alreadyPushed) pushHistory();
        if (which == 0) clipBrightness.set(selectedClip, Math.max(-0.5f, Math.min(0.5f, value)));
        if (which == 1) clipContrast.set(selectedClip, Math.max(0.5f, Math.min(2f, value)));
        if (which == 2) clipSaturation.set(selectedClip, Math.max(0f, Math.min(3f, value)));
        android.util.Log.i("WorldNewsEditor", "grade slider: channel=" + which + " value=" + value);
    }

    private void adjustSelected(int which, float delta) {
        if (videoLocked) {
            status("مسار الفيديو مقفول. افتحه من علامة القفل في التايم لاين.");
            return;
        }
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
        if (videoLocked) {
            status("مسار الفيديو مقفول. افتحه من علامة القفل في التايم لاين.");
            return;
        }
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
        if (index < clipSharpen.size() && clipSharpen.get(index) > 0.01f) {
            if (chain.length() > 0) chain.append(',');
            chain.append("unsharp=5:5:").append(String.format(Locale.US, "%.2f", clipSharpen.get(index)));
        }
        if (index < clipVignette.size() && clipVignette.get(index) > 0.01f) {
            if (chain.length() > 0) chain.append(',');
            chain.append("vignette=PI/5");
        }
        if (index < clipWarmth.size() && Math.abs(clipWarmth.get(index)) > 0.01f) {
            if (chain.length() > 0) chain.append(',');
            float warmth = clipWarmth.get(index);
            chain.append("colorbalance=rs=").append(String.format(Locale.US, "%.3f", warmth * 0.15f))
                    .append(":bs=").append(String.format(Locale.US, "%.3f", -warmth * 0.15f));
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
        normaliseClipLists();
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
        // The library sheet is built the first time a sheet opens, and a clip can land on the
        // timeline before that: the picker's selection, or a clip handed to the editor. Both of
        // these views are null until then, and writing to them killed the app on open.
        if (clipCount != null) clipCount.setText(clips.size() + " مقطع");
        if (libraryControls != null && "وسائط".equals(currentSection)) renderMediaCards();
        if (clips.isEmpty()) {
            if (libraryBody != null) {
                libraryBody.setText("مفيش وسائط لسه. اضغط «اختيار صور وفيديوهات» وتختار كذا ملف مرة واحدة.");
            }
            return;
        }
        StringBuilder text = new StringBuilder();
        for (int i = 0; i < clips.size(); i++) {
            text.append(i + 1).append(". ").append(label(clips.get(i))).append('\n');
        }
        if (libraryBody != null) libraryBody.setText(text.toString().trim());
    }

    /**
     * Sizes the stage to the project's shape. The holder's own layout only runs when the column
     * changes size, so changing the ratio left the stage at the old shape until something else
     * forced a layout: the chip said 1080x1920 while the picture still sat in a 16:9 frame.
     * Both the layout listener and setRatio call this, so the chip and the stage always agree.
     */
    /**
     * Fullscreen on the stage: the top bar, the timeline and the tool row step aside and the picture
     * takes the height they were using. Nothing else changes - the same stage, the same gestures, and
     * the same button returns the chrome.
     */
    private void toggleFullscreen() {
        fullscreenStage = !fullscreenStage;
        int chrome = fullscreenStage ? android.view.View.GONE : android.view.View.VISIBLE;
        if (topBarView != null) topBarView.setVisibility(chrome);
        if (timelineView != null) timelineView.setVisibility(chrome);
        if (toolRowWrap != null) toolRowWrap.setVisibility(chrome);
        if (optionsRow != null && fullscreenStage) optionsRow.setVisibility(android.view.View.GONE);
        if (previewHolder != null) {
            android.view.ViewGroup.LayoutParams holderParams = previewHolder.getLayoutParams();
            holderParams.height = fullscreenStage
                    ? android.view.ViewGroup.LayoutParams.MATCH_PARENT : stageHeightPx;
            previewHolder.setLayoutParams(holderParams);
        }
        if (fullscreenButtonRef != null) fullscreenButtonRef.setText(fullscreenStage ? "\u2715" : "\u26F6");
        android.util.Log.i("WorldNewsEditor", "fullscreen: " + fullscreenStage);
        if (previewHolder != null) previewHolder.post(this::applyStageSize);
    }

    private void applyStageSize() {
        if (previewHolder == null || previewFrame == null) return;
        int availableWidth = previewHolder.getWidth();
        int availableHeight = previewHolder.getHeight();
        if (availableWidth <= 0 || availableHeight <= 0) return;
        if (outputW <= 0 || outputH <= 0) return;
        float ratio = (float) outputW / (float) outputH;
        int width = Math.min(availableWidth, Math.round(availableHeight * ratio));
        int height = Math.round(width / ratio);
        android.view.ViewGroup.LayoutParams params = previewFrame.getLayoutParams();
        if (params == null) return;
        if (params.width != width || params.height != height) {
            params.width = width;
            params.height = height;
            previewFrame.setLayoutParams(params);
            // One line per real change, so the harness report shows the stage following the chip.
            android.util.Log.i("WorldNewsEditor", "stage sized to project: " + width + "x" + height
                    + " from " + outputW + "x" + outputH);
            // setLayoutParams only schedules the layout, so anything drawn right now still uses the
            // old size: the picture stayed at the previous stage's size and the selection box sat at
            // the previous picture's place. Redo both after the layout has landed.
            previewFrame.post(() -> {
                if (playerWindow != null) {
                    FrameLayout.LayoutParams windowParams =
                            (FrameLayout.LayoutParams) playerWindow.getLayoutParams();
                    windowParams.width = previewFrame.getWidth();
                    windowParams.height = previewFrame.getHeight();
                    windowParams.leftMargin = 0;
                    windowParams.topMargin = 0;
                    playerWindow.setLayoutParams(windowParams);
                }
                applyZoom();
                if (cardOverlay != null) cardOverlay.invalidate();
            });
        }
    }

    // ---- the project file ----
    // Nothing in the editor was ever written to disk, so an uninstall took the timeline with it.
    // This writes the state the export reads to Download/World News as one JSON, and reads it back.
    private static final String PROJECT_FOLDER = "Download/World News";
    private static final String PROJECT_PREFIX = "مشروع-";

    private org.json.JSONObject projectJson() throws org.json.JSONException {
        org.json.JSONObject root = new org.json.JSONObject();
        root.put("app", "world-news-editor");
        root.put("version", 1);
        root.put("savedAt", System.currentTimeMillis());
        root.put("outputW", outputW);
        root.put("outputH", outputH);
        root.put("cardVisible", cardVisible);
        root.put("transitionMs", transitionMs);
        org.json.JSONArray joins = new org.json.JSONArray();
        for (Long value : clipTransitions) joins.put(value == null ? transitionMs : value.longValue());
        root.put("clipTransitions", joins);
        root.put("musicGain", (double) musicGain);
        root.put("musicMuted", musicMuted);
        root.put("paletteIndex", paletteIndex);
        root.put("breakingNews", breakingNews);
        root.put("timelineZoom", (double) timelineZoom);
        root.put("stickerX", (double) stickerX);
        root.put("stickerY", (double) stickerY);
        root.put("stickerScale", (double) stickerScale);
        if (narrationUri != null) root.put("narration", narrationUri.toString());
        // A muted narration has no active track, only the file kept aside. Saving just the active
        // one dropped it, so after a restore the second tap had nothing to bring back.
        if (savedNarration != null) root.put("narrationSaved", savedNarration.toString());
        if (musicUri != null) root.put("music", musicUri.toString());
        if (stickerUri != null) root.put("sticker", stickerUri.toString());
        org.json.JSONArray list = new org.json.JSONArray();
        for (int i = 0; i < clips.size(); i++) {
            org.json.JSONObject c = new org.json.JSONObject();
            c.put("uri", clips.get(i).toString());
            c.put("duration", i < clipDurations.size() ? clipDurations.get(i).longValue() : 0L);
            c.put("start", i < clipStarts.size() ? clipStarts.get(i).longValue() : 0L);
            c.put("zoom", i < clipZooms.size() ? (double) clipZooms.get(i).floatValue() : 1.0);
            c.put("rotation", i < clipRotations.size() ? (double) clipRotations.get(i).floatValue() : 0.0);
            c.put("brightness", i < clipBrightness.size() ? (double) clipBrightness.get(i).floatValue() : 0.0);
            c.put("contrast", i < clipContrast.size() ? (double) clipContrast.get(i).floatValue() : 0.0);
            c.put("saturation", i < clipSaturation.size() ? (double) clipSaturation.get(i).floatValue() : 0.0);
            c.put("filter", i < clipFilters.size() ? String.valueOf(clipFilters.get(i)) : "الأصلي");
            c.put("caption", i < clipCaptions.size() ? String.valueOf(clipCaptions.get(i)) : "");
            c.put("credit", i < clipCredits.size() ? String.valueOf(clipCredits.get(i)) : "");
            c.put("headline", i < clipHeadlines.size() ? String.valueOf(clipHeadlines.get(i)) : "");
            list.put(c);
        }
        root.put("clips", list);
        return root;
    }

    private String projectFileName() {
        String stamp = new java.text.SimpleDateFormat("yyyyMMdd-HHmm", java.util.Locale.US)
                .format(new java.util.Date());
        return PROJECT_PREFIX + stamp + ".json";
    }

    /** Writes the timeline to Download/World News, where an uninstall cannot reach it. */
    private void saveProject() {
        final String json;
        try {
            json = projectJson().toString(2);
        } catch (Exception error) {
            status("مقدرتش أجهّز المشروع: " + error.getMessage());
            return;
        }
        final String name = projectFileName();
        if (android.os.Build.VERSION.SDK_INT >= 29) {
            Uri target = null;
            try {
                android.content.ContentValues values = new android.content.ContentValues();
                values.put(android.provider.MediaStore.MediaColumns.DISPLAY_NAME, name);
                values.put(android.provider.MediaStore.MediaColumns.MIME_TYPE, "application/json");
                values.put(android.provider.MediaStore.MediaColumns.RELATIVE_PATH, PROJECT_FOLDER);
                values.put(android.provider.MediaStore.MediaColumns.IS_PENDING, 1);
                target = getContentResolver().insert(
                        android.provider.MediaStore.Downloads.EXTERNAL_CONTENT_URI, values);
                if (target == null) throw new java.io.IOException("الجهاز رفض مجلد التنزيلات");
                try (java.io.OutputStream out = getContentResolver().openOutputStream(target)) {
                    if (out == null) throw new java.io.IOException("مفيش مسار للكتابة");
                    out.write(json.getBytes(java.nio.charset.StandardCharsets.UTF_8));
                }
                values.clear();
                values.put(android.provider.MediaStore.MediaColumns.IS_PENDING, 0);
                getContentResolver().update(target, values, null, null);
                status("المشروع اتحفظ في التنزيلات: " + name + " (" + clips.size() + " مقاطع)");
                return;
            } catch (Exception error) {
                if (target != null) getContentResolver().delete(target, null, null);
                android.util.Log.i("WorldNewsEditor", "project save failed: " + error);
            }
        }
        status("مقدرتش أحفظ في التنزيلات على الجهاز ده. المشروع لسه في الذاكرة بس.");
    }

    /** Reads the newest saved project back into the editor. */
    private void openProject() {
        if (android.os.Build.VERSION.SDK_INT < 29) {
            status("فتح المشروع محتاج أندرويد 10 أو أحدث على الجهاز ده.");
            return;
        }
        Uri newest = null;
        String newestName = "";
        try (android.database.Cursor cursor = getContentResolver().query(
                android.provider.MediaStore.Downloads.EXTERNAL_CONTENT_URI,
                new String[]{android.provider.MediaStore.MediaColumns._ID,
                        android.provider.MediaStore.MediaColumns.DISPLAY_NAME},
                android.provider.MediaStore.MediaColumns.RELATIVE_PATH + " LIKE ? AND "
                        + android.provider.MediaStore.MediaColumns.DISPLAY_NAME + " LIKE ?",
                new String[]{"%" + PROJECT_FOLDER + "%", PROJECT_PREFIX + "%"},
                android.provider.MediaStore.MediaColumns.DATE_ADDED + " DESC")) {
            if (cursor != null && cursor.moveToFirst()) {
                long id = cursor.getLong(0);
                newestName = cursor.getString(1);
                newest = android.content.ContentUris.withAppendedId(
                        android.provider.MediaStore.Downloads.EXTERNAL_CONTENT_URI, id);
            }
        } catch (Exception error) {
            android.util.Log.i("WorldNewsEditor", "project lookup failed: " + error);
        }
        if (newest == null) {
            status("مفيش مشروع محفوظ في التنزيلات.");
            return;
        }
        String text;
        try (java.io.InputStream in = getContentResolver().openInputStream(newest)) {
            if (in == null) throw new java.io.IOException("مفيش قراءة للملف");
            java.io.ByteArrayOutputStream buffer = new java.io.ByteArrayOutputStream();
            byte[] chunk = new byte[8192];
            int read;
            while ((read = in.read(chunk)) > 0) buffer.write(chunk, 0, read);
            text = new String(buffer.toByteArray(), java.nio.charset.StandardCharsets.UTF_8);
        } catch (Exception error) {
            status("مقدرتش أقرا الملف " + newestName + ": " + error.getMessage());
            return;
        }
        try {
            applyProject(new org.json.JSONObject(text));
            // One line the harness can assert on: a tap that opens nothing and a tap that loads the
            // project look identical from the screen, and only one of them is a working reload.
            android.util.Log.i("WorldNewsEditor", "project opened: " + newestName
                    + " clips=" + clips.size());
        } catch (Exception error) {
            android.util.Log.i("WorldNewsEditor", "project open failed: " + error);
            status("الملف " + newestName + " مش مقروء: " + error.getMessage());
        }
    }

    private void applyProject(org.json.JSONObject root) {
        org.json.JSONArray list = root.optJSONArray("clips");
        clips.clear();
        clipDurations.clear();
        clipStarts.clear();
        clipZooms.clear();
        clipRotations.clear();
        clipBrightness.clear();
        clipContrast.clear();
        clipSaturation.clear();
        clipFilters.clear();
        clipCaptions.clear();
        clipCredits.clear();
        clipHeadlines.clear();
        int missing = 0;
        if (list != null) {
            for (int i = 0; i < list.length(); i++) {
                org.json.JSONObject c = list.optJSONObject(i);
                if (c == null) continue;
                String raw = c.optString("uri", "");
                if (raw.isEmpty()) continue;
                Uri uri = Uri.parse(raw);
                boolean readable = true;
                try (java.io.InputStream probe = getContentResolver().openInputStream(uri)) {
                    if (probe == null) readable = false;
                } catch (Exception error) {
                    readable = false;
                }
                if (!readable) { missing++; continue; }
                clips.add(uri);
                clipDurations.add(c.optLong("duration", 0L));
                clipStarts.add(c.optLong("start", 0L));
                clipZooms.add((float) c.optDouble("zoom", 1.0));
                clipRotations.add((float) c.optDouble("rotation", 0.0));
                clipBrightness.add((float) c.optDouble("brightness", 0.0));
                clipContrast.add((float) c.optDouble("contrast", 0.0));
                clipSaturation.add((float) c.optDouble("saturation", 0.0));
                clipFilters.add(c.optString("filter", "الأصلي"));
                clipCaptions.add(c.optString("caption", ""));
                clipCredits.add(c.optString("credit", ""));
                clipHeadlines.add(c.optString("headline", ""));
            }
        }
        outputW = root.optInt("outputW", outputW);
        outputH = root.optInt("outputH", outputH);
        cardVisible = root.optBoolean("cardVisible", cardVisible);
        transitionMs = root.optLong("transitionMs", transitionMs);
        clipTransitions.clear();
        org.json.JSONArray savedJoins = root.optJSONArray("clipTransitions");
        if (savedJoins != null) {
            for (int i = 0; i < savedJoins.length(); i++) clipTransitions.add(savedJoins.optLong(i, transitionMs));
        }
        musicGain = (float) root.optDouble("musicGain", musicGain);
        musicMuted = root.optBoolean("musicMuted", musicMuted);
        paletteIndex = root.optInt("paletteIndex", paletteIndex);
        breakingNews = root.optBoolean("breakingNews", breakingNews);
        timelineZoom = (float) root.optDouble("timelineZoom", timelineZoom);
        stickerX = (float) root.optDouble("stickerX", stickerX);
        stickerY = (float) root.optDouble("stickerY", stickerY);
        stickerScale = (float) root.optDouble("stickerScale", stickerScale);
        String narration = root.optString("narration", "");
        narrationUri = narration.isEmpty() ? null : Uri.parse(narration);
        String narrationSaved = root.optString("narrationSaved", "");
        savedNarration = narrationSaved.isEmpty() ? null : Uri.parse(narrationSaved);
        String music = root.optString("music", "");
        musicUri = music.isEmpty() ? null : Uri.parse(music);
        String sticker = root.optString("sticker", "");
        stickerUri = sticker.isEmpty() ? null : Uri.parse(sticker);
        selectedClip = clips.isEmpty() ? -1 : 0;
        applyStageSize();
        if (cardOverlay != null) cardOverlay.invalidate();
        renderClips();
        updateInfoLine();
        if (!clips.isEmpty()) showClip(0);
        status(missing == 0
                ? "المشروع رجع: " + clips.size() + " مقاطع."
                : "المشروع رجع بـ " + clips.size() + " مقاطع، و" + missing
                        + " مقطع مش موجود على الجهاز.");
    }

    private LinearLayout buildPreviewColumn() {
        LinearLayout column = new LinearLayout(this);
        column.setOrientation(LinearLayout.VERTICAL);
        column.setGravity(Gravity.CENTER_HORIZONTAL);

        FrameLayout frame = new StageFrame(this);
        previewFrame = frame;
        frame.addOnLayoutChangeListener((v, l, t, r, b, ol, ot, or_, ob) -> {
            int w = r - l, h = b - t;
            android.util.Log.i("WorldNewsEditor", "preview surface laid out " + w + "x" + h);
            if (w == 0 || h == 0) {
                status("المعاينة مالهاش مساحة على الشاشة دي.");
            }
        });
        attachStageGestures(frame);
        // The canvas is clearly lighter than the area outside the frame, so the edge of the video
        // reads at a glance. See CANVAS and OUTSIDE.
        frame.setBackgroundColor(CANVAS);
        // The player sits inside a clipping window: pinching scales the picture inside the window
        // instead of letting it spill over the card, which is what two fingers have to do.
        playerWindow = new FrameLayout(this);
        playerWindow.setClipChildren(true);
        playerWindow.setBackgroundColor(CANVAS);
        previewVideo = new VideoView(this);
        playerWindow.addView(previewVideo, new FrameLayout.LayoutParams(-1, -1));
        frame.addView(playerWindow, new FrameLayout.LayoutParams(-1, -1));
        previewStill = new ImageView(this);
        previewStill.setScaleType(ImageView.ScaleType.FIT_CENTER);
        previewStill.setVisibility(View.GONE);
        frame.addView(previewStill, new FrameLayout.LayoutParams(-1, -1));
        cardOverlay = new CardOverlayView();
        frame.addView(cardOverlay, new FrameLayout.LayoutParams(-1, -1));

        // No play button is drawn over the preview: his picture has none, and the one that was
        // here took every tap meant for the transport's play, so play looked dead.

        timeReadout = new TextView(this);

        LinearLayout frameHolder = new LinearLayout(this);
        previewHolder = frameHolder;
        frameHolder.setOrientation(LinearLayout.HORIZONTAL);
        frameHolder.setGravity(Gravity.CENTER);
        // Black around the picture, always: an empty project is a black screen with the clip in it,
        // and the card, when he adds one, is the only white thing on the stage.
        // Outside the frame is a different shade from the canvas, so the edge of the video reads
        // even when the picture inside is black too. His instruction, see FRAME_EDGE.
        frameHolder.setBackgroundColor(OUTSIDE);
        // AT_MOST inside a centred holder, so the stage measures to the project's shape.
        frameHolder.addView(frame, new LinearLayout.LayoutParams(-2, -2));
        // A concrete height for the holder, worked out from the screen width and a 16:9 canvas. A
        // wrap-content holder would have had no height at all on the first layout - the frame is
        // measured from the holder and the holder from the frame - and the stage would have opened
        // empty. This is the tallest a 16:9 frame can be at this width; applyStageSize then fits the
        // project's own ratio inside it.
        int stageHeight = Math.round(getResources().getDisplayMetrics().widthPixels * 9f / 16f);
        stageHeightPx = stageHeight;
        // The stage takes what is left, as he asked: the holder gets the leftover height and the
        // picture is centred inside it, so the extra space reads as the canvas around the picture
        // rather than a dead band between the transport and the timeline. The minimum keeps the
        // holder from collapsing on a short screen.
        frameHolder.setMinimumHeight(stageHeight);
        column.addView(frameHolder, new LinearLayout.LayoutParams(-1, 0, 1f));
        frameHolder.addOnLayoutChangeListener((v, l, t, r, b, ol, ot, or, ob) -> applyStageSize());


        LinearLayout transport = new LinearLayout(this);
        transport.setOrientation(LinearLayout.HORIZONTAL);
        transport.setGravity(Gravity.CENTER_VERTICAL);
        // CapCut's transport reads in one fixed order whatever the phone's language is: the timecode
        // at the left, play in the middle, and the quiet controls at the right. It was inheriting the
        // screen's RTL, so the time sat at the right and the order was mirrored.
        transport.setLayoutDirection(View.LAYOUT_DIRECTION_LTR);
        // Undo and redo sit in the transport row, as they do in his picture: quiet, at the leading
        // edge, with play alone in the middle and nothing crowding it.
        // The arrow characters rendered as a faint fallback shape and both buttons read as empty.
        // They are drawn as line art now, at the same weight as the tool icons.

        // The timecode lives in the transport row now, at the left, where CapCut puts it. It was on
        // its own line above the row, which cost a whole line of height and left the row looking
        // like it was missing its first element.
        transportTime = new TextView(this);
        transportTime.setText("00:00 / 00:00");
        transportTime.setTextColor(MUTED);
        transportTime.setTextSize(13);
        transportTime.setSingleLine(true);
        transportTime.setGravity(Gravity.LEFT | Gravity.CENTER_VERTICAL);
        transport.addView(transportTime, new LinearLayout.LayoutParams(-2, -2));

        TextView leftSpacer = new TextView(this);
        transport.addView(leftSpacer, new LinearLayout.LayoutParams(0, 1, 1f));

        Button playButton = new Button(this);
        // Play is the primary control in the transport: bigger than everything beside it, on the
        // accent, with the label that says what it does. The rest stay quiet so it reads first.
        playButton.setText("\u25B6");
        playButton.setAllCaps(false);
        playButton.setTextColor(DARK);
        playButton.setTextSize(20);
        playButton.setBackground(round(ACCENT, 12));
        playButton.setOnClickListener(v -> {
            togglePlay();
            playButton.setText(playing ? "\u25A0" : "\u25B6");
        });
        playButtonRef = playButton;
        LinearLayout.LayoutParams playPrimaryParams = new LinearLayout.LayoutParams(dp(96), dp(48));
        playPrimaryParams.setMargins(dp(6), 0, dp(6), 0);
        transport.addView(playButton, playPrimaryParams);

        TextView rightSpacer = new TextView(this);
        transport.addView(rightSpacer, new LinearLayout.LayoutParams(0, 1, 1f));

        FrameLayout undoWrap = new FrameLayout(this);
        undoWrap.setBackground(round(INERT, 8));
        undoWrap.addView(new ArrowIcon(false), new FrameLayout.LayoutParams(-1, -1));
        undoWrap.setOnClickListener(v -> undoStep());
        transport.addView(undoWrap, new LinearLayout.LayoutParams(dp(44), dp(32)));
        FrameLayout redoWrap = new FrameLayout(this);
        redoWrap.setBackground(round(INERT, 8));
        redoWrap.addView(new ArrowIcon(true), new FrameLayout.LayoutParams(-1, -1));
        redoWrap.setOnClickListener(v -> redoStep());
        LinearLayout.LayoutParams redoParams = new LinearLayout.LayoutParams(dp(44), dp(32));
        redoParams.setMargins(dp(6), 0, 0, 0);
        transport.addView(redoWrap, redoParams);

        // Fullscreen, where CapCut puts it: the last quiet control in the transport. A 16:9 canvas on
        // a portrait phone is exactly the case that earns it - the chrome hides and the picture takes
        // the screen, and the same button brings it back.
        Button fullscreen = new Button(this);
        fullscreen.setText("\u26F6");
        fullscreen.setAllCaps(false);
        fullscreen.setTextColor(MUTED);
        fullscreen.setTextSize(15);
        fullscreen.setBackground(round(INERT, 8));
        fullscreen.setContentDescription("ملء الشاشة");
        fullscreen.setOnClickListener(v -> toggleFullscreen());
        fullscreenButtonRef = fullscreen;
        LinearLayout.LayoutParams fullscreenParams = new LinearLayout.LayoutParams(dp(44), dp(32));
        fullscreenParams.setMargins(dp(6), 0, 0, 0);
        transport.addView(fullscreen, fullscreenParams);

        // The readout used to be the last child of the transport row, and at his window width the
        // row ran out of room: it showed «0 / 00:03» with the leading digits off the left edge. It
        // has its own line now, which is also where the reference puts the timecode.
        // The readout used to be the last child of the transport row, and at his window width the row
        // ran out of room: it showed «0 / 00:03» with the leading digits off the left edge. It has a
        // fixed place at the row's left now, and the row is taller than a 13sp line at his font scale
        // of 1.5, so the box cannot cut the bottom off a glyph.
        column.addView(transport, new LinearLayout.LayoutParams(-1, dp(44)));
        statusText = new TextView(this);
        statusText.setTextColor(MUTED);
        statusText.setTextSize(11);
        statusText.setGravity(Gravity.CENTER);
        // Same rule as the readout: the row follows the text, so a larger system font cannot clip it.
        column.addView(statusText, new LinearLayout.LayoutParams(-1, -2));
        updateInfoLine();
        return column;
    }

    private LinearLayout buildProperties() {
        LinearLayout panel = card();
        TextView head = new TextView(this);
        head.setText("الخصائص");
        head.setTextColor(WHITE);
        head.setTextSize(16);
        head.setGravity(Gravity.CENTER);
        panel.addView(head);

        LinearLayout tabs = new LinearLayout(this);
        tabs.setOrientation(LinearLayout.HORIZONTAL);
        final String[] tabNames = {"فيديو", "صوت", "حركة", "AI"};
        for (String name : tabNames) {
            Button b = new Button(this);
            b.setText(name);
            b.setAllCaps(false);
            b.setTextColor(WHITE);
            b.setTextSize(14);
            b.setBackground(round(INERT, 8));
            b.setOnClickListener(v -> renderPropTab(name));
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, dp(30), 1f);
            lp.setMargins(dp(2), dp(2), dp(2), dp(2));
            tabs.addView(b, lp);
        }
        panel.addView(tabs);

        propBody = new LinearLayout(this);
        propBody.setOrientation(LinearLayout.VERTICAL);
        panel.addView(propBody, new LinearLayout.LayoutParams(-1, 0, 1f));

        shareButton = new TextView(this);
        shareButton.setText("مشاركة الفيديو");
        shareButton.setTextColor(DARK);
        shareButton.setTextSize(15);
        shareButton.setGravity(Gravity.CENTER);
        shareButton.setBackground(round(GOLD, 8));
        shareButton.setVisibility(View.GONE);
        shareButton.setOnClickListener(v -> shareLastExport());
        panel.addView(shareButton, new LinearLayout.LayoutParams(-1, dp(34)));

        renderPropTab("فيديو");
        return panel;
    }

    /** The right panel body. Each tab holds only controls whose action exists right now. */
    private void renderPropTab(String tab) {
        if (propBody == null) return;
        propBody.removeAllViews();
        if ("فيديو".equals(tab)) {
            addGroupTitle("المقاس");
            LinearLayout ratioRow = new LinearLayout(this);
            ratioRow.setOrientation(LinearLayout.HORIZONTAL);
            for (int r = 0; r < RATIO_NAMES.length; r++) {
                final int index = r;
                Button ratioButton = new Button(this);
                ratioButton.setText(RATIO_NAMES[r]);
                ratioButton.setAllCaps(false);
                ratioButton.setTextColor(WHITE);
                ratioButton.setTextSize(13);
                ratioButton.setBackground(round(outputW == RATIO_SIZES[r][0] && outputH == RATIO_SIZES[r][1] ? GOLD : INERT, 8));
                ratioButton.setOnClickListener(v -> setRatio(index));
                LinearLayout.LayoutParams rp = new LinearLayout.LayoutParams(0, dp(28), 1f);
                rp.setMargins(dp(1), dp(1), dp(1), dp(1));
                ratioRow.addView(ratioButton, rp);
            }
            propBody.addView(ratioRow);
            addGroupTitle("التحويل");
            addStepper("المقاس", () -> nudgeZoom(0.1f), () -> nudgeZoom(-0.1f));
            addStepper("الدوران", () -> rotateSelected(15f), () -> rotateSelected(-15f));
            addGroupTitle("الضبط");
            addStepper("الإضاءة", () -> adjustSelected(0, 0.05f), () -> adjustSelected(0, -0.05f));
            addStepper("التضاد", () -> adjustSelected(1, 0.05f), () -> adjustSelected(1, -0.05f));
            addStepper("التشبع", () -> adjustSelected(2, 0.05f), () -> adjustSelected(2, -0.05f));
            addStepper("الحدّة", () -> nudgeExtra(0, 0.1f), () -> nudgeExtra(0, -0.1f));
            addStepper("التمويه الحافي", () -> nudgeExtra(1, 0.1f), () -> nudgeExtra(1, -0.1f));
            addStepper("حرارة اللون", () -> nudgeExtra(2, 0.1f), () -> nudgeExtra(2, -0.1f));
        } else if ("صوت".equals(tab)) {
            addGroupTitle("الصوت");
            addStepper("مستوى الموسيقى", () -> nudgeMusic(0.05f), () -> nudgeMusic(-0.05f));
            addPickRow("اختار الموسيقى", () -> pickAudio(2), musicUri == null ? "مفيش" : "متحددة");
            addPickRow("اختار التعليق", () -> pickAudio(1), narrationUri == null ? "مفيش" : "متحدد");
        } else if ("حركة".equals(tab)) {
            addGroupTitle("حركة المقطع");
            addPickRow("مقرّب 1.3x", () -> setZoomPreset(1.3f), "");
            addPickRow("طبيعي 1.0x", () -> setZoomPreset(1f), "");
            addPickRow("واسع 0.7x", () -> setZoomPreset(0.7f), "");
        } else {
            addGroupTitle("تحسين تلقائي");
            addPickRow("سينمائي", () -> applyCinematic(), "");
            addPickRow("تحسين تلقائي", () -> applyAutoEnhance(), "");
            addPickRow("افتح الشات", () -> showSection("الشات"), "");
        }
    }

    private void addGroupTitle(String text) {
        TextView title = new TextView(this);
        title.setText(text);
        title.setTextColor(MUTED);
        title.setTextSize(14);
        title.setPadding(0, dp(6), 0, dp(2));
        propBody.addView(title);
    }

    private void addStepper(String label, Runnable plus, Runnable minus) {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        TextView name = new TextView(this);
        name.setText(label);
        name.setTextColor(WHITE);
        name.setTextSize(14);
        row.addView(name, new LinearLayout.LayoutParams(0, dp(30), 1f));
        Button plusButton = new Button(this);
        plusButton.setText("+");
        plusButton.setAllCaps(false);
        plusButton.setTextColor(WHITE);
        plusButton.setTextSize(14);
        plusButton.setBackground(round(INERT, 8));
        plusButton.setOnClickListener(v -> plus.run());
        row.addView(plusButton, new LinearLayout.LayoutParams(dp(38), dp(28)));
        Button minusButton = new Button(this);
        minusButton.setText("−");
        minusButton.setAllCaps(false);
        minusButton.setTextColor(WHITE);
        minusButton.setTextSize(14);
        minusButton.setBackground(round(INERT, 8));
        minusButton.setOnClickListener(v -> minus.run());
        row.addView(minusButton, new LinearLayout.LayoutParams(dp(38), dp(28)));
        propBody.addView(row);
    }

    /** One place that changes the export size, so the chip, the preview and the request agree. */
    private void setRatio(int index) {
        if (index < 0 || index >= RATIO_SIZES.length) return;
        outputW = RATIO_SIZES[index][0];
        outputH = RATIO_SIZES[index][1];
        updateInfoLine();
        // The stage takes the project's shape, so a ratio change has to resize it here: waiting for
        // the column to lay out again left the picture in the old frame with the chip already new.
        applyStageSize();
        if (cardOverlay != null) cardOverlay.invalidate();
        renderPropTab("فيديو");
        status("المقاس بقى " + outputW + "×" + outputH + "، والتصدير هيكتب بالمقاس ده.");
    }

    private void cycleRatio() {
        for (int i = 0; i < RATIO_SIZES.length; i++) {
            if (RATIO_SIZES[i][0] == outputW && RATIO_SIZES[i][1] == outputH) {
                setRatio((i + 1) % RATIO_SIZES.length);
                return;
            }
        }
        setRatio(0);
    }

    private void nudgeZoom(float delta) {
        if (selectedClip < 0 || selectedClip >= clips.size()) { status("اختار مقطع الأول."); return; }
        pushHistory();
        clipZooms.set(selectedClip, Math.max(0.5f, Math.min(3f, clipZooms.get(selectedClip) + delta)));
        updateInfoLine();
        if (cardOverlay != null) cardOverlay.invalidate();
        status("المقاس " + String.format(Locale.US, "%.1f", clipZooms.get(selectedClip)) + "x");
    }

    /** «كل الانتقالات»: one length for every join, and the film's own value with it. */
    private void setTransition(long ms) {
        transitionMs = ms;
        clipTransitions.clear();
        status(ms <= 0L ? "بقى قطع بين المقاطع." : "الانتقال " + (ms / 1000.0) + " ثانية، والتصدير هيطبقه.");
    }

    /** The join after the selected clip, on its own. */
    private void setTransitionAfter(long ms) {
        if (selectedClip < 0 || selectedClip >= clips.size()) {
            status("اختار المقطع الأول، وبعدها الانتقال اللي بعده.");
            return;
        }
        while (clipTransitions.size() <= selectedClip) clipTransitions.add(transitionMs);
        clipTransitions.set(selectedClip, ms);
        android.util.Log.i("WorldNewsEditor", "clip transition: clip=" + (selectedClip + 1)
                + " ms=" + ms + " joins=" + java.util.Arrays.toString(transitionsForExport()));
        status("انتقال المقطع " + (selectedClip + 1) + " بقى "
                + (ms <= 0L ? "قطع" : (ms / 1000.0) + " ثانية") + ".");
    }

    /** The lengths the export gets: one per join, or empty when they are all the same. */
    private long[] transitionsForExport() {
        if (clipTransitions.isEmpty()) return new long[0];
        int joins = Math.max(0, clips.size() - 1);
        long[] out = new long[joins];
        for (int i = 0; i < joins; i++) {
            out[i] = i < clipTransitions.size() && clipTransitions.get(i) != null
                    ? clipTransitions.get(i) : transitionMs;
        }
        return out;
    }

    private void setZoomPreset(float value) {
        if (selectedClip < 0 || selectedClip >= clips.size()) { status("اختار مقطع الأول."); return; }
        pushHistory();
        clipZooms.set(selectedClip, value);
        updateInfoLine();
        status("الحركة بقت " + String.format(Locale.US, "%.1f", value) + "x");
    }

    private void nudgeExtra(int which, float delta) {
        if (selectedClip < 0 || selectedClip >= clips.size()) { status("اختار مقطع الأول."); return; }
        pushHistory();
        if (which == 0) clipSharpen.set(selectedClip, Math.max(0f, Math.min(2f, clipSharpen.get(selectedClip) + delta)));
        if (which == 1) clipVignette.set(selectedClip, Math.max(0f, Math.min(1f, clipVignette.get(selectedClip) + delta)));
        if (which == 2) clipWarmth.set(selectedClip, Math.max(-1f, Math.min(1f, clipWarmth.get(selectedClip) + delta)));
        status("الضبط اتطبق، والتصدير هيطبقه.");
    }

    private void nudgeMusic(float delta) {
        musicGain = Math.max(0f, Math.min(1f, musicGain + delta));
        status("مستوى الموسيقى " + Math.round(musicGain * 100) + "%");
    }

    private void applyCinematic() {
        if (clips.isEmpty()) { status("ضيف مقطع الأول."); return; }
        pushHistory();
        for (int i = 0; i < clips.size(); i++) {
            clipContrast.set(i, 1.08f);
            clipSaturation.set(i, 1.15f);
            clipWarmth.set(i, 0.3f);
        }
        status("سينمائي على كل المقاطع: تضاد وتشبع وحرارة.");
    }

    private void applyAutoEnhance() {
        if (clips.isEmpty()) { status("ضيف مقطع الأول."); return; }
        pushHistory();
        for (int i = 0; i < clips.size(); i++) {
            clipBrightness.set(i, 0.05f);
            clipContrast.set(i, 1.05f);
            clipSaturation.set(i, 1.1f);
            clipSharpen.set(i, 0.4f);
        }
        status("تحسين تلقائي على كل المقاطع.");
    }

    /**
     * One strip, the way his picture has it: a time line above, then a single row of the clip's own
     * thumbnails with the playhead drawn over it and a «+» tile at the end. The four labelled track
     * rows, the lock chips and the row of trim buttons are gone; trimming moved to a long press on
     * the clip, which opens a sheet, because his screen has no room for a button row under the strip.
     */
    /**
     * The filter row: one tile per filter, each showing what that filter does to a fixed sample
     * picture instead of to his clip. He asked for it in his own words - «حط صور تدل على شكل الفلتر
     * عامل ازاي من بره» - and CapCut's listing screenshots preview on fixed stills too.
     */
    private android.view.View buildFilterRow() {
        android.widget.HorizontalScrollView scroller = new android.widget.HorizontalScrollView(this);
        scroller.setHorizontalScrollBarEnabled(false);
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setPadding(0, 0, 0, 0);
        // Arabic names, the way a person says them; the engine's own name stays out of the tile.
        final String[] names = {"بدون", "eq", "hue", "curves", "vignette", "colorbalance"};
        final String[] labels = {"الأصلي", "تشبّع", "درجة اللون", "تباين", "إطار داكن", "حرارة"};
        for (String name : names) {
            String chosen = selectedClip >= 0 && selectedClip < clipFilters.size() ? clipFilters.get(selectedClip) : null;
            boolean selected = "بدون".equals(name) ? chosen == null : name.equals(chosen);

            LinearLayout tile = new LinearLayout(this);
            tile.setOrientation(LinearLayout.VERTICAL);
            tile.setGravity(Gravity.CENTER_HORIZONTAL);

            ImageView preview = new ImageView(this);
            preview.setScaleType(ImageView.ScaleType.CENTER_CROP);
            preview.setImageBitmap(filterSample());
            preview.setColorFilter(new android.graphics.ColorMatrixColorFilter(filterMatrix(name)));
            android.graphics.drawable.GradientDrawable box = new android.graphics.drawable.GradientDrawable();
            box.setCornerRadius(dp(8));
            box.setColor(0xFF101318);
            box.setStroke(selected ? dp(2) : dp(1), selected ? GOLD : EDGE);
            preview.setBackground(box);
            // 84dp: two filters side by side have to look different at arm's length.
            tile.addView(preview, new LinearLayout.LayoutParams(dp(84), dp(84)));

            int nameIndex = java.util.Arrays.asList(names).indexOf(name);
            TextView caption = new TextView(this);
            caption.setText(nameIndex >= 0 && nameIndex < labels.length ? labels[nameIndex] : name);
            caption.setTextColor(selected ? GOLD : MUTED);
            caption.setTextSize(10);
            caption.setGravity(Gravity.CENTER);
            caption.setSingleLine(true);
            caption.setEllipsize(android.text.TextUtils.TruncateAt.END);
            // A fixed width equal to the tile: a caption that wraps or is measured narrower shows a
            // stray letter at the edge, which is the defect he saw as «e».
            tile.addView(caption, new LinearLayout.LayoutParams(dp(84), -2));

            tile.setOnClickListener(v -> {
                setClipFilter("بدون".equals(name) ? null : name);
                showSection("تأثيرات");
            });
            LinearLayout.LayoutParams tileParams = new LinearLayout.LayoutParams(-2, -2);
            tileParams.setMargins(0, 0, dp(8), 0);
            row.addView(tile, tileParams);
        }
        scroller.addView(row, new android.widget.FrameLayout.LayoutParams(-2, -2));
        return scroller;
    }

    /**
     * The sample still the tiles show: one photograph from assets, decoded once, never a frame of
     * his video. The licence and the source page are in filter_sample_credit.txt beside it.
     */
    private android.graphics.Bitmap filterSample() {
        if (filterSample != null) return filterSample;
        try (java.io.InputStream in = getAssets().open("filter_sample.jpg")) {
            android.graphics.Bitmap loaded = android.graphics.BitmapFactory.decodeStream(in);
            if (loaded != null) {
                filterSample = loaded;
                return loaded;
            }
        } catch (Exception ignored) {
            // Falls through to the drawn sample below rather than leaving the row empty.
        }
        int width = 192, height = 192;
        android.graphics.Bitmap bitmap = android.graphics.Bitmap.createBitmap(width, height, android.graphics.Bitmap.Config.ARGB_8888);
        Canvas canvas = new Canvas(bitmap);
        android.graphics.Paint paint = new android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG);
        paint.setShader(new android.graphics.LinearGradient(0, 0, 0, height,
                new int[]{0xFF2F6FB8, 0xFF9FC6EA}, null, android.graphics.Shader.TileMode.CLAMP));
        canvas.drawRect(0, 0, width, height, paint);
        paint.setShader(null);
        paint.setColor(0xFFF7D774);
        canvas.drawCircle(width * 0.72f, height * 0.28f, height * 0.12f, paint);
        paint.setColor(0xFF35603F);
        canvas.drawRect(0, height * 0.66f, width, height, paint);
        paint.setColor(0xFFC98B6B);
        canvas.drawOval(new android.graphics.RectF(width * 0.12f, height * 0.40f, width * 0.42f, height * 0.80f), paint);
        paint.setColor(0xFFEDEDED);
        canvas.drawRect(width * 0.52f, height * 0.52f, width * 0.88f, height * 0.58f, paint);
        filterSample = bitmap;
        return bitmap;
    }

    /** What each filter does, as a colour matrix, so a tile shows the change without rendering. */
    private android.graphics.ColorMatrix filterMatrix(String name) {
        android.graphics.ColorMatrix matrix = new android.graphics.ColorMatrix();
        if ("eq".equals(name)) {
            matrix.setSaturation(1.45f);
            matrix.postConcat(contrast(1.12f));
        } else if ("hue".equals(name)) {
            matrix.setSaturation(1.2f);
            matrix.postConcat(new android.graphics.ColorMatrix(new float[]{
                    0.62f, 0.38f, 0f, 0f, 0f,
                    0.10f, 0.90f, 0f, 0f, 0f,
                    0f, 0.30f, 0.70f, 0f, 0f,
                    0f, 0f, 0f, 1f, 0f}));
        } else if ("curves".equals(name)) {
            matrix.postConcat(contrast(1.30f));
        } else if ("vignette".equals(name)) {
            matrix.setSaturation(0.92f);
            matrix.postConcat(contrast(1.06f));
        } else if ("colorbalance".equals(name)) {
            matrix.setScale(1.12f, 1.0f, 0.86f, 1f);
        }
        return matrix;
    }

    private android.graphics.ColorMatrix contrast(float amount) {
        float translate = (-0.5f * amount + 0.5f) * 255f;
        return new android.graphics.ColorMatrix(new float[]{
                amount, 0, 0, 0, translate,
                0, amount, 0, 0, translate,
                0, 0, amount, 0, translate,
                0, 0, 0, 1, 0});
    }

    /**
     * The time ruler. CapCut labels every two seconds at rest with a dot tick between the labels,
     * which is what its own listing screenshots show; the spacing is worked out from how much time
     * the strip is showing, so zooming out thins the labels out and zooming in brings a dot grid in.
     */
    /**
     * The one number the ruler and the strip both use. Zoom multiplies this and nothing else, so the
     * two cannot drift apart: a second is always this many pixels on both.
     */
    private float timelinePxPerSecond() {
        return dp(90) * Math.max(0.25f, timelineZoom);
    }

    /**
     * Half the visible strip. The content is padded by this much at both ends and the playhead is
     * fixed at the centre, so scrolling by exactly the time's pixel distance puts that time under
     * the line - zero at zero, and half a panel of empty timeline to the left to scrub back into.
     * One value: the padding, the content width and the scroll all read this.
     */
    private int timelineHalfPanel() {
        return timelineStripArea == null ? 0 : Math.max(0, timelineStripArea.getWidth() / 2);
    }

    /** Width of the ruler-and-clips content: the whole timeline at that scale, plus the two insets. */
    private int timelineContentWidth() {
        long total = Math.max(totalTimelineMs(), 1000L);
        return Math.round(total / 1000f * timelinePxPerSecond()) + timelineHalfPanel() * 2;
    }

    private final class RulerView extends View {
        private final android.graphics.Paint labelPaint = new android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG);
        private final android.graphics.Paint dotPaint = new android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG);
        /** The last geometry written to the log, so a redraw does not repeat the same line. */
        private String logged;
        // The ruler is the same picture every frame of a scroll: ticks, labels and dots only change
        // when the geometry does. Drawing it once into a bitmap turns a scroll frame from "measure
        // and draw every label" into one blit.
        private android.graphics.Bitmap cache;
        private String cacheKey;
        private long drawNanos;
        private int drawCount;

        RulerView(android.content.Context context) {
            super(context);
            labelPaint.setColor(MUTED);
            labelPaint.setTextSize(dp(10));
            dotPaint.setColor(0xFF5A6270);
        }

        @Override protected void onDraw(Canvas canvas) {
            super.onDraw(canvas);
            int width = getWidth();
            int height = getHeight();
            long total = totalTimelineMs();
            if (width <= 0 || height <= 0 || total <= 0) return;
            int inset = timelineHalfPanel();
            float pxPerSecond = timelinePxPerSecond();
            long[] steps = {1000L, 2000L, 5000L, 10000L, 15000L, 30000L, 60000L, 120000L};
            long step = steps[steps.length - 1];
            for (long candidate : steps) {
                if (pxPerSecond * (candidate / 1000f) >= dp(46)) { step = candidate; break; }
            }
            String geometry = "timeline ruler: pxPerSecond=" + pxPerSecond
                    + " insetPx=" + inset + " widthPx=" + width + " totalMs=" + total
                    + " stepMs=" + step + " contentPx=" + timelineContentWidth()
                    + " halfPanelPx=" + timelineHalfPanel();
            if (!geometry.equals(logged)) {
                logged = geometry;
                android.util.Log.i("WorldNewsEditor", geometry);
            }
            long startedAt = System.nanoTime();
            String key = width + "x" + height + "@" + total + "/" + pxPerSecond + "/" + inset + "/" + step;
            if (cache == null || !key.equals(cacheKey)) {
                if (cache != null) cache.recycle();
                cache = android.graphics.Bitmap.createBitmap(width, height,
                        android.graphics.Bitmap.Config.ARGB_8888);
                paintRuler(new Canvas(cache), width, height, total, inset, pxPerSecond, step);
                cacheKey = key;
            }
            canvas.drawBitmap(cache, 0f, 0f, null);
            // Measured, not asserted: the average cost of one ruler frame, logged every 60 draws so
            // the number in the report comes from the device rather than from my expectations.
            drawNanos += System.nanoTime() - startedAt;
            drawCount++;
            if (drawCount >= 20) {
                android.util.Log.i("WorldNewsEditor", "ruler draw: avg "
                        + (drawNanos / drawCount / 1000000f) + "ms over " + drawCount
                        + " frames, cached=" + (cache != null));
                drawNanos = 0;
                drawCount = 0;
            }
        }

        /** The ticks, labels and dots, drawn once per geometry into the cache bitmap. */
        private void paintRuler(Canvas canvas, int width, int height, long total,
                                int inset, float pxPerSecond, long step) {
            boolean dots = pxPerSecond * (step / 1000f) >= dp(92);
            float baseline = height - dp(3);
            for (long ms = 0; ms <= total; ms += step) {
                float x = inset + pxPerSecond * (ms / 1000f);
                if (x > width - inset + dp(2)) break;
                String text = timecode(ms);
                float textWidth = labelPaint.measureText(text);
                // No clamping: the inset already leaves room for half a label at each end, and
                // clamping was what made the end labels' centres disagree with their own ticks.
                canvas.drawText(text, x - textWidth / 2f, baseline, labelPaint);
                if (dots && ms + step <= total) {
                    float mid = inset + pxPerSecond * ((ms + step / 2f) / 1000f);
                    canvas.drawCircle(mid, baseline - dp(4), Math.max(1f, dp(1)), dotPaint);
                }
            }
        }
    }

    /**
     * THE RULE FOR EVERYTHING INSIDE THE STRIP: the strip is laid out LTR whatever the phone's
     * language is, so inside it use LEFT and RIGHT, never START and END. START and END mean the
     * reading edge, and in an Arabic app the reading edge is the left - the add tile was given
     * Gravity.END and landed exactly where it should not have, on top of the timeline's start.
     * Outside the strip the layout is the phone's own, and there START and END are correct.
     *
     * The second rule: time becomes pixels in one place only, timelinePxPerSecond(). The ruler, the
     * clip widths, the content width and the playhead all read it; nothing computes its own scale.
     */
    private android.view.View buildTimeline() {
        FrameLayout timelineFrame = new FrameLayout(this);
        timelineFrame.setBackground(round(CHROME, 10));

        LinearLayout column = new LinearLayout(this);
        column.setOrientation(LinearLayout.VERTICAL);
        column.setPadding(dp(10), dp(5), dp(10), dp(7));

        // The ruler and the clips are one piece of content inside one scroller: the same origin and
        // the same scroll offset, so a label always sits over the time it names. Two separate views
        // looked right at rest and drifted apart the moment the strip moved.
        // Four tracks, as he described the editor on the first day: video, text, audio, effects. The
        // labels live in a fixed gutter outside the scroller, so they stay put while the clips move -
        // a label that scrolls away is not a label. The scroller keeps the ruler and all four rows in
        // one piece of content, which is what keeps the playhead honest across them.
        LinearLayout trackRow = new LinearLayout(this);
        trackRow.setOrientation(LinearLayout.HORIZONTAL);
        trackRow.setLayoutDirection(View.LAYOUT_DIRECTION_LTR);

        LinearLayout trackLabels = new LinearLayout(this);
        trackLabels.setOrientation(LinearLayout.VERTICAL);
        trackLabels.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        trackLabels.addView(new View(this), new LinearLayout.LayoutParams(-1, dp(16)));
        String[] trackNames = {"فيديو", "نص", "صوت", "تأثيرات"};
        int[] trackHeights = {96, 34, 34, 34};
        for (int t = 0; t < trackNames.length; t++) {
            TextView label = new TextView(this);
            label.setText(trackNames[t]);
            label.setTextColor(MUTED);
            label.setTextSize(10);
            label.setGravity(Gravity.CENTER_VERTICAL);
            label.setPadding(dp(2), 0, dp(2), 0);
            trackLabels.addView(label, new LinearLayout.LayoutParams(-1, dp(trackHeights[t])));
        }
        trackRow.addView(trackLabels, new LinearLayout.LayoutParams(dp(46), -2));

        FrameLayout stripArea = new FrameLayout(this);
        timelineStripArea = stripArea;
        // Exact height, not wrap: the playhead inside is a match-parent child, and a match-parent
        // child inside a wrap-content parent measures to the whole available height - so the strip
        // area inflated to the full screen, the scroller centred the ruler and clips in the middle
        // of it, and the stage and transport row were pushed off the screen. 16 + 96 + 34*3 = 214.
        trackRow.addView(stripArea, new LinearLayout.LayoutParams(0, dp(214), 1f));

        timelineScroller = new android.widget.HorizontalScrollView(this);
        timelineScroller.setHorizontalScrollBarEnabled(false);
        timelineScroller.setFillViewport(true);

        LinearLayout content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        // Left to right whatever the phone's language is: a ruler that reads right to left and a
        // strip that lays out right to left cannot share one origin.
        content.setLayoutDirection(View.LAYOUT_DIRECTION_LTR);
        timelineContent = content;

        rulerView = new RulerView(this);
        content.addView(rulerView, new LinearLayout.LayoutParams(-1, dp(16)));

        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setLayoutDirection(View.LAYOUT_DIRECTION_LTR);
        row.setPadding(0, 0, 0, 0);
        clipRow = row;
        content.addView(row, new LinearLayout.LayoutParams(-1, dp(96)));
        // Empty rows are structure, not a defect: a track with nothing on it still says what could
        // go there, and it is where a text clip or a music bed will land when he adds one.
        for (int t = 0; t < 3; t++) {
            LinearLayout emptyTrack = new LinearLayout(this);
            emptyTrack.setOrientation(LinearLayout.HORIZONTAL);
            emptyTrack.setLayoutDirection(View.LAYOUT_DIRECTION_LTR);
            View rule = new View(this);
            rule.setBackgroundColor(EDGE);
            emptyTrack.addView(rule, new LinearLayout.LayoutParams(-1, dp(1)));
            content.addView(emptyTrack, new LinearLayout.LayoutParams(-1, dp(34)));
        }
        // The row keeps its 64dp of thumbnails and the content column is centred in the taller strip,
        // so the extra height reads as breathing room above and below the clips rather than a gap
        // under them.

        timelineScroller.addView(content, new FrameLayout.LayoutParams(-2, -2));
        FrameLayout.LayoutParams scrollerInStrip = new FrameLayout.LayoutParams(-1, -2);
        scrollerInStrip.gravity = Gravity.CENTER_VERTICAL;
        stripArea.addView(timelineScroller, scrollerInStrip);

        View playhead = new View(this);
        playheadView = playhead;
        playhead.setBackgroundColor(Color.rgb(255, 82, 82));
        FrameLayout.LayoutParams playheadParams = new FrameLayout.LayoutParams(dp(2), -1);
        // The line stands still and the strip moves under it, as in the reference. A line that
        // moved across the viewport could not be right once the content scrolls.
        playheadParams.gravity = Gravity.TOP | Gravity.CENTER_HORIZONTAL;
        stripArea.addView(playhead, playheadParams);

        // The add tile is fixed at the strip's end and outside the scrolling content: inside it, it
        // pushed every clip along by its own width, which is why zero and the first clip disagreed.
        timelineAddTile = new TextView(this);
        timelineAddTile.setText("+");
        timelineAddTile.setTextColor(WHITE);
        timelineAddTile.setTextSize(24);
        timelineAddTile.setGravity(Gravity.CENTER);
        timelineAddTile.setBackground(round(CHROME, 7));
        timelineAddTile.setOnClickListener(v -> openPicker());
        FrameLayout.LayoutParams addTileParams = new FrameLayout.LayoutParams(dp(48), dp(52));
        // RIGHT, not END: the activity is Arabic, so END resolves to the left edge and the tile
        // landed on top of the timeline's start.
        addTileParams.gravity = Gravity.RIGHT | Gravity.CENTER_VERTICAL;
        stripArea.addView(timelineAddTile, addTileParams);

        // The ruler is a fixed 16dp and the strip takes everything else, so the extra height the
        // timeline is given becomes thumbnails rather than a band of empty background.
        // As tall as its content: a ruler and four rows. The stage takes what is left over, which is
        // the right way round - the timeline's height is a fact about the timeline, not a share of
        // the screen.
        column.addView(trackRow, new LinearLayout.LayoutParams(-1, -2));
        // The half panel is only known once the strip area has a width, so the geometry is applied
        // again the first time it lays out.
        final int[] lastStripWidth = {0};
        stripArea.addOnLayoutChangeListener((v, l, t, r, b3, ol, ot, orr, ob) -> {
            int width = r - l;
            if (width != lastStripWidth[0]) {
                lastStripWidth[0] = width;
                renderClips();
                paintPlayhead();
            }
        });

        // The overlay layer's own row sits UNDER the main strip, as he described it: the picture
        // track first, then whatever is laid over it.
        overlayRow = new LinearLayout(this);
        overlayRow.setOrientation(LinearLayout.HORIZONTAL);
        overlayRow.setGravity(Gravity.CENTER_VERTICAL);
        overlayRow.setVisibility(View.GONE);
        LinearLayout.LayoutParams overlayParams = new LinearLayout.LayoutParams(-1, dp(34));
        overlayParams.setMargins(0, dp(4), 0, 0);
        column.addView(overlayRow, overlayParams);
        // Wrap, not match: a match-parent column inside a wrap-content frame measures against a
        // height the frame does not have yet, and it took the whole screen - which pushed the stage
        // and the transport off the top of the layout entirely.
        timelineFrame.addView(column, new FrameLayout.LayoutParams(-1, -2));
        return timelineFrame;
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

    /** The last file the picker handed over, and when: used only to drop a double-fired intent. */
    private Uri lastPickUri;
    private long lastPickAt;

    private void addClip(Uri uri, int flags) {
        if (uri == null) return;
        // A picker can hand the same intent back twice in the same second; that repeat is dropped.
        // Adding the same file again on purpose is kept: the timeline is a list of clips, not a set
        // of files, and two entries of one file have to export as two clips.
        long now = System.currentTimeMillis();
        if (uri.equals(lastPickUri) && now - lastPickAt < 1000L) return;
        lastPickUri = uri;
        lastPickAt = now;
        try {
            if ((flags & Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION) != 0) {
                getContentResolver().takePersistableUriPermission(uri, Intent.FLAG_GRANT_READ_URI_PERMISSION);
            }
        } catch (SecurityException ignored) { }
        addClipToTimeline(uri);
    }

    /**
     * The only place a clip is added. Every per-clip list is appended here in the same order, so the
     * caption, headline, duration, zoom, filter, rotation and adjustment lists can never drift out
     * of step with the media list no matter which path produced the clip.
     */
    private void addClipToTimeline(Uri uri) {
        if (uri == null) return;
        clips.add(uri);
        clipDurations.add(0L);
        clipStarts.add(0L);
        clipZooms.add(1f);
        clipFilters.add(null);
        clipRotations.add(0f);
        clipBrightness.add(0f);
        clipContrast.add(1f);
        clipSaturation.add(1f);
        clipSharpen.add(0f);
        clipVignette.add(0f);
        clipWarmth.add(0f);
        clipCaptions.add("");
        clipHeadlines.add("");
        clipCredits.add("");
    }

    /** Safety net: pad every per-clip list up to the media list before anything reads them. */
    private void normaliseClipLists() {
        int size = clips.size();
        while (clipDurations.size() < size) clipDurations.add(0L);
        while (clipStarts.size() < size) clipStarts.add(0L);
        while (clipZooms.size() < size) clipZooms.add(1f);
        while (clipFilters.size() < size) clipFilters.add(null);
        while (clipRotations.size() < size) clipRotations.add(0f);
        while (clipBrightness.size() < size) clipBrightness.add(0f);
        while (clipContrast.size() < size) clipContrast.add(1f);
        while (clipSaturation.size() < size) clipSaturation.add(1f);
        while (clipSharpen.size() < size) clipSharpen.add(0f);
        while (clipVignette.size() < size) clipVignette.add(0f);
        while (clipWarmth.size() < size) clipWarmth.add(0f);
        while (clipCaptions.size() < size) clipCaptions.add("");
        while (clipHeadlines.size() < size) clipHeadlines.add("");
        while (clipCredits.size() < size) clipCredits.add("");
        while (clipPanX.size() < size) clipPanX.add(0f);
        while (clipPanY.size() < size) clipPanY.add(0f);
    }

    /**
     * The MIME type of a clip, including the ones this app writes itself. A generated sample clip,
     * and anything handed in as a file path, has no content-resolver type at all, so the preview
     * read it as a still picture: the player stayed hidden and play had nothing to start. That is
     * why the picture never moved while the playhead did.
     */
    private String getTypeFor(Uri uri) {
        if (uri == null) return null;
        String type = null;
        try {
            type = getContentResolver().getType(uri);
        } catch (Exception ignored) {
            // A file uri has no provider behind it; the extension below is the answer.
        }
        if (type != null && type.startsWith("video/")) return type;
        String name = uri.getLastPathSegment();
        if (name == null) return type;
        String lower = name.toLowerCase(Locale.US);
        if (lower.endsWith(".mp4") || lower.endsWith(".m4v") || lower.endsWith(".mov")
                || lower.endsWith(".webm") || lower.endsWith(".mkv") || lower.endsWith(".3gp")) {
            return "video/mp4";
        }
        return type;
    }

    /** Shows one clip in the preview. The clip that just landed is the one that must be shown. */
    private void showClip(int index) {
        // The tool row follows the selection, so it is rebuilt whenever the selected clip changes.
        refreshTools();
        if (clips.isEmpty() || index < 0 || index >= clips.size()) return;
        Uri uri = clips.get(index);
        String type = getTypeFor(uri);
        boolean video = type != null && type.startsWith("video/");
        previewStill.setVisibility(video ? View.GONE : View.VISIBLE);
        previewVideo.setVisibility(video ? View.VISIBLE : View.GONE);
        if (video) {
            // seekTo before preparation is dropped by VideoView, which is one reason the preview
            // sat on a black first frame. Seek in the prepared callback instead.
            previewVideo.setOnPreparedListener(mp -> {
                previewVideo.seekTo(1);
                // The surface's own size at the moment it prepares, not the frame's: a surface that
                // prepares at zero size never delivers a frame and reports no error at all.
                if (mp.getVideoWidth() > 0 && mp.getVideoHeight() > 0) {
                    videoAspect = mp.getVideoWidth() / (float) mp.getVideoHeight();
                    applyZoom();
                }
                android.util.Log.i("WorldNewsEditor", "preview ready: " + mp.getVideoWidth() + "x"
                        + mp.getVideoHeight() + " duration=" + mp.getDuration() + "ms surface="
                        + previewVideo.getWidth() + "x" + previewVideo.getHeight());
            });
            previewVideo.setOnErrorListener((mp, what, extra) -> {
                android.util.Log.w("WorldNewsEditor", "preview failed what=" + what + " extra=" + extra);
                status("المعاينة مش قادرة تشغل المقطع ده. التصدير لسه شغال.");
                return true;
            });
            // Exactly what the player is handed, and whether the app may read it: a permission
            // refusal and a codec refusal both arrive as MediaPlayer error 1, so the source has to
            // be on the record before the player sees it.
            String scheme = uri.getScheme();
            boolean fileExists = true;
            boolean fileReadable = true;
            if ("file".equals(scheme) && uri.getPath() != null) {
                java.io.File source = new java.io.File(uri.getPath());
                fileExists = source.exists();
                fileReadable = source.canRead();
            }
            android.util.Log.i("WorldNewsEditor", "player source: " + uri + " scheme=" + scheme
                    + " exists=" + fileExists + " canRead=" + fileReadable);
            previewVideo.setVideoURI(uri);
        } else {
            previewStill.setImageURI(uri);
        }
        cardOverlay.invalidate();
    }

    private void showFirst() { showClip(0); }

    /** Previous and next move the selection, which is what the preview follows. */
    /** Hiding the card exports the clips on their own, so this is a real switch, not a preview toggle. */
    private void toggleCardVisible() {
        cardVisible = !cardVisible;
        // The overlay stays drawn either way: with no card it is the layer that places the picture
        // inside the stage, so hiding the view left the stage empty instead of showing the clip.
        if (cardOverlay != null) {
            cardOverlay.setVisibility(View.VISIBLE);
            cardOverlay.invalidate();
        }
        status(cardVisible ? "الكارت ظاهر في التصدير." : "الكارت مقفول: التصدير هيطلع المقاطع من غير كارت.");
    }

    private void toggleLock(int track) {
        if (track == 0) videoLocked = !videoLocked;
        else if (track == 1) textLocked = !textLocked;
        else if (track == 2) audioLocked = !audioLocked;
        else effectsLocked = !effectsLocked;
        boolean locked = track == 0 ? videoLocked : track == 1 ? textLocked : track == 2 ? audioLocked : effectsLocked;
        status(locked ? "المسار مقفول: التعديل عليه ممنوع." : "المسار مفتوح للتعديل.");
    }

    /** A2 is the music bed and A1 the narration, so muting one really removes it from the export. */
    private void toggleTrackMute(int track) {
        if (track == 2) {
            musicMuted = !musicMuted;
            if (musicMuted) {
                musicGainBeforeMute = musicGain;
                musicGain = 0f;
                status("الموسيقى مقفولة، مش هتطلع في التصدير.");
            } else {
                musicGain = musicGainBeforeMute;
                status("الموسيقى رجعت.");
            }
        } else if (track == 3) {
            // Both null is the only case with nothing to toggle: after a mute, narrationUri is null
            // and savedNarration holds the file, so testing narrationUri alone made the second tap
            // a dead end that could never restore it.
            if (narrationUri == null && savedNarration == null) {
                status("مفيش تعليق صوتي متحدد.");
                return;
            }
            if (savedNarration == null) {
                savedNarration = narrationUri;
                narrationUri = null;
                android.util.Log.i("WorldNewsEditor", "mute toggle: narration muted, saved=" + savedNarration);
                status("التعليق مقفول، مش هيطلع في التصدير.");
            } else {
                narrationUri = savedNarration;
                savedNarration = null;
                android.util.Log.i("WorldNewsEditor", "mute toggle: narration restored, uri=" + narrationUri);
                status("التعليق رجع.");
            }
        } else {
            status("المسار ده مش صوتي.");
        }
    }

    private void stepClip(int delta) {
        if (clips.isEmpty()) return;
        int next = Math.max(0, Math.min(clips.size() - 1, (selectedClip < 0 ? 0 : selectedClip) + delta));
        selectedClip = next;
        renderClips();
        renderMediaCards();
        showClip(next);
        status("المقطع " + (next + 1) + " من " + clips.size());
    }

    /** The harness hands the editor a narration track, so the mute control has something to mute. */
    public void harnessLoadNarration() {
        try {
            java.io.File folder = getExternalFilesDir(null);
            java.io.File track = folder == null ? null : new java.io.File(folder, "ready-narration.wav");
            if (track == null || !track.isFile()) {
                android.util.Log.i("WorldNewsEditor", "harness narration: no track in the app folder");
                return;
            }
            narrationUri = Uri.fromFile(track);
            savedNarration = null;
            android.util.Log.i("WorldNewsEditor", "harness narration: loaded " + track.getAbsolutePath());
            showSection("صوتيات");
        } catch (Throwable error) {
            android.util.Log.i("WorldNewsEditor", "harness narration failed: " + error);
        }
    }

    /** The height the tab bar and the navigation bar take at the bottom of the screen. */
    /** Just the navigation bar, which the sheet has to clear as well as the tool row. */
    private int systemNavInset() {
        try {
            if (android.os.Build.VERSION.SDK_INT >= 23) {
                android.view.WindowInsets insets = getWindow().getDecorView().getRootWindowInsets();
                if (insets != null) return insets.getStableInsetBottom();
            }
        } catch (Throwable ignored) {
        }
        return 0;
    }

    /** The tool row and the navigation bar together. */
    private int bottomInset() {
        return dp(96) + systemNavInset();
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
        // The real timeline total, not five seconds per clip: with the fake number, lengthening a
        // clip changed nothing on screen and read as a broken trim.
        long totalMs = clips.isEmpty() ? 0L : totalTimelineMs();
        long seconds = Math.max(0L, totalMs / 1000L);
        long nowSeconds = Math.max(0L, playheadMs / 1000L);
        String shown = String.format(Locale.US, "%02d:%02d", nowSeconds / 60, nowSeconds % 60)
                + " / " + String.format(Locale.US, "%02d:%02d", seconds / 60, seconds % 60);
        if (timeReadout != null) timeReadout.setText(shown);
        if (transportTime != null) transportTime.setText(shown);
        if (timeStartLabel != null) timeStartLabel.setText("00:00");
        if (timeEndLabel != null) {
            timeEndLabel.setText(String.format(Locale.US, "%02d:%02d", seconds / 60, seconds % 60));
        }
        if (rulerView != null) rulerView.invalidate();
    }

    private long clipDurationMs(int index) {
        long ms = index < clipDurations.size() ? clipDurations.get(index) : 0L;
        return ms > 0L ? ms : 5000L;
    }

    private long totalTimelineMs() {
        long total = 0L;
        for (int i = 0; i < clips.size(); i++) total += clipDurationMs(i);
        return Math.max(1000L, total);
    }

    private String clipName(int index) {
        Uri uri = clips.get(index);
        String last = uri == null ? null : uri.getLastPathSegment();
        if (last == null) return "مقطع " + (index + 1);
        int slash = last.lastIndexOf('/');
        if (slash >= 0) last = last.substring(slash + 1);
        int dot = last.lastIndexOf('.');
        if (dot > 0) last = last.substring(0, dot);
        if (last.length() > 14) last = last.substring(0, 14);
        return last.isEmpty() ? "مقطع " + (index + 1) : last;
    }

    private static String timecode(long ms) {
        long seconds = Math.max(0L, ms / 1000L);
        return String.format(Locale.US, "%02d:%02d", seconds / 60, seconds % 60);
    }

    /** Moves the existing line and rewrites the clock. It never re-inflates the timeline. */
    private void paintPlayhead() {
        long total = totalTimelineMs();
        // The line is fixed at the centre, so the content is what moves: the same scale that sizes
        // the clips says how far to scroll to bring this time under the line.
        if (timelineScroller != null) {
            int x = Math.round(playheadMs / 1000f * timelinePxPerSecond());
            if (timelineScroller.getScrollX() != x) {
                timelineScroller.scrollTo(x, 0);
                android.util.Log.i("WorldNewsEditor", "timeline playhead: ms=" + playheadMs
                        + " scrollX=" + timelineScroller.getScrollX() + " expectPx=" + x
                        + " halfPanelPx=" + timelineHalfPanel());
            }
        }
        if (playheadView != null) playheadView.setTranslationX(0f);
        if (transportTime != null) transportTime.setText(timecode(playheadMs) + " / " + timecode(total));
    }

    private void togglePlay() {
        if (clips.isEmpty()) {
            status("ضيف مقطع الأول.");
            return;
        }
        if (playing) {
            playing = false;
            tickHandler.removeCallbacks(tickRunnable);
            if (previewVideo != null && previewVideo.isPlaying()) previewVideo.pause();
            if (playButtonRef != null) playButtonRef.setText("\u25B6");
            return;
        }
        if (playheadMs >= totalTimelineMs()) playheadMs = 0L;
        playing = true;
        // The picture has to move, not only the playhead: the transport used to animate the line
        // while the preview stayed on its first frame, which reads as "press play and nothing runs".
        if (previewVideo != null && previewVideo.getVisibility() == View.VISIBLE) {
            if (!previewVideo.isPlaying()) {
                previewVideo.seekTo((int) Math.max(0L, playheadMs));
                previewVideo.start();
            }
            android.util.Log.i("WorldNewsEditor", "play pressed: visible="
                    + (previewVideo.getVisibility() == View.VISIBLE) + " size="
                    + previewVideo.getWidth() + "x" + previewVideo.getHeight()
                    + " playing=" + previewVideo.isPlaying() + " position="
                    + previewVideo.getCurrentPosition());
        } else {
            android.util.Log.w("WorldNewsEditor", "play pressed with no player on screen: visible="
                    + (previewVideo != null && previewVideo.getVisibility() == View.VISIBLE)
                    + " clips=" + clips.size());
        }
        tickHandler.post(tickRunnable);
    }

    /**
     * A sample clip that is a real video with sound, generated on the device by the same ffmpeg the
     * export uses. A still image cannot be a clip: the engine reads a duration from the media, and a
     * PNG has none, so the export died before it wrote a frame.
     */
    private void addStarterClip() {
        final File dir = new File(getCacheDir(), "starter");
        final File file = new File(dir, "starter-clip.mp4");
        if (file.exists() && file.length() > 4096) {
            attachStarterClip(file);
            return;
        }
        status("بجهّز مقطع العيّنة…");
        new Thread(() -> {
            String failure = null;
            try {
                if (!dir.exists() && !dir.mkdirs()) throw new java.io.IOException("no cache dir");
                String command = "-y -f lavfi -i testsrc=size=1920x1080:rate=30:duration=3"
                        + " -f lavfi -i sine=frequency=440:sample_rate=48000:duration=3"
                        + " -c:v libx264 -preset ultrafast -pix_fmt yuv420p -c:a aac -shortest "
                        + file.getAbsolutePath();
                com.arthenica.ffmpegkit.FFmpegSession session =
                        com.arthenica.ffmpegkit.FFmpegKit.execute(command);
                if (!com.arthenica.ffmpegkit.ReturnCode.isSuccess(session.getReturnCode())) {
                    failure = "ffmpeg " + session.getReturnCode();
                }
            } catch (Throwable error) {
                // Error, not only Exception: a missing ffmpeg library throws UnsatisfiedLinkError,
                // and that must cost the sample clip rather than the whole screen.
                failure = error.getClass().getSimpleName();
            }
            final String problem = failure;
            runOnUiThread(() -> {
                if (problem != null || !file.exists() || file.length() < 4096) {
                    status("مقدرتش أجهّز مقطع العيّنة" + (problem == null ? "." : ": " + problem));
                    return;
                }
                attachStarterClip(file);
            });
        }).start();
    }

    private void attachStarterClip(File file) {
        addClipToTimeline(Uri.fromFile(file));
        int index = clips.size() - 1;
        clipDurations.set(index, 3000L);
        selectedClip = index;
        playheadMs = 0L;
        renderClips();
        updateTimeReadout();
        showClip(selectedClip);
        paintPlayhead();
        // No permanent sentence here: the strip already shows the clip and its length.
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
                headline,
                lowerThird, ticker, output, outputW, outputH, defaultClipSeconds, musicGain, breakingNews, paletteIndex,
                buildClipSpecs())
                .withTransition(transitionMs)
                .withTransitions(transitionsForExport())
                .withSegmentCaptions(new ArrayList<>(clipCaptions))
                .withSegmentHeadlines(new ArrayList<>(clipHeadlines))
                .withSegmentCredits(new ArrayList<>(clipCredits))
                .withCardVisible(cardVisible)
                .withSticker(stickerUri, stickerX, stickerY, stickerScale)
                .withBlend(blendLayerClip >= 0 && blendLayerClip < clips.size()
                        ? clips.get(blendLayerClip) : null, blendMode, 0.6f);

        exporting = true;
        // One line that says exactly what the engine was asked to draw: without it, "the logo is
        // missing from the file" is a guess about which of three paths went wrong.
        android.util.Log.i("WorldNewsEditor", "export request card=" + request.isCardVisible()
                + " sticker=" + request.getStickerUri() + " scale=" + request.getStickerScale()
                + " transition=" + request.getTransitionMs()
                + " credits=" + request.getSegmentCredits()
                + " captions=" + request.getSegmentCaptions());
        status("جارٍ التصدير… 0%");
        final EditorCardOverlay fallbackOverlay = new EditorCardOverlay();
        final VideoExportEngineCoordinator running = new VideoExportEngineCoordinator(
                new FfmpegVideoExportEngine(this),
                new Media3VideoExportEngine(this, durationsUs -> fallbackOverlay));
        running.export(request, new VideoExportEngine.Listener() {
            @Override public void onProgress(int percent) {
                status("جارٍ التصدير… " + percent + "%");
                // A video order speaks in the chat, not only in the status bar: the wait is the part
                // he cannot see, and silence reads as "it did nothing".
                if (videoOrderInChat && percent >= 25 && percent / 25 != videoChatPercent / 25) {
                    videoChatPercent = percent;
                    final int shown = percent;
                    runOnUiThread(() -> chatProgress("الرندر", "تصدير", 80 + (int) (shown * 0.2f)));
                }
            }

            @Override public void onCompleted(File file) {
                exporting = false;
                lastExportUri = publishToGallery(file);
                boolean fellBack = running.lastExportUsedFallback();
                android.util.Log.i("WorldNewsEditor", "export engine fallback=" + fellBack
                        + " file=" + (file == null ? "none" : file.getName()));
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
                if (videoOrderInChat) {
                    videoOrderInChat = false;
                    videoOrderRunning = false;
                    chatVideoReady(file);
                }
            }

            @Override public void onError(Exception error) {
                exporting = false;
                status(exportFailure(error));
                if (videoOrderInChat) {
                    videoOrderInChat = false;
                    videoOrderRunning = false;
                    android.util.Log.i("WorldNewsEditor", "video order failed: render: "
                            + (error == null ? "none" : error.getClass().getName() + ": " + error.getMessage()));
                    chatAppend(exportFailure(error));
                }
            }
        });
    }

    /**
     * An Arabic sentence he can act on, with the engine's own words kept after it so the cause is
     * never hidden. The technical part is isolated with bidi controls so it cannot reorder the
     * Arabic around it.
     */
    private String exportFailure(Throwable error) {
        String name = error == null ? "" : error.getClass().getSimpleName();
        String message = error == null || error.getMessage() == null ? "" : error.getMessage();
        String all = (name + " " + message).toLowerCase(Locale.US);
        String arabic;
        if (all.contains("no space") || all.contains("enospc")) {
            arabic = "فشل التصدير: مفيش مساحة كفاية على الهاتف.";
        } else if (all.contains("permission") || all.contains("eacces")) {
            arabic = "فشل التصدير: التطبيق مش قادر يكتب الملف.";
        } else if (all.contains("memory")) {
            arabic = "فشل التصدير: الذاكرة مش كفاية للمقاس ده.";
        } else if (all.contains("codec") || all.contains("decoder")) {
            arabic = "فشل التصدير: المشغّل مش قادر يفك ترميز المقطع.";
        } else {
            arabic = "فشل التصدير: المحرّك وقف قبل ما يكتب الملف.";
        }
        String detail = message.isEmpty() ? name : name + ": " + message;
        if (detail.isEmpty()) return arabic;
        return arabic + " التفاصيل: \u2066" + detail + "\u2069";
    }

    private final android.os.Handler statusHandler =
            new android.os.Handler(android.os.Looper.getMainLooper());

    private void status(String text) {
        android.util.Log.i("WorldNewsEditor", text);
        if (statusText == null) return;
        statusText.setTextColor(text.startsWith("فشل") ? RED : MUTED);
        statusText.setText(text);
        // The line clears itself. His picture has no permanent sentence under the transport, and a
        // message that stays on screen reads as part of the layout instead of as a reply.
        statusHandler.removeCallbacksAndMessages(null);
        statusHandler.postDelayed(() -> {
            if (statusText != null) statusText.setText("");
        }, 4500);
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
        // A Button's default padding is wider than a rail entry, and it clips the label away
        // entirely. Strip it so the text has the whole narrow column to itself.
        button.setPadding(dp(2), 0, dp(2), 0);
        button.setMinWidth(0);
        button.setMinimumWidth(0);
        button.setMinHeight(0);
        button.setMinimumHeight(0);
        button.setIncludeFontPadding(false);
        button.setSingleLine(false);
        button.setGravity(Gravity.CENTER);
        return button;
    }

    private GradientDrawable round(int color, int radiusDp) {
        GradientDrawable drawable = new GradientDrawable();
        drawable.setColor(color);
        drawable.setCornerRadius(dp(radiusDp));
        return drawable;
    }

    /**
     * A soft accent halo behind a view, plus a lit body inside it. The halo is a radial gradient at
     * low alpha, so it reads as light rather than as a border, and only primary actions get one.
     */
    private Drawable glowBg(int color, int radiusDp) {
        GradientDrawable halo = new GradientDrawable();
        halo.setShape(GradientDrawable.RECTANGLE);
        halo.setCornerRadius(dp(radiusDp + 10));
        halo.setGradientType(GradientDrawable.RADIAL_GRADIENT);
        halo.setGradientRadius(dp(radiusDp + 26));
        halo.setGradientCenter(0.5f, 0.5f);
        halo.setColors(new int[]{withAlpha(color, 210), withAlpha(color, 90), withAlpha(color, 26), withAlpha(color, 0)});
        GradientDrawable lit = new GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM,
                new int[]{lighten(color, 0.24f), color});
        lit.setCornerRadius(dp(radiusDp));
        LayerDrawable layers = new LayerDrawable(new Drawable[]{halo, lit});
        layers.setLayerInset(1, dp(6), dp(5), dp(6), dp(5));
        return layers;
    }

    private static int withAlpha(int color, int alpha) {
        return (color & 0x00FFFFFF) | (alpha << 24);
    }

    private static int lighten(int color, float amount) {
        int r = Math.min(255, Math.round(Color.red(color) + 255 * amount));
        int g = Math.min(255, Math.round(Color.green(color) + 255 * amount));
        int b = Math.min(255, Math.round(Color.blue(color) + 255 * amount));
        return Color.rgb(r, g, b);
    }

    /** Press lift: the control dips a little under the finger instead of flashing a colour. */
    private void pressFx(View view) {
        view.setOnTouchListener((v, event) -> {
            if (event.getActionMasked() == MotionEvent.ACTION_DOWN) {
                v.animate().scaleX(0.95f).scaleY(0.95f).setDuration(80).start();
            } else if (event.getActionMasked() == MotionEvent.ACTION_UP
                    || event.getActionMasked() == MotionEvent.ACTION_CANCEL) {
                v.animate().scaleX(1f).scaleY(1f).setDuration(140).start();
            }
            return false;
        });
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    @Override
    protected void onDestroy() {
        // A recogniser left running holds the microphone after the screen is gone.
        if (voice != null) {
            try {
                voice.cancel();
                voice.destroy();
            } catch (Exception ignored) {
                // Nothing to recover here; the activity is going away.
            }
            voice = null;
        }
        super.onDestroy();
    }

    private void trimSelected(long deltaMs) {
        if (videoLocked) {
            status("مسار الفيديو مقفول. افتحه من علامة القفل في التايم لاين.");
            return;
        }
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
        updateTimeReadout();
        status("مدة المقطع " + (next / 1000L) + " ثانية، والتصدير هيقف عندها.");
    }

    private void moveStart(long deltaMs) {
        if (videoLocked) {
            status("مسار الفيديو مقفول. افتحه من علامة القفل في التايم لاين.");
            return;
        }
        if (selectedClip < 0 || selectedClip >= clips.size()) {
            status("اختار مقطع من التايم لاين الأول.");
            return;
        }
        pushHistory();
        long next = Math.max(0L, Math.min(300000L, clipStarts.get(selectedClip) + deltaMs));
        clipStarts.set(selectedClip, next);
        status("المقطع بيبدأ من " + (next / 1000L) + " ثانية جوه الملف، والتصدير هياخد من هنا.");
    }

    /**
     * The picture on the stage is an object, not a picture in a frame: one finger drags it anywhere,
     * two fingers resize it, and the selection outline follows it. This is what he asked for by name
     * - «مش عارف أمسك الصورة أكبرها» - so the gesture lives on the stage itself.
     */
    private void attachStageGestures(View target) {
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
                        applyZoom();
                        if (cardOverlay != null) cardOverlay.invalidate();
                        return true;
                    }
                });
        target.setOnTouchListener((v, event) -> {
            detector.onTouchEvent(event);
            switch (event.getActionMasked()) {
                case android.view.MotionEvent.ACTION_DOWN:
                    dragLastX = event.getX();
                    dragLastY = event.getY();
                    resizingHandle = false;
                    if (selectedClip >= 0 && selectedClip < clips.size() && pictureWidth > 0f) {
                        float handleX = pictureLeft + pictureWidth;
                        float handleY = pictureTop + pictureHeight;
                        if (Math.hypot(event.getX() - handleX, event.getY() - handleY) <= dp(36)) {
                            resizingHandle = true;
                            float cx = pictureLeft + pictureWidth / 2f;
                            float cy = pictureTop + pictureHeight / 2f;
                            resizeStartDistance = (float) Math.hypot(event.getX() - cx, event.getY() - cy);
                            resizeStartZoom = clipZooms.get(selectedClip);
                        }
                    }
                    if (!clips.isEmpty() && (selectedClip < 0 || selectedClip >= clips.size())) {
                        selectedClip = 0;
                        renderClips();
                    }
                    if (cardOverlay != null) cardOverlay.invalidate();
                    return true;
                case android.view.MotionEvent.ACTION_MOVE: {
                    if (event.getPointerCount() > 1) {
                        dragLastX = event.getX();
                        dragLastY = event.getY();
                        return true;
                    }
                    if (selectedClip < 0 || selectedClip >= clips.size()) return true;
                    if (resizingHandle) {
                        float cx = pictureLeft + pictureWidth / 2f;
                        float cy = pictureTop + pictureHeight / 2f;
                        float distance = (float) Math.hypot(event.getX() - cx, event.getY() - cy);
                        if (resizeStartDistance > 4f) {
                            float next = Math.max(0.5f, Math.min(3f,
                                    resizeStartZoom * (distance / resizeStartDistance)));
                            clipZooms.set(selectedClip, next);
                            updateInfoLine();
                            applyZoom();
                            if (cardOverlay != null) cardOverlay.invalidate();
                        }
                        return true;
                    }
                    float dx = event.getX() - dragLastX;
                    float dy = event.getY() - dragLastY;
                    dragLastX = event.getX();
                    dragLastY = event.getY();
                    int w = target.getWidth(), h = target.getHeight();
                    if (w <= 0 || h <= 0) return true;
                    setPan(selectedClip,
                            clipPanX.get(selectedClip) + dx / w,
                            clipPanY.get(selectedClip) + dy / h);
                    applyZoom();
                    if (cardOverlay != null) cardOverlay.invalidate();
                    return true;
                }
                case android.view.MotionEvent.ACTION_UP:
                case android.view.MotionEvent.ACTION_CANCEL:
                    if (selectedClip >= 0 && selectedClip < clips.size()
                            && (clipPanX.get(selectedClip) != 0f || clipPanY.get(selectedClip) != 0f)) {
                        status("حرّكت الصورة. اسحب تاني أو اضغط عليها مرتين لترجّعها في النص.");
                    }
                    return true;
            }
            return true;
        });
    }

    /** Keeps the picture reachable: it can be moved, not thrown off the stage. */
    private void setPan(int index, float x, float y) {
        if (index < 0 || index >= clipPanX.size()) return;
        clipPanX.set(index, Math.max(-0.9f, Math.min(0.9f, x)));
        clipPanY.set(index, Math.max(-0.9f, Math.min(0.9f, y)));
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


    /** The failed order, with one button that runs the same picture again. */
    private void chatAppendRetry(final String prompt) {
        if (chatThread == null) return;
        LinearLayout row = new LinearLayout(this);
        row.setGravity(Gravity.RIGHT);
        TextView retry = new TextView(this);
        retry.setText("إعادة المحاولة");
        retry.setTextColor(DARK);
        retry.setTextSize(14);
        retry.setGravity(Gravity.CENTER);
        retry.setBackground(round(GOLD, 10));
        retry.setPadding(dp(16), dp(8), dp(16), dp(8));
        retry.setOnClickListener(v -> {
            chatAppend("بعيد المحاولة على نفس الوصف…");
            generateImage(prompt);
        });
        row.addView(retry, new LinearLayout.LayoutParams(-2, -2));
        chatThread.addView(row, new LinearLayout.LayoutParams(-1, -2));
    }

    /**
     * The buttons under an output: save it on the phone, and share it.
     *
     * A result that only exists inside the chat is not a result - he asked for a picture, an mp4, a
     * script or a post he can take out of the app. So every output carries its own two buttons: one
     * that writes the file to the phone's own storage (gallery for pictures, Downloads for text) and
     * one that hands it to any other app through the share sheet.
     */
    private void chatOutputActions(final File file, final String mime, final String text, final String name) {
        if (chatThread == null) return;
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.RIGHT);
        row.setPadding(0, 0, 0, dp(6));
        TextView save = new TextView(this);
        save.setText("تنزيل");
        save.setTextColor(WHITE);
        save.setTextSize(13);
        save.setGravity(Gravity.CENTER);
        save.setBackground(round(GOLD, 10));
        save.setPadding(dp(14), dp(7), dp(14), dp(7));
        save.setOnClickListener(v -> saveOutput(file, mime, text, name));
        TextView share = new TextView(this);
        share.setText("مشاركة");
        share.setTextColor(WHITE);
        share.setTextSize(13);
        share.setGravity(Gravity.CENTER);
        share.setBackground(round(INERT, 10));
        share.setPadding(dp(14), dp(7), dp(14), dp(7));
        LinearLayout.LayoutParams shareParams = new LinearLayout.LayoutParams(-2, -2);
        shareParams.setMargins(dp(6), 0, 0, 0);
        row.addView(share, shareParams);
        row.addView(save, new LinearLayout.LayoutParams(-2, -2));
        chatThread.addView(row, new LinearLayout.LayoutParams(-1, -2));
        share.setOnClickListener(v -> shareOutput(file, mime, text, name));
    }

    /** Writes the output where the phone keeps it: gallery for a picture, Downloads for text. */
    private void saveOutput(File file, String mime, String text, String name) {
        Uri saved = null;
        if (file != null && file.isFile()) {
            saved = mime != null && mime.startsWith("image/")
                    ? publishImageToGallery(file, name)
                    : publishToGallery(file);
        } else if (text != null && !text.trim().isEmpty()) {
            saved = publishTextToDownloads(name == null || name.isEmpty() ? "ناتج.txt" : name, text);
        }
        if (saved == null) {
            status("مقدرتش أحفظ الملف على الجهاز. جرّب تاني.");
            chatAppend("مقدرتش أحفظ الملف على الجهاز. جرّب تاني.");
            return;
        }
        String where = mime != null && mime.startsWith("image/")
                ? "الاستوديو، في مجلد Pictures/World News"
                : (file == null ? "التنزيلات، في مجلد Download/World News" : "الاستوديو، في مجلد World News");
        status("اتحفظ في " + where + ".");
        chatAppend("اتحفظ على الجهاز: " + where + ".");
    }

    /** The share sheet, with the saved content uri so the other app can actually read the file. */
    private void shareOutput(File file, String mime, String text, String name) {
        Intent share = new Intent(Intent.ACTION_SEND);
        if (file != null && file.isFile()) {
            Uri uri = mime != null && mime.startsWith("image/")
                    ? publishImageToGallery(file, name) : publishToGallery(file);
            if (uri == null) {
                status("مقدرتش أجهّز الملف للمشاركة. جرّب «تنزيل» الأول.");
                return;
            }
            share.setType(mime == null ? "application/octet-stream" : mime);
            share.putExtra(Intent.EXTRA_STREAM, uri);
            share.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        } else if (text != null && !text.trim().isEmpty()) {
            share.setType("text/plain");
            share.putExtra(Intent.EXTRA_TEXT, text.trim());
        } else {
            return;
        }
        startActivity(Intent.createChooser(share, "مشاركة الناتج"));
    }

    /** The picture into the phone's gallery, so it downloads to the device and not only to the chat. */
    private Uri publishImageToGallery(File file, String name) {
        if (file == null || !file.isFile()) return null;
        android.content.ContentValues values = new android.content.ContentValues();
        values.put(android.provider.MediaStore.Images.Media.DISPLAY_NAME,
                name == null || name.isEmpty() ? file.getName() : name);
        values.put(android.provider.MediaStore.Images.Media.MIME_TYPE, "image/jpeg");
        values.put(android.provider.MediaStore.Images.Media.RELATIVE_PATH,
                Environment.DIRECTORY_PICTURES + "/World News");
        values.put(android.provider.MediaStore.Images.Media.IS_PENDING, 1);
        Uri target = getContentResolver().insert(
                android.provider.MediaStore.Images.Media.EXTERNAL_CONTENT_URI, values);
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
        values.put(android.provider.MediaStore.Images.Media.IS_PENDING, 0);
        getContentResolver().update(target, values, null, null);
        return target;
    }

    /** A written post or script as a real file in Downloads, where he can pick it up. */
    private Uri publishTextToDownloads(String name, String text) {
        if (text == null || text.trim().isEmpty()) return null;
        android.content.ContentValues values = new android.content.ContentValues();
        values.put(android.provider.MediaStore.MediaColumns.DISPLAY_NAME, name);
        values.put(android.provider.MediaStore.MediaColumns.MIME_TYPE, "text/plain");
        values.put(android.provider.MediaStore.MediaColumns.RELATIVE_PATH,
                Environment.DIRECTORY_DOWNLOADS + "/World News");
        values.put(android.provider.MediaStore.MediaColumns.IS_PENDING, 1);
        Uri target = getContentResolver().insert(
                android.provider.MediaStore.Downloads.EXTERNAL_CONTENT_URI, values);
        if (target == null) return null;
        try (java.io.OutputStream out = getContentResolver().openOutputStream(target)) {
            if (out == null) throw new java.io.IOException("no output stream");
            out.write(text.getBytes(java.nio.charset.StandardCharsets.UTF_8));
        } catch (Exception error) {
            getContentResolver().delete(target, null, null);
            return null;
        }
        values.clear();
        values.put(android.provider.MediaStore.MediaColumns.IS_PENDING, 0);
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

    /**
     * Sends an avatar order to the Worker: the face, the voice and the size, then polls the job and
     * keeps the conversation honest while it runs. A one-minute clip takes minutes, so queued and
     * running are said in words, and the job id is on disk so leaving the app does not lose it.
     */
    private void startAvatarOrder(ChatOrder order) {
        final File face = copyUriToFile(order.face, "avatar-face-");
        final File voice = copyUriToFile(order.audio, "avatar-voice-");
        if (face == null || voice == null) {
            chatAppend("مقدرتش أقرا الصورة أو الصوت من الشات. ابعتهم تاني وأنا أعيد الطلب.");
            return;
        }
        final String size = avatarSizeOf(order);
        chatAppend("بعت الطلب للمحرك… (" + ("square".equals(size) ? "مربع" : "طولي") + ")");
        new Thread(() -> {
            String id = null;
            String failure = null;
            try {
                id = postAvatar(face, voice, size);
            } catch (Exception error) {
                failure = error.getMessage() == null || error.getMessage().isEmpty()
                        ? "مقدرتش أبعت الطلب للمحرك. جرّب تاني بعد شوية." : error.getMessage();
            }
            final String jobId = id;
            final String problem = failure;
            runOnUiThread(() -> {
                if (problem != null || jobId == null) {
                    chatAppend(problem == null ? "المحرك مارجعش رقم طلب. جرّب تاني." : problem);
                    return;
                }
                saveAvatarJob(jobId);
                chatAppend("الطلب وصل المحرك، وهستنى النتيجة وأحطها هنا أول ما تجهز.");
                pollAvatar(jobId);
            });
        }).start();
    }

    /** POST /avatar with the face, the voice and the size as multipart, as the engine expects. */
    private String postAvatar(File face, File voice, String size) throws Exception {
        String boundary = "----worldnews" + System.currentTimeMillis();
        java.net.HttpURLConnection connection = (java.net.HttpURLConnection)
                new java.net.URL(WORKER_BASE + "/avatar").openConnection();
        connection.setRequestMethod("POST");
        connection.setConnectTimeout(30000);
        connection.setReadTimeout(180000);
        connection.setDoOutput(true);
        connection.setRequestProperty("Content-Type", "multipart/form-data; boundary=" + boundary);
        try (java.io.OutputStream out = connection.getOutputStream()) {
            writePart(out, boundary, "size", null, null, size.getBytes("UTF-8"));
            writePart(out, boundary, "face", face.getName(), "image/jpeg", readBytes(face));
            writePart(out, boundary, "audio", voice.getName(), "audio/wav", readBytes(voice));
            out.write(("--" + boundary + "--\r\n").getBytes("UTF-8"));
        }
        int code = connection.getResponseCode();
        java.io.InputStream in = code >= 200 && code < 300
                ? connection.getInputStream() : connection.getErrorStream();
        String body = in == null ? "" : new String(readBytes(in), "UTF-8");
        if (code < 200 || code >= 300) {
            throw new IllegalStateException(readMessage(body, "المحرك رفض طلب الأفاتار."));
        }
        String id = "";
        try {
            id = new org.json.JSONObject(body).optString("job_id", "");
        } catch (Exception ignored) { }
        if (id.isEmpty()) throw new IllegalStateException("المحرك مارجعش رقم طلب. جرّب تاني.");
        return id;
    }

    /** GET /avatar/{job_id} until it lands. Returns nothing; it reports through the chat. */
    private void pollAvatar(String jobId) {
        avatarPollingJob = jobId;
        new Thread(() -> {
            String lastLine = "";
            int lastShown = -100;
            long deadline = System.currentTimeMillis() + 20L * 60L * 1000L;
            while (System.currentTimeMillis() < deadline) {
                String state = null, clipUrl = "", message = "";
                int progress = -1;
                try {
                    java.net.HttpURLConnection c = (java.net.HttpURLConnection)
                            new java.net.URL(WORKER_BASE + "/avatar/" + jobId).openConnection();
                    c.setConnectTimeout(20000);
                    c.setReadTimeout(30000);
                    int code = c.getResponseCode();
                    java.io.InputStream in = code == 200 ? c.getInputStream() : c.getErrorStream();
                    String body = in == null ? "" : new String(readBytes(in), "UTF-8");
                    if (code == 200) {
                        org.json.JSONObject json = new org.json.JSONObject(body);
                        state = json.optString("state", "");
                        clipUrl = json.optString("clip_url", "");
                        message = json.optString("message_ar", "");
                        progress = json.optInt("progress", -1);
                    }
                } catch (Exception ignored) { }
                if (state != null) {
                    final String clip = clipUrl, note = message;
                    if ("done".equals(state)) {
                        runOnUiThread(() -> finishAvatar(jobId, clip, note));
                        return;
                    }
                    if ("failed".equals(state)) {
                        runOnUiThread(() -> {
                            clearAvatarJob();
                            chatAppend(note == null || note.isEmpty()
                                    ? "المحرك ماقدرش يطلع الفيديو ده." : note);
                        });
                        return;
                    }
                    String line = "queued".equals(state)
                            ? "الطلب في الانتظار عند المحرك…"
                            : ("جارٍ التجهيز" + (progress >= 0 ? "… " + progress + "%" : "…"));
                    if (!line.equals(lastLine) && (progress < 0 || progress - lastShown >= 10)) {
                        lastLine = line;
                        lastShown = progress;
                        runOnUiThread(() -> chatAppend(line));
                    }
                }
                try {
                    Thread.sleep(8000L);
                } catch (InterruptedException stop) {
                    return;
                }
            }
            runOnUiThread(() -> chatAppend("المحرك خد وقت أطول من المتوقع، وهفضل أراجع عليه وأقولك أول ما تجهز."));
        }).start();
    }

    /** Downloads the finished clip and puts it where every other result goes: the chat and the track. */
    private void finishAvatar(String jobId, String clipUrl, String message) {
        new Thread(() -> {
            File saved = null;
            String failure = null;
            try {
                if (clipUrl == null || clipUrl.isEmpty()) throw new IllegalStateException("no clip url");
                java.net.HttpURLConnection c = (java.net.HttpURLConnection)
                        new java.net.URL(clipUrl).openConnection();
                c.setConnectTimeout(30000);
                c.setReadTimeout(180000);
                if (c.getResponseCode() == 200) {
                    saved = new File(getCacheDir(), "avatar-" + System.currentTimeMillis() + ".mp4");
                    try (java.io.InputStream in = c.getInputStream();
                         java.io.FileOutputStream out = new java.io.FileOutputStream(saved)) {
                        byte[] buffer = new byte[1 << 16];
                        int read;
                        while ((read = in.read(buffer)) > 0) out.write(buffer, 0, read);
                    }
                }
            } catch (Exception error) {
                failure = "الفيديو اتجهز بس مقدرتش أنزّله على الجهاز.";
            }
            final File result = saved;
            final String problem = failure;
            runOnUiThread(() -> {
                clearAvatarJob();
                if (problem != null || result == null || result.length() == 0) {
                    chatAppend(problem == null ? "الفيديو اتجهز بس مقدرتش أنزّله على الجهاز." : problem);
                    return;
                }
                addClipToTimeline(Uri.fromFile(result));
                selectedClip = clips.size() - 1;
                renderClips();
                updateLibrary();
                updateTimeReadout();
                showClip(selectedClip);
                chatAppend(message == null || message.isEmpty()
                        ? "فيديو الأفاتار جاهز، وحطيته على التايم لاين." : message);
                chatAppend("• " + result.getName() + " · " + Math.round(secondsOf(selectedClip)) + "ث");
            });
        }).start();
    }

    private String avatarSizeOf(ChatOrder order) {
        if (order.width > 0 && order.width == order.height) return "square";
        return "vertical";
    }

    private void writePart(java.io.OutputStream out, String boundary, String name,
                           String filename, String mime, byte[] data) throws Exception {
        StringBuilder head = new StringBuilder();
        head.append("--").append(boundary).append("\r\n");
        head.append("Content-Disposition: form-data; name=\"").append(name).append('"');
        if (filename != null) head.append("; filename=\"").append(filename).append('"');
        head.append("\r\n");
        if (mime != null) head.append("Content-Type: ").append(mime).append("\r\n");
        head.append("\r\n");
        out.write(head.toString().getBytes("UTF-8"));
        out.write(data);
        out.write("\r\n".getBytes("UTF-8"));
    }

    private static byte[] readBytes(java.io.InputStream in) throws Exception {
        java.io.ByteArrayOutputStream buffer = new java.io.ByteArrayOutputStream();
        byte[] chunk = new byte[1 << 16];
        int read;
        while ((read = in.read(chunk)) > 0) buffer.write(chunk, 0, read);
        return buffer.toByteArray();
    }

    private static byte[] readBytes(File file) throws Exception {
        try (java.io.InputStream in = new java.io.FileInputStream(file)) {
            return readBytes(in);
        }
    }

    private static String readMessage(String body, String fallback) {
        try {
            String message = new org.json.JSONObject(body).optString("message_ar", "");
            return message == null || message.isEmpty() ? fallback : message;
        } catch (Exception error) {
            return fallback;
        }
    }

    private File copyUriToFile(Uri uri, String prefix) {
        if (uri == null) return null;
        try (java.io.InputStream in = getContentResolver().openInputStream(uri)) {
            if (in == null) return null;
            File out = new File(getCacheDir(), prefix + System.currentTimeMillis() + ".bin");
            try (java.io.FileOutputStream os = new java.io.FileOutputStream(out)) {
                byte[] buffer = new byte[1 << 16];
                int read;
                while ((read = in.read(buffer)) > 0) os.write(buffer, 0, read);
            }
            return out.length() > 0 ? out : null;
        } catch (Exception error) {
            return null;
        }
    }

    private void saveAvatarJob(String jobId) {
        getSharedPreferences("world_news", MODE_PRIVATE).edit().putString(AVATAR_JOB_PREF, jobId).apply();
    }

    private void clearAvatarJob() {
        avatarPollingJob = null;
        getSharedPreferences("world_news", MODE_PRIVATE).edit().remove(AVATAR_JOB_PREF).apply();
    }

    private void resumeAvatarJobIfAny() {
        if (!AVATAR_ROUTE_LIVE) return;
        String jobId = getSharedPreferences("world_news", MODE_PRIVATE).getString(AVATAR_JOB_PREF, "");
        if (jobId == null || jobId.isEmpty()) return;
        if (jobId.equals(avatarPollingJob)) return;
        chatAppend("براجع على طلب الأفاتار اللي كان شغال…");
        pollAvatar(jobId);
    }

    /** Asks the Worker for one image and drops it on the timeline as a clip. */
    /**
     * The image model reads English only and draws Arabic letters as scribbles, so the Arabic order
     * is turned into one English line before it is sent - and the instruction words come off first,
     * because «اعمل لي صورة رجل» was being sent whole and the model drew the instruction.
     */
    /** The style table, read once: each style carries the cues of its own medium. */
    private static org.json.JSONArray imageStyles;

    private org.json.JSONArray imageStyles() {
        if (imageStyles != null) return imageStyles;
        try (java.io.InputStream in = getAssets().open("image-styles.json")) {
            java.io.ByteArrayOutputStream buffer = new java.io.ByteArrayOutputStream();
            byte[] chunk = new byte[8192];
            int read;
            while ((read = in.read(chunk)) > 0) buffer.write(chunk, 0, read);
            imageStyles = new org.json.JSONObject(buffer.toString("UTF-8")).optJSONArray("styles");
        } catch (Throwable error) {
            android.util.Log.i("WorldNewsEditor", "image styles unavailable: " + error);
        }
        if (imageStyles == null) imageStyles = new org.json.JSONArray();
        return imageStyles;
    }

    /**
     * The medium the order asked for, in its own words. The words and the cues come from the skills
     * library: an order that says «كولاج» gets torn paper and fibre, not a generic illustration.
     */
    /** The style the last order named, so a photographic rewrite can be cleaned before the medium. */
    private String imageStyleId = "";

    private String styleBriefFor(String order) {
        if (order == null || order.trim().isEmpty()) return "";
        String text = order.trim();
        org.json.JSONArray styles = imageStyles();
        String best = "", bestId = "", bestWord = "";
        int bestScore = 0;
        for (int i = 0; i < styles.length(); i++) {
            org.json.JSONObject style = styles.optJSONObject(i);
            if (style == null) continue;
            org.json.JSONArray words = style.optJSONArray("ar");
            if (words == null) continue;
            // The longest word that matches wins: «كولاج» names a medium, «قديم» is an adjective
            // that happens to sit in a sentence about a cafe.
            String hit = "";
            for (int j = 0; j < words.length(); j++) {
                String word = words.optString(j, "");
                if (!word.isEmpty() && text.contains(word) && word.length() > hit.length()) hit = word;
            }
            if (!hit.isEmpty() && hit.length() > bestScore) {
                bestScore = hit.length();
                best = style.optString("en", "");
                bestId = style.optString("id");
                bestWord = hit;
            }
        }
        imageStyleId = best.isEmpty() ? "" : bestId;
        if (!best.isEmpty()) {
            android.util.Log.i("WorldNewsEditor", "image style: " + bestId + " from \"" + bestWord + "\"");
        }
        return best;
    }

    private String englishForImage(String order) {
        String subject = stripImageVerb(order);
        imageRewriteRefusal = null;
        String raw = "";
        try {
            raw = ChatRouter.englishImagePrompt(getApplicationContext(), subject);
        } catch (Throwable error) {
            android.util.Log.i("WorldNewsEditor", "image prompt rewrite failed: " + error);
        }
        String english = latinOnly(raw);
        // Anything that is not a description of a picture is a refusal, in the words of whoever
        // said it - a policy sentence counts even when it does not contain the word sorry. There is
        // no stand-in: no glossary, no safer version of his subject, nothing on the timeline in its
        // place. Every substitution that used to live here existed to keep the button working when
        // something said no, and a button that says no is the honest answer.
        if (looksLikeRefusal(raw) || !looksLikeDescription(english)) {
            imageRewriteRefusal = raw == null ? "" : raw.trim();
            android.util.Log.i("WorldNewsEditor", "image rewrite refused: " + imageRewriteRefusal);
            return "";
        }
        if (!english.isEmpty() && !english.toLowerCase(Locale.ROOT).contains("no text")) {
            english = english + ", no text, no watermark";
        }
        String styleBrief = styleBriefFor(order);
        if (!english.isEmpty() && !styleBrief.isEmpty()) {
            // A hand-made medium and "photorealistic documentary photo" in the same prompt: the
            // model takes the photograph every time. The rewriter's photographic words come out
            // before the medium's own cues go in.
            boolean photographic = "photograph".equals(imageStyleId) || "documentary".equals(imageStyleId);
            if (!photographic) english = stripPhotographic(english);
            english = english + ", " + styleBrief;
        }
        android.util.Log.i("WorldNewsEditor", "image prompt: order=" + order + " english=" + english);
        return english;
    }

    /** The rewriter's photographic wording, out of the way of a hand-made medium. */
    private static String stripPhotographic(String text) {
        if (text == null) return "";
        String out = text.replaceAll("(?i)photorealistic|photo-realistic|hyperrealistic|documentary photo(graph)?|photograph(y)?|realistic photo|camera shot", "");
        out = out.replaceAll("\\s*,\\s*,\\s*", ", ");
        out = out.replaceAll("^\\s*,\\s*", "").replaceAll("\\s*,\\s*$", "");
        return out.replaceAll("\\s+", " ").trim();
    }

    /** The strip's title: the subject's first few words, with the style words taken out. */
    private String stillTitleFor(String order) {
        String subject = stripImageVerb(order);
        if (subject.isEmpty()) return "";
        return StripTitle.from(subject, mediumWords());
    }

    /** Every word that names a medium, from the style table the picture order reads. */
    private java.util.List<String> mediumWords() {
        java.util.List<String> words = new java.util.ArrayList<>();
        org.json.JSONArray styles = imageStyles();
        for (int i = 0; i < styles.length(); i++) {
            org.json.JSONObject style = styles.optJSONObject(i);
            if (style == null) continue;
            org.json.JSONArray list = style.optJSONArray("ar");
            if (list == null) continue;
            for (int j = 0; j < list.length(); j++) {
                String word = list.optString(j, "");
                if (!word.isEmpty()) words.add(word);
            }
        }
        return words;
    }

    /**
     * The strip's title out of the order's subject: the style phrase comes off the front, and what
     * is left has to be a whole nominal phrase. The title stops before the first verb or
     * preposition, and a leading preposition letter comes off its first word («لرجل» → «رجل»). A
     * cut phrase is worse than none, so anything shorter than two words is no title at all.
     *
     * Static and free of the screen so the rule can be checked without an emulator: the picture
     * needs the free image quota, and the title must be right whether or not the quota is there.
     */
    /** «بأسلوب», «بشكل», «على طريقة»: the words that introduce a medium, never the subject. */
    private static boolean isStyleConnector(String word) {
        String bare = word.replaceFirst("^[وف]", "");
        String[] connectors = {"بأسلوب", "بأسلوب", "أسلوب", "بستايل", "ستايل", "بشكل", "شكل",
                "بطريقة", "طريقة", "بستايل", "زي", "كأنه"};
        for (String connector : connectors) {
            if (bare.equals(connector)) return true;
        }
        return false;
    }

    /** True when the word names a medium, including its derived forms: «ورق» covers «ورقي». */

    /** True when the word names a medium rather than the subject. */
    private boolean isStyleWord(String word) {
        org.json.JSONArray styles = imageStyles();
        for (int i = 0; i < styles.length(); i++) {
            org.json.JSONObject style = styles.optJSONObject(i);
            if (style == null) continue;
            org.json.JSONArray words = style.optJSONArray("ar");
            if (words == null) continue;
            for (int j = 0; j < words.length(); j++) {
                if (word.equals(words.optString(j, ""))) return true;
            }
        }
        return false;
    }

    /** The verb and the word picture come off, so only the subject reaches the model. */
    private static String stripImageVerb(String text) {
        String out = text == null ? "" : text;
        String[] verbs = {"اعمل لي", "اعمللى", "اعمل", "صمم لي", "صمم", "ارسم لي", "ارسم",
                "عايز صورة", "عاوز صورة", "صورة", "صور", "image of", "image", "picture of",
                "picture", "draw"};
        for (String verb : verbs) out = out.replace(verb, " ");
        return out.replaceAll("\\s+", " ").trim();
    }

    /** A refusal is prose about the request, not a description of a picture. */
    private static boolean looksLikeRefusal(String text) {
        if (text == null) return false;
        String lower = text.toLowerCase(Locale.ROOT);
        return lower.contains("can't") || lower.contains("cannot") || lower.contains("can not")
                || lower.contains("i'm sorry") || lower.contains("i am sorry")
                || lower.contains("unable to") || lower.contains("not able to")
                || lower.contains("لا أستطيع") || lower.contains("لا يمكنني") || text.contains("آسف")
                || text.contains("أعتذر");
    }

    /**
     * A description is a short line about a picture. A policy sentence is prose about the request:
     * first person, or a word from the refusal vocabulary, or a question. Anything that is not a
     * description is treated as a refusal and shown as it was said, never replaced.
     */
    private static boolean looksLikeDescription(String text) {
        if (text == null) return false;
        String lower = text.toLowerCase(Locale.ROOT).trim();
        if (lower.isEmpty()) return false;
        if (lower.indexOf('?') >= 0) return false;
        if (lower.split("\\s+").length > 40) return false;
        String[] aboutTheRequest = {" i ", "i'm", "i am", "i can", "i cannot", "my ", "policy",
                "policies", "guideline", "violat", "unable", "cannot", "can't", "can not",
                "not able", "sorry", "apolog", "inappropriate", "explicit", "nsfw", "refuse",
                "won't", "will not", "as an ai", "language model", "assist you", "i'd rather",
                "i won't", "against my"};
        for (String marker : aboutTheRequest) {
            if (lower.startsWith(marker.trim() + " ") || lower.contains(marker)) return false;
        }
        return true;
    }

    /** Latin only: Arabic characters in a prompt are drawn as scribbles, so none is allowed through. */
    private static String latinOnly(String text) {
        if (text == null) return "";
        StringBuilder out = new StringBuilder();
        for (int i = 0; i < text.length(); i++) {
            char c = text.charAt(i);
            if (c < 128) out.append(c); else out.append(' ');
        }
        String cleaned = out.toString().replaceAll("\\s+", " ").trim();
        return cleaned.matches(".*[A-Za-z].*") ? cleaned : "";
    }

    /**
     * The Arabic sentence the debug build's own door hands over. It runs the same generateImage the
     * send button runs, so the rewrite, the worker and the clip on the timeline are the paths he
     * actually uses. The release build carries neither the door nor a caller for this.
     */
    void runImageOrder(String text) {
        generateImage(text);
    }


    /**
     * A picture from Pollinations: one GET, JPEG bytes back, no key and no account.
     *
     * The free route allows one picture every 45 seconds per network, and it says how long to wait
     * in the error body - so the wait is read from its own words, never guessed. The picture comes
     * back 1024x576 with a corner watermark; the crop below is the documented recipe: up to
     * 1280x720 and cut 1200x675 from x=40, which removes the watermark and keeps 16:9 exact.
     */
    /** The free route allows one picture every 45 seconds, so the app keeps that spacing itself. */
    private static final long POLLINATIONS_GAP_MS = 45000L;
    private static long lastPictureAt;
    /** Why the last picture did not arrive, said to him instead of a silent stop. */
    private static String lastPictureProblem;

    private File pictureFromPollinations(String prompt, int seed) {
        // His own orders come faster than the provider allows. Waiting here is what makes three
        // pictures in a row work instead of the second one coming back 402.
        long since = System.currentTimeMillis() - lastPictureAt;
        if (lastPictureAt > 0 && since < POLLINATIONS_GAP_MS) {
            final long wait = POLLINATIONS_GAP_MS - since;
            runOnUiThread(() -> status("بستنى " + (wait / 1000) + " ثانية بين الصور…"));
            try {
                Thread.sleep(wait);
            } catch (InterruptedException ignored) {
                Thread.currentThread().interrupt();
            }
        }
        lastPictureAt = System.currentTimeMillis();
        for (int attempt = 1; attempt <= 3; attempt++) {
            java.net.HttpURLConnection connection = null;
            try {
                String encoded = java.net.URLEncoder.encode(prompt, "UTF-8").replace("+", "%20");
                java.net.URL url = new java.net.URL("https://image.pollinations.ai/prompt/" + encoded
                        + "?width=1280&height=720&nologo=true&seed=" + seed + "&model=flux");
                connection = (java.net.HttpURLConnection) url.openConnection();
                connection.setRequestProperty("User-Agent", "Mozilla/5.0");
                connection.setConnectTimeout(60000);
                connection.setReadTimeout(120000);
                int code = connection.getResponseCode();
                if (code == 200) {
                    File raw = new File(getCacheDir(), "poll-" + System.currentTimeMillis() + ".jpg");
                    try (java.io.InputStream in = connection.getInputStream();
                         java.io.FileOutputStream out = new java.io.FileOutputStream(raw)) {
                        byte[] buffer = new byte[1 << 16];
                        int read;
                        while ((read = in.read(buffer)) > 0) out.write(buffer, 0, read);
                    }
                    android.util.Log.i("WorldNewsEditor", "pollinations image: bytes=" + raw.length()
                            + " attempt=" + attempt);
                    return cropPollinationsWatermark(raw);
                }
                String body = readAll(connection.getErrorStream());
                int wait = retryAfterSeconds(body);
                android.util.Log.i("WorldNewsEditor", "pollinations " + code + " wait=" + wait
                        + " body=" + (body == null ? "" : body.trim()));
                if ((code == 402 || code == 429) && wait > 0 && attempt < 4) {
                    // Its own number, not a backoff of mine - and said out loud, because a wait he
                    // cannot see is the same to him as a picture that never came.
                    android.util.Log.i("WorldNewsEditor", "pollinations waiting " + (wait + 1)
                            + "s then attempt " + (attempt + 1));
                    status("الرسّام مشغول، هستنى " + (wait + 1) + " ثانية وأجرّب تاني…");
                    try {
                        Thread.sleep((wait + 1) * 1000L);
                    } catch (InterruptedException interrupted) {
                        Thread.currentThread().interrupt();
                        android.util.Log.i("WorldNewsEditor", "pollinations wait interrupted");
                        return null;
                    }
                    android.util.Log.i("WorldNewsEditor", "pollinations retrying attempt " + (attempt + 1));
                    continue;
                }
                if (code == 402 || code == 429) {
                    android.util.Log.i("WorldNewsEditor", "pollinations gave up after " + attempt
                            + " attempts, wait=" + wait);
                    lastPictureProblem = "الرسّام بيرسم صورة كل ٤٥ ثانية. جرّب تاني بعد شوية.";
                    return null;
                }
                return null;
            } catch (Exception error) {
                android.util.Log.i("WorldNewsEditor", "pollinations failed: " + error);
                return null;
            } finally {
                if (connection != null) connection.disconnect();
            }
        }
        return null;
    }

    /** «Retry after 16s» read as 16, so the wait is the site's and not a guess. */
    private static int retryAfterSeconds(String body) {
        if (body == null) return 0;
        java.util.regex.Matcher matcher = java.util.regex.Pattern
                .compile("Retry after (\\d+)s").matcher(body);
        if (matcher.find()) {
            try {
                return Math.min(120, Integer.parseInt(matcher.group(1)));
            } catch (NumberFormatException ignored) { }
        }
        return 0;
    }

    /** The documented crop: 1280x720, then 1200x675 from x=40 - the corner watermark goes with it. */
    private File cropPollinationsWatermark(File raw) {
        android.graphics.Bitmap src = android.graphics.BitmapFactory.decodeFile(raw.getAbsolutePath());
        if (src == null) return raw;
        android.graphics.Bitmap scaled = android.graphics.Bitmap.createScaledBitmap(src, 1280, 720, true);
        android.graphics.Bitmap cropped = android.graphics.Bitmap.createBitmap(scaled, 40, 0, 1200, 675);
        File out = new File(getCacheDir(), "image-" + System.currentTimeMillis() + ".jpg");
        try (java.io.FileOutputStream stream = new java.io.FileOutputStream(out)) {
            cropped.compress(android.graphics.Bitmap.CompressFormat.JPEG, 92, stream);
        } catch (Exception error) {
            return raw;
        } finally {
            if (cropped != src) cropped.recycle();
            if (scaled != src) scaled.recycle();
            src.recycle();
        }
        android.util.Log.i("WorldNewsEditor", "pollinations crop: " + out.length() + " bytes 1200x675");
        return out.length() > 0 ? out : raw;
    }

    private void generateImage(String prompt) {
        final String text = prompt == null ? "" : prompt.trim();
        if (text.isEmpty()) {
            status("اكتب وصف الصورة الأول.");
            return;
        }
        String rewritten = englishForImage(text);
        if (rewritten.isEmpty()) {
            final String refusal = imageRewriteRefusal;
            if (refusal != null && !refusal.isEmpty()) {
                // A refusal is an answer, and it is said as it came. Nothing is put on the timeline
                // in the picture's place.
                String line = "الموديل رفض الوصف، وقال: " + refusal;
                status(line);
                chatAppend(line);
                return;
            }
            // The model said nothing usable. The order still runs: the sentence goes to the worker
            // as it is rather than turning a picture order into a question.
            rewritten = text;
            android.util.Log.i("WorldNewsEditor", "image prompt: model silent, sending the order as it is");
        }
        // Final, because the worker call below runs on its own thread.
        final String english = rewritten;
        chatAppend("الوصف اللي راح للموديل: " + english);
        status("بجيب الصورة…");
        new Thread(() -> {
            String failure = null;
            File saved = pictureFromPollinations(english, (int) (System.currentTimeMillis() % 100000));
            boolean quotaGone = false;
            java.net.HttpURLConnection connection = null;
            if (saved != null && saved.length() > 0) {
                // The first provider answered with a picture; the second one is not called.
                android.util.Log.i("WorldNewsEditor", "image provider: pollinations");
            } else try {
                java.net.URL url = new java.net.URL("https://image-gen.sozanhnedy.workers.dev");
                connection = (java.net.HttpURLConnection) url.openConnection();
                connection.setRequestMethod("POST");
                connection.setConnectTimeout(60000);
                connection.setReadTimeout(60000);
                connection.setDoOutput(true);
                connection.setRequestProperty("Content-Type", "application/json; charset=utf-8");
                String body = "{\"prompt\":\"" + english.replace("\\", "\\\\").replace("\"", "\\\"")
                        + "\",\"steps\":4}";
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
                    // 429 is the free model's allowance running out, and it is the one answer that
                    // must never be covered up: the stock route used to run here with the words of
                    // his instruction, so «اعمل لي صورة رجل» put a military aircraft on his timeline
                    // and said nothing. A substitution he did not ask for is worse than a refusal.
                    quotaGone = code == 429;
                }
            } catch (Exception error) {
                failure = "مقدرتش أوصل لخدمة الصور. جرّب تاني بعد شوية.";
            } finally {
                if (connection != null) connection.disconnect();
            }
            final String problem = failure;
            final File result = saved;
            final boolean quota = quotaGone;
            runOnUiThread(() -> {
                if (problem != null) {
                    if (quota) {
                        // Out of allowance is not a dead end and not a silent substitution: one
                        // honest line, then real stock pictures he can tap, then the retry. Nothing
                        // reaches the timeline unless he taps one.
                        String line = "التوليد مش متاح دلوقتي (رصيد الصور المجاني خلص). "
                                + "دي صور جاهزة من المكتبة — دوس على واحدة تبقى مقطع، "
                                + "أو جرّب التوليد تاني بعد نص الليل.";
                        status(line);
                        chatAppend(line);
                        offerStockChoices(english);
                        chatAppendRetry(english);
                        return;
                    }
                    status(lastPictureProblem != null && !lastPictureProblem.isEmpty()
                            ? lastPictureProblem : problem);
                    chatAppend(problem);
                    // Said plainly, with a way to try again - never a line of text standing in for
                    // the picture.
                    chatAppendRetry(english);
                    return;
                }
                if (result == null || result.length() == 0) {
                    status("رجعت صورة فاضية، جرّب تاني.");
                    return;
                }
                // The picture comes out in the app's own look: torn out of paper, taped to the wall,
                // with the marker strip and grain the video uses. A bare photograph was the first
                // version he saw, and it is not what a picture order should hand back.
                File treated = CollageRenderer.renderStill(result, stillTitleFor(text), "", 1200, 675);
                final File picture = treated != null && treated.length() > 0 ? treated : result;
                android.util.Log.i("WorldNewsEditor", "picture still: " + picture.getName()
                        + " " + picture.length() + " bytes collage=" + (treated != null));
                lastChatImageUri = Uri.fromFile(picture);
                if (chatOnly) {
                    // The chat screen has no timeline to put it on, so it waits there until he opens
                    // the editor, which picks it up and makes it the last clip.
                    pendingChatImages.add(Uri.fromFile(picture));
                } else {
                    addClipToTimeline(Uri.fromFile(picture));
                    selectedClip = clips.size() - 1;
                    renderClips();
                    updateLibrary();
                    updateTimeReadout();
                    showClip(selectedClip);
                }
                android.graphics.BitmapFactory.Options bounds = new android.graphics.BitmapFactory.Options();
                bounds.inJustDecodeBounds = true;
                android.graphics.BitmapFactory.decodeFile(result.getAbsolutePath(), bounds);
                final String size = bounds.outWidth + "\u00D7" + bounds.outHeight;
                android.util.Log.i("WorldNewsEditor", "image got: " + size + " bytes=" + result.length());
                if (chatThread != null) {
                    LinearLayout row = new LinearLayout(this);
                    row.setGravity(Gravity.RIGHT);
                    ImageView thumb = new ImageView(this);
                    thumb.setImageURI(Uri.fromFile(result));
                    thumb.setAdjustViewBounds(true);
                    thumb.setScaleType(ImageView.ScaleType.FIT_CENTER);
                    LinearLayout.LayoutParams thumbParams = new LinearLayout.LayoutParams(dp(200), dp(150));
                    thumbParams.setMargins(0, dp(4), 0, dp(6));
                    row.addView(thumb, thumbParams);
                    chatThread.addView(row, new LinearLayout.LayoutParams(-1, -2));
                    // The picture he can take out of the app, not one that only lives in the chat.
                    chatOutputActions(result, "image/jpeg", null,
                            "صورة-" + System.currentTimeMillis() + ".jpg");
                } else if (chatImages != null) {
                    ImageView thumb = new ImageView(this);
                    thumb.setImageURI(Uri.fromFile(result));
                    thumb.setAdjustViewBounds(true);
                    thumb.setScaleType(ImageView.ScaleType.FIT_CENTER);
                    LinearLayout.LayoutParams thumbParams = new LinearLayout.LayoutParams(-1, dp(170));
                    thumbParams.setMargins(0, dp(4), 0, dp(6));
                    chatImages.addView(thumb, thumbParams);
                    chatAppend(chatOnly
                            ? "• الصورة جاهزة (" + size + "). افتح المحرر تلاقيها آخر مقطع على التايم لاين."
                            : "• الصورة جاهزة (" + size + ")، وبقت آخر مقطع على التايم لاين.");
                }
                status(chatOnly ? "الصورة جاهزة. افتح المحرر تلاقيها على التايم لاين."
                        : "الصورة اتضافت على التايم لاين كآخر مقطع، وهي معروضة في المعاينة.");
            });
        }).start();
    }

    // ---- the video order: plan, pictures, then the same engine the export uses ----
    private boolean videoOrderRunning = false;
    private boolean videoOrderInChat = false;
    private int videoChatPercent = -1;
    // A plan he has seen and not approved yet: the chat holds it, and his next line either edits it
    // or approves it. Nothing is rendered before that, which is the whole point of the step.
    private java.util.List<VideoScene> pendingVideoScenes;
    private String pendingVideoPlanJson;
    private String pendingVideoTopic;
    private int pendingVideoSeconds = 30;
    private String pendingVideoTone = "normal";
    /** A video order renders as soon as its script is written; an edit still waits for «تمام». */
    private boolean videoAutoRender;

    /** One scene of a video order: what the card says, and what the picture shows. */
    private static final class VideoScene {
        final String headline, caption, image;
        VideoScene(String headline, String caption, String image) {
            this.headline = headline;
            this.caption = caption;
            this.image = image;
        }
    }

    /**
     * «اعمل لي فيديو موشن جرافيك عن …»: the chat asks the model for a scene plan, fetches one
     * picture per scene through the same Worker the picture order uses, puts the scenes on the
     * timeline as card slides, and renders them with the engine the export already runs. Nothing
     * leaves the phone except the words and the picture prompts, and no key is in the APK.
     */
    private void startVideoOrder(final ChatOrder order) {
        if (videoOrderRunning) {
            chatAppend("فيه فيديو بيتعمل دلوقتي. استنى لما يخلص وأعملك اللي بعده.");
            return;
        }
        final int seconds = order.seconds > 0 ? order.seconds : 30;
        final String lower = order.text.toLowerCase(Locale.ROOT);
        final String tone = (lower.contains("سريع") || lower.contains("fast")) ? "fast"
                : (lower.contains("هادي") || lower.contains("هادئ") || lower.contains("calm")) ? "calm" : "normal";
        videoOrderRunning = true;
        videoAutoRender = true;
        pendingVideoScenes = null;
        pendingVideoPlanJson = null;
        pendingVideoSeconds = seconds;
        pendingVideoTone = tone;
        pendingVideoTopic = order.text;
        chatAppend("بكتب السكريبت (" + seconds + " ثانية" + ("fast".equals(tone) ? "، إيقاع سريع" : "calm".equals(tone) ? "، إيقاع هادي" : "") + ")…");
        status("بكتب سكريبت الفيديو…");
        new Thread(() -> {
            String plan = null;
            String failure = null;
            for (int attempt = 1; attempt <= 2; attempt++) {
                try {
                    plan = ChatRouter.planVideo(getApplicationContext(), order.text, seconds, tone);
                    failure = null;
                    break;
                } catch (Throwable error) {
                    failure = error.getMessage() == null ? error.getClass().getSimpleName() : error.getMessage();
                    android.util.Log.i("WorldNewsEditor", "video order: plan attempt " + attempt + " failed: " + failure);
                }
            }
            java.util.List<VideoScene> scenes = failure == null ? parseVideoPlan(plan) : null;
            if (scenes == null || scenes.size() < 2) {
                // The model did not give a usable plan. The order is still a video, so a plain plan
                // is made here rather than answering with an apology.
                android.util.Log.i("WorldNewsEditor", "video order: model plan unusable ("
                        + (failure == null ? "no scenes" : failure) + "), using the local plan");
                scenes = templatePlan(order.text);
                failure = null;
            }
            final java.util.List<VideoScene> finalScenes = scenes;
            final String planJson = plan;
            runOnUiThread(() -> showVideoPlan(finalScenes, planJson, seconds, tone));
        }).start();
    }

    /** The script he approves: every scene, its line, and what to type to change it. */
    private void showVideoPlan(java.util.List<VideoScene> scenes, String planJson, int seconds, String tone) {
        videoOrderRunning = false;
        pendingVideoScenes = scenes;
        pendingVideoPlanJson = planJson;
        pendingVideoSeconds = seconds;
        pendingVideoTone = tone;
        StringBuilder text = new StringBuilder();
        int total = Math.max(2, Math.min(8, seconds / Math.max(1, scenes.size()))) * scenes.size();
        text.append("السكريبت (").append(scenes.size()).append(" مشهد، حوالي ").append(total).append(" ثانية):");
        for (int i = 0; i < scenes.size(); i++) {
            text.append("\n").append(i + 1).append(") ").append(scenes.get(i).headline);
            if (!scenes.get(i).caption.isEmpty()) text.append(" — ").append(scenes.get(i).caption);
        }
        text.append("\n\nتمام أرندر، أو عدّل بكلامك: «خلّيها ٣٠ ثانية»، «شيل المشهد التاني»، «ابدأ بسطر كود».");
        chatAppend("الكاتب: خلّص السكريبت (" + scenes.size() + " مشاهد).");
        addScriptCard(scenes);
        android.util.Log.i("WorldNewsEditor", "video script ready: scenes=" + scenes.size() + " seconds=" + seconds);
        // The order is the approval. He asked for a video, so the video is rendered - waiting for
        // «تمام» was the step that turned an order into a conversation.
        if (videoAutoRender) {
            videoAutoRender = false;
            renderPendingPlan();
        } else {
            status("السكريبت جاهز. قولي «تمام» وأرندر.");
        }
    }

    /** His next line after the script: approval, or an edit the model applies to the same plan. */
    private void handlePlanReply(String text) {
        String lower = text.toLowerCase(Locale.ROOT);
        boolean approval = lower.contains("تمام") || lower.contains("موافق") || lower.contains("ماشي")
                || lower.contains("يلا") || lower.contains("رندر") || lower.contains("اعمله")
                || lower.contains("كده حلو") || lower.contains("حلو كده") || lower.contains("ok");
        if (approval) {
            renderPendingPlan();
            return;
        }
        if (videoOrderRunning) {
            chatAppend("لسه بعدّل. استنى ثانية.");
            return;
        }
        final int seconds = secondsIn(lower) > 0 ? secondsIn(lower) : pendingVideoSeconds;
        final String tone = (lower.contains("سريع") || lower.contains("fast")) ? "fast"
                : (lower.contains("هادي") || lower.contains("هادئ") || lower.contains("calm")) ? "calm"
                : pendingVideoTone;
        final String instruction = text;
        final String currentPlan = pendingVideoPlanJson;
        videoOrderRunning = true;
        videoAutoRender = false;
        pendingVideoSeconds = seconds;
        pendingVideoTone = tone;
        chatAppend("بعدّل السكريبت…");
        status("بعدّل السكريبت…");
        new Thread(() -> {
            String revised = null;
            String failure = null;
            try {
                revised = ChatRouter.reviseVideoPlan(getApplicationContext(), currentPlan, instruction, seconds);
            } catch (Throwable error) {
                failure = error.getMessage() == null ? error.getClass().getSimpleName() : error.getMessage();
            }
            final java.util.List<VideoScene> scenes = failure == null ? parseVideoPlan(revised) : null;
            if (failure == null && (scenes == null || scenes.size() < 2)) failure = "التعديل رجع من غير مشاهد.";
            final String problem = failure;
            final String planJson = revised;
            runOnUiThread(() -> {
                if (problem != null) {
                    videoOrderRunning = false;
                    android.util.Log.i("WorldNewsEditor", "video order failed: edit: " + problem);
                    chatAppend("مقدرتش أعدّل السكريبت: " + problem);
                    return;
                }
                showVideoPlan(scenes, planJson, seconds, tone);
            });
        }).start();
    }

    /** Approved: the pictures, then the timeline, then the render. */
    private void renderPendingPlan() {
        if (pendingVideoScenes == null) return;
        if (videoOrderRunning) {
            chatAppend("فيه فيديو بيتعمل دلوقتي. استنى لما يخلص.");
            return;
        }
        final java.util.List<VideoScene> scenes = pendingVideoScenes;
        // The plan's own words decide whether this is a religious or national occasion: the order
        // text is gone by now, and the scenes carry the subject anyway.
        StringBuilder planWords = new StringBuilder();
        for (VideoScene scene : scenes) {
            planWords.append(scene.headline).append(' ').append(scene.image).append(' ');
        }
        final boolean culturalOrder = isCulturalOrder(planWords.toString());
        final int seconds = pendingVideoSeconds;
        final String tone = pendingVideoTone;
        videoOrderRunning = true;
        pendingVideoScenes = null;
        pendingVideoPlanJson = null;
        chatAppend("تمام. بجيب صور المشاهد وأرندر…");
        new Thread(() -> {
            final java.util.List<Uri> images = new java.util.ArrayList<>();
            String imageFailure = null;
            // The archive is searched in English: its captions are English, and an Arabic query
            // finds almost nothing there. One small model call for the whole video, and a scene
            // with no English words of its own still falls back to its own text.
            final java.util.List<String> archiveQueries = new java.util.ArrayList<>();
            try {
                java.util.List<String> topics = new java.util.ArrayList<>();
                for (VideoScene scene : scenes) {
                    topics.add(scene.headline.isEmpty() ? scene.caption : scene.headline);
                }
                archiveQueries.addAll(ChatRouter.stockQueries(getApplicationContext(), topics));
                android.util.Log.i("WorldNewsEditor", "video order: archive queries=" + archiveQueries.size());
            } catch (Throwable error) {
                android.util.Log.i("WorldNewsEditor", "video order: archive queries unavailable: "
                        + (error.getMessage() == null ? error.getClass().getSimpleName() : error.getMessage()));
            }
            // The subject he asked for, in English, once: the archive is searched by the subject
            // and a picture whose own title does not mention it is refused.
            String subjectEnglish = "";
            java.util.List<String> subjectTokens = new java.util.ArrayList<>();
            try {
                String videoTopic = "";
                for (VideoScene scene : scenes) {
                    String words = scene.headline == null ? "" : scene.headline.trim();
                    if (words.isEmpty() && scene.caption != null) words = scene.caption.trim();
                    if (!words.isEmpty()) {
                        videoTopic = words;
                        break;
                    }
                }
                if (videoTopic.isEmpty()) videoTopic = planWords.toString();
                android.util.Log.i("WorldNewsEditor", "video order: archive topic=\"" + videoTopic + "\"");
                subjectEnglish = ChatRouter.englishSubject(getApplicationContext(), videoTopic);
                for (String word : subjectEnglish.toLowerCase(java.util.Locale.ROOT).split("[^a-z]+")) {
                    // Only linking words are dropped: a subject word like «sea» is exactly what the
                    // picture's title has to carry, so dropping it made «Red banner» pass as the sea.
                    if (word.length() > 1 && !java.util.Arrays.asList("the", "and", "for", "with",
                            "of", "in", "on", "a", "an", "at", "by", "to").contains(word)) {
                        subjectTokens.add(word);
                    }
                }
                android.util.Log.i("WorldNewsEditor", "video order: subject in English=\"" + subjectEnglish
                        + "\" tokens=" + subjectTokens);
            } catch (Throwable error) {
                android.util.Log.i("WorldNewsEditor", "video order: subject translation failed: "
                        + (error.getMessage() == null ? error.getClass().getSimpleName() : error.getMessage()));
            }
            int realPhotos = 0;
            for (int i = 0; i < scenes.size(); i++) {
                final int number = i + 1;
                final int total = scenes.size();
                runOnUiThread(() -> chatProgress("الرسّام", "صورة " + number + " من " + total,
                        (int) ((number - 1) * 70f / Math.max(1, total))));
                boolean got = false;
                pendingSceneCredits.add("");
                // A scene from the local plan has no English prompt, so the worker is not asked at
                // all: it is drawn here straight away.
                boolean drawHere = !scenes.get(i).image.matches(".*[A-Za-z].*");
                // A harness run can send every scene to the archive, so the subject check, the
                // titles and the corner gate are proved on real archive pictures.
                java.io.File harnessRoot = getExternalFilesDir(null);
                final boolean archiveOnly = new java.io.File(
                        harnessRoot == null ? new java.io.File("/tmp") : harnessRoot,
                        "harness-archive.txt").isFile();
                for (int attempt = 1; attempt <= 2 && !got && !drawHere && !archiveOnly; attempt++) {
                    try {
                        java.io.File workerPicture = fetchSceneImage(scenes.get(i).image);
                        if (pictureMarked(workerPicture)) {
                            android.util.Log.i("WorldNewsEditor", "video order: scene " + number
                                    + " refused, a mark in the corner of the picture");
                            workerPicture.delete();
                            throw new IllegalStateException("marked picture");
                        }
                        images.add(Uri.fromFile(workerPicture));
                        got = true;
                        realPhotos++;
                        imageFailure = null;
                    } catch (Throwable error) {
                        imageFailure = error.getMessage() == null
                                ? error.getClass().getSimpleName() : error.getMessage();
                        android.util.Log.i("WorldNewsEditor", "video order: image " + number
                                + " attempt " + attempt + " failed: " + imageFailure);
                    }
                }
                if (!got) {
                    // Generation refused (the free allowance is per day and a video is six
                    // pictures), so the stock library answers next, with the scene's own words as
                    // the query and its credit line kept on the clip.
                    String sceneWords = i < archiveQueries.size() ? archiveQueries.get(i) : "";
                    // The archive is searched with the scene's own words: a poetic English subject
                    // ("Underwater magic") matches nothing in a captions index, while the subject
                    // stays the filter that refuses a picture whose title is about something else.
                    String query = sceneWords.isEmpty()
                            ? (subjectEnglish.isEmpty()
                                    ? sceneStockQuery(scenes.get(i), culturalOrder) : subjectEnglish)
                            : sceneWords;
                    // Wikimedia Commons first: a documentary needs a real archive picture with a
                    // licence, and the stock library kept returning pictures that did not match.
                    // Only a licensed archive picture is used. The stock library kept returning
                    // pictures that did not match the scene, and a wrong picture is worse than a
                    // drawn clipping: when Commons has nothing, the scene is drawn, not filled.
                    String[] stock = fetchCommonsImage(query, subjectTokens);
                    if (stock != null && pictureMarked(new java.io.File(stock[0]))) {
                        android.util.Log.i("WorldNewsEditor", "video order: scene " + number
                                + " archive picture refused, a mark in the corner");
                        stock = null;
                    }
                    if (stock != null) {
                        android.util.Log.i("WorldNewsEditor", "video order: scene " + number
                                + " archive picture accepted, credit=\"" + stock[1] + "\"");
                        images.add(Uri.fromFile(new File(stock[0])));
                        pendingSceneCredits.set(pendingSceneCredits.size() - 1, stock[1]);
                        got = true;
                        realPhotos++;
                        // The generation error is spent: the scene has a picture now. Leaving it set
                        // aborted the whole order after every scene had already been filled.
                        imageFailure = null;
                        android.util.Log.i("WorldNewsEditor", "video order: scene " + number
                                + " from the stock library, credit=\"" + stock[1] + "\"");
                    }
                }
                if (!got) {
                    // The order is a video, not a picture order: a scene the worker could not draw
                    // is drawn here so the file still exists at the end.
                    File drawn = drawSceneCard(scenes.get(i), number, total);
                    if (drawn != null) {
                        images.add(Uri.fromFile(drawn));
                        got = true;
                        imageFailure = null;
                        android.util.Log.i("WorldNewsEditor",
                                "video order: scene " + number + " drawn on the phone");
                    }
                }
                if (!got) break;
            }
            // Never render and stay quiet: a video of drawn cards instead of photographs is a
            // fact he has to hear before the file lands, not something to discover afterwards.
            if (realPhotos == 0) {
                final String noPhotos = "مفيش ولا صورة حقيقية في الفيديو ده: رصيد الصور المجاني خلص "
                        + "النهاردة والبحث في الأرشيف مالقاش حاجة. المشاهد هتطلع كروت مرسومة، مش صور.";
                android.util.Log.i("WorldNewsEditor", "video order: no real photo in any scene");
                runOnUiThread(() -> chatAppend(noPhotos));
            } else {
                final int photoCount = realPhotos;
                runOnUiThread(() -> chatAppend("الصور: " + photoCount + " من " + scenes.size()
                        + " مشهد بصور حقيقية."));
            }
            final String sceneFailure = imageFailure;
            if (sceneFailure != null) {
                android.util.Log.i("WorldNewsEditor", "video order failed: image: " + sceneFailure);
                runOnUiThread(() -> {
                    videoOrderRunning = false;
                    String line = "الفيديو وقف عند صورة مشهد: " + sceneFailure;
                    chatAppend(line);
                    status(line);
                });
                return;
            }
            // The voice track: the script's own lines, read by Gemini's Arabic voice. A piece with
            // pictures and no narration is a slideshow, and that is not what he asked for.
            StringBuilder script = new StringBuilder();
            for (VideoScene scene : scenes) {
                if (!scene.caption.isEmpty()) script.append(scene.caption).append(". ");
                else if (!scene.headline.isEmpty()) script.append(scene.headline).append(". ");
            }
            String narrationPath = null;
            if (script.length() > 0) {
                runOnUiThread(() -> chatProgress("الصوت", "بيسجّل التعليق", 78));
                try {
                    // The voice he chose, at the speed he approved, for every video the app makes.
                    String readyNarration = readyNarrationFile();
                    narrationPath = readyNarration != null ? readyNarration
                            : GeminiSpeech.generateNarrationBlocking(getApplicationContext(),
                                    script.toString().trim());
                    narrationPath = FfmpegVideoExportEngine.speedNarration(narrationPath,
                            NarrationVoice.TEMPO);
                    android.util.Log.i("WorldNewsEditor", "narration: voice="
                            + NarrationVoice.VOICE + " tempo=" + NarrationVoice.TEMPO
                            + " file=" + narrationPath);
                } catch (Throwable error) {
                    final String why = error.getMessage() == null
                            ? error.getClass().getSimpleName() : error.getMessage();
                    android.util.Log.i("WorldNewsEditor", "video order: tts failed: " + why);
                    // Never silent: the video still lands, and the screen says why it has no voice.
                    runOnUiThread(() -> chatAppend("الفيديو هيطلع من غير صوتنا: " + why));
                }
            }
            // A silent voice track used to abort the whole render: the engine refuses a narration
            // with no sound, so the order ended with no file at all. The order is the point; the
            // voice is the extra. A dead track is dropped, said out loud, and the video still lands.
            if (narrationPath != null
                    && !FfmpegVideoExportEngine.narrationHasSound(narrationPath)) {
                android.util.Log.i("WorldNewsEditor",
                        "video order: narration silent, rendering without it");
                runOnUiThread(() -> chatAppend(
                        "الصوت: التعليق رجع ساكت، فالفيديو هيكمّل من غيره. جرّب التعليق تاني بعد شوية."));
                narrationPath = null;
            }
            final String narration = narrationPath;
            runOnUiThread(() -> buildVideoFromScenes(scenes, images, seconds, tone, narration));
        }).start();
    }

    /**
     * A narration file handed to the screen instead of a spoken one. Debug builds only: the emulator
     * has no Gemini App Check, so no voice can be recorded there, and the rest of the narration path
     * - the speed change, the mix and the file itself - has to be provable without one.
     */
    private String readyNarrationFile() {
        if (!BuildConfig.DEBUG) return null;
        try {
            // The launcher builds a fresh intent for this screen, so an extra handed to the launcher
            // never arrives here. The file is read from the app's own external folder instead.
            File external = getExternalFilesDir(null);
            if (external == null) return null;
            File file = new File(external, "ready-narration.wav");
            return file.isFile() ? file.getAbsolutePath() : null;
        } catch (Throwable ignored) {
            return null;
        }
    }

    /**
     * The model answers with JSON, and the shape of that JSON is not ours to choose: it arrives as an
     * object with a list inside, or as the list itself, and the keys differ from answer to answer.
     * The old parser only accepted {"scenes":[{"image":...}]} and silently threw away a whole plan
     * that used «visual» or «title» - the video then fell back to one repeated headline.
     */
    private java.util.List<VideoScene> parseVideoPlan(String raw) {
        if (raw == null) return null;
        int objectStart = raw.indexOf('{');
        int arrayStart = raw.indexOf('[');
        if (arrayStart >= 0 && (objectStart < 0 || arrayStart < objectStart)) {
            int arrayEnd = raw.lastIndexOf(']');
            if (arrayEnd > arrayStart) {
                java.util.List<VideoScene> fromArray = scenesFromArray(raw.substring(arrayStart, arrayEnd + 1));
                if (fromArray != null && fromArray.size() >= 2) return fromArray;
            }
        }
        if (objectStart < 0) return null;
        int objectEnd = raw.lastIndexOf('}');
        if (objectEnd <= objectStart) return null;
        try {
            org.json.JSONObject root = new org.json.JSONObject(raw.substring(objectStart, objectEnd + 1));
            for (String key : new String[]{"scenes", "shots", "plan", "script", "items", "beats"}) {
                org.json.JSONArray list = root.optJSONArray(key);
                if (list == null) continue;
                java.util.List<VideoScene> scenes = scenesFromArray(list.toString());
                if (scenes != null && !scenes.isEmpty()) return scenes;
            }
            return null;
        } catch (Exception error) {
            return null;
        }
    }

    /** One list of scenes, whatever the keys are called. A scene is never dropped for a missing key. */
    private java.util.List<VideoScene> scenesFromArray(String json) {
        try {
            org.json.JSONArray list = new org.json.JSONArray(json);
            java.util.List<VideoScene> scenes = new java.util.ArrayList<>();
            for (int i = 0; i < list.length(); i++) {
                org.json.JSONObject item = list.optJSONObject(i);
                if (item == null) {
                    String plain = list.optString(i, "").trim();
                    if (!plain.isEmpty()) scenes.add(new VideoScene(trimTo(plain, 60), plain, plain));
                    continue;
                }
                String headline = firstNonEmpty(item, "headline", "title", "heading", "scene", "text", "line");
                String caption = firstNonEmpty(item, "caption", "description", "voiceover", "narration",
                        "body", "detail", "subtitle");
                String image = firstNonEmpty(item, "image", "visual", "prompt", "picture", "image_prompt",
                        "visual_prompt", "image_description");
                if (headline.isEmpty()) headline = caption;
                if (headline.isEmpty() && image.isEmpty()) continue;
                if (headline.isEmpty()) headline = image;
                if (image.isEmpty()) image = headline;
                scenes.add(new VideoScene(trimTo(headline, 60), caption, image));
            }
            return scenes.isEmpty() ? null : scenes;
        } catch (Exception error) {
            return null;
        }
    }

    private static String firstNonEmpty(org.json.JSONObject item, String... keys) {
        for (String key : keys) {
            String value = item.optString(key, "").trim();
            if (!value.isEmpty()) return value;
        }
        return "";
    }

    private static String trimTo(String value, int max) {
        String out = value == null ? "" : value.trim();
        return out.length() > max ? out.substring(0, max).trim() : out;
    }

    /** The subject of his order without the command words: «اعمل لي فيديو عن عيد الفطر مثلا» → «عيد الفطر». */
    private static String extractTopic(String orderText) {
        String text = orderText == null ? "" : orderText.trim();
        String[] strip = {"اعمل لي", "اعملي", "اعمل", "عايز", "عاوز", "عايزك", "فيديو", "موشن", "جرافيك",
                "عن", "مثلا", "مثلاً", "بس", "يكون", "خليه", "خليها", "سريع", "هادي", "ثانية",
                "ثواني", "دقيقة", "من فضلك", "لو سمحت", "make", "a", "video", "about", "fast",
                "second", "seconds", "please"};
        String topic = text;
        for (String word : strip) topic = topic.replace(word, " ");
        topic = topic.replaceAll("\\s+", " ").trim();
        if (topic.isEmpty()) topic = text;
        if (topic.length() > 40) topic = topic.substring(0, 40).trim();
        return topic;
    }

    /**
     * Fixed scene roles for the kind of order, used when the model's own plan cannot be read.
     *
     * The old fallback repeated his sentence as every scene's headline, so a video order came out as
     * «اعمل لي فيديو عن عيد الفطر مثلا» five times - his words, not content. Each role here is a
     * different scene with a different meaning, and the subject he named sits inside them. The
     * English line is what the picture search understands; nothing here states a fact.
     */
    /** The stations of the technology story, in order, with a line each and an archive query. */
    private static final String[][] TECHNOLOGY_STATIONS = {
            {"أدوات حجرية", "أول أداة صنعها الإنسان من الحجر", "stone tools flint handaxe"},
            {"النار", "النار غيّرت الطعام والمسكن والحماية", "prehistoric campfire fire"},
            {"الكتابة", "الكتابة حفظت المعرفة عبر الأجيال", "ancient cuneiform tablet writing"},
            {"الطباعة", "الطباعة نقلت الكتب من نسخة إلى الناس", "historical printing press"},
            {"البخار", "البخار حرّك المصانع والقطارات", "steam engine industrial revolution"},
            {"الكهرباء", "الكهرباء أنارت البيوت والمصانع", "historical electric light bulb"},
            {"الترانزستور", "الترانزستور صغّر الحاسوب", "transistor circuit board close up"}};

    private java.util.List<VideoScene> templatePlan(String orderText) {
        String topic = extractTopic(orderText);
        String text = orderText == null ? "" : orderText;
        if (asksForStations(text)) {
            java.util.List<VideoScene> stations = new java.util.ArrayList<>();
            for (String[] station : TECHNOLOGY_STATIONS) {
                stations.add(new VideoScene(station[0], station[1], station[2]));
            }
            android.util.Log.i("WorldNewsEditor", "video order: station plan scenes=" + stations.size()
                    + " topic=\"" + topic + "\"");
            return stations;
        }
        String[][] roles;
        if (text.contains("عيد") || text.contains("رمضان") || text.contains("فطر") || text.contains("أضحى")
                || text.contains("حج") || text.contains("مولد")) {
            roles = new String[][]{
                    {topic, "eid celebration lanterns night"},
                    {"تكبيرات العيد", "mosque silhouette calligraphy lights"},
                    {"صلاة العيد", "eid prayer congregation outdoors"},
                    {"زكاة الفطر", "charity food donation box"},
                    {"لمّة العائلة", "family gathering feast table"}};
        } else if (text.contains("خبر") || text.contains("عاجل") || text.contains("أنباء")) {
            roles = new String[][]{
                    {topic, "newsroom breaking story desk"},
                    {"التفاصيل", "documents desk close up"},
                    {"الأطراف", "people meeting discussion"},
                    {"السياق", "city street wide context"},
                    {"ما بعد ذلك", "sunrise horizon calm"}};
        } else if (text.contains("منتج") || text.contains("سعر") || text.contains("عرض")) {
            roles = new String[][]{
                    {topic, "product studio shot"},
                    {"الميزات", "product close up detail"},
                    {"الاستخدام", "person using product hands"},
                    {"المقارنة", "two products side by side"},
                    {"السعر", "price tag shopping"}};
        } else {
            roles = new String[][]{
                    {topic, "editorial title background"},
                    {"الفكرة", "idea sketch lightbulb desk"},
                    {"التفاصيل", "close up detail texture"},
                    {"الأثر", "people walking city evening"},
                    {"الخلاصة", "horizon calm closing"}};
        }
        java.util.List<VideoScene> scenes = new java.util.ArrayList<>();
        for (String[] role : roles) scenes.add(new VideoScene(role[0], "", role[1]));
        android.util.Log.i("WorldNewsEditor", "video order: template plan scenes=" + scenes.size()
                + " topic=\"" + topic + "\"");
        return scenes;
    }

    /**
     * A plan made here, on the phone, when the model's plan came back unusable.
     *
     * The order is a video, so the answer is a video: the topic becomes the headline of every scene,
     * the seconds are split evenly, and the renderer draws the cards. It is plainer than a written
     * script and it is still a file he can watch, which is the promise. No invented facts - the
     * words are his own sentence.
     */
    private java.util.List<VideoScene> localVideoPlan(String topic, int seconds) {
        String subject = topic == null ? "" : topic.trim();
        String[] strip = {"اعمل لي", "اعملي", "اعمل", "عايز", "عاوز", "فيديو", "موشن", "جرافيك", "عن",
                "مثلا", "مثلاً", "بس", "يكون", "خليه", "خليها", "سريع", "هادي", "ثانية", "ثواني",
                "make", "a", "video", "about", "fast", "second", "seconds"};
        String headline = subject;
        for (String word : strip) headline = headline.replace(word, " ");
        headline = headline.replaceAll("\\s+", " ").trim();
        if (headline.isEmpty()) headline = subject;
        if (headline.length() > 60) headline = headline.substring(0, 60).trim();
        int count = Math.max(3, Math.min(6, Math.max(1, seconds) / 6));
        java.util.List<VideoScene> scenes = new java.util.ArrayList<>();
        for (int i = 0; i < count; i++) {
            scenes.add(new VideoScene(headline, "", headline + " " + (i + 1)));
        }
        android.util.Log.i("WorldNewsEditor", "video order: local plan scenes=" + count
                + " headline=" + headline);
        return scenes;
    }

    /**
     * What the picture search is asked for, per scene.
     *
     * A generic English description pulled a photograph of foreign women raising glasses for «لمة
     * العائلة» - a wrong picture is worse than no picture, so a cultural scene asks for its own
     * place and people first. Anything else falls back to the description the plan came with.
     */
    /** An order that names the technology story gets the station plan, not five generic scenes. */
    private static boolean asksForStations(String text) {
        if (text == null) return false;
        String lower = text.toLowerCase(java.util.Locale.US);
        int hits = 0;
        for (String word : new String[]{"أدوات", "النار", "الكتابة", "الطباعة", "البخار",
                "الكهرباء", "الترانزستور", "تكنولوجيا", "technology"}) {
            if (lower.contains(word.toLowerCase(java.util.Locale.US))) hits++;
        }
        return hits >= 3;
    }

    private static String sceneStockQuery(VideoScene scene, boolean cultural) {
        String head = scene == null || scene.headline == null ? "" : scene.headline;
        String mapped = null;
        // Only the concepts a stock library reliably has in an Egyptian form keep a photograph.
        // Family, charity and celebration pictures came back as a stranger's party, a hand holding
        // an object and a pile of bananas: a wrong picture is worse than the designed field, so
        // those scenes are drawn instead of guessed at.
        if (head.contains("تكبير") || head.contains("أذان") || head.contains("منارة")) {
            mapped = "mosque minaret egypt";
        } else if (head.contains("صلاة") || head.contains("مسجد") || head.contains("جامع")) {
            mapped = "mosque egypt courtyard";
        } else if (head.contains("هلال") || head.contains("رؤية")) {
            mapped = "crescent moon night sky";
        } else if (head.contains("صائم") || head.contains("صيام") || head.contains("إفطار") || head.contains("سحور")) {
            mapped = "iftar table ramadan food";
        } else if (head.contains("فانوس") || head.contains("زينة") || head.contains("استقبال")
                || head.contains("عيد")) {
            mapped = "eid lanterns cairo";
        }
        if (mapped != null) return mapped;
        // A cultural scene with no matching words gets no picture at all: the designed field is
        // cleaner than a photograph of the wrong people in the wrong country.
        if (cultural) return null;
        String image = scene == null || scene.image == null ? "" : scene.image.trim();
        if (image.matches(".*[A-Za-z].*")) return image;
        return head;
    }

    /** An order about a religious or national occasion: its pictures have to be of that place. */
    private static boolean isCulturalOrder(String text) {
        if (text == null) return false;
        return text.contains("عيد") || text.contains("رمضان") || text.contains("فطر")
                || text.contains("أضحى") || text.contains("حج") || text.contains("مولد")
                || text.contains("مصر") || text.contains("مصري");
    }

    /** «Photo by X on Pixabay» in the words and the script he reads: «الصورة: X — Pixabay». */
    private static String arabicCredit(String raw) {
        String credit = raw == null ? "" : raw.trim();
        if (credit.isEmpty()) return "";
        String author = credit;
        String source = "Pixabay";
        if (author.startsWith("Photo by ")) author = author.substring("Photo by ".length());
        int on = author.lastIndexOf(" on ");
        if (on > 0) {
            source = author.substring(on + 4).trim();
            author = author.substring(0, on).trim();
        }
        if (author.isEmpty()) return "";
        return "الصورة: " + author + " — " + source;
    }

    /**
     * One picture from the stock library, saved in the cache. Returns {path, credit line}, or null
     * when the library has nothing - and then the scene is drawn, never left empty.
     */
    /**
     * A real archive picture from Wikimedia Commons, with its licence. Commons answers without a
     * key and its files are free to reuse, which the stock library's results were not reliable at.
     * Returns {path, credit} or null.
     */
    private String[] fetchCommonsImage(String rawQuery) {
        return fetchCommonsImage(rawQuery, java.util.Collections.<String>emptyList());
    }

    /**
     * An archive picture that must mention the video's subject in its own title. A street in New
     * York in a video about the Red Sea is worse than no picture at all, so a candidate whose title
     * carries none of the subject's words is refused and the scene is drawn instead.
     */
    private String[] fetchCommonsImage(String rawQuery, java.util.List<String> subjectTokens) {
        if (rawQuery == null || rawQuery.trim().isEmpty()) return null;
        // A picture already fetched for this query is reused: a repeat run (or a second video on the
        // same subject) must not depend on the archive answering again.
        String key = Integer.toHexString(rawQuery.trim().toLowerCase(java.util.Locale.US).hashCode());
        File cached = new File(getCacheDir(), "archive-" + key + ".jpg");
        File cachedCredit = new File(getCacheDir(), "archive-" + key + ".txt");
        if (subjectTokens.isEmpty() && cached.isFile() && cached.length() > 4000) {
            String credit = "";
            try (java.io.FileInputStream creditIn = new java.io.FileInputStream(cachedCredit)) {
                java.io.ByteArrayOutputStream creditBuffer = new java.io.ByteArrayOutputStream();
                byte[] creditChunk = new byte[1024];
                int creditRead;
                while ((creditRead = creditIn.read(creditChunk)) > 0) creditBuffer.write(creditChunk, 0, creditRead);
                credit = creditBuffer.toString("UTF-8").trim();
            } catch (Throwable ignored) {
            }
            android.util.Log.i("WorldNewsEditor", "archive picture for \"" + rawQuery + "\" from cache: "
                    + cached.getName());
            return new String[]{cached.getAbsolutePath(), credit.isEmpty()
                    ? "الصورة: أرشيف" : credit};
        }
        for (int attempt = 1; attempt <= 3; attempt++) {
            String[] found = fetchCommonsOnce(rawQuery, key, cached, cachedCredit, subjectTokens);
            if (found != null) return found;
            android.util.Log.i("WorldNewsEditor", "archive attempt " + attempt + " found nothing for \""
                    + rawQuery + "\"");
            try {
                Thread.sleep(1200L * attempt);
            } catch (InterruptedException ignored) {
                Thread.currentThread().interrupt();
                break;
            }
        }
        return subjectTokens.isEmpty() ? fetchOpenverseImage(rawQuery, key, cached, cachedCredit) : null;
    }

    /** One Wikimedia Commons search, saved under the query's cache name. */
    private String[] fetchCommonsOnce(String rawQuery, String key, File cached, File cachedCredit,
            java.util.List<String> subjectTokens) {
        if (rawQuery == null || rawQuery.trim().isEmpty()) return null;
        try {
            String search = java.net.URLEncoder.encode(rawQuery.trim() + " filetype:bitmap", "UTF-8");
            String url = "https://commons.wikimedia.org/w/api.php?action=query&format=json"
                    + "&generator=search&gsrsearch=" + search
                    + "&gsrnamespace=6&gsrlimit=10&prop=imageinfo"
                    + "&iiprop=url|size|extmetadata&iiurlwidth=1400";
            java.net.HttpURLConnection connection =
                    (java.net.HttpURLConnection) new java.net.URL(url).openConnection();
            connection.setConnectTimeout(15000);
            connection.setReadTimeout(20000);
            connection.setRequestProperty("User-Agent", "AinAlKhabar/1.0 (news video editor)");
            java.io.InputStream stream = connection.getInputStream();
            java.io.ByteArrayOutputStream buffer = new java.io.ByteArrayOutputStream();
            byte[] chunk = new byte[8192];
            int read;
            while ((read = stream.read(chunk)) > 0) buffer.write(chunk, 0, read);
            stream.close();
            org.json.JSONObject root = new org.json.JSONObject(buffer.toString("UTF-8"));
            org.json.JSONObject pages = root.optJSONObject("query") == null ? null
                    : root.getJSONObject("query").optJSONObject("pages");
            if (pages == null) return null;
            java.util.Iterator<String> keys = pages.keys();
            while (keys.hasNext()) {
                org.json.JSONObject page = pages.optJSONObject(keys.next());
                if (page == null) continue;
                org.json.JSONArray info = page.optJSONArray("imageinfo");
                if (info == null || info.length() == 0) continue;
                org.json.JSONObject first = info.optJSONObject(0);
                if (first == null) continue;
                String picture = first.optString("thumburl", first.optString("url", ""));
                if (picture.isEmpty()) continue;
                // A montage of several pictures reads as a contact sheet, not as an archive print.
                String title = page.optString("title", "").toLowerCase(java.util.Locale.US);
                // A contact sheet, a map, a diagram or a crest is not a photograph of the subject:
                // a topographic map of the Red Sea passed every other test and would have shipped.
                if (title.contains("collage") || title.contains("montage") || title.contains("grid")
                        || title.contains("comparison") || title.contains("map")
                        || title.contains("topographic") || title.contains("diagram")
                        || title.contains("chart") || title.contains("logo")
                        || title.contains("seal") || title.contains("coat of arms")
                        || title.contains("satellite image")) continue;
                // The picture must be about the video's subject, and its own title has to say so:
                // a street in New York passed every other test and landed in a video about the Red Sea.
                if (!subjectTokens.isEmpty()) {
                    boolean matches = false;
                    for (String token : subjectTokens) if (title.contains(token)) { matches = true; break; }
                    if (!matches) {
                        android.util.Log.i("WorldNewsEditor", "archive picture refused, not about the subject: "
                                + title);
                        continue;
                    }
                }
                int width = first.optInt("width", 0), height = first.optInt("height", 0);
                if (width > 0 && height > 0) {
                    float ratio = width / (float) height;
                    if (ratio > 2.2f || ratio < 0.65f || width < 700) continue;
                }
                org.json.JSONObject meta = first.optJSONObject("extmetadata");
                String artist = meta == null ? "" : stripHtml(meta.optJSONObject("Artist") == null
                        ? "" : meta.getJSONObject("Artist").optString("value", ""));
                String licence = meta == null ? "" : stripHtml(meta.optJSONObject("LicenseShortName") == null
                        ? "" : meta.getJSONObject("LicenseShortName").optString("value", ""));
                java.net.HttpURLConnection download =
                        (java.net.HttpURLConnection) new java.net.URL(picture).openConnection();
                download.setConnectTimeout(15000);
                download.setReadTimeout(30000);
                download.setRequestProperty("User-Agent", "AinAlKhabar/1.0 (news video editor)");
                java.io.InputStream image = download.getInputStream();
                File out = new File(getCacheDir(), "commons-" + System.currentTimeMillis() + ".jpg");
                java.io.FileOutputStream writer = new java.io.FileOutputStream(out);
                byte[] block = new byte[16384];
                int count;
                while ((count = image.read(block)) > 0) writer.write(block, 0, count);
                writer.close();
                image.close();
                if (out.length() < 4000) {
                    //noinspection ResultOfMethodCallIgnored
                    out.delete();
                    continue;
                }
                String credit = "الصورة: " + (artist.isEmpty() ? "Wikimedia Commons" : artist)
                        + (licence.isEmpty() ? " — Wikimedia Commons" : " — " + licence);
                try {
                    java.io.FileOutputStream keep = new java.io.FileOutputStream(cached);
                    java.io.FileInputStream savedIn = new java.io.FileInputStream(out);
                    byte[] move = new byte[16384];
                    int moved;
                    while ((moved = savedIn.read(move)) > 0) keep.write(move, 0, moved);
                    savedIn.close();
                    keep.close();
                    java.io.FileOutputStream creditOut = new java.io.FileOutputStream(cachedCredit);
                    creditOut.write(credit.getBytes("UTF-8"));
                    creditOut.close();
                } catch (Throwable ignored) {
                }
                android.util.Log.i("WorldNewsEditor", "commons picture for \"" + rawQuery + "\": "
                        + out.getName() + " credit=\"" + credit + "\"");
                return new String[]{out.getAbsolutePath(), credit};
            }
        } catch (Throwable error) {
            android.util.Log.i("WorldNewsEditor", "commons picture failed: "
                    + (error.getMessage() == null ? error.getClass().getSimpleName() : error.getMessage()));
        }
        return null;
    }

    /**
     * Openverse answers with openly licensed pictures from many archives, and it is the second
     * source when Wikimedia has nothing for a query. Same rules: a real picture, a real credit.
     */
    private String[] fetchOpenverseImage(String rawQuery, String key, File cached, File cachedCredit) {
        if (rawQuery == null || rawQuery.trim().isEmpty()) return null;
        try {
            String query = java.net.URLEncoder.encode(rawQuery.trim(), "UTF-8");
            String url = "https://api.openverse.org/v1/images/?q=" + query
                    + "&page_size=12&license_type=all&filter_dead=true";
            java.net.HttpURLConnection connection =
                    (java.net.HttpURLConnection) new java.net.URL(url).openConnection();
            connection.setConnectTimeout(15000);
            connection.setReadTimeout(20000);
            connection.setRequestProperty("User-Agent", "AinAlKhabar/1.0 (news video editor)");
            java.io.InputStream stream = connection.getInputStream();
            java.io.ByteArrayOutputStream buffer = new java.io.ByteArrayOutputStream();
            byte[] chunk = new byte[8192];
            int read;
            while ((read = stream.read(chunk)) > 0) buffer.write(chunk, 0, read);
            stream.close();
            org.json.JSONObject root = new org.json.JSONObject(buffer.toString("UTF-8"));
            org.json.JSONArray results = root.optJSONArray("results");
            if (results == null) return null;
            for (int i = 0; i < results.length(); i++) {
                org.json.JSONObject item = results.optJSONObject(i);
                if (item == null) continue;
                String picture = item.optString("url", "");
                if (picture.isEmpty()) continue;
                int width = item.optInt("width", 0), height = item.optInt("height", 0);
                if (width > 0 && height > 0) {
                    float ratio = width / (float) height;
                    if (ratio > 2.2f || ratio < 0.65f || width < 700) continue;
                }
                java.net.HttpURLConnection download =
                        (java.net.HttpURLConnection) new java.net.URL(picture).openConnection();
                download.setConnectTimeout(15000);
                download.setReadTimeout(30000);
                download.setRequestProperty("User-Agent", "AinAlKhabar/1.0 (news video editor)");
                java.io.InputStream image = download.getInputStream();
                File out = new File(getCacheDir(), "openverse-" + System.currentTimeMillis() + ".jpg");
                java.io.FileOutputStream writer = new java.io.FileOutputStream(out);
                byte[] block = new byte[16384];
                int count;
                while ((count = image.read(block)) > 0) writer.write(block, 0, count);
                writer.close();
                image.close();
                if (out.length() < 4000) {
                    //noinspection ResultOfMethodCallIgnored
                    out.delete();
                    continue;
                }
                String creator = item.optString("creator", "");
                String licence = item.optString("license", "");
                String credit = "الصورة: " + (creator.isEmpty() ? "Openverse" : creator)
                        + (licence.isEmpty() ? " — Openverse" : " — " + licence.toUpperCase(java.util.Locale.US));
                try {
                    java.io.FileOutputStream keep = new java.io.FileOutputStream(cached);
                    java.io.FileInputStream readBack = new java.io.FileInputStream(out);
                    byte[] move = new byte[16384];
                    int moved;
                    while ((moved = readBack.read(move)) > 0) keep.write(move, 0, moved);
                    readBack.close();
                    keep.close();
                    java.io.FileOutputStream creditOut = new java.io.FileOutputStream(cachedCredit);
                    creditOut.write(credit.getBytes("UTF-8"));
                    creditOut.close();
                } catch (Throwable ignored) {
                }
                android.util.Log.i("WorldNewsEditor", "openverse picture for \"" + rawQuery + "\": "
                        + out.getName() + " credit=\"" + credit + "\"");
                return new String[]{out.getAbsolutePath(), credit};
            }
        } catch (Throwable error) {
            android.util.Log.i("WorldNewsEditor", "openverse picture failed: "
                    + (error.getMessage() == null ? error.getClass().getSimpleName() : error.getMessage()));
        }
        return null;
    }

    private static String stripHtml(String value) {
        if (value == null) return "";
        return value.replaceAll("<[^>]*>", "").replace("&amp;", "&").trim();
    }

    private String[] fetchSceneStock(String rawQuery) {
        String query = rawQuery == null ? "" : rawQuery.trim();
        int cut = query.indexOf(", photorealistic");
        if (cut > 0) query = query.substring(0, cut);
        String[] words = query.split("\\s+");
        if (words.length > 5) {
            StringBuilder kept = new StringBuilder();
            for (int i = 0; i < 5; i++) {
                if (i > 0) kept.append(' ');
                kept.append(words[i]);
            }
            query = kept.toString();
        }
        query = query.trim();
        if (query.isEmpty()) return null;
        java.net.HttpURLConnection connection = null;
        try {
            java.net.URL url = new java.net.URL("https://image-gen.sozanhnedy.workers.dev/stock?q="
                    + java.net.URLEncoder.encode(query, "UTF-8") + "&count=1");
            connection = (java.net.HttpURLConnection) url.openConnection();
            connection.setRequestMethod("GET");
            connection.setConnectTimeout(20000);
            connection.setReadTimeout(30000);
            if (connection.getResponseCode() != 200) {
                android.util.Log.i("WorldNewsEditor", "video order: stock answered "
                        + connection.getResponseCode() + " for \"" + query + "\"");
                return null;
            }
            org.json.JSONArray results = stockResults(readAll(connection.getInputStream()));
            if (results == null || results.length() == 0) return null;
            org.json.JSONObject item = results.optJSONObject(0);
            if (item == null) return null;
            String imageUrl = item.optString("image_url", "");
            if (imageUrl.isEmpty()) return null;
            java.net.HttpURLConnection image =
                    (java.net.HttpURLConnection) new java.net.URL(imageUrl).openConnection();
            image.setConnectTimeout(20000);
            image.setReadTimeout(40000);
            File saved = new File(getCacheDir(), "scene-stock-" + System.currentTimeMillis() + ".jpg");
            try (java.io.InputStream in = image.getInputStream();
                 java.io.FileOutputStream out = new java.io.FileOutputStream(saved)) {
                byte[] buffer = new byte[1 << 16];
                int read;
                while ((read = in.read(buffer)) > 0) out.write(buffer, 0, read);
            } finally {
                image.disconnect();
            }
            if (saved.length() == 0) return null;
            return new String[]{saved.getAbsolutePath(), arabicCredit(item.optString("credit_line", ""))};
        } catch (Exception error) {
            android.util.Log.i("WorldNewsEditor", "video order: stock failed: " + error);
            return null;
        } finally {
            if (connection != null) connection.disconnect();
        }
    }

    /** One picture from the Worker, saved in the app's cache. The caller deletes nothing: it is cache. */
    private File fetchSceneImage(String english) throws Exception {
        java.net.HttpURLConnection connection = null;
        try {
            java.net.URL url = new java.net.URL("https://image-gen.sozanhnedy.workers.dev");
            connection = (java.net.HttpURLConnection) url.openConnection();
            connection.setRequestMethod("POST");
            connection.setConnectTimeout(60000);
            connection.setReadTimeout(120000);
            connection.setDoOutput(true);
            connection.setRequestProperty("Content-Type", "application/json; charset=utf-8");
            String body = "{\"prompt\":\"" + english.replace("\\", "\\\\").replace("\"", "\\\"")
                    + "\",\"steps\":4}";
            try (java.io.OutputStream out = connection.getOutputStream()) {
                out.write(body.getBytes(java.nio.charset.StandardCharsets.UTF_8));
            }
            int code = connection.getResponseCode();
            if (code != 200) {
                String message = readWorkerMessage(connection.getErrorStream());
                throw new IllegalStateException(message == null || message.trim().isEmpty()
                        ? ("خدمة الصور رجعت " + code) : message);
            }
            File saved = new File(getCacheDir(), "scene-" + System.currentTimeMillis() + ".jpg");
            try (java.io.InputStream in = connection.getInputStream();
                 java.io.FileOutputStream out = new java.io.FileOutputStream(saved)) {
                byte[] buffer = new byte[1 << 16];
                int read;
                while ((read = in.read(buffer)) > 0) out.write(buffer, 0, read);
            }
            if (saved.length() == 0) throw new IllegalStateException("رجعت صورة فاضية.");
            return saved;
        } finally {
            if (connection != null) connection.disconnect();
        }
    }

    /**
     * The scenes become the timeline, so the video he asked for is the video he gets - not the clips
     * that happened to be open. The chat says so before it happens.
     */
    /** One credit line per scene, so a stock picture in a scene keeps its rights line. */
    private java.util.List<String> pendingSceneCredits = new java.util.ArrayList<>();
    /** The scene plan the editor opens, written when a video order has its pictures. */
    private String sceneProjectPath;

    private void buildVideoFromScenes(java.util.List<VideoScene> scenes, java.util.List<Uri> images,
            int seconds, String tone, String narrationPath) {
        clips.clear();
        clipDurations.clear();
        clipStarts.clear();
        clipZooms.clear();
        clipFilters.clear();
        clipCaptions.clear();
        clipCredits.clear();
        clipHeadlines.clear();
        clipRotations.clear();
        clipBrightness.clear();
        clipContrast.clear();
        clipSaturation.clear();
        clipSharpen.clear();
        clipVignette.clear();
        clipWarmth.clear();
        clipPanX.clear();
        clipPanY.clear();
        int count = Math.min(scenes.size(), images.size());
        for (int i = 0; i < count; i++) addClipToTimeline(images.get(i));
        // The narration decides the length: a voice track cut off mid-sentence is worse than a
        // video that runs a little longer than he asked for.
        long audioMs = 0L;
        if (narrationPath != null) {
            android.media.MediaPlayer probe = new android.media.MediaPlayer();
            try {
                probe.setDataSource(narrationPath);
                probe.prepare();
                audioMs = probe.getDuration();
            } catch (Exception ignored) {
            } finally {
                probe.release();
            }
        }
        int per = Math.max(2, Math.min(8, seconds / Math.max(1, count)));
        if (audioMs > 0) {
            per = (int) Math.max(2, Math.min(15, Math.round((audioMs / 1000.0) / Math.max(1, count)) + 1));
        }
        defaultClipSeconds = per;
        narrationUri = narrationPath == null ? null : Uri.fromFile(new File(narrationPath));
        // The project's narration replaces whatever was muted before it: a stale savedNarration
        // would come back on the next tap instead of this project's own audio.
        savedNarration = null;
        for (int i = 0; i < count && i < clipCaptions.size(); i++) {
            clipCaptions.set(i, scenes.get(i).caption);
            clipHeadlines.set(i, scenes.get(i).headline);
            clipCredits.set(i, i < pendingSceneCredits.size() ? pendingSceneCredits.get(i) : "");
        }
        writeSceneProject(scenes, images, per);
        cardVisible = true;
        transitionMs = "fast".equals(tone) ? 250L : "calm".equals(tone) ? 900L : 400L;
        selectedClip = 0;
        normaliseClipLists();
        // On the chat screen there is no timeline to redraw; the lists above are all the engine
        // needs, and the video lands in the gallery and the chat either way.
        if (!chatOnly) {
            renderClips();
            updateLibrary();
            updateTimeReadout();
            showClip(0);
        }
        int total = per * count;
        android.util.Log.i("WorldNewsEditor", "video order built: scenes=" + count
                + " per=" + per + " total=" + total + " tone=" + tone);
        chatAppend("المحرر: ظبط التايم لاين — " + count + " مشهد، حوالي " + total + " ثانية"
                + (narrationPath == null ? " (من غير تعليق صوتي)" : " مع تعليق صوتي") + ". ببدأ الرندر…");
        videoOrderInChat = true;
        videoChatPercent = -1;
        if (ANIMATED_EXPORT) {
            startAnimatedExport(scenes, images, count, per, narrationPath);
            return;
        }
        export();
    }

    /** Every scene is drawn as a moving picture from the catalog preset; this is the video order path. */
    private void startAnimatedExport(java.util.List<VideoScene> scenes, java.util.List<Uri> images,
            int count, int per, String narrationPath) {
        final MotionPreset preset = MotionPreset.get(getApplicationContext());
        // The collage is a vertical form, like the reference: 1080x1920 at 30 frames a second.
        final int renderWidth = 1080, renderHeight = 1920, fps = Math.max(24, preset.fps);
        File directory = getExternalFilesDir(Environment.DIRECTORY_MOVIES);
        if (directory == null) directory = getFilesDir();
        File outputDir = new File(directory, "WorldNews");
        if (!outputDir.exists() && !outputDir.mkdirs()) {
            status("تعذر تجهيز مجلد الفيديو على الهاتف.");
            return;
        }
        final File output = new File(outputDir, "world-news-" + System.currentTimeMillis() + ".mp4");
        final String voice = narrationPath;
        final int sceneCount = count;
        final int baseSeconds = per;
        exporting = true;
        status("جارٍ التصدير… 0%");
        new Thread(() -> {
            File work = new File(getCacheDir(), "anim-" + System.currentTimeMillis());
            java.util.List<File> dirs = new java.util.ArrayList<>();
            java.util.List<Float> lengths = new java.util.ArrayList<>();
            try {
                float total = Math.max(sceneCount * (float) baseSeconds, 2f);
                if (voice != null) {
                    android.media.MediaPlayer probe = new android.media.MediaPlayer();
                    try {
                        probe.setDataSource(voice);
                        probe.prepare();
                        total = Math.max(total, probe.getDuration() / 1000f);
                    } catch (Exception ignored) {
                    } finally {
                        probe.release();
                    }
                }
                float each = total / Math.max(1, sceneCount);
                final CardCatalog sceneCatalog = CardCatalog.get(getApplicationContext());
                final boolean sceneBreaking = breakingFromOrder;
                final CardTemplate sceneTemplate = templateNamedInOrder && sceneCatalog != null
                        ? sceneCatalog.byId(CardCatalog.selectedId) : null;
                for (int i = 0; i < sceneCount && i < images.size(); i++) {
                    final int number = i + 1;
                    runOnUiThread(() -> chatProgress("الموشن", "مشهد " + number + " من " + sceneCount,
                            10 + (int) ((number - 1) * 70f / Math.max(1, sceneCount))));
                    CollageRenderer.Scene scene = new CollageRenderer.Scene();
                    scene.title = scenes.get(i).headline == null ? "" : scenes.get(i).headline;
                    scene.line1 = scenes.get(i).caption == null ? "" : scenes.get(i).caption;
                    if (scene.line1.trim().isEmpty()) scene.line1 = "المحطة " + arabicIndex(number);
                    scene.line2 = "";
                    scene.credit = i < pendingSceneCredits.size() ? pendingSceneCredits.get(i) : "";
                    // No date is drawn unless the scene text carries one: an invented year is worse
                    // than no year.
                    scene.year = yearIn(scene.title + " " + scene.line1);
                    scene.seed = number;
                    scene.seconds = each;
                    scene.photo = decodeScenePhoto(images.get(i), renderWidth);
                    File dir = new File(work, "scene" + i);
                    int frames;
                    if (sceneTemplate != null) {
                        // A template the order named draws the scene: the collage stays for the
                        // documentary order that named none.
                        frames = TemplateSceneRenderer.render(dir, renderWidth, renderHeight, fps,
                                each, sceneCatalog, sceneTemplate, scene.photo, scene.title,
                                scene.line1, "", sceneBreaking, scene.credit);
                        android.util.Log.i("WorldNewsEditor", "animated export: scene " + number
                                + " drawn with template " + sceneTemplate.id
                                + (sceneBreaking ? " (عاجل)" : ""));
                    } else {
                        frames = CollageRenderer.render(dir, renderWidth, renderHeight, fps, scene);
                    }
                    if (scene.photo != null) scene.photo.recycle();
                    android.util.Log.i("WorldNewsEditor", "animated export: scene " + number
                            + " frames=" + frames + " seconds=" + each
                            + " photo=" + (scene.photo != null));
                    if (frames <= 0) throw new IllegalStateException("scene " + number + " drew no frames");
                    dirs.add(dir);
                    lengths.add(each);
                }
                runOnUiThread(() -> chatProgress("الرندر", "تجميع الفيديو", 85));
                if (!FfmpegVideoExportEngine.available()) {
                    // No native engine on this device: say it before a five minute render that
                    // cannot finish, and say it in Arabic.
                    runOnUiThread(() -> {
                        exporting = false;
                        videoOrderInChat = false;
                        videoOrderRunning = false;
                        String line = "التصدير مش متاح على الجهاز ده: محرك الفيديو (ffmpeg) مش قادر يقوم.";
                        chatAppend(line);
                        status(line);
                    });
                    return;
                }
                FfmpegVideoExportEngine engine = new FfmpegVideoExportEngine(getApplicationContext());
                engine.assembleAnimated(dirs, lengths, fps, renderWidth, renderHeight, voice, output,
                        new VideoExportEngine.Listener() {
                            @Override public void onProgress(int percent) {
                                runOnUiThread(() -> status("جارٍ التصدير… " + percent + "%"));
                            }
                            @Override public void onCompleted(File file) { }
                            @Override public void onError(Exception error) { }
                        });
                android.util.Log.i("WorldNewsEditor", "animated export done: " + output.getName()
                        + " " + output.length() + " bytes preset=" + preset.presetName);
                runOnUiThread(() -> {
                    exporting = false;
                    lastExportUri = publishToGallery(output);
                    videoOrderInChat = false;
                    videoOrderRunning = false;
                    status("تم التصدير وحفظته في الاستوديو، في مجلد World News.");
                    chatVideoReady(output);
                });
            } catch (Throwable error) {
                String detail = error.getMessage() == null ? error.getClass().getSimpleName() : error.getMessage();
                android.util.Log.i("WorldNewsEditor", "animated export failed: " + detail);
                runOnUiThread(() -> {
                    exporting = false;
                    videoOrderInChat = false;
                    videoOrderRunning = false;
                    String line = detail != null && (detail.contains("FFmpegKit")
                            || detail.contains("UnsatisfiedLink"))
                            ? "التصدير مش متاح على الجهاز ده: محرك الفيديو (ffmpeg) مش قادر يقوم."
                            : "الفيديو وقف في المحرك: " + detail;
                    chatAppend(line);
                    status(line);
                });
            } finally {
                deleteTree(work);
            }
        }).start();
    }

    /**
     * The scenes and their pictures as a small project file, so the editor opens on exactly what
     * the order produced: the words, the credit line, the picture on disk and the seconds.
     */
    private void writeSceneProject(java.util.List<VideoScene> scenes, java.util.List<Uri> images,
            int per) {
        if (scenes == null || images == null) return;
        try {
            org.json.JSONArray array = new org.json.JSONArray();
            int count = Math.min(scenes.size(), images.size());
            for (int i = 0; i < count; i++) {
                org.json.JSONObject item = new org.json.JSONObject();
                item.put("title", scenes.get(i).headline == null ? "" : scenes.get(i).headline);
                item.put("line", scenes.get(i).caption == null ? "" : scenes.get(i).caption);
                item.put("credit", i < pendingSceneCredits.size() ? pendingSceneCredits.get(i) : "");
                Uri image = images.get(i);
                item.put("image", image == null ? "" : image.getPath() == null ? "" : image.getPath());
                item.put("seconds", per);
                array.put(item);
            }
            org.json.JSONObject root = new org.json.JSONObject();
            root.put("scenes", array);
            File folder = new File(getCacheDir(), "scene-editor");
            if (!folder.exists() && !folder.mkdirs()) return;
            File file = new File(folder, "project-" + System.currentTimeMillis() + ".json");
            try (java.io.FileOutputStream out = new java.io.FileOutputStream(file)) {
                out.write(root.toString().getBytes("UTF-8"));
            }
            sceneProjectPath = file.getAbsolutePath();
            android.util.Log.i("WorldNewsEditor", "scene editor project: " + sceneProjectPath
                    + " scenes=" + count);
        } catch (Throwable error) {
            android.util.Log.i("WorldNewsEditor", "scene editor project failed: " + error);
        }
    }

    /** A four-digit year in the scene becomes the big yellow number, the way the reference does it. */
    private static String yearIn(String text) {
        if (text == null) return "";
        java.util.regex.Matcher matcher = java.util.regex.Pattern
                .compile("(1[89][0-9]{2}|20[0-9]{2})").matcher(text);
        return matcher.find() ? matcher.group(1) : "";
    }

    private static String arabicIndex(int number) {
        String[] digits = {"٠", "١", "٢", "٣", "٤", "٥", "٦", "٧", "٨", "٩"};
        StringBuilder out = new StringBuilder();
        for (char c : String.valueOf(number).toCharArray()) {
            out.append(c >= '0' && c <= '9' ? digits[c - '0'] : String.valueOf(c));
        }
        return out.toString();
    }

    private static void deleteTree(File file) {
        if (file == null || !file.exists()) return;
        File[] children = file.listFiles();
        if (children != null) for (File child : children) deleteTree(child);
        //noinspection ResultOfMethodCallIgnored
        file.delete();
    }

    /** A photo for one scene, sampled down: the frames are 720p, so a full-size bitmap is waste. */
    private android.graphics.Bitmap decodeScenePhoto(Uri uri, int targetWidth) {
        try {
            android.graphics.BitmapFactory.Options bounds = new android.graphics.BitmapFactory.Options();
            bounds.inJustDecodeBounds = true;
            java.io.InputStream probe = getContentResolver().openInputStream(uri);
            android.graphics.BitmapFactory.decodeStream(probe, null, bounds);
            if (probe != null) probe.close();
            int sample = 1;
            while (bounds.outWidth / (sample * 2) >= targetWidth) sample *= 2;
            android.graphics.BitmapFactory.Options options = new android.graphics.BitmapFactory.Options();
            options.inSampleSize = sample;
            java.io.InputStream stream = getContentResolver().openInputStream(uri);
            android.graphics.Bitmap bitmap = android.graphics.BitmapFactory.decodeStream(stream, null, options);
            if (stream != null) stream.close();
            return bitmap;
        } catch (Throwable error) {
            android.util.Log.i("WorldNewsEditor", "animated export: photo unreadable: "
                    + (error.getMessage() == null ? error.getClass().getSimpleName() : error.getMessage()));
            return null;
        }
    }


    /**
     * One scene drawn on the phone: the same card the export draws, as a still.
     *
     * A video order used to stop dead when the picture service answered «الرصيد خلص» - the free
     * allowance is 60 pictures a day and one video is six of them. The order is a video, so a
     * scene with no picture from the worker is drawn here instead: a designed field in the brand's
     * colours, shapes, rules, the brand line and the scene number. The headline and the caption are
     * left to the card, which draws them - printing them here put every line on screen twice.
     */
    /**
     * One big drawn element per scene, in the brand's gold, in the band the card actually shows.
     *
     * The card crops the still to its middle band, so anything drawn near the top is invisible and a
     * scene with no photograph looked empty. Each scene gets a different shape at a different
     * position and size, so five designed scenes are not five copies of the same picture.
     */
    private void drawSceneIcon(Canvas canvas, String headline, int number, int width, int height) {
        String head = headline == null ? "" : headline;
        android.graphics.Paint line = new android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG);
        line.setStyle(android.graphics.Paint.Style.STROKE);
        line.setStrokeCap(android.graphics.Paint.Cap.ROUND);
        line.setStrokeJoin(android.graphics.Paint.Join.ROUND);
        line.setColor(0xE6E8C36A);
        android.graphics.Paint fill = new android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG);
        fill.setColor(0x22E8C36A);
        float size = width * (number % 2 == 0 ? 0.34f : 0.42f);
        float cx = width * (number % 3 == 0 ? 0.30f : number % 3 == 1 ? 0.50f : 0.70f);
        float cy = height * 0.5f;
        line.setStrokeWidth(Math.max(6f, size * 0.028f));

        if (head.contains("مسجد") || head.contains("صلاة") || head.contains("تكبير") || head.contains("جامع")) {
            android.graphics.RectF dome = new android.graphics.RectF(cx - size * 0.52f, cy - size * 0.42f,
                    cx + size * 0.52f, cy + size * 0.22f);
            canvas.drawArc(dome, 180f, 180f, true, fill);
            canvas.drawArc(dome, 180f, 180f, false, line);
            canvas.drawRect(cx - size * 0.52f, cy + size * 0.22f, cx + size * 0.52f, cy + size * 0.52f, line);
            canvas.drawLine(cx + size * 0.78f, cy + size * 0.52f, cx + size * 0.78f, cy - size * 0.52f, line);
            canvas.drawCircle(cx + size * 0.78f, cy - size * 0.60f, size * 0.07f, line);
        } else if (head.contains("طفل") || head.contains("بهجة") || head.contains("عيدية")) {
            float r = size * 0.17f;
            canvas.drawCircle(cx - size * 0.34f, cy - size * 0.18f, r, line);
            canvas.drawCircle(cx, cy - size * 0.38f, r, line);
            canvas.drawCircle(cx + size * 0.34f, cy - size * 0.10f, r, line);
            canvas.drawLine(cx - size * 0.34f, cy + r, cx - size * 0.28f, cy + size * 0.48f, line);
            canvas.drawLine(cx, cy - size * 0.20f, cx + size * 0.04f, cy + size * 0.30f, line);
            canvas.drawLine(cx + size * 0.34f, cy + size * 0.06f, cx + size * 0.38f, cy + size * 0.52f, line);
        } else if (head.contains("رحم") || head.contains("عائلة") || head.contains("لمة") || head.contains("بيت")) {
            // A house: roof, body, door.
            android.graphics.Path roof = new android.graphics.Path();
            roof.moveTo(cx - size * 0.55f, cy - size * 0.05f);
            roof.lineTo(cx, cy - size * 0.50f);
            roof.lineTo(cx + size * 0.55f, cy - size * 0.05f);
            canvas.drawPath(roof, line);
            canvas.drawRect(cx - size * 0.42f, cy - size * 0.05f, cx + size * 0.42f, cy + size * 0.50f, line);
            canvas.drawRect(cx - size * 0.12f, cy + size * 0.14f, cx + size * 0.12f, cy + size * 0.50f, line);
        } else if (head.contains("فانوس") || head.contains("احتفال") || head.contains("زينة")) {
            // A lantern: body, cap, base, glow.
            canvas.drawRoundRect(new android.graphics.RectF(cx - size * 0.28f, cy - size * 0.34f,
                    cx + size * 0.28f, cy + size * 0.34f), size * 0.16f, size * 0.16f, fill);
            canvas.drawRoundRect(new android.graphics.RectF(cx - size * 0.28f, cy - size * 0.34f,
                    cx + size * 0.28f, cy + size * 0.34f), size * 0.16f, size * 0.16f, line);
            canvas.drawRect(cx - size * 0.20f, cy - size * 0.44f, cx + size * 0.20f, cy - size * 0.34f, line);
            canvas.drawRect(cx - size * 0.20f, cy + size * 0.34f, cx + size * 0.20f, cy + size * 0.44f, line);
            canvas.drawLine(cx, cy + size * 0.44f, cx, cy + size * 0.56f, line);
        } else {
            // Nothing to draw for this scene: a big clear mark, never an empty window.
            canvas.drawCircle(cx, cy, size * 0.46f, fill);
            canvas.drawCircle(cx, cy, size * 0.46f, line);
            android.graphics.Paint digit = new android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG);
            digit.setColor(0xFFE8C36A);
            digit.setTextSize(size * 0.52f);
            digit.setTypeface(android.graphics.Typeface.create("sans-serif", android.graphics.Typeface.BOLD));
            digit.setTextAlign(android.graphics.Paint.Align.CENTER);
            canvas.drawText(arabicNumber(number), cx, cy + size * 0.18f, digit);
        }
    }

    /** Scene numbers in the digits he reads, so the title card is not half English. */
    private static String arabicNumber(int value) {
        String digits = "٠١٢٣٤٥٦٧٨٩";
        StringBuilder out = new StringBuilder();
        for (char c : String.valueOf(value).toCharArray()) {
            out.append(c >= '0' && c <= '9' ? digits.charAt(c - '0') : c);
        }
        return out.toString();
    }

    private File drawSceneCard(VideoScene scene, int number, int total) {
        int width = 1080, height = 1920;
        android.graphics.Bitmap bitmap = android.graphics.Bitmap.createBitmap(
                width, height, android.graphics.Bitmap.Config.ARGB_8888);
        Canvas canvas = new Canvas(bitmap);
        android.graphics.Paint paint = new android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG);
        // A designed field, not a blank box: the brand gradient, big shapes, a rule pattern and the
        // scene number. An empty panel is what he saw as «فيديو فاضي», so there is no empty panel.
        int paper = 0xFF0E1524, ink = 0xFFE8C36A, accent = 0xFFDC1C28;
        paint.setShader(new android.graphics.LinearGradient(0, 0, width, height,
                0xFF16233F, paper, android.graphics.Shader.TileMode.CLAMP));
        canvas.drawRect(0, 0, width, height, paint);
        paint.setShader(null);

        // A large soft disc and a ring: geometry reads as designed even when nothing else is there.
        android.graphics.Paint shape = new android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG);
        shape.setColor(0x1AE8C36A);
        canvas.drawCircle(width * 0.78f, height * 0.30f, width * 0.46f, shape);
        shape.setStyle(android.graphics.Paint.Style.STROKE);
        shape.setStrokeWidth(3f);
        shape.setColor(0x33E8C36A);
        canvas.drawCircle(width * 0.22f, height * 0.72f, width * 0.34f, shape);
        shape.setStyle(android.graphics.Paint.Style.FILL);

        // Fine rules across the field, at the weight of a printed grid.
        shape.setColor(0x14FFFFFF);
        for (int line = 0; line < height; line += 64) {
            canvas.drawRect(0, line, width, line + 2, shape);
        }

        // The brand band at the top and the scene number, the two things that make it read as a
        // title card rather than a missing picture.
        shape.setColor(accent);
        canvas.drawRect(0, 0, width, 18, shape);
        android.graphics.Paint text = new android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG);
        text.setColor(ink);
        text.setTextSize(64f);
        text.setTypeface(android.graphics.Typeface.create("sans-serif", android.graphics.Typeface.BOLD));
        text.setTextAlign(android.graphics.Paint.Align.RIGHT);
        canvas.drawText(arabicNumber(number) + " / " + arabicNumber(total), width - 70, 150, text);
        text.setTextSize(34f);
        text.setColor(0xFFB9C4D4);
        text.setTextAlign(android.graphics.Paint.Align.LEFT);
        canvas.drawText("عين الخبر  •  AIN AL KHABAR", 70, 150, text);

        // A drawn element inside the window, every scene: the card crops the still to the middle
        // band, so an empty field reads as «nothing here» no matter how nice the gradient is.
        drawSceneIcon(canvas, scene == null ? "" : scene.headline, number, width, height);

        // The headline is drawn by the card in the export, so it is not printed here again.
        File out = new File(getCacheDir(), "scene-" + number + "-" + System.currentTimeMillis() + ".jpg");
        try (java.io.FileOutputStream stream = new java.io.FileOutputStream(out)) {
            bitmap.compress(android.graphics.Bitmap.CompressFormat.JPEG, 92, stream);
        } catch (Exception error) {
            android.util.Log.i("WorldNewsEditor", "scene card draw failed: " + error);
            return null;
        } finally {
            bitmap.recycle();
        }
        return out.length() > 0 ? out : null;
    }

    /** Right-aligned wrapped text, one line at a time, so an Arabic headline is never cut mid-word. */
    private void drawWrapped(Canvas canvas, android.graphics.Paint paint, String text,
                             int right, int top, int lineHeight, int maxLines) {
        if (text == null || text.trim().isEmpty()) return;
        String[] words = text.trim().split("\\s+");
        StringBuilder line = new StringBuilder();
        int y = top;
        int used = 0;
        for (String word : words) {
            String attempt = line.length() == 0 ? word : line + " " + word;
            if (paint.measureText(attempt) > right - 120 && line.length() > 0) {
                canvas.drawText(line.toString(), right, y, paint);
                y += lineHeight;
                used++;
                if (used >= maxLines) return;
                line = new StringBuilder(word);
            } else {
                line = new StringBuilder(attempt);
            }
        }
        if (line.length() > 0) canvas.drawText(line.toString(), right, y, paint);
    }

    /** The finished file, said in the chat with a way to share it, not only a status line. */
    private void chatVideoReady(File file) {
        String size = file == null ? "" : String.format(Locale.US, "%.1f", file.length() / (1024f * 1024f)) + " ميجا";
        chatAppend("الفيديو جاهز (" + size + ") ومحفوظ في الاستوديو في مجلد World News.");
        addVideoCard(file);
        chatProgressCard = null;
        if (chatThread != null) {
            LinearLayout row = new LinearLayout(this);
            row.setGravity(Gravity.RIGHT);
            TextView share = new TextView(this);
            share.setText("شارك الفيديو");
            share.setTextColor(DARK);
            share.setTextSize(15);
            share.setGravity(Gravity.CENTER);
            share.setBackground(round(GOLD, 10));
            share.setPadding(dp(14), dp(8), dp(14), dp(8));
            share.setOnClickListener(v -> shareLastExport());
            row.addView(share, new LinearLayout.LayoutParams(-2, -2));
            if (sceneProjectPath != null) {
                TextView edit = new TextView(this);
                edit.setText("عدّل المشاهد");
                edit.setTextColor(DARK);
                edit.setTextSize(15);
                edit.setGravity(Gravity.CENTER);
                edit.setBackground(round(Color.parseColor("#EDEDED"), 10));
                edit.setPadding(dp(14), dp(8), dp(14), dp(8));
                edit.setOnClickListener(v -> {
                    android.content.Intent intent = new android.content.Intent(this, SceneEditorActivity.class);
                    intent.putExtra("project", sceneProjectPath);
                    startActivity(intent);
                });
                LinearLayout.LayoutParams editParams = new LinearLayout.LayoutParams(-2, -2);
                editParams.rightMargin = dp(8);
                row.addView(edit, editParams);
            }
            chatThread.addView(row, new LinearLayout.LayoutParams(-1, -2));
            if (sheetScroll != null) sheetScroll.post(() -> sheetScroll.fullScroll(View.FOCUS_DOWN));
        }
    }

    /** The Worker answers with JSON carrying message_ar; that sentence is what he should see. */
    private String readWorkerMessage(java.io.InputStream stream) {
        if (stream == null) return "خدمة الصور رجعت خطأ. جرّب تاني.";
        try (java.io.InputStream in = stream) {
            java.io.ByteArrayOutputStream buffer = new java.io.ByteArrayOutputStream();
            byte[] chunk = new byte[4096];
            int read;
            while ((read = in.read(chunk)) > 0) buffer.write(chunk, 0, read);
            String raw = buffer.toString("UTF-8").trim();
            org.json.JSONObject json = new org.json.JSONObject(raw);
            String message = json.optString("message_ar", "");
            if (message.isEmpty()) message = json.optString("message", "");
            if (message.isEmpty()) message = json.optString("error", "");
            if (message.isEmpty()) message = json.optString("detail", "");
            if (!message.isEmpty()) return message;
            // Whatever the worker or the model said, in its own words, rather than a sentence of
            // ours standing in for it. A refusal he can read is better than a reason he cannot.
            return raw.isEmpty() || raw.length() > 300 ? "خدمة الصور رجعت خطأ. جرّب تاني." : raw;
        } catch (Exception error) {
            return "خدمة الصور رجعت خطأ. جرّب تاني.";
        }
    }

    private void updateInfoLine() {
        if (formatChip != null) formatChip.setText(outputW + "×" + outputH + "   30fps");
        if (ratioChipRef != null) {
            String name = "16:9";
            for (int i = 0; i < RATIO_SIZES.length; i++) {
                if (RATIO_SIZES[i][0] == outputW && RATIO_SIZES[i][1] == outputH) name = RATIO_NAMES[i];
            }
            ratioChipRef.setText(name);
        }
        if (infoLine == null) return;
        float zoom = (selectedClip >= 0 && selectedClip < clipZooms.size()) ? clipZooms.get(selectedClip) : 1f;
        if (previewCaption != null) {
            previewCaption.setText(clips.isEmpty() ? "لا مقاطع بعد"
                    : "المقطع " + (selectedClip + 1) + " من " + clips.size());
        }
        infoLine.setText(outputW + "×" + outputH + "  ·  " + clips.size() + " مقاطع  ·  مقاس "
                + String.format(Locale.US, "%.1f", zoom) + "x");
    }

    /** The picked files and the generated image as visible cards, each one tap from the preview. */
    private void renderMediaCards() {
        if (libraryControls == null) return;
        for (int child = libraryControls.getChildCount() - 1; child >= 0; child--) {
            if (libraryControls.getChildAt(child).getId() == MEDIA_GRID_ID) {
                libraryControls.removeViewAt(child);
            }
        }
        LinearLayout grid = new LinearLayout(this);
        grid.setId(MEDIA_GRID_ID);
        grid.setOrientation(LinearLayout.VERTICAL);
        LinearLayout gridLine = null;
        int perLine = 0;
        for (int i = 0; i < clips.size(); i++) {
            String type = getContentResolver().getType(clips.get(i));
            boolean isVideo = type != null && type.startsWith("video/");
            boolean generated = "file".equals(clips.get(i).getScheme());
            if ("صور AI".equals(libraryTab) && !generated) continue;
            if ("فيديو".equals(mediaFilter) && !isVideo) continue;
            if ("صور".equals(mediaFilter) && isVideo) continue;
            FrameLayout cardView = new FrameLayout(this);
            // Quiet panel, and the accent only as an outline on the selected one: three flat blue
            // blocks in one panel left nothing for the eye to land on.
            GradientDrawable cardBg = round(CHROME, 8);
            cardBg.setStroke(dp(i == selectedClip ? 2 : 1), i == selectedClip ? ACCENT : 0x33FFFFFF);
            cardView.setBackground(cardBg);
            ImageView thumb = new ImageView(this);
            thumb.setScaleType(ImageView.ScaleType.CENTER_CROP);
            // A video clip used to draw as an empty tile, because setImageURI cannot make a frame
            // from an mp4. The same retriever the timeline strip uses gives the card a picture.
            android.graphics.Bitmap frame = clipThumb(clips.get(i));
            if (frame != null) {
                thumb.setImageBitmap(frame);
            } else {
                try {
                    thumb.setImageURI(clips.get(i));
                } catch (Exception ignored) { }
            }
            cardView.addView(thumb, new FrameLayout.LayoutParams(-1, -1));
            TextView label = new TextView(this);
            label.setText("مقطع " + (i + 1));
            label.setTextColor(WHITE);
            label.setTextSize(13);
            label.setGravity(Gravity.CENTER);
            label.setBackground(round(Color.argb(150, 0, 0, 0), 5));
            // Wrap again: an 18dp strip cut the bottom of a 13sp label at his font scale.
            label.setPadding(0, dp(2), 0, dp(2));
            FrameLayout.LayoutParams lp = new FrameLayout.LayoutParams(-1, -2);
            lp.gravity = Gravity.BOTTOM;
            cardView.addView(label, lp);
            final int index = i;
            cardView.setOnClickListener(v -> {
                selectedClip = index;
                renderClips();
                renderMediaCards();
                showClip(index);
            });
            // Three to a row, wrapping. One row of cards ran off the edge of the sheet once he had
            // more than three clips, which is the same overflow defect as the clipped readout.
            if (gridLine == null || perLine == 3) {
                gridLine = new LinearLayout(this);
                gridLine.setOrientation(LinearLayout.HORIZONTAL);
                grid.addView(gridLine, new LinearLayout.LayoutParams(-1, -2));
                perLine = 0;
            }
            LinearLayout.LayoutParams cardParams = new LinearLayout.LayoutParams(dp(84), dp(84));
            cardParams.setMargins(dp(2), dp(2), dp(2), dp(2));
            gridLine.addView(cardView, cardParams);
            perLine++;
        }
        libraryControls.addView(grid);
    }

    private void renderClips() {
        normaliseClipLists();
        if (clipRow == null) return;
        clipRow.removeAllViews();
        int timelineWidth = timelineContentWidth();
        int chipStartPx = timelineHalfPanel();
        if (timelineContent != null) {
            int half = timelineHalfPanel();
            if (clipRow != null && (clipRow.getPaddingLeft() != half || clipRow.getPaddingRight() != half)) {
                clipRow.setPadding(half, 0, half, 0);
            }
            android.view.ViewGroup.LayoutParams contentParams = timelineContent.getLayoutParams();
            if (contentParams != null && contentParams.width != timelineWidth) {
                contentParams.width = timelineWidth;
                timelineContent.setLayoutParams(contentParams);
            }
        }
        if (clips.isEmpty()) {
            // An empty strip has to LOOK empty: a hint that reads as a placeholder, not as a clip.
            TextView hint = new TextView(this);
            hint.setText("التايم لاين فاضي · اضغط + لإضافة مقطع");
            hint.setTextColor(MUTED);
            hint.setTextSize(12);
            hint.setGravity(Gravity.CENTER);
            GradientDrawable outline = round(0x00000000, 6);
            outline.setStroke(dp(1), 0x55FFFFFF);
            hint.setBackground(outline);
            hint.setOnClickListener(v -> openPicker());
            clipRow.addView(hint, new LinearLayout.LayoutParams(0, dp(56), 1f));
            updateInfoLine();
            updateTimeReadout();
            return;
        }
        long totalMs = totalTimelineMs();
        // The «أخبار العالم» card is an item on the strip, not fixed furniture: «أنا مش عايزها،
        // أشيلها». It sits first, it can be selected, and a long press offers to remove it.
        if (cardVisible) {
            LinearLayout cardChip = new LinearLayout(this);
            cardChip.setOrientation(LinearLayout.VERTICAL);
            cardChip.setGravity(Gravity.CENTER);
            GradientDrawable cardEdge = round(0xF2FFFFFF, 7);
            cardEdge.setStroke(dp(cardSelected ? 3 : 1), cardSelected ? GOLD : 0x55000000);
            cardChip.setBackground(cardEdge);
            // The tile shows the card itself, not a generic list glyph: a placeholder where a picture
            // belongs is the same defect as a cropped thumbnail.
            ImageView cardThumb = new ImageView(this);
            cardThumb.setScaleType(ImageView.ScaleType.FIT_CENTER);
            android.graphics.Bitmap preview = cardThumbnail(dp(58), dp(33));
            if (preview != null) {
                cardThumb.setImageBitmap(preview);
            } else {
                cardThumb.setBackgroundColor(Color.rgb(20, 40, 70));
            }
            LinearLayout.LayoutParams cardThumbParams = new LinearLayout.LayoutParams(dp(58), dp(33));
            cardThumbParams.setMargins(0, dp(2), 0, 0);
            cardChip.addView(cardThumb, cardThumbParams);
            TextView cardLabel = new TextView(this);
            cardLabel.setText("الكارت");
            cardLabel.setTextSize(10);
            cardLabel.setTextColor(Color.rgb(20, 40, 70));
            cardLabel.setGravity(Gravity.CENTER);
            cardChip.addView(cardLabel, new LinearLayout.LayoutParams(-1, -2));
            cardChip.setOnClickListener(v -> {
                cardSelected = true;
                selectedClip = -1;
                renderClips();
                status("كارت الأخبار متحدد. اضغط مطوّلاً لحذفه.");
            });
            cardChip.setOnLongClickListener(v -> {
                cardSelected = true;
                renderClips();
                showSection("قص");
                return true;
            });
            LinearLayout.LayoutParams cardParams = new LinearLayout.LayoutParams(dp(66), dp(56));
            cardParams.setMargins(dp(2), 0, dp(2), 0);
            clipRow.addView(cardChip, cardParams);
        }
        for (int i = 0; i < clips.size(); i++) {
            FrameLayout chip = new FrameLayout(this);
            // A clip with a name: the timeline reads to a screen reader, and the harness can pick
            // the second clip without guessing at pixels.
            chip.setContentDescription("مقطع " + (i + 1));
            android.graphics.Bitmap frame = clipThumb(clips.get(i));
            ImageView image = new ImageView(this);
            image.setScaleType(ImageView.ScaleType.CENTER_CROP);
            if (frame != null) {
                image.setImageBitmap(frame);
            } else {
                image.setBackgroundColor(Color.rgb(40, 44, 52));
            }
            chip.addView(image, new FrameLayout.LayoutParams(-1, -1));

            TextView badge = new TextView(this);
            badge.setText(String.format(Locale.US, "%.1fث", clipDurationMs(i) / 1000f));
            badge.setTextColor(WHITE);
            badge.setTextSize(9);
            // Opaque, not 60% black: over the black part of a picture the translucent pill vanished
            // and only its end where it crossed a bright bar was visible, which reads as a second
            // handle sitting on the badge. One opaque pill reads as one label.
            GradientDrawable badgeBg = round(0xF2000000, 4);
            // A thin light edge, because an opaque near-black pill over the black part of a picture
            // is invisible there: with the edge it reads as one label on a light thumbnail and on a
            // dark one.
            badgeBg.setStroke(dp(1), 0x59FFFFFF);
            badge.setBackground(badgeBg);
            badge.setPadding(dp(7), dp(1), dp(7), dp(1));
            // Top-left, like the reference, and out of reach of the chip's lower edge: at the
            // bottom the pill was sliced by the strip's own height at his window size, which is the
            // one thing that frame had to prove. The top has room at every font scale.
            FrameLayout.LayoutParams badgeParams =
                    new FrameLayout.LayoutParams(-2, -2, Gravity.TOP | Gravity.LEFT);
            badgeParams.setMargins(dp(6), dp(4), 0, 0);
            chip.addView(badge, badgeParams);
            // A short clip is narrower than the label: the pill is held inside the clip's own width,
            // and hidden outright when there is no room for it. The chip clips to its rounded
            // outline, so a pill that reaches the edge is cut by that curve instead of spilling out.
            final TextView badgeToFit = badge;
            final int badgeMargin = dp(11);
            chip.addOnLayoutChangeListener((v, l, t, r, b2, ol, ot, orr, ob) -> {
                int width = r - l;
                int room = width - badgeMargin * 2;
                if (room < dp(34)) {
                    badgeToFit.setVisibility(View.GONE);
                    return;
                }
                badgeToFit.setVisibility(View.VISIBLE);
                badgeToFit.setMaxWidth(room);
            });

            GradientDrawable edge = round(0x00000000, 7);
            edge.setStroke(dp(i == selectedClip ? 3 : 1), i == selectedClip ? GOLD : 0x44FFFFFF);
            chip.setBackground(edge);
            chip.setClipToOutline(true);
            final int index = i;
            chip.setOnClickListener(v -> {
                selectedClip = index;
                cardSelected = false;
                renderClips();
                showClip(index);
            });
            // Trimming has no button row any more; it lives behind a long press on the clip.
            chip.setOnLongClickListener(v -> {
                selectedClip = index;
                renderClips();
                showSection("قص");
                return true;
            });
            // Width from the same scale as the ruler: seconds x px/s, not a share of whatever space
            // the add tile left over. That is what made the clip cover 2.7s on a 3.0s badge.
            int chipWidth = Math.max(dp(28), Math.round(clipDurationMs(i) / 1000f * timelinePxPerSecond()));
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(chipWidth, dp(56));
            lp.setMargins(dp(2), 0, dp(2), 0);
            clipRow.addView(chip, lp);
            android.util.Log.i("WorldNewsEditor", "timeline clip " + (i + 1) + ": startPx="
                    + chipStartPx + " widthPx=" + chipWidth + " ms=" + clipDurationMs(i)
                    + " pxPerSecond=" + timelinePxPerSecond() + " contentPx=" + timelineWidth);
            chipStartPx += chipWidth + dp(4);
        }

        renderOverlayRow();
        updateInfoLine();
        updateTimeReadout();
    }

    /**
     * Two fingers on the stage scale the picture inside the window it was given. The number is the
     * same one the export reads for that clip, so what he pinched is what comes out of the file.
     */
    private int getStageWidth() { return previewFrame == null ? 0 : previewFrame.getWidth(); }

    private int getStageHeight() { return previewFrame == null ? 0 : previewFrame.getHeight(); }

    private void applyZoom() {
        if (previewVideo == null || playerWindow == null) return;
        int windowW = playerWindow.getWidth();
        int windowH = playerWindow.getHeight();
        if (windowW <= 0 || windowH <= 0) return;
        float zoom = 1f;
        if (selectedClip >= 0 && selectedClip < clipZooms.size()) {
            zoom = Math.max(0.5f, Math.min(3f, clipZooms.get(selectedClip)));
        }
        // Fit the picture inside the window by its own shape, then scale it by the pinch. Sizing the
        // player straight to the window stretched the video to the window's ratio.
        float aspect = videoAspect > 0.01f ? videoAspect : windowW / (float) windowH;
        int fitW = windowW;
        int fitH = Math.round(windowW / aspect);
        if (fitH > windowH) {
            fitH = windowH;
            fitW = Math.round(windowH * aspect);
        }
        int width = Math.max(1, Math.round(fitW * zoom));
        int height = Math.max(1, Math.round(fitH * zoom));
        FrameLayout.LayoutParams params = new FrameLayout.LayoutParams(width, height);
        params.gravity = Gravity.CENTER;
        previewVideo.setLayoutParams(params);
        float panX = 0f, panY = 0f;
        if (selectedClip >= 0 && selectedClip < clipPanX.size()) {
            panX = clipPanX.get(selectedClip) * windowW;
            panY = clipPanY.get(selectedClip) * windowH;
        }
        previewVideo.setTranslationX(panX);
        previewVideo.setTranslationY(panY);
        // The same rect, in the stage's own coordinates, for the selection outline.
        int windowLeft = 0, windowTop = 0;
        if (playerWindow.getLayoutParams() instanceof FrameLayout.LayoutParams) {
            FrameLayout.LayoutParams windowParams = (FrameLayout.LayoutParams) playerWindow.getLayoutParams();
            windowLeft = windowParams.leftMargin;
            windowTop = windowParams.topMargin;
        }
        pictureWidth = width;
        pictureHeight = height;
        pictureLeft = windowLeft + (windowW - width) / 2f + panX;
        pictureTop = windowTop + (windowH - height) / 2f + panY;
        android.util.Log.i("WorldNewsEditor", "pinch zoom: " + zoom + " window=" + windowW + "x"
                + windowH + " picture=" + width + "x" + height + " aspect=" + aspect
                + " stage=" + getStageWidth() + "x" + getStageHeight());
        // The chrome is drawn from the rects above, so it has to be redrawn after they change: the
        // selection box was left at the previous picture's place, across the canvas.
        if (cardOverlay != null) cardOverlay.invalidate();
    }

    /**
     * The «التراكب» layer as its own row above the picture: the thing he dropped on top, its own
     * chip, running to the last frame. It is only there when something is actually on the layer.
     */
    private void installHarnessLogo() {
        try {
            int w = 480, h = 160;
            android.graphics.Bitmap bitmap = android.graphics.Bitmap.createBitmap(w, h,
                    android.graphics.Bitmap.Config.ARGB_8888);
            Canvas canvas = new Canvas(bitmap);
            android.graphics.Paint fill = new android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG);
            fill.setColor(0xE6112B4E);
            canvas.drawRoundRect(new android.graphics.RectF(0, 0, w, h), 24, 24, fill);
            android.graphics.Paint ink = new android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG);
            ink.setColor(0xFFFFFFFF);
            ink.setTextSize(52);
            ink.setTextAlign(android.graphics.Paint.Align.CENTER);
            canvas.drawText("WORLD NEWS", w / 2f, h * 0.62f, ink);
            java.io.File file = new java.io.File(getCacheDir(), "logo.png");
            try (java.io.FileOutputStream out = new java.io.FileOutputStream(file)) {
                bitmap.compress(android.graphics.Bitmap.CompressFormat.PNG, 100, out);
            }
            stickerUri = Uri.fromFile(file);
            stickerBitmap = bitmap;
            // A corner of the video with a margin, not a corner of the card: at 0.30 on 0.80/0.16
            // the logo sat flush on the card's header and covered it.
            stickerScale = 0.20f;
            stickerX = 0.84f;
            stickerY = 0.20f;
            renderOverlayRow();
            if (cardOverlay != null) cardOverlay.invalidate();
            android.util.Log.i("WorldNewsEditor", "logo layer installed at " + file);
        } catch (Exception error) {
            android.util.Log.w("WorldNewsEditor", "could not install the logo layer: " + error);
        }
    }

    private void renderOverlayRow() {
        if (overlayRow == null) return;
        overlayRow.removeAllViews();
        if (stickerUri == null && stickerBitmap == null) {
            overlayRow.setVisibility(View.GONE);
            return;
        }
        overlayRow.setVisibility(View.VISIBLE);
        TextView label = new TextView(this);
        label.setText("التراكب");
        label.setTextColor(MUTED);
        label.setTextSize(11);
        label.setGravity(Gravity.CENTER);
        label.setPadding(dp(4), 0, dp(4), 0);
        overlayRow.addView(label, new LinearLayout.LayoutParams(-2, -2));

        LinearLayout chip = new LinearLayout(this);
        chip.setOrientation(LinearLayout.HORIZONTAL);
        chip.setGravity(Gravity.CENTER_VERTICAL);
        GradientDrawable edge = round(0x33FFFFFF, 7);
        edge.setStroke(dp(1), 0x66FFFFFF);
        chip.setBackground(edge);
        ImageView thumb = new ImageView(this);
        // Fit, not crop: the chip is small, and a cropped thumbnail cut the word in the picture
        // down to «/ORLD NEW».
        thumb.setScaleType(ImageView.ScaleType.FIT_CENTER);
        if (stickerBitmap != null) {
            thumb.setImageBitmap(stickerBitmap);
        } else if (stickerUri != null) {
            try {
                thumb.setImageURI(stickerUri);
            } catch (Exception ignored) {
                // No picture is a blank chip, not a crash.
            }
        }
        chip.addView(thumb, new LinearLayout.LayoutParams(dp(56), dp(24)));
        TextView span = new TextView(this);
        span.setText("لآخر الفيديو");
        span.setTextColor(WHITE);
        span.setTextSize(11);
        span.setPadding(dp(6), 0, dp(6), 0);
        chip.addView(span, new LinearLayout.LayoutParams(-2, -2));
        chip.setOnClickListener(v -> showSection("التراكب"));
        // A short chip that hugs its own content, not a bar across the whole row: a full-width
        // strip of grey reads as another track instead of as one item laid on top.
        LinearLayout.LayoutParams chipParams = new LinearLayout.LayoutParams(-2, dp(30));
        chipParams.setMargins(dp(4), 0, dp(4), 0);
        overlayRow.addView(chip, chipParams);
    }

    /** One frame from a clip, decoded once and kept: the strip must not decode on every redraw. */
    private final java.util.Map<String, android.graphics.Bitmap> thumbCache = new java.util.HashMap<>();

    private android.graphics.Bitmap clipThumb(Uri uri) {
        if (uri == null) return null;
        String key = uri.toString();
        if (thumbCache.containsKey(key)) return thumbCache.get(key);
        android.graphics.Bitmap bitmap = null;
        try {
            android.media.MediaMetadataRetriever reader = new android.media.MediaMetadataRetriever();
            reader.setDataSource(this, uri);
            bitmap = reader.getFrameAtTime(200000L,
                    android.media.MediaMetadataRetriever.OPTION_CLOSEST_SYNC);
            reader.release();
        } catch (Exception ignored) {
            // A clip that will not yield a frame still gets a chip, just without a picture.
        }
        // Scaled once, here, to the size the chip actually draws. The frame comes off the decoder at
        // the video's own size (1920x1080) and the chip is a few hundred pixels wide, so every frame
        // of a scroll was scaling a full-size bitmap - which is most of what "not smooth" measured.
        if (bitmap != null) {
            int targetW = dp(120), targetH = Math.max(1, dp(72));
            int w = bitmap.getWidth(), h = bitmap.getHeight();
            if (w > targetW || h > targetH) {
                float scale = Math.min((float) targetW / w, (float) targetH / h);
                android.graphics.Bitmap small = android.graphics.Bitmap.createScaledBitmap(bitmap,
                        Math.max(1, Math.round(w * scale)), Math.max(1, Math.round(h * scale)), true);
                if (small != bitmap) bitmap.recycle();
                bitmap = small;
            }
        }
        thumbCache.put(key, bitmap);
        return bitmap;
    }

    private void deleteSelectedClip() {
        if (videoLocked) {
            status("مسار الفيديو مقفول. افتحه من علامة القفل في التايم لاين.");
            return;
        }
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
        if (selectedClip < clipSharpen.size()) clipSharpen.remove(selectedClip);
        if (selectedClip < clipVignette.size()) clipVignette.remove(selectedClip);
        if (selectedClip < clipWarmth.size()) clipWarmth.remove(selectedClip);
        if (selectedClip < clipZooms.size()) clipZooms.remove(selectedClip);
        if (selectedClip < clipFilters.size()) clipFilters.remove(selectedClip);
        if (selectedClip < clipCaptions.size()) clipCaptions.remove(selectedClip);
        if (selectedClip < clipCredits.size()) clipCredits.remove(selectedClip);
        if (selectedClip < clipHeadlines.size()) clipHeadlines.remove(selectedClip);
        selectedClip = -1;
        renderClips();
        updateLibrary();
        updateTimeReadout();
        status("اتحذف من التايم لاين، والتصدير هيطلع من غير.");
    }

    private void moveSelected(int direction) {
        if (videoLocked) {
            status("مسار الفيديو مقفول. افتحه من علامة القفل في التايم لاين.");
            return;
        }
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
        java.util.Collections.swap(clipCaptions, from, to);
        java.util.Collections.swap(clipCredits, from, to);
        java.util.Collections.swap(clipHeadlines, from, to);
        selectedClip = to;
        renderClips();
        status("المقطع بقى رقم " + (to + 1) + " في الترتيب، والتصدير هيمشي بالترتيب ده.");
    }

    /** The card over the playing video, from the same painter the export uses. */
    /**
     * The stage takes the project's shape. «الشاشة دي تتغير مع تغيير نسبة العرض إلى الارتفاع»: a
     * portrait project gets a tall stage, a landscape one a wide stage, a square one square, so the
     * card and the picture inside it reflow with the choice instead of sitting in a fixed panel.
     */
    private final class StageFrame extends FrameLayout {
        /**
         * He asked to see where the video ends: a thin line on the frame itself, and a different
         * shade outside it. CapCut draws neither - a flat canvas with no frame. This is the one
         * place the rebuild deliberately differs from the reference, recorded in the map as a
         * decision, not drift.
         */
        private final android.graphics.Paint frameEdge = new android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG);

        StageFrame(android.content.Context context) {
            super(context);
            frameEdge.setStyle(android.graphics.Paint.Style.STROKE);
            frameEdge.setStrokeWidth(dp(2));
            frameEdge.setColor(FRAME_EDGE);
        }

        @Override protected void dispatchDraw(Canvas canvas) {
            super.dispatchDraw(canvas);
            // Drawn after the children, or the player window's own fill would cover it.
            float half = frameEdge.getStrokeWidth() / 2f;
            canvas.drawRect(half, half, getWidth() - half, getHeight() - half, frameEdge);
        }

        @Override protected void onMeasure(int widthSpec, int heightSpec) {
            int maxW = MeasureSpec.getSize(widthSpec);
            int maxH = MeasureSpec.getSize(heightSpec);
            if (maxW > 0 && maxH > 0 && outputW > 0 && outputH > 0) {
                float scale = Math.min(maxW / (float) outputW, maxH / (float) outputH);
                int stageW = Math.max(1, Math.round(outputW * scale));
                int stageH = Math.max(1, Math.round(outputH * scale));
                super.onMeasure(MeasureSpec.makeMeasureSpec(stageW, MeasureSpec.EXACTLY),
                        MeasureSpec.makeMeasureSpec(stageH, MeasureSpec.EXACTLY));
                return;
            }
            super.onMeasure(widthSpec, heightSpec);
        }
    }

    private final class CardOverlayView extends View {
        CardOverlayView() { super(EditorActivity.this); }
        @Override protected void onDraw(Canvas canvas) {
            // Nothing is drawn in the preview that is not a clip on the timeline. The card used to be
            // painted here permanently, which reads as a frame baked into the editor - he asked for
            // it to be one of the clips, so an empty timeline shows a hint and no card.
            if (clips.isEmpty()) {
                android.graphics.Paint hint = new android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG);
                hint.setColor(MUTED);
                hint.setTextSize(Math.max(24f, getHeight() * 0.045f));
                hint.setTextAlign(android.graphics.Paint.Align.CENTER);
                canvas.drawText("التايم لاين فاضي · اضغط + في الشريط تحت", getWidth() / 2f,
                        getHeight() / 2f, hint);
                return;
            }
            if (!cardVisible) {
                // No card on the timeline: the picture fills the stage on its own, and the overlay
                // layer still draws on top of it.
                placePlayer(0, 0, getWidth(), getHeight());
                drawSelectionChrome(canvas);
                float stageScale = getWidth() / (float) outputW;
                canvas.save();
                canvas.scale(stageScale, stageScale);
                drawSticker(canvas);
                canvas.restore();
                return;
            }
            // The card is drawn at the export's own size and fitted inside the frame, so the
            // preview shows the ratio that will come out of the export, not the shape of the panel.
            // The stage is already the project's shape, so the card fills it exactly.
            float scale = Math.min(getWidth() / (float) outputW, getHeight() / (float) outputH);
            float w = outputW * scale, h = outputH * scale;
            float offsetX = (getWidth() - w) / 2f, offsetY = (getHeight() - h) / 2f;
            canvas.save();
            canvas.translate(offsetX, offsetY);
            canvas.scale(scale, scale);
            String shownCaption = selectedClip >= 0 && selectedClip < clipCaptions.size()
                    && !clipCaptions.get(selectedClip).isEmpty() ? clipCaptions.get(selectedClip) : caption;
            String shownHeadline = selectedClip >= 0 && selectedClip < clipHeadlines.size()
                    && !clipHeadlines.get(selectedClip).isEmpty() ? clipHeadlines.get(selectedClip) : headline;
            // The background is painted, so the picture only shows inside the card's window: his
            // reference frames the video in the card, it does not run edge to edge behind it.
            drawCardOn(canvas, outputW, outputH, shownHeadline, shownCaption, 0L, true);
            drawSticker(canvas);
            canvas.restore();
            // The player is moved into the card's own photo window instead of filling the frame:
            // the picture then sits inside the card, as in his reference, and nothing shows around
            // it. Done after drawing so the geometry is the one the card was just painted with.
            final android.graphics.RectF painted =
                    cardPhotoRect(outputW, outputH, shownHeadline, shownCaption);
            final int left = Math.round(offsetX + painted.left * scale);
            final int top = Math.round(offsetY + painted.top * scale);
            final int width = Math.round(painted.width() * scale);
            final int height = Math.round(painted.height() * scale);
            placePlayer(left, top, width, height);
            drawSelectionChrome(canvas);
        }

        /**
         * The selected picture shows its own edge and one handle, on the object, instead of a bar of
         * controls somewhere else on the screen.
         */
        private void drawSelectionChrome(Canvas canvas) {
            if (selectedClip < 0 || selectedClip >= clips.size()) return;
            if (pictureWidth <= 0f || pictureHeight <= 0f) return;
            android.graphics.Paint edge = new android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG);
            edge.setStyle(android.graphics.Paint.Style.STROKE);
            edge.setStrokeWidth(Math.max(2f, getHeight() * 0.004f));
            edge.setColor(GOLD);
            android.graphics.RectF box = new android.graphics.RectF(pictureLeft, pictureTop,
                    pictureLeft + pictureWidth, pictureTop + pictureHeight);
            canvas.drawRect(box, edge);
            float handle = Math.max(14f, getHeight() * 0.022f);
            android.graphics.Paint fill = new android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG);
            fill.setColor(GOLD);
            canvas.drawCircle(box.right, box.bottom, handle, fill);
            android.graphics.Paint grip = new android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG);
            grip.setStyle(android.graphics.Paint.Style.STROKE);
            grip.setStrokeWidth(Math.max(1.5f, getHeight() * 0.0025f));
            grip.setColor(0xFF10233A);
            canvas.drawLine(box.right - handle * 0.45f, box.bottom + handle * 0.45f,
                    box.right + handle * 0.45f, box.bottom - handle * 0.45f, grip);
        }

        /** The overlay image, in the card's own coordinates, drawn after whatever is underneath. */
        private void drawSticker(Canvas canvas) {
            if (stickerBitmap == null || stickerScale <= 0f || stickerBitmap.getWidth() <= 0) return;
            float sw = stickerScale * outputW;
            float sh = sw * stickerBitmap.getHeight() / stickerBitmap.getWidth();
            // Held inside a margin of the frame: a logo pinned at the very edge reads as cut off.
            float margin = 0.03f * outputW;
            float cx = Math.max(margin + sw / 2f, Math.min(outputW - margin - sw / 2f, stickerX * outputW));
            float cy = Math.max(margin + sh / 2f, Math.min(outputH - margin - sh / 2f, stickerY * outputH));
            canvas.drawBitmap(stickerBitmap, null,
                    new android.graphics.RectF(cx - sw / 2f, cy - sh / 2f, cx + sw / 2f, cy + sh / 2f),
                    new android.graphics.Paint(android.graphics.Paint.FILTER_BITMAP_FLAG));
        }

        private void placePlayer(final int left, final int top, final int width, final int height) {
            if (previewVideo == null || width <= 0 || height <= 0) return;
            if (playerWindow != null) {
                FrameLayout.LayoutParams windowParams =
                        (FrameLayout.LayoutParams) playerWindow.getLayoutParams();
                if (windowParams.leftMargin != left || windowParams.topMargin != top
                        || windowParams.width != width || windowParams.height != height) {
                    windowParams.leftMargin = left;
                    windowParams.topMargin = top;
                    windowParams.width = width;
                    windowParams.height = height;
                    windowParams.gravity = Gravity.TOP | Gravity.LEFT;
                    playerWindow.post(() -> {
                        playerWindow.setLayoutParams(windowParams);
                        applyZoom();
                    });
                }
            }
        }
    }

    /** A small still of the card itself, for its tile on the strip. */
    /** The credit line of the clip on screen, or empty when it has none. */
    private String shownCredit() {
        return selectedClip >= 0 && selectedClip < clipCredits.size() ? clipCredits.get(selectedClip) : "";
    }

    private android.graphics.Bitmap cardThumbnail(int width, int height) {
        if (width <= 0 || height <= 0) return null;
        try {
            android.graphics.Bitmap bitmap = android.graphics.Bitmap.createBitmap(width, height,
                    android.graphics.Bitmap.Config.ARGB_8888);
            Canvas canvas = new Canvas(bitmap);
            String shownCaption = selectedClip >= 0 && selectedClip < clipCaptions.size()
                    && !clipCaptions.get(selectedClip).isEmpty() ? clipCaptions.get(selectedClip) : caption;
            String shownHeadline = selectedClip >= 0 && selectedClip < clipHeadlines.size()
                    && !clipHeadlines.get(selectedClip).isEmpty() ? clipHeadlines.get(selectedClip) : headline;
            drawCardOn(canvas, width, height, shownHeadline, shownCaption, 0L, false);
            return bitmap;
        } catch (Exception error) {
            return null;
        }
    }

    /**
     * The card, through the template engine when the catalog is loaded. The preview, the still card
     * and the exporter all come through here, so the picture on the phone and the picture in the
     * file are drawn by the same code and cannot drift apart.
     */
    private void drawCardOn(Canvas canvas, int width, int height, String head, String cap,
            long timeUs, boolean withBackground) {
        CardTemplate template = CardCatalog.currentTemplate();
        CardCatalog catalog = CardCatalog.current();
        if (template != null && catalog != null) {
            CardTemplates.paint(canvas, width, height, template, catalog, head, cap, ticker,
                    breakingNews, timeUs, withBackground, shownCredit());
            return;
        }
        CardPainter.paint(canvas, width, height, head, cap, ticker, true,
                CardPainter.NAVY_WHITE_RED, timeUs, withBackground, shownCredit());
    }

    /** Where the template puts the picture, so the player sits inside the card's own window. */
    private android.graphics.RectF cardPhotoRect(int width, int height, String head, String cap) {
        CardTemplate template = CardCatalog.currentTemplate();
        if (template != null && template.has(template.photo)) {
            return new android.graphics.RectF(template.photo[0] * width, template.photo[1] * height,
                    template.photo[2] * width, template.photo[3] * height);
        }
        return CardPainter.photoWindow(width, height, head, cap);
    }

    /** Undo and redo, drawn: an arc with a head, at the weight of the tool icons. */
    private final class ArrowIcon extends View {
        private final boolean redo;
        // Paint, rect and path are allocated once: this view is redrawn on every undo/redo state change,
        // and a fresh Paint per draw is a garbage-collector pause in the middle of a tap.
        private final android.graphics.Paint paint = new android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG);
        private final android.graphics.RectF arc = new android.graphics.RectF();
        private final android.graphics.Path head = new android.graphics.Path();
        ArrowIcon(boolean redo) {
            super(EditorActivity.this);
            this.redo = redo;
            paint.setStyle(android.graphics.Paint.Style.STROKE);
            paint.setColor(WHITE);
            paint.setStrokeCap(android.graphics.Paint.Cap.ROUND);
        }
        @Override protected void onDraw(Canvas canvas) {
            float w = getWidth(), h = getHeight();
            float cx = w / 2f, cy = h / 2f;
            float r = Math.min(w, h) * 0.30f;
            paint.setStrokeWidth(Math.max(2f, h * 0.08f));
            arc.set(cx - r, cy - r, cx + r, cy + r);
            float startDegrees = redo ? 200f : -70f;
            canvas.drawArc(arc, startDegrees, 250f, false, paint);
            float hx = cx + r * (float) Math.cos(Math.toRadians(startDegrees));
            float hy = cy + r * (float) Math.sin(Math.toRadians(startDegrees));
            head.reset();
            float dir = redo ? -1f : 1f;
            head.moveTo(hx + dir * r * 0.55f, hy - r * 0.15f);
            head.lineTo(hx, hy);
            head.lineTo(hx - dir * r * 0.15f, hy + r * 0.55f);
            canvas.drawPath(head, paint);
        }
    }

    /** The same card for the Media3 fallback export path. */
    private final class EditorCardOverlay extends CanvasOverlay {
        EditorCardOverlay() { super(false); }
        @Override public void onDraw(Canvas canvas, long presentationTimeUs) {
            CardTemplate template = CardCatalog.currentTemplate();
            CardCatalog catalog = CardCatalog.current();
            if (template != null && catalog != null) {
                CardTemplates.paint(canvas, canvas.getWidth(), canvas.getHeight(), template, catalog,
                        headline, caption, ticker, breakingNews, presentationTimeUs, false, shownCredit());
            } else {
                CardPainter.paint(canvas, canvas.getWidth(), canvas.getHeight(), headline, caption, ticker, true,
                        CardPainter.NAVY_WHITE_RED, presentationTimeUs, false, shownCredit());
            }
            // The overlay layer travels through this path too: a sticker that shows in the preview
            // and is missing from the exported file is the one failure he would call a lie.
            if (stickerBitmap != null && stickerScale > 0f && stickerBitmap.getWidth() > 0) {
                float frameW = canvas.getWidth(), frameH = canvas.getHeight();
                float sw = stickerScale * frameW;
                float sh = sw * stickerBitmap.getHeight() / stickerBitmap.getWidth();
                float margin = 0.03f * frameW;
                float cx = Math.max(margin + sw / 2f, Math.min(frameW - margin - sw / 2f, stickerX * frameW));
                float cy = Math.max(margin + sh / 2f, Math.min(frameH - margin - sh / 2f, stickerY * frameH));
                canvas.drawBitmap(stickerBitmap, null,
                        new android.graphics.RectF(cx - sw / 2f, cy - sh / 2f, cx + sw / 2f, cy + sh / 2f),
                        new android.graphics.Paint(android.graphics.Paint.FILTER_BITMAP_FLAG));
            }
        }
    }
                                                                  }



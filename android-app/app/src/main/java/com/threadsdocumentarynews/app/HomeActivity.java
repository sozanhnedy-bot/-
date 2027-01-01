package com.threadsdocumentarynews.app;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.Color;
import android.graphics.drawable.GradientDrawable;
import android.media.MediaMetadataRetriever;
import android.os.Bundle;
import android.os.Environment;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.FrameLayout;
import android.widget.HorizontalScrollView;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import java.io.File;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Comparator;
import java.util.List;
import java.util.Locale;

/**
 * The home screen: two large cards, the videos he already made, and a grid of tools that exist.
 *
 * The editor used to be the launcher, so the first thing he saw was a control panel of twelve text
 * labels. This screen opens instead, the way the reference he sent does: big targets first, tools
 * after. Every tile here opens something that is built - a tile with nothing behind it is worse
 * than a missing tile, because he will press it.
 */
public class HomeActivity extends Activity {

    private static final int BG = 0xFFF7F8FA;
    private static final int CARD = 0xFFFFFFFF;
    private static final int CARD_ALT = 0xFFEAF2FF;
    private static final int INK = 0xFF14202E;
    private static final int MUTED = 0xFF6B7683;
    private static final int ACCENT = 0xFF2F8BFF;

    private static final String EXTRA_SECTION = "section";

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        // The control panel is not exported, so the screenshot harness reaches it through this
        // exported launcher: one extra, no new surface. A normal tap still lands on the chat.
        if (getIntent() != null && getIntent().getBooleanExtra("panel", false)) {
            startActivity(new Intent(this, ControlPanelActivity.class)
                    .putExtra("tab", getIntent().getIntExtra("tab", 0)));
            finish();
            return;
        }

        // The scene editor is not exported either: the harness reaches it through this launcher, and
        // so does a tap that carries the extra.
        if (getIntent() != null && getIntent().getBooleanExtra("scenes", false)) {
            Intent sceneEditor = new Intent(this, SceneEditorActivity.class);
            String project = getIntent().getStringExtra("project");
            if (project != null && !project.trim().isEmpty()) sceneEditor.putExtra("project", project);
            startActivity(sceneEditor);
            finish();
            return;
        }

        // The app opens on the chat. The launcher lands here and is sent straight on, so the front
        // door is the chat screen; every other way in (the harness, a shared clip, an order) keeps
        // working exactly as before because those intents are not ACTION_MAIN with LAUNCHER.
        if (Intent.ACTION_MAIN.equals(getIntent().getAction())
                && getIntent().hasCategory(Intent.CATEGORY_LAUNCHER)) {
            startActivity(new Intent(this, EditorActivity.class).putExtra("chatOnly", true));
            finish();
            return;
        }

        LinearLayout screen = new LinearLayout(this);
        screen.setOrientation(LinearLayout.VERTICAL);
        screen.setBackgroundColor(BG);

        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        LinearLayout body = new LinearLayout(this);
        body.setOrientation(LinearLayout.VERTICAL);
        body.setPadding(dp(16), dp(14), dp(16), dp(18));

        body.addView(header());
        body.addView(orderBox());
        body.addView(primaryCards());
        body.addView(recentTitle());
        body.addView(recentRow());
        body.addView(toolsTitle());
        body.addView(toolsGrid());

        scroll.addView(body, new FrameLayout.LayoutParams(-1, -2));
        screen.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1f));
        screen.addView(bottomBar());

        setContentView(screen);

        // The screenshot harness cannot tap a canvas-only editor, and EditorActivity is not
        // exported, so a clip handed to the launcher is forwarded straight to the editor. The
        // picker hands the editor the same extra under the same name.
        String[] harnessClips = getIntent() == null ? null : getIntent().getStringArrayExtra("clips");
        boolean harnessStarter = getIntent() != null && getIntent().getBooleanExtra("starter", false);
        boolean harnessCard = getIntent() != null && getIntent().getBooleanExtra("card", false);
        boolean harnessLogo = getIntent() != null && getIntent().getBooleanExtra("logo", false);
        // An order and a section are forwarded too, so a device can drive the chat with real Arabic
        // text: adb's input text only types ASCII, and the field plus the router are the thing being
        // tested. The text lands in the same chat field and goes through the same send path.
        String harnessOrder = getIntent() == null ? null : getIntent().getStringExtra("order");
        String harnessSection = getIntent() == null ? null : getIntent().getStringExtra("section");
        // The voice harness extras have to be handed on like the order, and they have to be part of
        // the test that decides whether to build the editor intent at all: HomeActivity builds a
        // fresh intent, so an extra it does not copy never reaches the editor.
        String harnessVoiceOrder = getIntent() == null ? null : getIntent().getStringExtra("voiceOrder");
        String harnessCallOrders = getIntent() == null ? null : getIntent().getStringExtra("callOrders");
        String harnessSkillName = getIntent() == null ? null : getIntent().getStringExtra("skillName");
        boolean harnessVoiceListen = getIntent() != null
                && getIntent().getBooleanExtra("voiceListen", false);
        if ((harnessClips != null && harnessClips.length > 0) || harnessStarter
                || harnessCard || harnessLogo || harnessVoiceListen
                || (harnessVoiceOrder != null && !harnessVoiceOrder.trim().isEmpty())
                || (harnessCallOrders != null && !harnessCallOrders.trim().isEmpty())
                || (harnessSkillName != null && !harnessSkillName.trim().isEmpty())
                || (harnessOrder != null && !harnessOrder.trim().isEmpty())
                || (harnessSection != null && !harnessSection.trim().isEmpty())) {
            Intent harnessEditor = new Intent(this, EditorActivity.class);
            if (harnessClips != null) harnessEditor.putExtra("clips", harnessClips);
            if (harnessStarter) harnessEditor.putExtra("starter", true);
            // Forwarded so a harness can photograph the card on and the overlay layer without a tap:
            // the launcher is the only entry point that is exported.
            if (harnessCard) harnessEditor.putExtra("card", true);
            // A section on its own is a real request: the harness photographs «انتقالات» and «ضبط»
            // without sending an order first.
            if (harnessSection != null && !harnessSection.trim().isEmpty()) {
                harnessEditor.putExtra("section", harnessSection);
            }
            if (harnessLogo) harnessEditor.putExtra("logo", true);
            // The chat screen is the front door an order comes through, so the caller that asks for
            // it has to be able to say so: without this the order landed in the editor's palette
            // sheet and the chat screen was never built.
            if (harnessVoiceOrder != null) harnessEditor.putExtra("voiceOrder", harnessVoiceOrder);
            if (harnessVoiceListen) harnessEditor.putExtra("voiceListen", true);
            if (harnessCallOrders != null) harnessEditor.putExtra("callOrders", harnessCallOrders);
            if (harnessSkillName != null) harnessEditor.putExtra("skillName", harnessSkillName);
            if (getIntent() != null && getIntent().getBooleanExtra("chatOnly", false)) {
                harnessEditor.putExtra("chatOnly", true);
            }
            if (harnessOrder != null && !harnessOrder.trim().isEmpty()) {
                harnessEditor.putExtra("order", harnessOrder);
                harnessEditor.putExtra("section", harnessSection == null || harnessSection.trim().isEmpty()
                        ? "قوالب" : harnessSection);
            }
            startActivity(harnessEditor);
        }
    }

    private View header() {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.VERTICAL);

        TextView title = new TextView(this);
        title.setText("عين الخبر");
        title.setTextSize(26);
        title.setTextColor(INK);
        title.setTypeface(title.getTypeface(), android.graphics.Typeface.BOLD);
        row.addView(title);

        TextView sub = new TextView(this);
        sub.setText("Ain Al Khabar · حوّل فكرتك لفيديو");
        sub.setTextSize(14);
        sub.setTextColor(MUTED);
        LinearLayout.LayoutParams subParams = new LinearLayout.LayoutParams(-2, -2);
        subParams.setMargins(0, dp(2), 0, dp(14));
        row.addView(sub, subParams);
        return row;
    }

    /**
     * The chat, on the home screen. Everything he has asked for tonight comes out of a typed
     * order, so the order box sits above the cards rather than inside a project: a typed order
     * works with nothing open, which is what the image order already does.
     */
    private View orderBox() {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.HORIZONTAL);
        box.setGravity(Gravity.CENTER_VERTICAL);
        box.setBackground(round(CARD, 14));
        box.setPadding(dp(10), dp(6), dp(10), dp(6));

        final android.widget.EditText field = new android.widget.EditText(this);
        field.setHint("اكتب اللي عايزه… صورة، سكريبت، بوست");
        field.setTextSize(14);
        field.setTextColor(INK);
        field.setHintTextColor(MUTED);
        field.setSingleLine(true);
        field.setBackground(null);
        box.addView(field, new LinearLayout.LayoutParams(0, dp(46), 1f));

        TextView send = new TextView(this);
        send.setText("ابعت");
        send.setTextSize(14);
        send.setTextColor(0xFF06121F);
        send.setGravity(Gravity.CENTER);
        send.setBackground(round(ACCENT, 10));
        send.setOnClickListener(v -> {
            String order = field.getText().toString().trim();
            if (order.isEmpty()) {
                field.setHint("اكتب الطلب الأول");
                return;
            }
            Intent intent = new Intent(this, EditorActivity.class);
            intent.putExtra("chatOnly", true);
            intent.putExtra("order", order);
            startActivity(intent);
            field.setText("");
        });
        box.addView(send, new LinearLayout.LayoutParams(dp(72), dp(42)));

        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, -2);
        params.setMargins(0, 0, 0, dp(12));
        box.setLayoutParams(params);
        return box;
    }

    private View primaryCards() {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);

        LinearLayout newVideo = card("فيديو جديد", "\uFF0B", CARD_ALT, this::openPicker);
        LinearLayout imageCard = card("تعديل الصورة", "\u25A3", CARD, () -> openEditor("مكتبة"));

        TextView pill = new TextView(this);
        pill.setText("قوالب مجانية");
        pill.setTextSize(11);
        pill.setTextColor(INK);
        pill.setPadding(dp(8), dp(3), dp(8), dp(3));
        pill.setBackground(round(0xFFE6EEF9, 20));
        LinearLayout.LayoutParams pillParams = new LinearLayout.LayoutParams(-2, -2);
        pillParams.setMargins(0, dp(6), 0, 0);
        pillParams.gravity = Gravity.CENTER_HORIZONTAL;
        imageCard.addView(pill, pillParams);

        LinearLayout.LayoutParams left = new LinearLayout.LayoutParams(0, dp(126), 1f);
        left.setMargins(0, 0, dp(6), 0);
        LinearLayout.LayoutParams right = new LinearLayout.LayoutParams(0, dp(126), 1f);
        right.setMargins(dp(6), 0, 0, 0);
        row.addView(newVideo, left);
        row.addView(imageCard, right);
        return row;
    }

    private LinearLayout card(String label, String glyph, int colour, Runnable action) {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setGravity(Gravity.CENTER);
        box.setBackground(round(colour, 18));
        box.setOnClickListener(v -> action.run());

        TextView icon = new TextView(this);
        icon.setText(glyph);
        icon.setTextSize(30);
        icon.setTextColor(INK);
        icon.setGravity(Gravity.CENTER);
        box.addView(icon);

        TextView text = new TextView(this);
        text.setText(label);
        text.setTextSize(16);
        text.setTextColor(INK);
        text.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams textParams = new LinearLayout.LayoutParams(-2, -2);
        textParams.setMargins(0, dp(6), 0, 0);
        box.addView(text, textParams);
        return box;
    }

    private View recentTitle() {
        TextView title = new TextView(this);
        title.setText("فيديوهاتك");
        title.setTextSize(16);
        title.setTextColor(INK);
        title.setTypeface(title.getTypeface(), android.graphics.Typeface.BOLD);
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-2, -2);
        params.setMargins(0, dp(18), 0, dp(8));
        title.setLayoutParams(params);
        return title;
    }

    /** The real exports on this phone, newest first. No thumbnails means no section. */
    private View recentRow() {
        List<File> videos = recentVideos();
        if (videos.isEmpty()) {
            TextView hint = new TextView(this);
            hint.setText("لسه مفيش فيديو. اضغط «فيديو جديد» وابدأ.");
            hint.setTextSize(14);
            hint.setTextColor(MUTED);
            hint.setPadding(dp(4), dp(6), dp(4), dp(6));
            return hint;
        }

        HorizontalScrollView scroller = new HorizontalScrollView(this);
        scroller.setHorizontalScrollBarEnabled(false);
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        for (File file : videos) {
            row.addView(recentCard(file));
        }
        scroller.addView(row);
        return scroller;
    }

    private View recentCard(File file) {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);

        ImageView thumb = new ImageView(this);
        thumb.setScaleType(ImageView.ScaleType.CENTER_CROP);
        thumb.setBackground(round(0xFF22303F, 12));
        Bitmap frame = firstFrame(file);
        if (frame != null) thumb.setImageBitmap(frame);
        box.addView(thumb, new LinearLayout.LayoutParams(dp(104), dp(104)));

        TextView label = new TextView(this);
        label.setText(file.getName().replaceAll("\\.mp4$", ""));
        label.setTextSize(12);
        label.setTextColor(MUTED);
        label.setMaxLines(1);
        label.setEllipsize(android.text.TextUtils.TruncateAt.MIDDLE);
        LinearLayout.LayoutParams labelParams = new LinearLayout.LayoutParams(dp(104), -2);
        labelParams.setMargins(0, dp(4), 0, 0);
        box.addView(label, labelParams);

        box.setOnClickListener(v -> openEditor("وسائط"));

        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-2, -2);
        params.setMargins(0, 0, dp(10), 0);
        box.setLayoutParams(params);
        return box;
    }

    private View toolsTitle() {
        TextView title = new TextView(this);
        title.setText("أدوات");
        title.setTextSize(16);
        title.setTextColor(INK);
        title.setTypeface(title.getTypeface(), android.graphics.Typeface.BOLD);
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-2, -2);
        params.setMargins(0, dp(18), 0, dp(8));
        title.setLayoutParams(params);
        return title;
    }

    /**
     * The tools, each of which opens a section the editor actually has - plus «ترندات», which is a
     * screen of its own (the radar) rather than an editor section. The ones that are not built -
     * transitions, publishing, the template tiles - are deliberately absent.
     */
    private View toolsGrid() {
        // ترندات and البوابة sit in the first row now: they were last, below the fold, and he read
        // that as "the radar was removed from the app".
        String[][] tools = {
                {"\u25C8", "ترندات", "رادار"},
                {"\u25A4", "البوابة", "بوابة"},
                {"\u2726", "الشات", "الشات"},
                {"\u2630", "لوحة التحكم", "لوحة"},
                {"\u25A6", "صور جاهزة من الإنترنت", "صور جاهزة"},
                {"\u270E", "نصوص وتعليقات", "نصوص"},
                {"\u25D0", "تأثيرات ودمج", "تأثيرات"},
                {"\u266A", "صوتيات", "صوتيات"},
                {"\u2699", "إعدادات الفيديو", "ضبط"},
        };

        LinearLayout grid = new LinearLayout(this);
        grid.setOrientation(LinearLayout.VERTICAL);
        for (int i = 0; i < tools.length; i += 3) {
            LinearLayout row = new LinearLayout(this);
            row.setOrientation(LinearLayout.HORIZONTAL);
            for (int j = i; j < i + 3 && j < tools.length; j++) {
                final String section = tools[j][2];
                row.addView(toolTile(tools[j][0], tools[j][1], () -> {
                    if ("لوحة".equals(section)) {
                        openControlPanel();
                    } else if ("رادار".equals(section)) {
                        openRadar();
                    } else if ("بوابة".equals(section)) {
                        openPortal();
                    } else {
                        openEditor(section);
                    }
                }));
            }
            grid.addView(row, new LinearLayout.LayoutParams(-1, -2));
        }
        return grid;
    }

    private View toolTile(String glyph, String label, Runnable action) {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setGravity(Gravity.CENTER);
        box.setPadding(0, dp(10), 0, dp(10));
        box.setOnClickListener(v -> action.run());

        TextView icon = new TextView(this);
        icon.setText(glyph);
        icon.setTextSize(26);
        icon.setTextColor(INK);
        icon.setGravity(Gravity.CENTER);
        box.addView(icon);

        TextView text = new TextView(this);
        text.setText(label);
        text.setTextSize(13);
        text.setTextColor(INK);
        text.setGravity(Gravity.CENTER);
        text.setMaxLines(2);
        LinearLayout.LayoutParams textParams = new LinearLayout.LayoutParams(-1, -2);
        textParams.setMargins(dp(2), dp(4), dp(2), 0);
        box.addView(text, textParams);

        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(0, -2, 1f);
        box.setLayoutParams(params);
        return box;
    }

    private View bottomBar() {
        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        bar.setBackgroundColor(CARD);
        bar.setPadding(dp(6), dp(8), dp(6), dp(8));

        String[][] items = {
                {"\u25C9", "الرئيسية", null},
                {"\u2702", "تعديل", "وسائط"},
                {"\u2726", "الشات", "الشات"},
                {"\u2699", "إعدادات", "ضبط"},
        };
        for (String[] item : items) {
            final String section = item[2];
            LinearLayout cell = new LinearLayout(this);
            cell.setOrientation(LinearLayout.VERTICAL);
            cell.setGravity(Gravity.CENTER);
            cell.setOnClickListener(v -> {
                if (section != null) openEditor(section);
            });

            TextView icon = new TextView(this);
            icon.setText(item[0]);
            icon.setTextSize(18);
            icon.setTextColor(section == null ? ACCENT : MUTED);
            icon.setGravity(Gravity.CENTER);
            cell.addView(icon);

            TextView label = new TextView(this);
            label.setText(item[1]);
            label.setTextSize(12);
            label.setTextColor(section == null ? ACCENT : MUTED);
            label.setGravity(Gravity.CENTER);
            cell.addView(label);

            bar.addView(cell, new LinearLayout.LayoutParams(0, -2, 1f));
        }
        return bar;
    }

    /** «فيديو جديد» opens the picker first: choose what goes in, then the editor. */
    private void openPicker() {
        startActivity(new Intent(this, PickerActivity.class));
    }

    /**
     * The radar screen, opened from the home grid. If it cannot open, it says so in Arabic instead
     * of closing the app: he taps this himself, minutes after installing.
     */
    private void openRadar() {
        try {
            startActivity(new Intent(this, RadarActivity.class));
        } catch (Exception error) {
            android.widget.Toast.makeText(this, "مقدرتش أفتح الرادار. جرّب تاني بعد شوية.",
                    android.widget.Toast.LENGTH_LONG).show();
        }
    }

    /**
     * The old portal page, back as a screen of its own and unchanged: its own buttons, its own
     * web view. He asked for it exactly as it was, so nothing in it is rewritten.
     */
    private void openPortal() {
        try {
            startActivity(new Intent(this, PortalActivity.class));
        } catch (Exception error) {
            android.widget.Toast.makeText(this, "مقدرتش أفتح البوابة. جرّب تاني بعد شوية.",
                    android.widget.Toast.LENGTH_LONG).show();
        }
    }

    /** The control panel: read-only state of the whole project, on one screen. */
    private void openControlPanel() {
        try {
            startActivity(new Intent(this, ControlPanelActivity.class));
        } catch (Exception error) {
            android.widget.Toast.makeText(this, "مقدرتش أفتح لوحة التحكم. جرّب تاني بعد شوية.",
                    android.widget.Toast.LENGTH_LONG).show();
        }
    }

    private void openEditor(String section) {
        Intent intent = new Intent(this, EditorActivity.class);
        if ("الشات".equals(section)) {
            // The chat is its own screen now: full width, nothing beside it.
            intent.putExtra("chatOnly", true);
        } else {
            intent.putExtra(EXTRA_SECTION, section);
        }
        startActivity(intent);
    }

    /** Exports the app itself wrote, newest first, at most four. */
    private List<File> recentVideos() {
        List<File> found = new ArrayList<>();
        File dir = new File(Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_MOVIES),
                "World News");
        File[] files = dir.listFiles();
        if (files == null) return found;
        Arrays.sort(files, new Comparator<File>() {
            @Override
            public int compare(File a, File b) {
                return Long.compare(b.lastModified(), a.lastModified());
            }
        });
        for (File file : files) {
            if (file.isFile() && file.getName().toLowerCase(Locale.ROOT).endsWith(".mp4")
                    && file.length() > 1024L) {
                found.add(file);
                if (found.size() == 4) break;
            }
        }
        return found;
    }

    private Bitmap firstFrame(File file) {
        MediaMetadataRetriever retriever = new MediaMetadataRetriever();
        try {
            retriever.setDataSource(file.getAbsolutePath());
            return retriever.getFrameAtTime(500_000L,
                    MediaMetadataRetriever.OPTION_CLOSEST_SYNC);
        } catch (Exception e) {
            return null;
        } finally {
            try {
                retriever.release();
            } catch (Exception ignored) {
                // A retriever that cannot close is not worth a crash on the home screen.
            }
        }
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
}

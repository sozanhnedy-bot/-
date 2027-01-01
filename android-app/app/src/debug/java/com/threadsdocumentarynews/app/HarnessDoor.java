package com.threadsdocumentarynews.app;

import android.app.Activity;
import android.app.Application;
import android.content.ContentProvider;
import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.nio.charset.StandardCharsets;

/**
 * The harness door, and it exists only in the debug build: this file lives in src/debug, and so does
 * the manifest entry that starts it. The release variant has neither the class nor the declaration,
 * so the APK he installs carries no door at all - not even the words for one, which the build step
 * proves by grepping the release dex.
 *
 * It exists for one input: Arabic. adb cannot type Arabic, and the Arabic sentence is the only input
 * the rewrite exists for, so the harness has to hand it over some other way. Two gates stay on - the
 * build must be debuggable, and the global flag below must be 1, which only a shell with
 * WRITE_SECURE_SETTINGS can write. The sentence itself is a file in this app's own storage.
 */
public final class HarnessDoor extends ContentProvider {

    private static final String FLAG = "worldnews_harness";
    private static final String ORDER_FILE = "harness-order.txt";
    private static final String CHAT_FILE = "harness-chat.txt";
    private static final String NARRATION_FILE = "harness-narration.txt";
    private static final String TINYASR_FILE = "tinyasr-test.txt";
    private static final String VOICE_TTS_FILE = "voice-tts-test.txt";
    private static final String VOICE_GUARD_FILE = "voice-guard-test.txt";
    private static final String VOICE_SAMPLES_FILE = "voice-samples.txt";
    private static final String VIDEO_PLAYER_FILE = "video-player-test.txt";

    private Handler handler;
    private EditorActivity screen;

    @Override public boolean onCreate() {
        try {
            Context app = getContext().getApplicationContext();
            if (app instanceof Application) {
                ((Application) app).registerActivityLifecycleCallbacks(new Application.ActivityLifecycleCallbacks() {
                    @Override public void onActivityCreated(Activity activity, Bundle state) { }
                    @Override public void onActivityStarted(Activity activity) { }
                    @Override public void onActivityResumed(Activity activity) {
                        if (activity instanceof EditorActivity) {
                            screen = (EditorActivity) activity;
                            watch(activity);
                        }
                    }
                    @Override public void onActivityPaused(Activity activity) { }
                    @Override public void onActivityStopped(Activity activity) { }
                    @Override public void onActivitySaveInstanceState(Activity activity, Bundle state) { }
                    @Override public void onActivityDestroyed(Activity activity) {
                        if (activity == screen) {
                            stop();
                            screen = null;
                        }
                    }
                });
            }
        } catch (Throwable ignored) {
            // A door that fails to open must never take the app down with it.
        }
        return true;
    }

    private void watch(Activity activity) {
        if ((activity.getApplicationInfo().flags
                & android.content.pm.ApplicationInfo.FLAG_DEBUGGABLE) == 0) return;
        if (handler != null) return;
        handler = new Handler(Looper.getMainLooper());
        handler.postDelayed(new Runnable() {
            @Override public void run() {
                read();
                if (handler != null) handler.postDelayed(this, 2000);
            }
        }, 2000);
    }

    private void stop() {
        if (handler != null) {
            handler.removeCallbacksAndMessages(null);
            handler = null;
        }
    }

    private void read() {
        EditorActivity target = screen;
        if (target == null) return;
        Context context = target.getApplicationContext();
        try {
            if (Settings.Global.getInt(context.getContentResolver(), FLAG, 0) != 1) return;
        } catch (Throwable ignored) {
            return;
        }
        // Which model the desk runs on, so the same sentence can be measured on more than one.
        try {
            File external = context.getExternalFilesDir(null);
            if (external != null) {
                File modelFile = new File(external, "harness-model.txt");
                if (modelFile.isFile()) {
                    String name = readText(modelFile);
                    modelFile.delete();
                    if (!name.isEmpty()) {
                        ChatAgent.setModelOverride(name);
                        android.util.Log.i("WorldNewsEditor", "harness model: " + name);
                        return;
                    }
                }
            }
        } catch (Throwable ignored) {
        }
        // The in-app player, opened on a real video id so the screen is proven and not described.
        try {
            File external = context.getExternalFilesDir(null);
            if (external != null) {
                File flag = new File(external, VIDEO_PLAYER_FILE);
                if (flag.isFile()) {
                    String id = readText(flag).trim();
                    flag.delete();
                    android.util.Log.i("WorldNewsEditor", "harness video: id=" + id);
                    if (!id.isEmpty()) {
                        target.harnessPlayVideo(id);
                        return;
                    }
                }
            }
        } catch (Throwable ignored) {
        }
        // One sample per candidate voice: the picker is built from these, not from a list.
        try {
            File external = context.getExternalFilesDir(null);
            if (external != null) {
                File flag = new File(external, VOICE_SAMPLES_FILE);
                if (flag.isFile()) {
                    flag.delete();
                    target.harnessVoiceSamples();
                    return;
                }
            }
        } catch (Throwable ignored) {
        }
        // The three guards, run in order, so "it stopped answering itself" is a log line.
        try {
            File external = context.getExternalFilesDir(null);
            if (external != null) {
                File flag = new File(external, VOICE_GUARD_FILE);
                if (flag.isFile()) {
                    flag.delete();
                    target.harnessVoiceGuard();
                    return;
                }
            }
        } catch (Throwable ignored) {
        }
        // The call's voice: the same path a real call speaks through, so the WAV kept here is the
        // voice itself and the log says which engine spoke it.
        try {
            File external = context.getExternalFilesDir(null);
            if (external != null) {
                File flag = new File(external, VOICE_TTS_FILE);
                if (flag.isFile()) {
                    String line = readText(flag);
                    flag.delete();
                    if (line.isEmpty()) line = "\u0645\u0631\u062d\u0628\u0627\u060c \u0647\u0630\u0627 \u0627\u062e\u062a\u0628\u0627\u0631 \u0644\u0635\u0648\u062a \u0627\u0644\u0645\u0643\u0627\u0644\u0645\u0629.";
                    final String sentence = line;
                    android.util.Log.i("WorldNewsEditor", "harness voice: " + sentence);
                    target.harnessSpeak(sentence);
                    new Handler(Looper.getMainLooper()).postDelayed(
                            () -> copyNewestVoice(context, external), 20000L);
                    return;
                }
            }
        } catch (Throwable ignored) {
        }
        // The recognizer gate: it runs the on-device model over whatever clips were pushed, and
        // logs one line per clip, so the transcript is a log line and not an impression.
        try {
            File external = context.getExternalFilesDir(null);
            if (external != null) {
                File flag = new File(external, TINYASR_FILE);
                if (flag.isFile()) {
                    flag.delete();
                    final Context app = context;
                    final File root = external;
                    Thread worker = new Thread(() -> runTinyAsrProbe(app, root), "tinyasr-probe");
                    worker.setDaemon(true);
                    worker.start();
                    return;
                }
            }
        } catch (Throwable ignored) {
        }
        // The narration gate first: it loads a track so the mute control has something to act on.
        try {
            File external = context.getExternalFilesDir(null);
            if (external != null) {
                File flag = new File(external, NARRATION_FILE);
                if (flag.isFile()) {
                    flag.delete();
                    target.harnessLoadNarration();
                    return;
                }
            }
        } catch (Throwable ignored) {
        }
        // A chat line first: the conversation is driven one line at a time, so a chat file is
        // handed to the running screen and the order file is left alone.
        try {
            File external = context.getExternalFilesDir(null);
            if (external != null) {
                File chat = new File(external, CHAT_FILE);
                if (chat.isFile()) {
                    String line = readText(chat);
                    chat.delete();
                    if (!line.isEmpty()) {
                        android.util.Log.i("WorldNewsEditor", "harness chat line: " + line);
                        // The chat screen first, then the line: the bubbles are what the shot shows.
                        target.harnessOpenChat();
                        new Handler(Looper.getMainLooper()).postDelayed(() -> target.harnessChat(line), 900L);
                        return;
                    }
                }
            }
        } catch (Throwable ignored) {
        }
        File file = null;
        try {
            File external = context.getExternalFilesDir(null);
            if (external != null) {
                File candidate = new File(external, ORDER_FILE);
                if (candidate.isFile()) file = candidate;
            }
        } catch (Throwable ignored) {
        }
        if (file == null) {
            File internal = new File(context.getFilesDir(), ORDER_FILE);
            if (internal.isFile()) file = internal;
        }
        if (file == null) return;
        String text = "";
        try (FileInputStream in = new FileInputStream(file)) {
            ByteArrayOutputStream buffer = new ByteArrayOutputStream();
            byte[] chunk = new byte[4096];
            int got;
            while ((got = in.read(chunk)) > 0) buffer.write(chunk, 0, got);
            text = new String(buffer.toByteArray(), StandardCharsets.UTF_8).trim();
        } catch (Throwable ignored) {
        }
        file.delete();
        if (text.isEmpty()) return;
        android.util.Log.i("WorldNewsEditor", "harness image order: " + text);
        target.runImageOrder(text);
    }

    /** The WAV this run just made, copied where adb can pull it without run-as. */
    private void copyNewestVoice(Context context, File external) {
        try {
            File[] found = context.getCacheDir().listFiles(
                    (dir, name) -> name.startsWith("gemini-voice-") && name.endsWith(".wav"));
            if (found == null || found.length == 0) {
                android.util.Log.i("WorldNewsEditor", "harness voice: no wav in the cache");
                return;
            }
            File newest = found[0];
            for (File file : found) if (file.lastModified() > newest.lastModified()) newest = file;
            File target = new File(external, "voice-call-proof.wav");
            FileInputStream in = new FileInputStream(newest);
            java.io.FileOutputStream out = new java.io.FileOutputStream(target);
            byte[] buffer = new byte[8192];
            int got;
            while ((got = in.read(buffer)) > 0) out.write(buffer, 0, got);
            in.close();
            out.close();
            android.util.Log.i("WorldNewsEditor", "harness voice: saved " + target.getAbsolutePath()
                    + " bytes=" + target.length() + " source=" + newest.getName());
        } catch (Throwable error) {
            android.util.Log.i("WorldNewsEditor", "harness voice: copy failed - "
                    + error.getClass().getSimpleName());
        }
    }

    /**
     * The on-device recognizer over the pushed clips: one "tinyasr result:" line each, with the
     * time it took, so the number in the report is read from the run and not estimated.
     */
    private static void runTinyAsrProbe(Context context, File root) {
        android.util.Log.i("WorldNewsEditor", "tinyasr probe: starting");
        long loadStarted = android.os.SystemClock.uptimeMillis();
        boolean ok = TinyAsr.load(context);
        long loadTook = android.os.SystemClock.uptimeMillis() - loadStarted;
        android.util.Log.i("WorldNewsEditor", "tinyasr probe: load=" + ok + " in " + loadTook + "ms"
                + " languages=" + TinyAsr.languages() + (ok ? "" : " error=" + TinyAsr.lastError()));
        if (!ok) return;
        File audio = new File(root, "tinyasr-audio");
        File[] clips = audio.listFiles();
        if (clips == null || clips.length == 0) {
            android.util.Log.i("WorldNewsEditor", "tinyasr probe: no clips in " + audio.getAbsolutePath());
            return;
        }
        java.util.Arrays.sort(clips);
        for (File clip : clips) {
            float[] pcm = AudioPcm.decode(clip);
            if (pcm == null) {
                android.util.Log.i("WorldNewsEditor", "tinyasr result: " + clip.getName() + " | undecodable | 0ms");
                continue;
            }
            long started = android.os.SystemClock.uptimeMillis();
            String text = TinyAsr.transcribe(pcm, "ar");
            long took = android.os.SystemClock.uptimeMillis() - started;
            android.util.Log.i("WorldNewsEditor", "tinyasr result: " + clip.getName() + " | "
                    + (text == null ? "failed: " + TinyAsr.lastError() : text) + " | " + took + "ms");
        }
        android.util.Log.i("WorldNewsEditor", "tinyasr probe: done");
    }

    private static String readText(File file) {
        try (FileInputStream in = new FileInputStream(file)) {
            ByteArrayOutputStream buffer = new ByteArrayOutputStream();
            byte[] chunk = new byte[4096];
            int got;
            while ((got = in.read(chunk)) > 0) buffer.write(chunk, 0, got);
            return new String(buffer.toByteArray(), StandardCharsets.UTF_8).trim();
        } catch (Throwable error) {
            return "";
        }
    }

    @Override public Cursor query(Uri uri, String[] projection, String selection,
            String[] selectionArgs, String sortOrder) { return null; }

    @Override public String getType(Uri uri) { return null; }

    @Override public Uri insert(Uri uri, ContentValues values) { return null; }

    @Override public int delete(Uri uri, String selection, String[] selectionArgs) { return 0; }

    @Override public int update(Uri uri, ContentValues values, String selection,
            String[] selectionArgs) { return 0; }
}

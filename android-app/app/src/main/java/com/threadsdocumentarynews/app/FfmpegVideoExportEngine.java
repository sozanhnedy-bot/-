package com.threadsdocumentarynews.app;

import android.content.ContentResolver;
import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.PorterDuff;
import android.graphics.PorterDuffXfermode;
import android.graphics.RectF;
import android.graphics.Shader;
import android.graphics.Typeface;
import android.net.Uri;
import android.text.Layout;
import android.text.StaticLayout;
import android.text.TextDirectionHeuristics;
import android.text.TextPaint;
import android.text.TextUtils;
import android.os.Handler;
import android.os.Looper;

import com.arthenica.ffmpegkit.FFmpegKit;
import com.arthenica.ffmpegkit.FFmpegKitConfig;
import com.arthenica.ffmpegkit.FFmpegSession;
import com.arthenica.ffmpegkit.FFprobeKit;
import com.arthenica.ffmpegkit.FFprobeSession;
import com.arthenica.ffmpegkit.ReturnCode;

import java.io.BufferedWriter;
import java.io.File;
import java.io.FileOutputStream;
import java.io.OutputStreamWriter;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * On-device FFmpeg export backend. Media is read through Android SAF and all
 * intermediate files stay in the app cache. Media3 remains a coordinator fallback.
 */
public final class FfmpegVideoExportEngine implements VideoExportEngine {
    private static final int FPS = 30;
    /** Length of the crossfade between clips. The video loses this much per join. */
    private static final long TRANSITION_MS = 400L;
    private static final int OVERLAY_FPS = 10;
    private static final int OVERLAY_FRAMES = 10;
    private final Context context;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private final AtomicBoolean cancelled = new AtomicBoolean(false);
    // SAF URLs are reused by FFprobe and multiple FFmpeg commands during one export.
    private final List<String> registeredSafUrls = Collections.synchronizedList(new ArrayList<>());
    private volatile boolean running;
    private volatile Listener listener;

    public FfmpegVideoExportEngine(Context context) {
        this.context = context.getApplicationContext();
    }

    @Override public synchronized void export(VideoExportRequest request, Listener callback) {
        if (request == null || callback == null) return;
        if (running) {
            main.post(() -> callback.onError(new IllegalStateException("An FFmpeg export is already running.")));
            return;
        }
        running = true;
        cancelled.set(false);
        registeredSafUrls.clear();
        listener = callback;
        worker.execute(() -> runExport(request, callback));
    }

    private void runExport(VideoExportRequest request, Listener callback) {
        File work = null;
        File stagedOutput = null;
        try {
            File cache = new File(context.getCacheDir(), "ffmpeg-video-export");
            if (!cache.exists() && !cache.mkdirs()) throw new IllegalStateException("Cannot create FFmpeg cache directory.");
            work = new File(cache, "job-" + System.nanoTime());
            if (!work.mkdirs()) throw new IllegalStateException("Cannot create FFmpeg job directory.");
            File target = request.getOutputFile().getAbsoluteFile();
            File parent = target.getParentFile();
            if (parent == null || (!parent.exists() && !parent.mkdirs())) {
                throw new IllegalStateException("Cannot create output directory.");
            }
            // Write the muxed file into app-private storage first. A Storage Access Framework URI is
            // not a plain writable path, and pointing ffmpeg at it is what killed the final mux.
            stagedOutput = new File(work, "final.mp4");
            delete(stagedOutput);

            List<MediaInput> inputs = new ArrayList<>();
            List<VideoExportRequest.ClipSpec> specs = request.getClipSpecs();
            long totalMs = 0L;
            int index = 0;
            int clip = 0;
            for (Uri uri : request.getMediaUris()) {
                checkCancelled();
                String path = readablePath(uri);
                boolean image = isImage(uri);
                VideoExportRequest.ClipSpec spec = clip < specs.size() ? specs.get(clip) : VideoExportRequest.ClipSpec.defaults();
                clip++;
                // A clip's own duration wins over the one-size-fits-all image duration, so trimming
                // an image on the timeline is a real change to the file and not a preview effect.
                long durationMs = spec.durationMs > 0L
                        ? spec.durationMs
                        : (image ? request.getImageDurationSeconds() * 1000L : probeDurationMs(path));
                if (durationMs <= 0L) throw new IllegalStateException("Could not determine media duration: " + uri);
                boolean hasAudio = !image && hasAudio(path);
                // Still images are decoded by Android and handed to ffmpeg as raw pixels: this
                // ffmpeg build has no PNG decoder (it is compiled with --disable-zlib), so a PNG
                // chosen from the phone would fail exactly like the card overlay did.
                File rawStill = image ? writeRawStill(work, uri, index, request) : null;
                inputs.add(new MediaInput(path, image, durationMs, hasAudio, index++, rawStill, spec));
                totalMs += durationMs;
            }
            if (totalMs <= 0L) throw new IllegalStateException("The selected media has no duration.");
            // One line, so the device's own log answers what the engine was actually handed: how many
            // clips, which files, and how long the graph should run. Three clips exported as one
            // 3.07s file with three clips on the timeline, and this is the number that settles why.
            android.util.Log.i("WorldNewsEditor", "export inputs=" + inputs.size()
                    + " uris=" + request.getMediaUris().size()
                    + " totalMs=" + totalMs
                    + " transitionMs=" + request.getTransitionMs());
            for (MediaInput logged : inputs) {
                android.util.Log.i("WorldNewsEditor", "export input " + logged.index + " -> " + logged.path
                        + " (" + logged.durationMs + "ms, image=" + logged.image + ")");
            }

            // One encode, not two: every source goes into a single ffmpeg pass that scales and
            // trims each input, concatenates them in the filter graph, lays the card overlay on top
            // and encodes once. The old path encoded every segment, joined them, then re-encoded the
            // whole video again for the overlay.
            // The card is fed to ffmpeg as raw RGBA frames, not PNG. This ffmpeg build is compiled
            // without zlib, so it has no PNG decoder at all: a PNG sequence reaches the image2 demuxer
            // as "Video: png, none: unspecified size" and never decodes. Raw video needs no codec.
            // No card means the clips are exported as they are, with no overlay input at all.
            // A sticker is a layer on its own: it has to reach the file whether or not the card is on.
            java.util.List<File> overlayFiles = request.isCardVisible() || request.hasSticker()
                    ? renderSegmentOverlays(work, request, inputs, request.getTransitionMs())
                    : java.util.Collections.emptyList();
            progress(callback, 15);

            List<String> args = new ArrayList<>();
            args.add("-y");
            for (MediaInput input : inputs) {
                if (input.rawStill != null) {
                    args.add("-f"); args.add("rawvideo");
                    args.add("-pix_fmt"); args.add("rgba");
                    args.add("-s"); args.add(request.getWidth() + "x" + request.getHeight());
                    args.add("-framerate"); args.add(String.valueOf(FPS));
                    args.add("-stream_loop"); args.add("-1");
                    args.add("-t"); args.add(seconds(input.durationMs));
                    args.add("-i"); args.add(input.rawStill.getAbsolutePath());
                } else {
                    // Seek before the input so ffmpeg jumps instead of decoding and discarding, and
                    // read only the clip's own length from there. This is what makes a video clip
                    // start where he says rather than always at zero.
                    if (input.startMs > 0L) {
                        args.add("-ss"); args.add(seconds(input.startMs));
                    }
                    args.add("-i"); args.add(input.path);
                    args.add("-t"); args.add(seconds(input.durationMs));
                }
            }
            int nextInput = inputs.size();
            int narrationIndex = -1;
            int musicIndex = -1;
            String narrationPath = request.getNarrationUri() == null ? null : readablePath(request.getNarrationUri());
            String musicPath = request.getMusicUri() == null ? null : readablePath(request.getMusicUri());
            if (narrationPath != null) {
                // A silent or empty narration used to reach the mix and produce a video with no voice
                // in it, which reads as "there is no sound". Refuse it with a sentence he can act on.
                assertNarrationAudible(narrationPath, displayNameOf(request.getNarrationUri()));
                narrationIndex = nextInput++;
                args.add("-i"); args.add(narrationPath);
            }
            if (musicPath != null) {
                musicIndex = nextInput++;
                args.add("-i"); args.add(musicPath);
            }
            // A second real layer over the whole piece, with a blend mode. This is the difference
            // between one clip laid on another and two layers actually mixed: ffmpeg's blend filter
            // works on two full frames, so the layer is looped and trimmed to the timeline length.
            int blendIndex = -1;
            String blendPath = request.getBlendUri() == null ? null : readablePath(request.getBlendUri());
            if (blendPath != null) {
                blendIndex = nextInput++;
                args.add("-stream_loop"); args.add("-1");
                args.add("-t"); args.add(seconds(totalMs));
                args.add("-i"); args.add(blendPath);
            }
            int firstOverlayIndex = nextInput;
            for (int i = 0; i < overlayFiles.size(); i++) {
                nextInput++;
                args.add("-f"); args.add("rawvideo");
                args.add("-pix_fmt"); args.add("rgba");
                args.add("-s"); args.add(request.getWidth() + "x" + request.getHeight());
                args.add("-framerate"); args.add(String.valueOf(OVERLAY_FPS));
                args.add("-stream_loop"); args.add("-1");
                args.add("-t"); args.add(seconds(inputs.get(i).durationMs));
                args.add("-i"); args.add(overlayFiles.get(i).getAbsolutePath());
            }

            // Each clip is cropped into the photo window, not into the whole frame. Cropping to the
            // frame and then punching a smaller window in the card showed an arbitrary slice of the
            // image, with navy bands above and below it inside the card.
            CardLayout card = cardFor(request);
            int windowWidth = card.photoWidth(), windowHeight = card.photoHeight();
            int windowX = card.photoX(), windowY = card.photoY();
            String geometry;
            if (request.isCardVisible()) {
                geometry = "scale=" + windowWidth + ":" + windowHeight
                        + ":force_original_aspect_ratio=increase,crop=" + windowWidth + ":" + windowHeight
                        + ",setsar=1,fps=" + FPS
                        + ",pad=" + request.getWidth() + ":" + request.getHeight()
                        + ":" + windowX + ":" + windowY + ":color=white";
            } else {
                // No card means the clip IS the picture: it keeps its own shape inside the frame and
                // the rest is black, which is what the stage shows. Cropping it into the card's
                // window and padding white put a white field where the card used to be, so the file
                // did not match the screen.
                geometry = "scale=" + request.getWidth() + ":" + request.getHeight()
                        + ":force_original_aspect_ratio=decrease,setsar=1,fps=" + FPS
                        + ",pad=" + request.getWidth() + ":" + request.getHeight()
                        + ":(ow-iw)/2:(oh-ih)/2:color=black";
            }
            // A still is already laid out into the window by Android, so it needs no window crop.
            String stillGeometry = "setsar=1,fps=" + FPS;
            StringBuilder graph = new StringBuilder();
            for (MediaInput input : inputs) {
                String chain;
                if (input.rawStill != null) {
                    chain = stillGeometry + stillMotion(input, request.getWidth(), request.getHeight());
                    if (input.spec.filter != null) chain = chain + "," + input.spec.filter;
                } else {
                    chain = clipGeometry(geometry, input.spec, windowWidth, windowHeight);
                }
                graph.append('[').append(input.index).append(":v]")
                        .append(chain)
                        .append(",trim=duration=").append(seconds(input.durationMs))
                        .append(",setpts=PTS-STARTPTS[v").append(input.index).append("];");
            }
            // With more than one clip the join is a crossfade, not a hard cut: each clip is blended
            // into the next over TRANSITION_SECONDS. The offsets are cumulative and integer-ms
            // derived, the same discipline the overlay window uses: offset(k) = sum(d0..dk) - D*(k+1).
            // Verified on ffmpeg 8.1 with two and five 5 s clips: 9.6 s and 23.4 s, exactly
            // sum(durations) - D*(clips-1).
            long transitionMs = request.getTransitionMs();
            // A join's own length, or the film's when the caller kept one number. before[k] is the
            // total length of the joins before clip k, which is what the offsets are built on.
            long[] perJoin = request.getTransitions();
            long[] fades = new long[inputs.size()];
            long[] before = new long[inputs.size() + 1];
            for (int k = 0; k < inputs.size(); k++) {
                fades[k] = (k > 0 && perJoin != null && k - 1 < perJoin.length)
                        ? Math.max(0L, Math.min(2000L, perJoin[k - 1])) : transitionMs;
                before[k + 1] = before[k] + fades[k];
            }
            android.util.Log.i("WorldNewsEditor", "export fades=" + java.util.Arrays.toString(fades)
                    + " joins=" + Math.max(0, inputs.size() - 1) + " default=" + transitionMs);
            if (inputs.size() == 1 || transitionMs <= 0L) {
                for (MediaInput input : inputs) graph.append("[v").append(input.index).append(']');
                graph.append("concat=n=").append(inputs.size()).append(":v=1:a=0[vcat];");
            } else {
                long cumulativeMs = 0L;
                String previous = null;
                for (int k = 0; k < inputs.size(); k++) {
                    MediaInput input = inputs.get(k);
                    cumulativeMs += input.durationMs;
                    if (k == 0) {
                        previous = "v" + input.index;
                        continue;
                    }
                    // The crossfade starts one transition before the next clip's own start, so the
                    // offset is the length of everything before this clip minus one transition per
                    // join so far. cumulativeMs already includes this clip, so take it back out:
                    // offset(k) = sum(d0..d(k-1)) - D*k. The old form left this clip's length in and
                    // pushed the offset past the end of the first clip, so ffmpeg blended nothing and
                    // the file came out one clip long: three 3.0s clips exported as 3.07s.
                    long fade = fades[k];
                    long offsetMs = cumulativeMs - input.durationMs - before[k];
                    if (offsetMs < 0L) offsetMs = 0L;
                    String out = (k == inputs.size() - 1) ? "vcat" : "xf" + k;
                    graph.append('[').append(previous).append("][v").append(input.index)
                            .append("]xfade=transition=fade:duration=").append(seconds(fade))
                            .append(":offset=").append(seconds(offsetMs)).append('[').append(out).append("];");
                    previous = out;
                }
            }
            if (overlayFiles.isEmpty()) {
                graph.append("[vcat]format=yuv420p[vpre];");
            } else {
                // Each segment's window comes from the same integer milliseconds that drive the
                // concat and the crossfade offsets: start(k) = sum(d0..d(k-1)) - D*k.
                long cursorMs = 0L;
                String previousLabel = "vcat";
                for (int k = 0; k < inputs.size(); k++) {
                    long segmentMs = inputs.get(k).durationMs;
                    long startMs = Math.max(0L, cursorMs - before[k]);
                    long endMs = startMs + segmentMs;
                    String outLabel = (k == inputs.size() - 1) ? "vseg" : "vs" + k;
                    // No single quotes in the enable expression: the whole graph is one shell-quoted
                    // argument, and a nested quote ends the quoting early, which is what made ffmpeg
                    // read "0.000" as a filter name. Escaped commas say the same thing without quotes.
                    graph.append('[').append(previousLabel).append("][").append(firstOverlayIndex + k)
                            .append(":v]overlay=0:0:enable=between(t\\,").append(seconds(startMs))
                            .append("\\,").append(seconds(endMs)).append(")[").append(outLabel).append("];");
                    previousLabel = outLabel;
                    cursorMs += segmentMs;
                }
                graph.append("[vseg]format=yuv420p[vpre];");
            }
            if (blendIndex >= 0) {
                // Both sides are scaled and converted first: blend needs matching geometry, and a
                // mismatch is what makes ffmpeg fail the whole graph instead of one filter.
                graph.append('[').append(blendIndex).append(":v]scale=").append(request.getWidth())
                        .append(':').append(request.getHeight())
                        .append(",setsar=1,fps=").append(FPS)
                        .append(",format=yuv420p,trim=duration=").append(seconds(totalMs))
                        .append(",setpts=PTS-STARTPTS[blendlayer];");
                graph.append("[vpre][blendlayer]blend=all_mode=").append(request.getBlendMode())
                        .append(":all_opacity=")
                        .append(String.format(Locale.US, "%.2f", request.getBlendOpacity()))
                        .append(",format=yuv420p[vout];");
            } else {
                graph.append("[vpre]format=yuv420p[vout];");
            }
            for (MediaInput input : inputs) {
                if (input.hasAudio) {
                    graph.append('[').append(input.index).append(":a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,apad,atrim=duration=")
                            .append(seconds(input.durationMs)).append(",asetpts=PTS-STARTPTS[a")
                            .append(input.index).append("];");
                } else {
                    graph.append("anullsrc=channel_layout=stereo:sample_rate=48000,atrim=duration=")
                            .append(seconds(input.durationMs)).append(",asetpts=PTS-STARTPTS[a")
                            .append(input.index).append("];");
                }
            }
            for (MediaInput input : inputs) graph.append("[a").append(input.index).append(']');
            graph.append("concat=n=").append(inputs.size()).append(":v=0:a=1[src];");

            // amix normalises by the number of inputs by default, which divided the narration by
            // three (clip audio + narration + music) and cost it 9.5 dB. Gains are explicit now:
            // clip audio is a bed, the narration is the voice at unity, and the music is ducked
            // under the voice by a sidechain instead of competing with it.
            boolean hasNarration = narrationIndex >= 0;
            boolean duckMusic = hasNarration && musicIndex >= 0;
            List<String> audioLabels = new ArrayList<>();
            graph.append("[src]volume=").append(hasNarration ? "0.30" : "0.60").append("[srcmix];");
            audioLabels.add("[srcmix]");
            if (hasNarration) {
                graph.append('[').append(narrationIndex)
                        .append(":a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,apad,atrim=duration=")
                        .append(seconds(totalMs)).append(",asetpts=PTS-STARTPTS")
                        .append(duckMusic ? ",asplit=2[narr][narrkey];" : "[narr];");
                audioLabels.add("[narr]");
            }
            if (musicIndex >= 0) {
                graph.append('[').append(musicIndex).append(":a]aresample=48000,volume=")
                        .append(String.format(Locale.US, "%.3f", request.getMusicGain()))
                        .append(",afade=t=out:st=").append(seconds(Math.max(0L, totalMs - 2000L)))
                        .append(":d=").append(seconds(Math.min(2000L, totalMs)))
                        .append(",aformat=sample_fmts=fltp:channel_layouts=stereo,apad,atrim=duration=")
                        .append(seconds(totalMs));
                if (duckMusic) {
                    graph.append("[musicraw];[musicraw][narrkey]sidechaincompress=")
                            .append("threshold=0.05:ratio=8:attack=20:release=400[music];");
                } else {
                    graph.append("[music];");
                }
                audioLabels.add("[music]");
            }
            for (String label : audioLabels) graph.append(label);
            graph.append("amix=inputs=").append(audioLabels.size())
                    .append(":duration=longest:dropout_transition=0:normalize=0,"
                            + "loudnorm=I=-16:TP=-1.5:LRA=11,alimiter=limit=0.95,aresample=48000[aout]");

            StringBuilder command = new StringBuilder();
            for (String arg : args) command.append(q(arg)).append(' ');
            command.append("-filter_complex ").append(q(graph.toString()))
                    .append(" -map ").append(q("[vout]"))
                    .append(" -map ").append(q("[aout]"))
                    .append(" -c:v libx264 -preset ultrafast -b:v 6M -r ").append(FPS)
                    .append(" -pix_fmt yuv420p -c:a aac -b:a 192k -ar 48000 -ac 2")
                    .append(" -movflags +faststart -shortest -f mp4 ").append(q(stagedOutput.getAbsolutePath()));
            execute(command.toString(), "single-pass MP4 export (segments: " + overlayFiles.size() + ")");
            progress(callback, 90);
            checkCancelled();
            if (!stagedOutput.isFile() || stagedOutput.length() < 1024L) {
                throw new IllegalStateException("FFmpeg completed without producing a valid MP4.");
            }
            if (target.exists() && !target.delete()) {
                throw new IllegalStateException("Could not replace the existing output file.");
            }
            copyInto(stagedOutput, target);
            if (!target.isFile() || target.length() < 1024L) {
                throw new IllegalStateException("Could not write the finished MP4 to the location he chose.");
            }
            progress(callback, 100);
            finish(callback, target, null);
        } catch (Exception error) {
            delete(stagedOutput);
            if (cancelled.get()) finish(callback, null, new java.util.concurrent.CancellationException("Video export cancelled."));
            else finish(callback, null, error);
        } finally {
            deleteRecursively(work);
            synchronized (registeredSafUrls) {
                for (String safUrl : registeredSafUrls) {
                    try { FFmpegKitConfig.unregisterSafProtocolUrl(safUrl); } catch (Exception ignored) { }
                }
                registeredSafUrls.clear();
            }
        }
    }

    private String segmentCommand(MediaInput input, VideoExportRequest request, File output) {
        StringBuilder command = new StringBuilder("-y ");
        // A SAF path arrives as an ffmpeg:// URL with no file extension, so the demuxer cannot be
        // guessed from the name: name the image demuxer explicitly or every still image fails to open.
        if (input.image) command.append("-f image2 -loop 1 -framerate ").append(FPS).append(" -t ")
                .append(seconds(input.durationMs)).append(" -i ").append(q(input.path)).append(' ');
        else command.append("-i ").append(q(input.path)).append(" -t ").append(seconds(input.durationMs)).append(' ');
        command.append("-vf ").append(q("scale=" + request.getWidth() + ":" + request.getHeight()
                + ":force_original_aspect_ratio=increase,crop=" + request.getWidth() + ":" + request.getHeight()
                + ",setsar=1,fps=" + FPS + ",format=yuv420p"))
                .append(" -an -c:v libx264 -preset ultrafast -b:v 6M -r ").append(FPS)
                .append(" -t ").append(seconds(input.durationMs))
                .append(" -movflags +faststart ").append(q(output.getAbsolutePath()));
        return command.toString();
    }

    private String readablePath(Uri uri) {
        if (uri == null) throw new IllegalArgumentException("Media URI is missing.");
        if (ContentResolver.SCHEME_CONTENT.equals(uri.getScheme())) {
            String path = FFmpegKitConfig.getSafParameterForRead(context, uri, true);
            if (path == null || path.trim().isEmpty()) throw new IllegalStateException("Android could not open the selected media URI.");
            registeredSafUrls.add(path);
            return path;
        }
        if (ContentResolver.SCHEME_FILE.equals(uri.getScheme())) return uri.getPath();
        throw new IllegalArgumentException("Unsupported media URI scheme: " + uri.getScheme());
    }

    private boolean isImage(Uri uri) {
        String mime = context.getContentResolver().getType(uri);
        if (mime != null && mime.toLowerCase(Locale.ROOT).startsWith("image/")) return true;
        String value = (uri.getLastPathSegment() == null ? "" : uri.getLastPathSegment()).toLowerCase(Locale.ROOT);
        return value.matches(".*\\.(jpg|jpeg|png|webp|bmp|gif)$");
    }

    private long probeDurationMs(String path) {
        FFprobeSession session = FFprobeKit.execute("-v error -show_entries format=duration -of default=noprint_wrappers=1:nokey=1 " + q(path));
        if (!ReturnCode.isSuccess(session.getReturnCode())) {
            throw new IllegalStateException("FFprobe could not read media duration: " + session.getOutput());
        }
        Matcher matcher = Pattern.compile("(\\d+(?:\\.\\d+)?)").matcher(session.getOutput() == null ? "" : session.getOutput());
        if (!matcher.find()) throw new IllegalStateException("FFprobe returned no media duration.");
        return Math.max(1L, (long) (Double.parseDouble(matcher.group(1)) * 1000.0));
    }

    private boolean hasAudio(String path) {
        FFprobeSession session = FFprobeKit.execute("-v error -select_streams a:0 -show_entries stream=index -of csv=p=0 " + q(path));
        return ReturnCode.isSuccess(session.getReturnCode())
                && session.getOutput() != null && !session.getOutput().trim().isEmpty();
    }

    private static void copyInto(File source, File target) throws Exception {
        java.io.FileInputStream in = new java.io.FileInputStream(source);
        java.io.FileOutputStream out = new java.io.FileOutputStream(target);
        try {
            byte[] buffer = new byte[65536];
            int read;
            while ((read = in.read(buffer)) > 0) out.write(buffer, 0, read);
            out.flush();
        } finally {
            try { in.close(); } catch (Exception ignored) { }
            try { out.close(); } catch (Exception ignored) { }
        }
    }

    private void execute(String command, String stage) {
        checkCancelled();
        FFmpegSession session = FFmpegKit.execute(command);
        checkCancelled();
        if (!ReturnCode.isSuccess(session.getReturnCode())) {
            // Keep the whole log on disk and quote its last lines. Cutting the tail of the combined
            // buffer kept showing ffmpeg's banner, which is not a diagnosis.
            String full = session.getAllLogsAsString();
            if (full == null || full.trim().isEmpty()) full = session.getOutput();
            if (full == null || full.trim().isEmpty()) full = session.getFailStackTrace();
            File log = new File(context.getCacheDir(), "ffmpeg-last-error.txt");
            try (java.io.FileWriter writer = new java.io.FileWriter(log, false)) {
                writer.write("stage: " + stage + "\ncommand: " + command + "\n\n" + (full == null ? "(no output)" : full));
            } catch (Exception ignored) {
                // The message below still carries the last lines.
            }
            throw new IllegalStateException("FFmpeg failed during " + stage + ":\n" + lastLines(full, 25)
                    + "\n(الملف الكامل: " + log.getAbsolutePath() + ")");
        }
    }

    /** Decode a chosen still with Android and write one opaque RGBA frame that ffmpeg can read as rawvideo. */
    private static float clipZoom(VideoExportRequest request, int index) {
        List<VideoExportRequest.ClipSpec> specs = request.getClipSpecs();
        if (index < 0 || index >= specs.size()) return 1f;
        float zoom = specs.get(index).scale;
        if (Float.isNaN(zoom) || zoom <= 0f) return 1f;
        return Math.max(0.25f, Math.min(4f, zoom));
    }

    private File writeRawStill(File work, Uri uri, int index, VideoExportRequest request) throws Exception {
        int width = request.getWidth(), height = request.getHeight();
        Bitmap source;
        try (java.io.InputStream in = context.getContentResolver().openInputStream(uri)) {
            if (in == null) throw new IllegalStateException("Could not open the selected image: " + uri);
            source = BitmapFactory.decodeStream(in);
        }
        if (source == null) throw new IllegalStateException("Could not decode the selected image: " + uri);
        Bitmap frame = Bitmap.createBitmap(width, height, Bitmap.Config.ARGB_8888);
        try {
            Canvas canvas = new Canvas(frame);
            // White, so a rounding seam between the window and the clip stays invisible under the card.
            canvas.drawColor(Color.WHITE);
            CardLayout card = cardFor(request);
            RectF window = new RectF(card.photoLeft, card.photoTop, card.photoRight, card.photoBottom);
            // The clip's own zoom, written by the pinch on the preview. Above 1 it crops closer,
            // below 1 it lays the whole picture on white inside the window, which is what the
            // preview draws from the same number.
            float zoom = clipZoom(request, index);
            float scale = Math.max(window.width() / source.getWidth(), window.height() / source.getHeight()) * zoom;
            float drawWidth = source.getWidth() * scale, drawHeight = source.getHeight() * scale;
            RectF target = new RectF(window.centerX() - drawWidth / 2f, window.centerY() - drawHeight / 2f,
                    window.centerX() + drawWidth / 2f, window.centerY() + drawHeight / 2f);
            canvas.save();
            canvas.clipRect(window);
            canvas.drawBitmap(source, null, target, new Paint(Paint.FILTER_BITMAP_FLAG));
            canvas.restore();
        } finally {
            source.recycle();
        }
        File raw = new File(work, "still-" + index + ".raw");
        byte[] pixels = new byte[width * height * 4];
        try {
            java.nio.ByteBuffer buffer = java.nio.ByteBuffer.wrap(pixels);
            frame.copyPixelsToBuffer(buffer);
        } finally {
            frame.recycle();
        }
        try (java.io.FileOutputStream out = new java.io.FileOutputStream(raw)) {
            out.write(pixels);
            out.flush();
        }
        if (!raw.isFile() || raw.length() < (long) width * height * 4) {
            throw new IllegalStateException("Could not prepare the selected image: " + raw.getAbsolutePath());
        }
        return raw;
    }

    /**
     * One card still per segment, instead of one card looped for the whole video.
     *
     * A card that never changes cannot carry anything that changes over time: captions, per-clip
     * text or motion steps. Each segment gets its own still, drawn once, and the graph shows it only
     * between that segment's own start and end on the output timeline.
     */
    private java.util.List<File> renderSegmentOverlays(File work, VideoExportRequest request,
            List<MediaInput> inputs, long transitionMs) throws Exception {
        int width = request.getWidth(), height = request.getHeight();
        java.util.List<File> files = new java.util.ArrayList<>(inputs.size());
        java.util.List<String> captions = request.getSegmentCaptions();
        java.util.List<String> credits = request.getSegmentCredits();
        Bitmap sticker = loadSticker(request);
        try {
            for (int i = 0; i < inputs.size(); i++) {
                checkCancelled();
                String caption = captions != null && i < captions.size() ? captions.get(i) : null;
                String credit = credits != null && i < credits.size() ? credits.get(i) : null;
                Bitmap bitmap = Bitmap.createBitmap(width, height, Bitmap.Config.ARGB_8888);
                File raw = new File(work, "segment-" + i + ".raw");
                try {
                    java.util.List<String> headlines = request.getSegmentHeadlines();
                    String headline = headlines != null && i < headlines.size() ? headlines.get(i) : null;
                    if (request.isCardVisible()) {
                        drawOverlay(bitmap, request, 0f, caption, headline, credit);
                    }
                    if (sticker != null) drawSticker(new Canvas(bitmap), request, sticker);
                    byte[] pixels = new byte[width * height * 4];
                    bitmap.copyPixelsToBuffer(java.nio.ByteBuffer.wrap(pixels));
                    try (java.io.FileOutputStream out = new java.io.FileOutputStream(raw)) {
                        out.write(pixels, 0, pixels.length);
                    }
                } finally {
                    bitmap.recycle();
                }
                if (!raw.isFile() || raw.length() < (long) width * height * 4) {
                    throw new IllegalStateException("Segment overlay was not written: " + raw.getAbsolutePath());
                }
                files.add(raw);
            }
        } finally {
            if (sticker != null) sticker.recycle();
        }
        return files;
    }

    private Bitmap loadSticker(VideoExportRequest request) {
        if (!request.hasSticker()) return null;
        try (java.io.InputStream in = context.getContentResolver().openInputStream(request.getStickerUri())) {
            Bitmap loaded = in == null ? null : BitmapFactory.decodeStream(in);
            android.util.Log.i("WorldNewsEditor", "export sticker " + request.getStickerUri()
                    + " loaded=" + (loaded != null));
            return loaded;
        } catch (Exception error) {
            android.util.Log.w("WorldNewsEditor", "export sticker failed: " + error);
            return null;
        }
    }

    /**
     * The sticker is drawn on the same canvas as the card, so it travels through the frames the
     * export already renders. Its position and size are fractions of the frame, which is what makes
     * it stay where it looks right when the ratio changes rather than drifting off the edge.
     */
    private static void drawSticker(Canvas canvas, VideoExportRequest request, Bitmap sticker) {
        int width = canvas.getWidth(), height = canvas.getHeight();
        float stickerWidth = request.getStickerScale() * width;
        if (stickerWidth <= 0f || sticker.getWidth() <= 0) return;
        // Held inside a margin of the frame, the same rule the preview uses.
        float stickerHeight = stickerWidth * sticker.getHeight() / (float) sticker.getWidth();
        float margin = 0.03f * width;
        float cx = Math.max(margin + stickerWidth / 2f,
                Math.min(width - margin - stickerWidth / 2f, request.getStickerX() * width));
        float cy = Math.max(margin + stickerHeight / 2f,
                Math.min(height - margin - stickerHeight / 2f, request.getStickerY() * height));
        Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG | Paint.FILTER_BITMAP_FLAG);
        canvas.drawBitmap(sticker, null,
                new RectF(cx - stickerWidth / 2f, cy - stickerHeight / 2f,
                        cx + stickerWidth / 2f, cy + stickerHeight / 2f), paint);
    }

    private static void drawOverlay(Bitmap bitmap, VideoExportRequest request, float timeSeconds,
            String captionOverride, String headlineOverride, String creditLine) throws Exception {
        int width = request.getWidth(), height = request.getHeight();
        float shortSide = Math.min(width, height);
        OverlayPalette palette = OverlayPalette.from(request.getColorPalette());
        Canvas canvas = new Canvas(bitmap);
        // One template, one painter: the card in the file is the card on the phone.
        CardTemplate template = CardCatalog.currentTemplate();
        CardCatalog catalog = CardCatalog.current();
        if (template != null && catalog != null) {
            String head = headlineOverride != null && !headlineOverride.trim().isEmpty()
                    ? headlineOverride.trim() : request.getHeadline();
            String cap = captionOverride != null ? captionOverride.trim() : request.getLowerThird();
            CardTemplates.paint(canvas, width, height, template, catalog, head, cap,
                    request.getTicker(), request.isBreakingNews(),
                    (long) (timeSeconds * 1000000L), true, creditLine);
            return;
        }
            Paint shape = new Paint(Paint.ANTI_ALIAS_FLAG);
            Paint text = new Paint(Paint.ANTI_ALIAS_FLAG);
            canvas.drawColor(palette.background);
            drawPulseCircles(canvas, timeSeconds, width, height, shortSide);

            CardLayout card = cardFor(request);
            RectF cardRect = new RectF(card.cardLeft, card.cardTop, card.cardRight, card.cardBottom);
            shape.setColor(Color.argb(58, 0, 0, 0));
            canvas.drawRoundRect(new RectF(cardRect.left, cardRect.top + shortSide * 0.018f, cardRect.right, cardRect.bottom + shortSide * 0.018f), card.corner, card.corner, shape);
            shape.setColor(palette.card);
            canvas.drawRoundRect(cardRect, card.corner, card.corner, shape);

            RectF brand = new RectF(card.brandLeft, card.brandTop, card.brandRight, card.brandBottom);
            shape.setColor(palette.softPanel);
            canvas.drawRoundRect(brand, shortSide * 0.018f, shortSide * 0.018f, shape);
            drawText(canvas, "عين الخبر  •  AIN AL KHABAR", brand.left, brand.centerY() - card.brandSize * 0.62f,
                    brand.width(), card.brandSize, 1, palette.ink);

            RectF photo = new RectF(card.photoLeft, card.photoTop, card.photoRight, card.photoBottom);
            Paint clear = new Paint(Paint.ANTI_ALIAS_FLAG);
            clear.setXfermode(new PorterDuffXfermode(PorterDuff.Mode.CLEAR));
            canvas.drawRoundRect(photo, shortSide * 0.027f, shortSide * 0.027f, clear);
            shape.setColor(palette.accent);
            canvas.drawRoundRect(new RectF(photo.left, photo.top, photo.right, photo.top + shortSide * 0.010f), shortSide * 0.005f, shortSide * 0.005f, shape);

            RectF badge = new RectF(card.badgeLeft, card.badgeTop, card.badgeRight, card.badgeBottom);
            shape.setColor(Color.argb(38, 0, 0, 0));
            canvas.drawRoundRect(new RectF(badge.left, badge.top + shortSide * 0.006f, badge.right, badge.bottom + shortSide * 0.006f), shortSide * 0.028f, shortSide * 0.028f, shape);
            shape.setColor(palette.card);
            canvas.drawRoundRect(badge, shortSide * 0.028f, shortSide * 0.028f, shape);
            drawText(canvas, request.isBreakingNews() ? "عاجل" : "الآن", badge.left, badge.centerY() - card.badgeSize * 0.62f,
                    badge.width(), card.badgeSize, 1, palette.ink);

            drawCardText(canvas, request, card, palette, captionOverride, headlineOverride);

            Path cardClip = new Path();
            cardClip.addRoundRect(cardRect, card.corner, card.corner, Path.Direction.CW);
            canvas.save();
            canvas.clipPath(cardClip);
            shape.setColor(palette.footer);
            canvas.drawRect(cardRect.left, card.footerTop, cardRect.right, cardRect.bottom, shape);
            shape.setColor(palette.accent);
            canvas.drawRect(cardRect.left, card.footerTop, cardRect.right, card.footerTop + shortSide * 0.007f, shape);

            text.setColor(palette.card);
            text.setTextSize(card.tickerSize);
            text.setTypeface(Typeface.create("sans-serif", Typeface.BOLD));
            text.setTextAlign(Paint.Align.LEFT);
            String ticker = request.getTicker().trim().isEmpty() ? "آخر التطورات" : request.getTicker().trim();
            String moving = ticker + "   •   عين الخبر   •   ";
            float textWidth = text.measureText(moving);
            float period = textWidth + card.tickerGap;
            float offset = VideoTransitionMath.tickerOffset((long) (timeSeconds * 1_000_000L), period, shortSide * 0.09f);
            float baseline = card.footerTop + (cardRect.bottom - card.footerTop) * 0.62f;
            RectF footerRect = new RectF(cardRect.left, card.footerTop, cardRect.right, cardRect.bottom);
            int layer = canvas.saveLayer(footerRect, null);
            for (float x = cardRect.right - offset; x > cardRect.left - period; x -= period) canvas.drawText(moving, x, baseline, text);
            // A word that reaches the edge dissolves instead of being sliced mid-letter.
            Paint fade = new Paint();
            fade.setShader(new LinearGradient(footerRect.left, 0f, footerRect.right, 0f,
                    new int[]{0x00FFFFFF, 0xFFFFFFFF, 0xFFFFFFFF, 0x00FFFFFF},
                    new float[]{0f, card.tickerFade, 1f - card.tickerFade, 1f}, Shader.TileMode.CLAMP));
            fade.setXfermode(new PorterDuffXfermode(PorterDuff.Mode.DST_IN));
            canvas.drawRect(footerRect, fade);
            canvas.restoreToCount(layer);
            // The credit goes in the card body just above the footer, on the text column. It cannot
            // go on the picture - the window is transparent here and the video is composited behind
            // this layer - and it cannot go in the footer, which belongs to the ticker.
            drawCredit(canvas, card, palette.ink, creditLine, shortSide);
            canvas.restore();

    }

    /**
     * The credit line: the picture's source, in the card's ink, on the text column just above the
     * footer. Same rule as CardPainter's, deliberately - the preview and the file must draw the
     * same card, so the two implementations are kept line for line in step.
     *
     * 0.045 of the short side: at the export's 1080-tall frame that is about 48px, which lands at
     * roughly 15px in his 591-wide window - the weight of the ticker, the smallest thing already
     * readable there.
     */
    /**
     * The card this request would draw, as a bitmap - the same code, the same geometry, the same
     * colours that end up in the exported file. The template strip renders its thumbnails through
     * this so a chip cannot disagree with the export: it is not an imitation of the card, it is the
     * card, drawn at export size and then scaled down for the screen.
     */
    public static Bitmap renderCardStill(VideoExportRequest request, String caption, String headline,
            String credit) throws Exception {
        Bitmap bitmap = Bitmap.createBitmap(request.getWidth(), request.getHeight(), Bitmap.Config.ARGB_8888);
        drawOverlay(bitmap, request, 0f, caption, headline, credit);
        return bitmap;
    }

    private static void drawCredit(Canvas canvas, CardLayout card, int ink, String credit, float shortSide) {
        if (credit == null || card == null) return;
        String line = credit.trim();
        if (line.isEmpty() || card.textWidth() <= 0) return;
        float size = shortSide * 0.045f;
        android.text.TextPaint text = new android.text.TextPaint(Paint.ANTI_ALIAS_FLAG);
        text.setColor(ink);
        text.setAlpha(185);
        text.setTextSize(size);
        text.setTypeface(Typeface.create("sans-serif", Typeface.NORMAL));
        CharSequence shown = android.text.TextUtils.ellipsize(line, text, card.textWidth(),
                android.text.TextUtils.TruncateAt.END);
        canvas.drawText(shown.toString(), card.textLeft, card.footerTop - size * 0.55f, text);
    }

    /** Headline and source line: bottom-anchored above the footer in 9:16, centred in 16:9. */
    private static void drawCardText(Canvas canvas, VideoExportRequest request, CardLayout card, OverlayPalette palette,
            String captionOverride, String headlineOverride) {
        String headline = headlineOverride != null && !headlineOverride.trim().isEmpty()
                ? headlineOverride.trim()
                : (request.getHeadline().trim().isEmpty() ? "أخبار العالم" : request.getHeadline());
        StaticLayout head = buildLayout(headline, card.textWidth(), card.headlineSize, card.headlineMaxLines, palette.ink);
        String lower = captionOverride != null ? captionOverride.trim() : request.getLowerThird().trim();
        StaticLayout cap = lower.isEmpty() ? null : buildLayout(lower, card.textWidth(), card.captionSize, card.captionMaxLines, palette.ink);
        float blockHeight = head.getHeight() + (cap == null ? 0f : cap.getHeight() + card.textGap);
        float headTop = card.textAnchoredTop ? card.textTop : card.textBottom - blockHeight;
        canvas.save();
        canvas.translate(card.textLeft, headTop);
        head.draw(canvas);
        canvas.restore();
        if (cap != null) {
            float capTop = headTop + head.getHeight() + card.textGap;
            if (card.textAnchoredTop) {
                capTop = Math.max(capTop, card.captionBottom - cap.getHeight());
            }
            canvas.save();
            canvas.translate(card.textLeft, capTop);
            cap.draw(canvas);
            canvas.restore();
        }
    }

    /**
     * One measured geometry, used by both the overlay hole and the padded clip. The text is
     * measured here so the photo window can grow into the space a short headline leaves.
     */
    private static CardLayout cardFor(VideoExportRequest request) {
        // The chosen template from assets/catalog-style.json decides the geometry, so the window the
        // clip is scaled into and the window the card leaves clear are the same rectangle.
        CardTemplate template = CardCatalog.currentTemplate();
        CardLayout base = template != null
                ? CardLayout.of(request.getWidth(), request.getHeight(), template, 0f, 0f)
                : CardLayout.of(request.getWidth(), request.getHeight());
        String headline = request.getHeadline().trim().isEmpty() ? "أخبار العالم" : request.getHeadline();
        StaticLayout head = buildLayout(headline, base.textWidth(), base.headlineSize, base.headlineMaxLines, 0);
        String lower = request.getLowerThird().trim();
        StaticLayout cap = lower.isEmpty() ? null
                : buildLayout(lower, base.textWidth(), base.captionSize, base.captionMaxLines, 0);
        return template != null
                ? CardLayout.of(request.getWidth(), request.getHeight(), template,
                        head.getHeight(), cap == null ? 0f : cap.getHeight())
                : CardLayout.of(request.getWidth(), request.getHeight(),
                head.getHeight(), cap == null ? 0f : cap.getHeight());
    }

    private static StaticLayout buildLayout(String value, float maxWidth, float textSize, int maxLines, int color) {
        TextPaint textPaint = new TextPaint(Paint.ANTI_ALIAS_FLAG);
        textPaint.setColor(color);
        textPaint.setTextSize(textSize);
        textPaint.setTypeface(Typeface.create("sans-serif", Typeface.BOLD));
        return StaticLayout.Builder.obtain(value, 0, value.length(), textPaint, Math.max(1, (int) maxWidth))
                .setAlignment(Layout.Alignment.ALIGN_CENTER)
                .setTextDirection(TextDirectionHeuristics.RTL)
                .setIncludePad(false)
                .setMaxLines(maxLines)
                .setEllipsize(TextUtils.TruncateAt.END)
                .build();
    }

    private String displayNameOf(Uri uri) {
        String last = uri == null ? null : uri.getLastPathSegment();
        if (last == null || last.trim().isEmpty()) return "التعليق الصوتي";
        int slash = last.lastIndexOf('/');
        return slash >= 0 ? last.substring(slash + 1) : last;
    }

    /**
     * The narration at the speed he approved. Gemini reads at its own pace; atempo changes the
     * speed without changing the pitch, so the voice stays the voice he chose and still keeps up
     * with the cuts. A failure here keeps the original track: a slower read is better than a video
     * with no voice at all.
     */
    public static String speedNarration(String path, double tempo) {
        if (path == null || path.trim().isEmpty()) return path;
        if (Math.abs(tempo - 1.0) < 0.001) return path;
        File input = new File(path);
        if (!input.isFile()) return path;
        File output = new File(input.getParentFile(),
                "narration-" + String.format(Locale.US, "%.2f", tempo) + "-" + input.getName());
        try {
            double before = lastTimeSeconds(FFmpegKit.execute("-hide_banner -nostats -i "
                    + q(input.getAbsolutePath()) + " -f null -").getAllLogsAsString());
            FFmpegSession session = FFmpegKit.execute("-y -hide_banner -nostats -i "
                    + q(input.getAbsolutePath())
                    + " -filter:a " + q(NarrationVoice.filter())
                    + " -ar 24000 " + q(output.getAbsolutePath()));
            double after = lastTimeSeconds(session.getAllLogsAsString());
            if (output.isFile() && output.length() > 1024L) {
                android.util.Log.i("WorldNewsEditor", "narration speed: " + NarrationVoice.filter()
                        + " before=" + String.format(Locale.US, "%.2f", before)
                        + "s after=" + String.format(Locale.US, "%.2f", after)
                        + "s file=" + output.getAbsolutePath());
                return output.getAbsolutePath();
            }
            android.util.Log.i("WorldNewsEditor",
                    "narration speed: ffmpeg wrote nothing, keeping the original track");
        } catch (Throwable error) {
            android.util.Log.i("WorldNewsEditor", "narration speed failed, keeping the original: "
                    + (error.getMessage() == null ? error.getClass().getSimpleName() : error.getMessage()));
        }
        return path;
    }

    /** The last `time=hh:mm:ss.ss` FFmpeg printed, which is the length of what it processed. */
    private static double lastTimeSeconds(String logs) {
        if (logs == null) return 0.0;
        Matcher matcher = Pattern.compile("time=(\\d+):(\\d{2}):(\\d{2}(?:\\.\\d+)?)").matcher(logs);
        double seconds = 0.0;
        while (matcher.find()) {
            seconds = Integer.parseInt(matcher.group(1)) * 3600.0
                    + Integer.parseInt(matcher.group(2)) * 60.0
                    + Double.parseDouble(matcher.group(3));
        }
        return seconds;
    }

    /**
     * The same audibility test the export applies, exposed so a caller can drop a dead track
     * before the export starts instead of losing the whole render to it.
     */
    /** True when the native ffmpeg in this build can start at all on this device. */
    public static boolean available() {
        try {
            FFmpegSession session = FFmpegKit.execute("-hide_banner -version");
            if (session == null) return false;
            if (ReturnCode.isSuccess(session.getReturnCode())) return true;
            android.util.Log.i("WorldNewsEditor", "ffmpeg unavailable: returnCode="
                    + session.getReturnCode() + " output=" + session.getOutput());
            return false;
        } catch (Throwable error) {
            android.util.Log.i("WorldNewsEditor", "ffmpeg unavailable: "
                    + error.getClass().getSimpleName()
                    + (error.getMessage() == null ? "" : " " + error.getMessage()));
            return false;
        }
    }

    public static boolean narrationHasSound(String path) {
        if (path == null || path.trim().isEmpty()) return false;
        // The samples decide first. volumedetect is a filter, and a build without it answers
        // nothing - which read as "silent" and dropped a real voice from the video.
        try {
            java.io.File file = new java.io.File(path);
            if (file.exists() && file.length() > 44L) {
                byte[] all = java.nio.file.Files.readAllBytes(file.toPath());
                if (all.length > 44 && all[0] == 'R' && all[1] == 'I' && all[2] == 'F' && all[3] == 'F') {
                    int peak = 0;
                    long sum = 0L;
                    int count = 0;
                    for (int i = 44; i + 1 < all.length; i += 2) {
                        int sample = (short) ((all[i] & 0xFF) | (all[i + 1] << 8));
                        int abs = Math.abs(sample);
                        if (abs > peak) peak = abs;
                        sum += (long) sample * (long) sample;
                        count++;
                    }
                    if (count > 0) {
                        long rms = (long) Math.sqrt((double) sum / count);
                        android.util.Log.i("WorldNewsEditor",
                                "narration check: samples=" + count + " peak=" + peak + " rms=" + rms);
                        return peak > 300;
                    }
                }
            }
        } catch (Throwable ignored) {
            // Not a readable PCM wav: fall through to ffmpeg.
        }
        try {
            FFmpegSession session = FFmpegKit.execute("-hide_banner -nostats -i " + q(path)
                    + " -map 0:a:0 -af volumedetect -f null -");
            String output = session.getAllLogsAsString();
            if (output == null || output.trim().isEmpty()) output = session.getOutput();
            double mean = parseVolumeDb(output, "mean_volume");
            return !Double.isNaN(mean) && mean > -50.0;
        } catch (Throwable error) {
            return false;
        }
    }

    /** Refuses a narration file with no audible sound, naming the file and the reason. */
    private void assertNarrationAudible(String path, String name) {
        long durationMs = probeDurationMs(path);
        if (durationMs < 1000L) {
            throw new IllegalStateException("ملف التعليق الصوتي «" + name + "» مدته أقل من ثانية واحدة، "
                    + "فمفيش كلام يتسمع. اختَر ملف صوت فيه التعليق كامل.");
        }
        FFmpegSession session = FFmpegKit.execute("-hide_banner -nostats -i " + q(path) + " -map 0:a:0 -af volumedetect -f null -");
        String output = session.getAllLogsAsString();
        if (output == null || output.trim().isEmpty()) output = session.getOutput();
        double mean = parseVolumeDb(output, "mean_volume");
        if (Double.isNaN(mean)) {
            throw new IllegalStateException("ملف التعليق الصوتي «" + name + "» مفيش فيه مسار صوت، "
                    + "فمش ممكن يتحط في الفيديو. اختَر ملف صوت تاني.");
        }
        if (mean <= -50.0) {
            throw new IllegalStateException("ملف التعليق الصوتي «" + name + "» مفيش فيه صوت مسموع: متوسط مستواه "
                    + String.format(Locale.US, "%.1f", mean) + " ديسيبل، يعني الملف صامت أو فاضي. "
                    + "ده مش عطل في التصدير — اختَر ملف فيه كلام، أو سيب خانة التعليق فاضية.");
        }
    }

    private static double parseVolumeDb(String output, String key) {
        if (output == null) return Double.NaN;
        Matcher matcher = Pattern.compile(key + ":\\s*(-?\\d+(?:\\.\\d+)?)\\s*dB").matcher(output);
        return matcher.find() ? Double.parseDouble(matcher.group(1)) : Double.NaN;
    }

    private static void drawPulseCircles(Canvas canvas, float timeSeconds, int width, int height, float shortSide) {
        Paint pulse = new Paint(Paint.ANTI_ALIAS_FLAG);
        pulse.setStyle(Paint.Style.STROKE);
        pulse.setStrokeWidth(Math.max(2f, shortSide * 0.003f));
        float[] centersX = {width * 0.78f, width * 0.20f, width * 0.62f};
        float[] centersY = {height * 0.27f, height * 0.58f, height * 0.53f};
        float[] phases = {0f, 0.8f, 1.5f};
        for (int i = 0; i < centersX.length; i++) {
            float phase = (timeSeconds + phases[i]) % 2.6f;
            float radius = shortSide * (0.035f + 0.28f * phase / 2.6f);
            pulse.setColor(Color.argb((int) (55f * (1f - phase / 2.6f)), 255, 150, 150));
            canvas.drawCircle(centersX[i], centersY[i], radius, pulse);
        }
    }

    private static final class OverlayPalette {
        final int background, card, ink, accent, footer, softPanel;
        private OverlayPalette(int background, int card, int ink, int accent, int footer, int softPanel) {
            this.background = background; this.card = card; this.ink = ink;
            this.accent = accent; this.footer = footer; this.softPanel = softPanel;
        }
        static OverlayPalette from(int index) {
            switch (index) {
                case 1: return new OverlayPalette(Color.rgb(17, 43, 78), Color.WHITE, Color.rgb(16, 37, 67), Color.rgb(220, 28, 40), Color.rgb(16, 37, 67), Color.rgb(239, 243, 248));
                case 2: return new OverlayPalette(Color.rgb(25, 26, 31), Color.rgb(250, 249, 246), Color.rgb(28, 31, 39), Color.rgb(230, 167, 45), Color.rgb(28, 31, 39), Color.rgb(239, 237, 232));
                case 3: return new OverlayPalette(Color.rgb(7, 105, 84), Color.WHITE, Color.rgb(16, 55, 55), Color.rgb(244, 188, 54), Color.rgb(16, 55, 55), Color.rgb(232, 244, 238));
                default: return new OverlayPalette(Color.rgb(220, 16, 27), Color.WHITE, Color.rgb(20, 35, 67), Color.rgb(220, 16, 27), Color.rgb(20, 35, 67), Color.rgb(245, 246, 249));
            }
        }
    }

    private static void drawText(Canvas canvas, String value, float x, float y, float maxWidth,
            float textSize, int maxLines, int color) {
        TextPaint textPaint = new TextPaint(Paint.ANTI_ALIAS_FLAG);
        textPaint.setColor(color);
        textPaint.setTextSize(textSize);
        textPaint.setTypeface(Typeface.create("sans-serif", Typeface.BOLD));
        StaticLayout layout = StaticLayout.Builder.obtain(value, 0, value.length(), textPaint, Math.max(1, (int) maxWidth))
                .setAlignment(Layout.Alignment.ALIGN_CENTER)
                .setTextDirection(TextDirectionHeuristics.RTL)
                .setIncludePad(false)
                .setMaxLines(maxLines)
                .setEllipsize(TextUtils.TruncateAt.END)
                .build();
        canvas.save();
        canvas.translate(x, y);
        layout.draw(canvas);
        canvas.restore();
    }

    private void writeConcatList(File list, List<File> files) throws Exception {
        try (BufferedWriter writer = new BufferedWriter(new OutputStreamWriter(
                new FileOutputStream(list), StandardCharsets.UTF_8))) {
            for (File file : files) {
                String path = file.getAbsolutePath().replace("'", "'\\''");
                writer.write("file '" + path + "'");
                writer.newLine();
            }
        }
    }

    private void progress(Listener callback, int value) {
        main.post(() -> { if (listener == callback && !cancelled.get()) callback.onProgress(Math.max(0, Math.min(99, value))); });
    }

    private void finish(Listener callback, File output, Exception error) {
        synchronized (this) {
            if (listener != callback) return;
            listener = null;
            running = false;
        }
        main.post(() -> {
            if (error == null) callback.onCompleted(output);
            else callback.onError(error);
        });
    }

    @Override public void cancel() {
        cancelled.set(true);
        FFmpegKit.cancel();
    }

    private void checkCancelled() {
        if (cancelled.get()) throw new java.util.concurrent.CancellationException("Video export cancelled.");
    }

    private static String seconds(long millis) {
        return String.format(Locale.US, "%.3f", millis / 1000.0);
    }

    private static String lastLines(String text, int count) {
        if (text == null || text.trim().isEmpty()) return "(no output)";
        String[] lines = text.split("\n");
        StringBuilder tail = new StringBuilder();
        for (int i = Math.max(0, lines.length - count); i < lines.length; i++) {
            tail.append(lines[i]).append('\n');
        }
        return tail.toString().trim();
    }

    private static String q(String value) {
        return "'" + value.replace("'", "'\\''") + "'";
    }

    /**
     * Joins the rendered scene folders into one 1080p file, each scene going into the next through a
     * different move. Every frame already carries its own motion, so this step only has to scale the
     * layers up, cross them, and lay the voice on top.
     */
    public File assembleAnimated(java.util.List<File> frameDirs, java.util.List<Float> seconds,
            int fps, int targetWidth, int targetHeight, String narrationPath, File output,
            Listener callback) throws Exception {
        if (frameDirs == null || frameDirs.isEmpty()) throw new IllegalArgumentException("no frames");
        if (output == null) throw new IllegalArgumentException("no output");
        boolean audio = narrationPath != null && new File(narrationPath).isFile();
        File work = new File(output.getParentFile() == null ? context.getCacheDir()
                : context.getCacheDir(), "assemble-" + System.currentTimeMillis());
        if (!work.isDirectory() && !work.mkdirs()) throw new IllegalStateException("no work dir");
        // One encode per scene, then a stream copy to join them. A chain of xfades over five 1080p
        // inputs ran past ten minutes on the phone and produced nothing; this finishes in one.
        java.util.List<File> segments = new java.util.ArrayList<>();
        for (int i = 0; i < frameDirs.size(); i++) {
            File segment = new File(work, String.format(Locale.US, "seg-%02d.mp4", i));
            String command = "-y -framerate " + fps + " -i "
                    + q(new File(frameDirs.get(i), "frame-%05d.jpg").getAbsolutePath())
                    + " -vf " + q("scale=" + targetWidth + ":" + targetHeight
                    + ":flags=lanczos,setsar=1,format=yuv420p")
                    + " -c:v libx264 -preset veryfast -crf 20 -r " + fps + " -an "
                    + q(segment.getAbsolutePath());
            execute(command, "encode scene " + (i + 1));
            if (!segment.isFile() || segment.length() == 0) {
                throw new IllegalStateException("scene " + (i + 1) + " encoded to nothing");
            }
            segments.add(segment);
            progress(callback, 10 + (int) (80f * (i + 1) / frameDirs.size()));
        }
        File list = new File(work, "concat.txt");
        try (java.io.PrintWriter writer = new java.io.PrintWriter(list, "UTF-8")) {
            for (File segment : segments) writer.println("file '" + segment.getAbsolutePath() + "'");
        }
        StringBuilder join = new StringBuilder("-y -f concat -safe 0 -i ").append(q(list.getAbsolutePath()));
        if (audio) join.append(" -i ").append(q(narrationPath));
        join.append(" -c:v copy");
        if (audio) join.append(" -map 0:v -map 1:a -af apad -c:a aac -b:a 128k -shortest");
        join.append(" -movflags +faststart ").append(q(output.getAbsolutePath()));
        execute(join.toString(), "join scenes");
        progress(callback, 100);
        if (!output.isFile() || output.length() == 0) {
            throw new IllegalStateException("ffmpeg reported success but wrote no file");
        }
        return output;
    }

    private static void delete(File file) {
        if (file != null && file.exists()) file.delete();
    }

    private static void deleteRecursively(File file) {
        if (file == null || !file.exists()) return;
        File[] children = file.listFiles();
        if (children != null) for (File child : children) deleteRecursively(child);
        delete(file);
    }

    /**
     * A slow push on every still, alternating to a slow pull on the next scene.
     *
     * A card drawn as one flat picture gave five identical frames per scene, and a file that never
     * moves is what he called «فيديو فاضي» even after the frame was no longer empty. The move is
     * gentle - eight percent over the whole scene - so the words stay readable while the picture
     * breathes. trim=duration below keeps exactly one pass, so the push never restarts mid-scene.
     */
    private static String stillMotion(MediaInput input, int width, int height) {
        int frames = Math.max(2, Math.round(input.durationMs * FPS / 1000f));
        boolean inward = (input.index % 2) == 0;
        // The comma inside the expression has to be escaped: the graph is handed to ffmpeg as one
        // string, and an unescaped comma ends the filter's options - that failure cost a whole run.
        String expression = inward ? "min(1.0+0.0016*on\\,1.08)" : "max(1.08-0.0016*on\\,1.0)";
        return ",zoompan=z='" + expression + "':d=" + frames + ":s=" + width + "x" + height
                + ":fps=" + FPS;
    }

    /**
     * The geometry for one clip: the shared window crop, with the clip's own zoom and filter folded
     * in. Zoom above 1 crops a smaller region of the source, so it reads as a closer look; zoom
     * below 1 lays the whole picture on white inside the window, which is what the preview draws.
     */
    private static String clipGeometry(String base, VideoExportRequest.ClipSpec spec,
            int windowWidth, int windowHeight) {
        StringBuilder chain = new StringBuilder();
        float zoom = spec.scale;
        if (zoom > 1.001f) {
            int zw = Math.max(2, Math.round(windowWidth * zoom / 2f) * 2);
            int zh = Math.max(2, Math.round(windowHeight * zoom / 2f) * 2);
            chain.append("scale=").append(zw).append(':').append(zh)
                    .append(":force_original_aspect_ratio=increase:flags=lanczos,");
        } else if (zoom < 0.999f) {
            int zw = Math.max(2, Math.round(windowWidth * zoom / 2f) * 2);
            int zh = Math.max(2, Math.round(windowHeight * zoom / 2f) * 2);
            return "scale=" + zw + ':' + zh + ":force_original_aspect_ratio=decrease:flags=lanczos,"
                    + "pad=" + windowWidth + ':' + windowHeight + ":(ow-iw)/2:(oh-ih)/2:color=white,"
                    + "setsar=1,fps=" + FPS
                    + (spec.filter == null ? "" : "," + spec.filter);
        }
        chain.append(base);
        if (spec.filter != null) chain.append(',').append(spec.filter);
        return chain.toString();
    }

    private static final class MediaInput {
        final String path;
        final boolean image;
        final long durationMs;
        final boolean hasAudio;
        final int index;
        final File rawStill;
        /** Where this clip starts inside its file, in milliseconds. 0 is the beginning. */
        final long startMs;
        /** Duration, photo scale and filter for this clip. Never null; defaults reproduce old output. */
        final VideoExportRequest.ClipSpec spec;
        MediaInput(String path, boolean image, long durationMs, boolean hasAudio, int index, File rawStill,
                VideoExportRequest.ClipSpec spec) {
            this.startMs = spec == null ? 0L : spec.startMs;
            this.path = path; this.image = image; this.durationMs = durationMs;
            this.hasAudio = hasAudio; this.index = index; this.rawStill = rawStill;
            this.spec = spec == null ? VideoExportRequest.ClipSpec.defaults() : spec;
        }
    }
                          }

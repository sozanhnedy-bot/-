package com.threadsdocumentarynews.app;

import android.media.MediaCodec;
import android.media.MediaExtractor;
import android.media.MediaFormat;
import android.util.Log;

import java.io.File;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.ShortBuffer;

/**
 * Any audio file the phone can decode, as mono float PCM at 16 kHz: what tinyasr takes.
 *
 * MediaCodec decodes; the channels are averaged and the result is resampled with linear
 * interpolation, which is plenty for speech recognition and needs no native library.
 */
public final class AudioPcm {
    private static final String TAG = "AudioPcm";

    private AudioPcm() {
    }

    public static float[] decode(File file) {
        MediaExtractor extractor = new MediaExtractor();
        MediaCodec codec = null;
        try {
            extractor.setDataSource(file.getAbsolutePath());
            int track = -1;
            MediaFormat format = null;
            for (int i = 0; i < extractor.getTrackCount(); i++) {
                MediaFormat candidate = extractor.getTrackFormat(i);
                String mime = candidate.getString(MediaFormat.KEY_MIME);
                if (mime != null && mime.startsWith("audio/")) {
                    track = i;
                    format = candidate;
                    break;
                }
            }
            if (format == null) {
                Log.e(TAG, "no audio track in " + file.getName());
                return null;
            }
            extractor.selectTrack(track);
            int sampleRate = format.getInteger(MediaFormat.KEY_SAMPLE_RATE);
            int channels = format.containsKey(MediaFormat.KEY_CHANNEL_COUNT)
                    ? format.getInteger(MediaFormat.KEY_CHANNEL_COUNT) : 1;
            String mime = format.getString(MediaFormat.KEY_MIME);
            codec = MediaCodec.createDecoderByType(mime);
            codec.configure(format, null, null, 0);
            codec.start();

            Shorts pcm = new Shorts();
            MediaCodec.BufferInfo info = new MediaCodec.BufferInfo();
            boolean inputDone = false;
            boolean outputDone = false;
            while (!outputDone) {
                if (!inputDone) {
                    int index = codec.dequeueInputBuffer(10000);
                    if (index >= 0) {
                        ByteBuffer input = codec.getInputBuffer(index);
                        int size = input == null ? -1 : extractor.readSampleData(input, 0);
                        if (size < 0) {
                            codec.queueInputBuffer(index, 0, 0, 0, MediaCodec.BUFFER_FLAG_END_OF_STREAM);
                            inputDone = true;
                        } else {
                            codec.queueInputBuffer(index, 0, size, extractor.getSampleTime(), 0);
                            extractor.advance();
                        }
                    }
                }
                int index = codec.dequeueOutputBuffer(info, 10000);
                if (index >= 0) {
                    ByteBuffer output = codec.getOutputBuffer(index);
                    if (output != null && info.size > 0) {
                        output.position(info.offset);
                        output.limit(info.offset + info.size);
                        ShortBuffer shorts = output.order(ByteOrder.nativeOrder()).asShortBuffer();
                        while (shorts.hasRemaining()) pcm.add(shorts.get());
                    }
                    codec.releaseOutputBuffer(index, false);
                    if ((info.flags & MediaCodec.BUFFER_FLAG_END_OF_STREAM) != 0) outputDone = true;
                } else if (index == MediaCodec.INFO_OUTPUT_FORMAT_CHANGED) {
                    MediaFormat changed = codec.getOutputFormat();
                    if (changed.containsKey(MediaFormat.KEY_SAMPLE_RATE)) {
                        sampleRate = changed.getInteger(MediaFormat.KEY_SAMPLE_RATE);
                    }
                    if (changed.containsKey(MediaFormat.KEY_CHANNEL_COUNT)) {
                        channels = changed.getInteger(MediaFormat.KEY_CHANNEL_COUNT);
                    }
                }
            }
            Log.i(TAG, file.getName() + ": " + pcm.size() + " samples, " + sampleRate + " Hz, " + channels + " ch");
            return resample(pcm.toArray(), channels, sampleRate);
        } catch (Throwable error) {
            Log.e(TAG, "decode failed for " + file.getName() + ": " + error);
            return null;
        } finally {
            if (codec != null) {
                try {
                    codec.stop();
                } catch (Throwable ignored) {
                }
                try {
                    codec.release();
                } catch (Throwable ignored) {
                }
            }
            extractor.release();
        }
    }

    /** Averages the channels and resamples to 16 kHz mono. */
    static float[] resample(short[] interleaved, int channels, int sampleRate) {
        if (interleaved.length == 0 || channels <= 0 || sampleRate <= 0) return new float[0];
        int frames = interleaved.length / channels;
        double ratio = sampleRate / 16000.0;
        int outLength = (int) Math.floor(frames / ratio);
        float[] out = new float[outLength];
        for (int i = 0; i < outLength; i++) {
            double position = i * ratio;
            int base = (int) Math.floor(position);
            double fraction = position - base;
            int next = Math.min(base + 1, frames - 1);
            float a = frame(interleaved, base, channels);
            float b = frame(interleaved, next, channels);
            out[i] = (float) (a + (b - a) * fraction);
        }
        return out;
    }

    private static float frame(short[] interleaved, int index, int channels) {
        int base = index * channels;
        if (base >= interleaved.length) return 0f;
        float sum = 0f;
        for (int c = 0; c < channels && base + c < interleaved.length; c++) {
            sum += interleaved[base + c] / 32768f;
        }
        return sum / channels;
    }

    /** A growable short array, so a long recording does not box every sample. */
    private static final class Shorts {
        private short[] data = new short[1 << 16];
        private int length;

        void add(short value) {
            if (length == data.length) {
                short[] grown = new short[data.length * 2];
                System.arraycopy(data, 0, grown, 0, length);
                data = grown;
            }
            data[length++] = value;
        }

        int size() {
            return length;
        }

        short[] toArray() {
            short[] out = new short[length];
            System.arraycopy(data, 0, out, 0, length);
            return out;
        }
    }
}

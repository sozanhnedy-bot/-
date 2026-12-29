package com.threadsdocumentarynews.app;

import android.content.Context;
import android.graphics.Color;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.InputStream;
import java.nio.charset.StandardCharsets;

/**
 * The design preset, read from assets/catalog-motion.json.
 *
 * This file is the catalog's own style, not a template written by hand: one accent colour, a dark
 * gradient, film grain and vignette, five type sizes, safe areas, and a motion spec (30 fps, a
 * 34 px slide with a fade over 460 ms, elements entering 90 ms apart, a rule that draws itself, a
 * background that drifts, and a crossfade between scenes). Everything the renderer draws comes from
 * here, so changing the look is editing JSON, not code.
 */
public final class MotionPreset {

    public int backgroundFrom = Color.parseColor("#0B0F13");
    public int backgroundTo = Color.parseColor("#1A2430");
    public int ink = Color.WHITE;
    public int accent = Color.parseColor("#E8C36A");
    public int muted = Color.parseColor("#A9B4BF");
    public float vignette = 0.34f;
    public float grain = 0.03f;
    public float ruleWidth = 84f;

    public float kickerSize = 34f, titleSize = 92f, titleMin = 58f, bodySize = 44f, creditSize = 28f;
    public float titleLineHeight = 1.3f, bodyLineHeight = 1.62f, trackingKicker = 1.5f;

    public float margin = 104f, safeTop = 240f, safeBottom = 300f, blockGap = 30f;
    public float gridWidth = 1080f, gridHeight = 1920f;

    public int fps = 30;
    public int enterMs = 460, exitMs = 280, staggerMs = 90;
    public float slidePx = 34f, backgroundScale = 1.045f, backgroundDriftPx = 10f;
    public int ruleDrawMs = 320, ruleDelayMs = 120;
    public int transitionMs = 500;

    public String[] axes = new String[0];
    public String[] rules = new String[0];
    public String presetName = "catalog-restrained";

    private static MotionPreset cached;

    public static synchronized MotionPreset get(Context context) {
        if (cached != null) return cached;
        MotionPreset preset = new MotionPreset();
        try (InputStream in = context.getAssets().open("catalog-motion.json")) {
            byte[] bytes = new byte[in.available()];
            int read = in.read(bytes);
            String json = new String(bytes, 0, Math.max(0, read), StandardCharsets.UTF_8);
            preset.read(new JSONObject(json));
        } catch (Throwable error) {
            android.util.Log.i("WorldNewsEditor", "motion preset unavailable, using the built-in numbers: "
                    + (error.getMessage() == null ? error.getClass().getSimpleName() : error.getMessage()));
        }
        cached = preset;
        return preset;
    }

    private void read(JSONObject root) {
        presetName = root.optString("preset", presetName);
        JSONObject palette = root.optJSONObject("palette");
        if (palette != null) {
            backgroundFrom = colour(palette.optString("bg_from", "#0B0F13"), backgroundFrom);
            backgroundTo = colour(palette.optString("bg_to", "#1A2430"), backgroundTo);
            ink = colour(palette.optString("ink", "#FFFFFF"), ink);
            accent = colour(palette.optString("accent", "#E8C36A"), accent);
            muted = colour(palette.optString("muted", "#A9B4BF"), muted);
            vignette = (float) palette.optDouble("vignette", vignette);
            grain = (float) palette.optDouble("grain", grain);
            ruleWidth = (float) palette.optDouble("rule_width", ruleWidth);
        }
        JSONObject type = root.optJSONObject("type");
        if (type != null) {
            JSONObject scale = type.optJSONObject("scale_vertical");
            if (scale != null) {
                kickerSize = (float) scale.optDouble("kicker", kickerSize);
                titleSize = (float) scale.optDouble("title", titleSize);
                titleMin = (float) scale.optDouble("title_min", titleMin);
                bodySize = (float) scale.optDouble("body", bodySize);
                creditSize = (float) scale.optDouble("credit", creditSize);
            }
            JSONObject line = type.optJSONObject("line_height");
            if (line != null) {
                titleLineHeight = (float) line.optDouble("title", titleLineHeight);
                bodyLineHeight = (float) line.optDouble("body", bodyLineHeight);
            }
            trackingKicker = (float) type.optDouble("tracking_kicker", trackingKicker);
        }
        JSONObject grid = root.optJSONObject("grid");
        if (grid != null) {
            margin = (float) grid.optDouble("margin", margin);
            safeTop = (float) grid.optDouble("safe_top", safeTop);
            safeBottom = (float) grid.optDouble("safe_bottom", safeBottom);
            blockGap = (float) grid.optDouble("block_gap", blockGap);
            gridWidth = (float) grid.optDouble("width", gridWidth);
            gridHeight = (float) grid.optDouble("height", gridHeight);
        }
        JSONObject motion = root.optJSONObject("motion");
        if (motion != null) {
            fps = motion.optInt("fps", fps);
            enterMs = motion.optInt("enter_ms", enterMs);
            exitMs = motion.optInt("exit_ms", exitMs);
            staggerMs = motion.optInt("stagger_ms", staggerMs);
            slidePx = (float) motion.optDouble("slide_px", slidePx);
            backgroundScale = (float) motion.optDouble("bg_scale", backgroundScale);
            backgroundDriftPx = (float) motion.optDouble("bg_drift_px", backgroundDriftPx);
            ruleDrawMs = motion.optInt("rule_draw_ms", ruleDrawMs);
            ruleDelayMs = motion.optInt("rule_delay_ms", ruleDelayMs);
        }
        JSONObject transition = root.optJSONObject("transition");
        if (transition != null) transitionMs = transition.optInt("duration_ms", transitionMs);

        JSONObject styleAxes = root.optJSONObject("style_axes");
        if (styleAxes != null) {
            JSONArray names = styleAxes.names();
            axes = new String[names == null ? 0 : names.length()];
            for (int i = 0; i < axes.length; i++) axes[i] = names.optString(i, "");
        }
        JSONArray ruleList = root.optJSONArray("rules");
        rules = new String[ruleList == null ? 0 : ruleList.length()];
        for (int i = 0; i < rules.length; i++) rules[i] = ruleList.optString(i, "");
    }

    private static int colour(String value, int fallback) {
        try {
            return Color.parseColor(value);
        } catch (Throwable ignored) {
            return fallback;
        }
    }

    /** The preset is drawn for a 1080-wide grid; the video is another size, so sizes scale. */
    public float scaleFor(float videoWidth) {
        return videoWidth / Math.max(1f, gridWidth);
    }
}

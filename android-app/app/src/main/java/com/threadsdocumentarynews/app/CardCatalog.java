package com.threadsdocumentarynews.app;

import android.content.Context;
import android.graphics.Color;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;

/**
 * The one place the card style lives: assets/catalog-style.json.
 *
 * Colours, the font, the crossfade and every template's geometry are read from that file at
 * runtime. Nothing here is a value copied into the code, so the file is the truth and a change to
 * it is the whole change.
 */
public final class CardCatalog {

    public static final String ASSET = "catalog-style.json";

    public int paper, ink, text, soft, accent;
    public String font = "sans-serif";
    public int crossfadeMs = 500;
    public final List<CardTemplate> templates = new ArrayList<>();

    private static CardCatalog cached;

    /** The template the next export and preview draw. Chosen from the قوالب sheet. */
    public static String selectedId = "video";

    /** The application context, kept so current() can load the catalog itself when it is asked for
     *  from a path that never called get() - the exporter used to fall back to the old card there. */
    private static android.content.Context appContext;

    /** The loaded catalog, for callers that only have a static context. */
    public static CardCatalog current() {
        if (cached == null && appContext != null) get(appContext);
        return cached;
    }

    /** The catalog's choice, without a Context: the app loads it once at startup. */
    public static CardTemplate currentTemplate() {
        if (cached == null) return null;
        return cached.byId(selectedId);
    }

    public static void select(String id) {
        if (id != null && !id.trim().isEmpty()) selectedId = id.trim();
    }

    public static synchronized CardCatalog get(Context context) {
        if (context != null) appContext = context.getApplicationContext();
        if (cached != null) return cached;
        cached = load(context);
        return cached;
    }

    private static CardCatalog load(Context context) {
        CardCatalog catalog = new CardCatalog();
        String raw = null;
        try (InputStream in = context.getAssets().open(ASSET)) {
            byte[] buffer = new byte[in.available()];
            int read = in.read(buffer);
            raw = new String(buffer, 0, Math.max(0, read), StandardCharsets.UTF_8);
        } catch (Exception error) {
            android.util.Log.i("WorldNewsEditor", "card catalog: " + error);
        }
        if (raw == null) {
            catalog.templates.add(fallback());
            return catalog;
        }
        try {
            JSONObject root = new JSONObject(raw);
            JSONObject style = root.optJSONObject("style");
            if (style != null) {
                catalog.paper = color(style.optString("paper", "#0E1524"), 0xFF0E1524);
                catalog.ink = color(style.optString("ink", "#E8C36A"), 0xFFE8C36A);
                catalog.text = color(style.optString("text", "#FFFFFF"), 0xFFFFFFFF);
                catalog.soft = color(style.optString("soft", "#EFF3F8"), 0xFFEFF3F8);
                catalog.accent = color(style.optString("accent", "#DC1C28"), 0xFFDC1C28);
                catalog.font = style.optString("font", "sans-serif");
                catalog.crossfadeMs = style.optInt("crossfade_ms", 500);
            }
            JSONArray list = root.optJSONArray("templates");
            if (list != null) {
                for (int i = 0; i < list.length(); i++) {
                    JSONObject item = list.optJSONObject(i);
                    if (item != null) catalog.templates.add(CardTemplate.from(item));
                }
            }
        } catch (Exception error) {
            android.util.Log.i("WorldNewsEditor", "card catalog parse: " + error);
        }
        if (catalog.templates.isEmpty()) catalog.templates.add(fallback());
        android.util.Log.i("WorldNewsEditor", "card catalog: templates=" + catalog.templates.size()
                + " font=" + catalog.font + " crossfade=" + catalog.crossfadeMs);
        return catalog;
    }

    /** Never an empty card: if the asset is missing the video still renders with one template. */
    private static CardTemplate fallback() {
        try {
            return CardTemplate.from(new JSONObject("{\"id\":\"video\",\"name\":\"فيديو\","
                    + "\"card\":[0.055,0.055,0.945,0.945],\"corner\":0.045,"
                    + "\"brand\":[0.09,0.085,0.91,0.132],\"photo\":[0.09,0.155,0.91,0.60],"
                    + "\"badge\":[0.33,0.585,0.67,0.638],\"text\":[0.09,0.655,0.91,0.855],"
                    + "\"footer\":0.855,\"ticker\":true,\"headline_size\":0.06,"
                    + "\"caption_size\":0.032,\"ticker_size\":0.028,\"headline_lines\":3,"
                    + "\"caption_lines\":2,\"align\":\"center\",\"photo_clear\":true,\"scrim\":false}"));
        } catch (Exception error) {
            throw new IllegalStateException(error);
        }
    }

    public CardTemplate byId(String id) {
        for (CardTemplate t : templates) if (t.id.equals(id)) return t;
        return templates.get(0);
    }

    public CardTemplate first() {
        return templates.get(0);
    }

    private static int color(String hex, int fallback) {
        try {
            return Color.parseColor(hex);
        } catch (Exception error) {
            return fallback;
        }
    }
}

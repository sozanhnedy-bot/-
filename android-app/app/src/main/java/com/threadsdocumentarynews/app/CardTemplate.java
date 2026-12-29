package com.threadsdocumentarynews.app;

import org.json.JSONArray;
import org.json.JSONObject;

/**
 * One card template, read from assets/catalog-style.json.
 *
 * A template is geometry, not a colour: where the picture sits, where the words sit, whether the
 * card has a brand bar, a badge, a ticker or a strip. Nothing here is written into the code, so a
 * new template is a line in the JSON and not a release.
 *
 * Every number is a fraction: rects are fractions of the canvas (left, top, right, bottom), sizes
 * are fractions of the short side.
 */
public final class CardTemplate {

    public final String id, name, note, align;
    public final float[] card, brand, photo, badge, text;
    public final float corner, footer, headlineSize, captionSize, tickerSize;
    public final int headlineLines, captionLines;
    public final boolean ticker, photoClear, scrim;

    private CardTemplate(JSONObject o) {
        id = o.optString("id", "video");
        name = o.optString("name", id);
        note = o.optString("note", "");
        align = o.optString("align", "center");
        card = rect(o.optJSONArray("card"));
        brand = rect(o.optJSONArray("brand"));
        photo = rect(o.optJSONArray("photo"));
        badge = rect(o.optJSONArray("badge"));
        text = rect(o.optJSONArray("text"));
        corner = (float) o.optDouble("corner", 0.04);
        footer = (float) o.optDouble("footer", 0.0);
        headlineSize = (float) o.optDouble("headline_size", 0.06);
        captionSize = (float) o.optDouble("caption_size", 0.032);
        tickerSize = (float) o.optDouble("ticker_size", 0.0);
        headlineLines = o.optInt("headline_lines", 3);
        captionLines = o.optInt("caption_lines", 2);
        ticker = o.optBoolean("ticker", false);
        photoClear = o.optBoolean("photo_clear", true);
        scrim = o.optBoolean("scrim", false);
    }

    static CardTemplate from(JSONObject o) {
        return new CardTemplate(o);
    }

    private static float[] rect(JSONArray a) {
        float[] out = {0f, 0f, 0f, 0f};
        if (a == null) return out;
        for (int i = 0; i < 4 && i < a.length(); i++) out[i] = (float) a.optDouble(i, 0.0);
        return out;
    }

    /** A rect with no area is a part the template does not have. */
    public boolean has(float[] r) {
        return r != null && (r[2] - r[0]) > 0.001f && (r[3] - r[1]) > 0.001f;
    }
}

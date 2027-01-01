"""A daily ceiling on speech calls, so a key in a shipped app cannot be used as an open tap.

Counting is per install, in the app's own preferences: past the ceiling the call uses the phone's
voice and the log says why. It is a guard against runaway use, not a billing control.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEECH = ROOT / "android-app/app/src/main/java/com/threadsdocumentarynews/app/GeminiSpeech.kt"

OLD = '''            val key = BuildConfig.AI_API_KEY'''
NEW = '''            if (!SpeechBudget.take(context)) {
                throw IllegalStateException("حد الصوت اليومي خلص؛ المكالمة هتتكلم بصوت الجهاز.")
            }
            val key = BuildConfig.AI_API_KEY'''

BUDGET = '''package com.threadsdocumentarynews.app;

import android.content.Context;
import android.content.SharedPreferences;
import android.util.Log;

import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;

/**
 * How many speech calls this install may make in a day.
 *
 * The speech key travels inside the app, so a ceiling is the difference between a feature and an
 * open tap. Past the ceiling the call falls back to the phone's own voice and the log says so.
 */
public final class SpeechBudget {
    private static final String TAG = "WorldNewsSpeech";
    private static final String PREFS = "world_news";
    private static final String KEY_DAY = "speech_day";
    private static final String KEY_COUNT = "speech_count";
    /** A call speaks a sentence per answer; a hundred and fifty a day is far past normal use. */
    public static final int DAILY_LIMIT = 150;

    public static synchronized boolean take(Context context) {
        String today = new SimpleDateFormat("yyyy-MM-dd", Locale.US).format(new Date());
        SharedPreferences prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        String day = prefs.getString(KEY_DAY, "");
        int used = today.equals(day) ? prefs.getInt(KEY_COUNT, 0) : 0;
        if (used >= DAILY_LIMIT) {
            Log.i(TAG, "speech budget: exhausted used=" + used + " limit=" + DAILY_LIMIT);
            return false;
        }
        prefs.edit().putString(KEY_DAY, today).putInt(KEY_COUNT, used + 1).apply();
        Log.i(TAG, "speech budget: used=" + (used + 1) + " of " + DAILY_LIMIT);
        return true;
    }

    private SpeechBudget() {
    }
}
'''


def main() -> None:
    text = SPEECH.read_text(encoding="utf-8")
    if "SpeechBudget.take" in text:
        print("already patched: the daily speech ceiling is in place")
        return
    if text.count(OLD) != 1:
        sys.exit(f"anchor found {text.count(OLD)} times")
    SPEECH.write_text(text.replace(OLD, NEW), encoding="utf-8")
    target = SPEECH.parent / "SpeechBudget.java"
    target.write_text(BUDGET, encoding="utf-8")
    print("patched: the daily speech ceiling")


if __name__ == "__main__":
    main()

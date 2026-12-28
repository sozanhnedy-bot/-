package com.threadsdocumentarynews.app

import android.content.Context
import java.io.BufferedReader
import java.io.InputStreamReader
import java.util.zip.GZIPInputStream

/**
 * The skill index: 391 skills, shipped gzipped in the APK and searched on the phone.
 *
 * The chat cannot carry the whole index in a prompt and it must not ask him which skill he means.
 * So the order's own words are scored against each skill's `when` line, its Arabic name and its
 * category, and only the few closest ones are offered to the desk. Nothing here calls a model: the
 * same order always picks the same candidates, which is what makes a wrong pick debuggable.
 */
object SkillIndex {

    data class Entry(
        val id: String,
        val name: String,
        val cat: String,
        val whenTo: String,
        val steps: List<String>
    )

    private const val ASSET = "skills-manifest.jsonl.gz"
    private var cache: List<Entry>? = null

    @JvmStatic
    fun all(context: Context): List<Entry> {
        cache?.let { return it }
        val loaded = ArrayList<Entry>()
        try {
            context.assets.open(ASSET).use { raw ->
                GZIPInputStream(raw).use { gz ->
                    BufferedReader(InputStreamReader(gz, Charsets.UTF_8)).useLines { lines ->
                        for (line in lines) {
                            val entry = parse(line)
                            if (entry != null) loaded.add(entry)
                        }
                    }
                }
            }
        } catch (error: Throwable) {
            android.util.Log.i("WorldNewsEditor", "skill index unreadable: " + error.message)
        }
        cache = loaded
        return loaded
    }

    @JvmStatic
    fun byId(context: Context, id: String): Entry? {
        val wanted = id.trim().lowercase()
        return all(context).firstOrNull { it.id.lowercase() == wanted }
    }

    /**
     * The closest skills to what he asked, by meaning rather than by a fixed phrase: every word of
     * his order is scored against the skill's `when`, its Arabic name and its category, and long
     * words count for more than short ones. A score of zero means nothing matched, and the desk is
     * told so instead of being handed a random skill.
     */
    @JvmStatic
    fun search(context: Context, order: String, limit: Int): List<Entry> {
        val words = tokens(order)
        if (words.isEmpty()) return emptyList()
        val scored = ArrayList<Pair<Entry, Int>>()
        for (entry in all(context)) {
            val haystack = tokens(entry.whenTo + " " + entry.name + " " + entry.cat)
            var score = 0
            for (word in words) {
                if (haystack.contains(word)) score += word.length
            }
            if (score > 0) scored.add(entry to score)
        }
        scored.sortByDescending { it.second }
        return scored.take(limit.coerceAtLeast(1)).map { it.first }
    }

    /** The entry as the desk reads it when it loads that skill. */
    @JvmStatic
    fun body(entry: Entry): String {
        val text = StringBuilder()
        text.append("المهارة: ").append(entry.name).append(" (").append(entry.cat).append(")\n")
        text.append("امتى: ").append(entry.whenTo).append('\n')
        if (entry.steps.isNotEmpty()) {
            text.append("خطواتها:\n")
            for (i in entry.steps.indices) text.append(i + 1).append(") ").append(entry.steps[i]).append('\n')
        }
        return text.toString().trim()
    }

    private fun parse(line: String): Entry? {
        val raw = line.trim()
        if (raw.isEmpty()) return null
        return try {
            val json = org.json.JSONObject(raw)
            if (json.optInt("ok", 0) != 1) return null
            if (json.optString("mode") != "prompt") return null
            val id = json.optString("id").trim()
            if (id.isEmpty()) return null
            val steps = ArrayList<String>()
            val array = json.optJSONArray("steps")
            if (array != null) {
                for (i in 0 until array.length()) {
                    val step = array.optString(i).trim()
                    if (step.isNotEmpty()) steps.add(step)
                }
            }
            Entry(
                id = id,
                name = json.optString("name_ar").ifBlank { json.optString("name") },
                cat = json.optString("cat"),
                whenTo = json.optString("when"),
                steps = steps
            )
        } catch (error: Throwable) {
            null
        }
    }

    /** Words with the Arabic letters folded together, so «إنشاء» and «انشاء» are the same word. */
    private fun tokens(value: String): List<String> {
        val folded = StringBuilder()
        for (ch in value.lowercase()) {
            val mapped = when (ch) {
                'أ' -> 'ا'
                'إ' -> 'ا'
                'آ' -> 'ا'
                'ٱ' -> 'ا'
                'ى' -> 'ي'
                'ة' -> 'ه'
                'ؤ' -> 'و'
                'ئ' -> 'ي'
                '\u064B' -> ' '
                '\u064C' -> ' '
                '\u064D' -> ' '
                '\u064E' -> ' '
                '\u064F' -> ' '
                '\u0650' -> ' '
                '\u0651' -> ' '
                '\u0652' -> ' '
                '.' -> ' '
                ',' -> ' '
                ';' -> ' '
                ':' -> ' '
                '(' -> ' '
                ')' -> ' '
                '"' -> ' '
                '\'' -> ' '
                else -> ch
            }
            if (mapped == '\u064B' || mapped == '\u064C' || mapped == '\u064D' || mapped == '\u064E'
                || mapped == '\u064F' || mapped == '\u0650' || mapped == '\u0651' || mapped == '\u0652') {
                continue
            }
            if (mapped == '،' || mapped == '·' || mapped == '؛' || mapped == '…' || mapped == '\u060C') {
                folded.append(' ')
                continue
            }
            folded.append(mapped)
        }
        return folded.toString().split(' ').map { it.trim() }.filter { it.length >= 3 }.distinct()
    }
}

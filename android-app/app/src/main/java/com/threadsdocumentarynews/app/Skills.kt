package com.threadsdocumentarynews.app

import android.content.Context
import java.io.File

/**
 * The skills the agents work from: markdown files, one per skill.
 *
 * They ship inside the APK under assets/skills, so a new build always has them, and the same file
 * name in the app's own files directory wins over the asset. That second location is where a
 * downloaded skills.json lands later, so a skill can be fixed without a new APK.
 */
object Skills {

    data class Skill(val name: String, val whenTo: String, val steps: String, val body: String)

    private const val DIR = "skills"

    /** Every skill, overrides first, assets second. Read on a worker thread. */
    @JvmStatic
    fun all(context: Context): List<Skill> {
        val found = LinkedHashMap<String, Skill>()
        val overrides = File(context.filesDir, DIR)
        if (overrides.isDirectory) {
            overrides.listFiles()?.sortedBy { it.name }?.forEach { file ->
                if (file.isFile && file.name.endsWith(".md")) {
                    val skill = parse(file.name.removeSuffix(".md"), file.readText())
                    if (skill != null) found[skill.name] = skill
                }
            }
        }
        try {
            val names = context.assets.list(DIR) ?: emptyArray()
            for (name in names.sorted()) {
                if (!name.endsWith(".md")) continue
                val key = name.removeSuffix(".md")
                if (found.containsKey(key)) continue
                val text = context.assets.open("$DIR/$name").bufferedReader().use { it.readText() }
                val skill = parse(key, text)
                if (skill != null) found[skill.name] = skill
            }
        } catch (error: Throwable) {
            android.util.Log.i("WorldNewsEditor", "skills: assets unreadable: " + error.message)
        }
        return found.values.toList()
    }

    /** The one-line index the orchestrator sees, so it knows which skill exists. */
    @JvmStatic
    fun index(context: Context): String {
        val skills = all(context)
        if (skills.isEmpty()) return ""
        val text = StringBuilder()
        for (skill in skills) {
            text.append("- ").append(skill.name)
            if (skill.whenTo.isNotEmpty()) text.append(" · امتى: ").append(skill.whenTo)
            if (skill.steps.isNotEmpty()) text.append(" · خطواتها: ").append(skill.steps)
            text.append('\n')
        }
        return text.toString()
    }

    /** The full text of one skill, or null when the name is unknown. */
    @JvmStatic
    fun body(context: Context, name: String): String? {
        val wanted = name.trim().lowercase()
        return all(context).firstOrNull { it.name.lowercase() == wanted }?.body
    }

    /**
     * The skill an order points at, so the right one loads without him naming it: the skill whose
     * `when:` words appear in the order, longest match first.
     */
    @JvmStatic
    fun match(context: Context, order: String): Skill? {
        val lower = order.lowercase()
        var best: Skill? = null
        var bestHits = 0
        for (skill in all(context)) {
            var hits = 0
            for (word in skill.whenTo.split(',', '،')) {
                val w = word.trim().lowercase()
                if (w.isNotEmpty() && lower.contains(w)) hits++
            }
            if (hits > bestHits) {
                best = skill
                bestHits = hits
            }
        }
        return best
    }

    private fun parse(name: String, text: String): Skill? {
        var realName = name
        var whenTo = ""
        var steps = ""
        val body = StringBuilder()
        var inHeader = true
        for (rawLine in text.lines()) {
            val line = rawLine.trimEnd()
            if (inHeader && line.startsWith("name:")) {
                realName = line.substringAfter("name:").trim()
                continue
            }
            if (inHeader && line.startsWith("when:")) {
                whenTo = line.substringAfter("when:").trim()
                continue
            }
            if (inHeader && line.startsWith("steps:")) {
                steps = line.substringAfter("steps:").trim()
                continue
            }
            if (inHeader && line.isBlank()) continue
            inHeader = false
            body.append(line).append('\n')
        }
        val content = body.toString().trim()
        if (content.isEmpty()) return null
        return Skill(realName, whenTo, steps, content)
    }
}

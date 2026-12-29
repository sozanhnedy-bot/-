package com.threadsdocumentarynews.app;

import java.util.ArrayDeque;
import java.util.Locale;

/**
 * What the chat has settled so far, carried into every turn.
 *
 * The desk used to be handed eight raw lines and nothing else, so a follow-up or a correction had
 * no ground to stand on: the app had already forgotten the topic, the kind of work and the template
 * it had just used. This keeps exactly those facts plus the last few turns, and it is capped so a
 * long conversation can never grow the prompt on his phone.
 */
public final class ChatState {

    private static final int MAX_TURNS = 8;
    private static final int MAX_BLOCK_CHARS = 900;

    private final ArrayDeque<String> turns = new ArrayDeque<>();

    /** The subject being worked on, in his own words. */
    public String topic = "";
    /** The kind of work last produced: image, script, post, video. */
    public String kind = "";
    /** The card template in play, by catalog id. */
    public String templateId = "";
    /** The last file the app wrote, so «كمّلها» has something to point at. */
    public String lastFile = "";

    public void addUser(String text) {
        add("هو", text);
    }

    public void addDesk(String text) {
        add("المكتب", text);
    }

    private void add(String who, String text) {
        if (text == null) return;
        String line = text.trim().replace('\n', ' ');
        if (line.isEmpty()) return;
        if (line.length() > 220) line = line.substring(0, 220) + "…";
        turns.addLast(who + ": " + line);
        while (turns.size() > MAX_TURNS) turns.removeFirst();
    }

    /** A tool ran: remember the kind of work and the subject it was given. */
    public void noteTool(String name, String task) {
        String tool = name == null ? "" : name.trim().toLowerCase(Locale.ROOT);
        if ("writer".equals(tool)) kind = "script";
        else if ("artist".equals(tool)) kind = "image";
        else if ("render".equals(tool)) kind = "video";
        else if ("publisher".equals(tool) || "publish_post".equals(tool)) kind = "post";
        if (task != null && !task.trim().isEmpty()) topic = task.trim();
    }

    /** The artefact landed: keep its path and, for a video or a picture, the kind it belongs to. */
    public void noteFile(String kind, String path) {
        if (kind != null && !kind.trim().isEmpty()) this.kind = kind.trim();
        if (path != null && !path.trim().isEmpty()) this.lastFile = path.trim();
    }

    /** The block the desk reads: what is settled, then the last few turns. */
    public String block() {
        StringBuilder out = new StringBuilder();
        if (!topic.isEmpty() || !kind.isEmpty() || !templateId.isEmpty() || !lastFile.isEmpty()) {
            out.append("اللي اتفقنا عليه:\n");
            if (!topic.isEmpty()) out.append("- الموضوع: ").append(topic).append('\n');
            if (!kind.isEmpty()) out.append("- النوع: ").append(kind).append('\n');
            if (!templateId.isEmpty()) out.append("- القالب: ").append(templateId).append('\n');
            if (!lastFile.isEmpty()) out.append("- آخر ملف: ").append(lastFile).append('\n');
        }
        if (!turns.isEmpty()) {
            out.append("آخر كلام في الشات:\n");
            for (String line : turns) out.append("- ").append(line).append('\n');
        }
        if (out.length() > MAX_BLOCK_CHARS) {
            return out.substring(out.length() - MAX_BLOCK_CHARS);
        }
        return out.toString();
    }
}

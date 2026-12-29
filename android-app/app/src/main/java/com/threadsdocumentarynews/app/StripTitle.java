package com.threadsdocumentarynews.app;

import java.util.List;

/**
 * The strip's title out of the order's subject, and nothing else: no Android in here, so the rule
 * can be checked without an emulator. The free image quota runs out and the picture waits; the
 * title has to be right whether or not a picture can be drawn today.
 *
 * The style phrase comes off the front, and what is left has to be a whole nominal phrase: the
 * title stops before the first verb or preposition, and a leading preposition letter comes off its
 * first word («لرجل» → «رجل»). A cut phrase is worse than none, so anything shorter than two words
 * is no title at all, and the strip is drawn empty.
 */
public final class StripTitle {

    private StripTitle() {
    }

    public static String from(String subject, List<String> mediums) {
        if (subject == null) return "";
        String[] words = subject.trim().split("\\s+");
        StringBuilder cleaned = new StringBuilder();
        // The style phrase sits right after the verb («بأسلوب كولاج ورقي») and is not part of the
        // subject. The connector and the run of medium words that follows it come off.
        int index = 0;
        int dropped = 0;
        while (index < words.length && dropped < 4) {
            String word = words[index].trim();
            if (word.isEmpty()) { index++; continue; }
            if (isConnector(word) || isMedium(word, mediums)) { index++; dropped++; continue; }
            break;
        }
        for (; index < words.length; index++) {
            String word = words[index];
            if (word.isEmpty()) continue;
            if (cleaned.length() > 0) cleaned.append(' ');
            cleaned.append(word);
        }
        String[] kept = cleaned.toString().split("\\s+");
        java.util.List<String> phrase = new java.util.ArrayList<>();
        for (int i = 0; i < kept.length && phrase.size() < 4; i++) {
            String word = kept[i] == null ? "" : kept[i].trim();
            if (word.isEmpty()) continue;
            if (!phrase.isEmpty() && isPhraseBreak(word)) break;
            phrase.add(word);
        }
        if (phrase.isEmpty()) return "";
        String first = phrase.get(0);
        if (first.length() > 3 && "لبكف".indexOf(first.charAt(0)) >= 0) {
            phrase.set(0, first.substring(1));
        }
        if (phrase.size() < 2) return "";
        StringBuilder out = new StringBuilder();
        for (String word : phrase) {
            if (word.isEmpty()) continue;
            if (out.length() > 0) out.append(' ');
            out.append(word);
        }
        return out.toString();
    }

    /** «بأسلوب», «بشكل», «على طريقة»: the words that introduce a medium, never the subject. */
    static boolean isConnector(String word) {
        String bare = word.replaceFirst("^[وف]", "");
        String[] connectors = {"بأسلوب", "أسلوب", "بستايل", "ستايل", "بشكل", "شكل",
                "بطريقة", "طريقة", "زي", "كأنه"};
        for (String connector : connectors) {
            if (bare.equals(connector)) return true;
        }
        return false;
    }

    /** True when the word names a medium, including its derived forms: «ورق» covers «ورقي». */
    static boolean isMedium(String word, List<String> mediums) {
        if (word == null || mediums == null) return false;
        for (String medium : mediums) {
            if (word.equals(medium)) return true;
        }
        String bare = word.replaceFirst("^(بال|كال|فال|ال|ب|ك|ف|ل)", "");
        if (bare.length() < 3) return false;
        for (String medium : mediums) {
            if (medium.length() < 3) continue;
            if (bare.startsWith(medium) || medium.startsWith(bare)) return true;
        }
        return false;
    }

    /**
     * True for the word that ends a nominal phrase: a preposition, a particle, or a present-tense
     * verb. «لرجل عجوز بيقرأ كتاب» gives «رجل عجوز», which is a phrase; «رجل عجوز بيقرأ» is not.
     */
    static boolean isPhraseBreak(String word) {
        String bare = word.replaceFirst("^(و|ف)", "");
        String[] particles = {"في", "من", "على", "عن", "إلى", "الى", "مع", "أن", "إن", "اللي",
                "التي", "الذي", "ده", "دي", "كل", "بين", "حتى", "عشان", "لأن", "لكن"};
        for (String particle : particles) {
            if (bare.equals(particle)) return true;
        }
        String[] verbStarts = {"بي", "يت", "بت", "هيب", "راح"};
        for (String start : verbStarts) {
            if (bare.length() >= 4 && bare.startsWith(start)) return true;
        }
        return false;
    }
}

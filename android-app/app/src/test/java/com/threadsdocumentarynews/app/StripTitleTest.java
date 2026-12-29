package com.threadsdocumentarynews.app;

import static org.junit.Assert.assertEquals;

import org.junit.Test;

import java.util.Arrays;
import java.util.List;

/**
 * The strip's title rule, checked without an emulator: the free image quota runs out, and the
 * title has to be a whole nominal phrase whether or not a picture can be drawn today.
 */
public class StripTitleTest {

    private static final List<String> MEDIUMS = Arrays.asList(
            "كولاج", "قصاصة", "ورق", "ممزق", "وثائقي", "أرشيف", "تاريخي", "حبر", "مائي",
            "رصاص", "بانك", "بوستر", "بيكسل", "طين", "خطي", "فوتوغرافي", "لوحة");

    @Test public void theOrderBecomesANominalPhrase() {
        assertEquals("رجل عجوز", StripTitle.from(
                "بأسلوب كولاج ورقي لرجل عجوز بيقرأ كتاب في مقهى قديم", MEDIUMS));
    }

    @Test public void aVerbEndsThePhrase() {
        assertEquals("رجل عجوز", StripTitle.from(
                "بأسلوب كولاج لرجل عجوز بيقرأ كتاب", MEDIUMS));
    }

    @Test public void aLoneWordIsNoTitle() {
        assertEquals("", StripTitle.from("بأسلوب كولاج لرجل", MEDIUMS));
    }

    @Test public void nothingButAStyleIsNoTitle() {
        assertEquals("", StripTitle.from("بأسلوب كولاج ورقي", MEDIUMS));
    }

    @Test public void aPlainSubjectKeepsItsWords() {
        assertEquals("ممرضة في مستشفى", StripTitle.from(
                "ممرضة في مستشفى", MEDIUMS));
    }
}

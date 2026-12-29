package com.threadsdocumentarynews.app;

import org.junit.Test;

import static org.junit.Assert.assertEquals;

/**
 * Pins the narration voice to the one Alaa chose. This is a plain JVM test on purpose: the choice
 * is a constant, and a build that quietly changes it should fail here rather than on his phone.
 */
public class NarrationVoiceTest {
    @Test
    public void theNarrationVoiceIsCharon() {
        assertEquals("Charon", NarrationVoice.VOICE);
    }

    @Test
    public void theNarrationSpeedIsTheApprovedOne() {
        assertEquals(1.08, NarrationVoice.TEMPO, 0.0001);
    }

    @Test
    public void theFilterCarriesTheSpeed() {
        assertEquals("atempo=1.08", NarrationVoice.filter());
    }
}

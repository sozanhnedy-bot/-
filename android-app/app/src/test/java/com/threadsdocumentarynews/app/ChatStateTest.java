package com.threadsdocumentarynews.app;

import org.junit.Test;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertTrue;

/** The chat's memory: what it carries into a turn, and the ceiling that keeps it small. */
public class ChatStateTest {

    @Test
    public void carriesTheTopicAndTheKind() {
        ChatState state = new ChatState();
        state.noteTool("writer", "حاجة عن البحر الأحمر");
        state.noteTool("render", "فيديو قصير عن البحر الأحمر");
        String block = state.block();
        assertTrue(block.contains("البحر الأحمر"));
        assertTrue(block.contains("video"));
    }

    @Test
    public void keepsTheTurnsWithWhoSaidThem() {
        ChatState state = new ChatState();
        state.addUser("عايز حاجة عن البحر");
        state.addDesk("تحبها صورة ولا فيديو؟");
        String block = state.block();
        assertTrue(block.contains("هو: عايز حاجة عن البحر"));
        assertTrue(block.contains("المكتب: تحبها صورة ولا فيديو؟"));
    }

    @Test
    public void theBlockNeverGrowsPastItsCeiling() {
        ChatState state = new ChatState();
        for (int i = 0; i < 200; i++) state.addUser("جملة رقم " + i + " عن موضوع طويل شوية عشان نكبر الذاكرة");
        String block = state.block();
        assertTrue("block was " + block.length() + " chars", block.length() <= 900);
    }

    @Test
    public void aCorrectionBecomesTheTopic() {
        ChatState state = new ChatState();
        state.noteTool("artist", "البحر المتوسط");
        state.noteTool("artist", "البحر الأحمر");
        assertTrue(state.block().contains("البحر الأحمر"));
        assertEquals("image", state.kind);
    }
}

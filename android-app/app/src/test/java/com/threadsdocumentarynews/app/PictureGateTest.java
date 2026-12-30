package com.threadsdocumentarynews.app;

import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import org.junit.Test;

/** The corner gate, on pictures made here: a mark is refused, plain texture is not. */
public class PictureGateTest {

    private static int[] picture(int w, int h, int base) {
        int[] px = new int[w * h];
        java.util.Arrays.fill(px, 0xff000000 | (base << 16) | (base << 8) | base);
        return px;
    }

    private static void glyph(int[] px, int w, int x, int y, int gw, int gh, int tone) {
        for (int j = 0; j < gh; j++) {
            for (int i = 0; i < gw; i++) {
                px[(y + j) * w + (x + i)] = 0xff000000 | (tone << 16) | (tone << 8) | tone;
            }
        }
    }

    @Test
    public void aLineOfLettersInTheCornerIsAMark() {
        int w = 800;
        int h = 600;
        int[] px = picture(w, h, 150);
        // Four letters of the same height, on one line, across the top-right corner.
        for (int i = 0; i < 4; i++) glyph(px, w, w - 140 + i * 28, 20, 20, 26, 60);
        assertTrue(PictureGate.marked(px, w, h));
    }

    @Test
    public void plainWaterIsNotAMark() {
        int w = 800;
        int h = 600;
        assertFalse(PictureGate.marked(picture(w, h, 150), w, h));
    }

    @Test
    public void textureEverywhereIsNotAMark() {
        int w = 800;
        int h = 600;
        int[] px = new int[w * h];
        java.util.Random random = new java.util.Random(7);
        for (int i = 0; i < px.length; i++) {
            int v = random.nextInt(256);
            px[i] = 0xff000000 | (v << 16) | (v << 8) | v;
        }
        assertFalse(PictureGate.marked(px, w, h));
    }

    @Test
    public void aBigBrightBlobIsNotALetter() {
        int w = 800;
        int h = 600;
        int[] px = picture(w, h, 120);
        glyph(px, w, w - 170, 20, 150, 150, 240);
        assertFalse(PictureGate.marked(px, w, h));
    }
}

package com.threadsdocumentarynews.app;

/**
 * A picture with a mark on it cannot go in a video.
 *
 * A stock agency's stamp, a logo or a URL burned into a corner is a licensing problem, not a taste
 * problem, and it is worse than a wrong subject: a wrong subject is caught by the scene's words,
 * while a watermark ships silently in a published file. The four corners are checked, because that
 * is where those marks sit, and a picture that looks marked is dropped for a drawn card instead.
 *
 * The test is text-shaped, not colour-shaped: a mark is a run of small strokes of the same height,
 * sitting on one line, spanning a good part of the corner. Coral, water and sand have texture
 * everywhere but rarely produce that.
 */
public final class PictureGate {

    /** A corner is this share of the picture's width. */
    private static final double BOX_W = 0.34;
    /** And this share of its height. */
    private static final double BOX_H = 0.16;

    private PictureGate() {
    }

    /**
     * True when a corner of the picture carries a text-shaped mark.
     *
     * @param argb pixels, one int per pixel, ARGB as Android stores them
     */
    public static boolean marked(int[] argb, int width, int height) {
        if (argb == null || width < 64 || height < 64 || argb.length < width * height) return false;
        int bw = Math.max(24, (int) (width * BOX_W));
        int bh = Math.max(16, (int) (height * BOX_H));
        int[][] corners = {{0, 0}, {width - bw, 0}, {0, height - bh}, {width - bw, height - bh}};
        for (int[] corner : corners) {
            if (cornerMarked(argb, width, corner[0], corner[1], bw, bh)) return true;
        }
        return false;
    }

    /** One corner: is there a line of glyph-sized strokes across it? */
    static boolean cornerMarked(int[] argb, int stride, int x0, int y0, int bw, int bh) {
        int[] lum = new int[bw * bh];
        int[] hist = new int[256];
        for (int y = 0; y < bh; y++) {
            int row = (y0 + y) * stride + x0;
            for (int x = 0; x < bw; x++) {
                int p = argb[row + x];
                int r = (p >> 16) & 0xff;
                int g = (p >> 8) & 0xff;
                int b = p & 0xff;
                int v = (r * 299 + g * 587 + b * 114) / 1000;
                lum[y * bw + x] = v;
                hist[v]++;
            }
        }
        int half = (bw * bh) / 2;
        int acc = 0;
        int median = 0;
        for (int v = 0; v < 256; v++) {
            acc += hist[v];
            if (acc >= half) {
                median = v;
                break;
            }
        }
        for (int sign = -1; sign <= 1; sign += 2) {
            boolean[] mask = new boolean[bw * bh];
            for (int i = 0; i < lum.length; i++) {
                mask[i] = sign < 0 ? median - lum[i] > 40 : lum[i] - median > 40;
            }
            int ink = 0;
            for (boolean m : mask) if (m) ink++;
            double inkFraction = (double) ink / mask.length;
            // A word covers a little of the corner; a picture full of contrast covers a lot.
            if (inkFraction < 0.004 || inkFraction > 0.18) continue;
            if (lineOfGlyphs(mask, bw, bh)) return true;
        }
        return false;
    }

    /** Components that look like letters of one word: same height, one line, wide across. */
    private static boolean lineOfGlyphs(boolean[] mask, int w, int h) {
        boolean[] seen = new boolean[mask.length];
        int[] stack = new int[mask.length];
        java.util.ArrayList<int[]> boxes = new java.util.ArrayList<>();
        for (int start = 0; start < mask.length; start++) {
            if (!mask[start] || seen[start]) continue;
            int top = stack.length;
            stack[--top] = start;
            seen[start] = true;
            int minX = w, maxX = -1, minY = h, maxY = -1, area = 0;
            while (top < stack.length) {
                int p = stack[top++];
                int x = p % w;
                int y = p / w;
                area++;
                if (x < minX) minX = x;
                if (x > maxX) maxX = x;
                if (y < minY) minY = y;
                if (y > maxY) maxY = y;
                for (int dy = -1; dy <= 1; dy++) {
                    for (int dx = -1; dx <= 1; dx++) {
                        int nx = x + dx;
                        int ny = y + dy;
                        if (nx < 0 || ny < 0 || nx >= w || ny >= h) continue;
                        int q = ny * w + nx;
                        if (mask[q] && !seen[q]) {
                            seen[q] = true;
                            stack[--top] = q;
                        }
                    }
                }
            }
            int cw = maxX - minX;
            int ch = maxY - minY;
            int minWidth = Math.max(3, (int) (0.012 * w));
            if (ch >= 6 && ch <= 90 && cw >= minWidth && cw <= 90 && area >= 40 && area <= 4000) {
                boxes.add(new int[]{minX, minY, maxX, maxY, ch});
            }
        }
        if (boxes.size() < 3) return false;
        int[] heights = new int[boxes.size()];
        for (int i = 0; i < boxes.size(); i++) heights[i] = boxes.get(i)[4];
        java.util.Arrays.sort(heights);
        int medH = heights[heights.length / 2];
        if (medH < 0.09 * h || medH > 0.45 * h) return false;
        java.util.ArrayList<int[]> same = new java.util.ArrayList<>();
        for (int[] box : boxes) {
            if (Math.abs(box[4] - medH) <= Math.max(2, (int) (medH * 0.35))) same.add(box);
        }
        if (same.size() < 3) return false;
        int band = Math.max(6, (int) (medH * 0.8));
        int best = 0;
        for (int[] a : same) {
            int count = 0;
            for (int[] b : same) {
                if (Math.abs(a[1] - b[1]) <= band) count++;
            }
            if (count > best) best = count;
        }
        if (best < 3) return false;
        int minX = w;
        int maxX = -1;
        for (int[] box : same) {
            if (box[0] < minX) minX = box[0];
            if (box[2] > maxX) maxX = box[2];
        }
        return (maxX - minX) >= 0.25 * w;
    }
}

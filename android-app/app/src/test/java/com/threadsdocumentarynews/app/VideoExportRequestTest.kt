package com.threadsdocumentarynews.app

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class VideoExportRequestTest {
    @Test
    fun acceptsAllFourWorkspaceColorPalettes() {
        for (palette in 0..3) assertTrue(VideoExportRequest.isValidColorPalette(palette))
    }

    @Test
    fun rejectsPaletteIndexesOutsideWorkspaceOptions() {
        assertFalse(VideoExportRequest.isValidColorPalette(-1))
        assertFalse(VideoExportRequest.isValidColorPalette(4))
    }

    @Test
    fun acceptsOverlayOpacityAtInclusiveBounds() {
        assertTrue(VideoExportRequest.isValidOverlayOpacity(0))
        assertTrue(VideoExportRequest.isValidOverlayOpacity(100))
        assertTrue(VideoExportRequest.isValidOverlayOpacity(47))
    }

    @Test
    fun rejectsOverlayOpacityOutsideInclusiveBounds() {
        assertFalse(VideoExportRequest.isValidOverlayOpacity(-1))
        assertFalse(VideoExportRequest.isValidOverlayOpacity(101))
    }

    @Test
    fun validatesOverlayTargetAgainstMediaList() {
        assertTrue(VideoExportRequest.isValidOverlayTargetIndex(0, 1))
        assertTrue(VideoExportRequest.isValidOverlayTargetIndex(2, 3))
        assertFalse(VideoExportRequest.isValidOverlayTargetIndex(-1, 3))
        assertFalse(VideoExportRequest.isValidOverlayTargetIndex(3, 3))
        assertFalse(VideoExportRequest.isValidOverlayTargetIndex(0, 0))
    }
}

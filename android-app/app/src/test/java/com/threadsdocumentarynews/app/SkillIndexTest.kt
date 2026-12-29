package com.threadsdocumentarynews.app

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class SkillIndexTest {
    private fun entry(
        id: String,
        name: String,
        category: String,
        status: String,
        license: String,
        summary: String = "",
        stars: Int = 0
    ) = SkillIndex.Entry(
        id = id,
        name = name,
        cat = category,
        whenTo = "",
        steps = emptyList(),
        summary = summary,
        status = status,
        license = license,
        licenseVerified = true,
        licenseSource = "Stringers README",
        repositoryUrl = "https://github.com/example/$id",
        previewUrl = "https://stringers.io/en/skills/#compare=$id",
        stars = stars,
        source = "Stringers",
        sourceUrl = "https://github.com/example/$id",
        firstSeen = "2026-12-29",
        exclusionReason = ""
    )

    private val entries = listOf(
        entry("motion-a", "Product Motion", "فيديو وموشن", "worth", "MIT", "Premium product animation", 90),
        entry("ui-a", "Dashboard UI", "واجهات وويب", "usable", "Apache-2.0", "Admin panels and components", 25),
        entry("excluded-a", "Weak motion demo", "موشن", "excluded", "Custom", "No gain in comparison", 8)
    )

    @Test
    fun searchMatchesArabicCategoryAndEnglishDescription() {
        assertEquals("motion-a", SkillIndex.browse(entries, "فيديو", limit = 5).first().id)
        assertEquals("motion-a", SkillIndex.browse(entries, "premium animation", limit = 5).first().id)
    }

    @Test
    fun filtersCombineCategoryStatusAndLicense() {
        val matches = SkillIndex.browse(entries, "", "فيديو وموشن", "worth", "MIT", 10)
        assertEquals(listOf("motion-a"), matches.map { it.id })
        assertTrue(SkillIndex.browse(entries, "", "فيديو وموشن", "worth", "Apache-2.0", 10).isEmpty())
    }

    @Test
    fun excludedItemsRemainVisibleOnlyWhenTheBrowserRequestsTheirStatus() {
        assertEquals(1, SkillIndex.browse(entries, "", category = "موشن").size)
        assertEquals(listOf("excluded-a"), SkillIndex.browse(entries, "", status = "excluded").map { it.id })
    }

    @Test
    fun loadedCardPreservesLicenseAttributionAndSourceCaution() {
        val card = SkillIndex.body(entries.first())
        assertTrue(card.contains("MIT"))
        assertTrue(card.contains("Stringers README"))
        assertTrue(card.contains("https://github.com/example/motion-a"))
        assertTrue(card.contains("https://stringers.io/en/skills/#compare=motion-a"))
        assertTrue(card.contains("ليست محتوى تعليمات Skill"))
    }
}

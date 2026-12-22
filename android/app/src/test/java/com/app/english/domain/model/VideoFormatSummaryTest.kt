package com.app.english.domain.model

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Test

class VideoFormatSummaryTest {

    @Test
    fun maskGeometry_normalizesMask() {
        val standard = VideoMaskGeometry.metrics(VideoMask(top = 0.78, bottom = 1.0))
        assertEquals(0.78f, standard.topFraction, 0.0001f)
        assertEquals(0.22f, standard.heightFraction, 0.0001f)

        val clamped = VideoMaskGeometry.metrics(VideoMask(top = -0.5, bottom = 2.0))
        assertEquals(0f, clamped.topFraction, 0.0001f)
        assertEquals(1f, clamped.heightFraction, 0.0001f)

        val nan = VideoMaskGeometry.metrics(VideoMask(top = Double.NaN, bottom = Double.NaN))
        assertEquals(0.78f, nan.topFraction, 0.0001f)
        assertEquals(1f, nan.bottomFraction, 0.0001f)
        assertEquals(0.22f, nan.heightFraction, 0.0001f)

        val inverted = VideoMaskGeometry.metrics(VideoMask(top = 0.9, bottom = 0.2))
        assertEquals(0f, inverted.heightFraction, 0.0001f)

        val zero = VideoMaskGeometry.metrics(VideoMask(top = 0.5, bottom = 0.5))
        assertEquals(0f, zero.heightFraction, 0.0001f)
    }

    @Test
    fun formatScoreValue_handlesNullAndRounding() {
        assertEquals("—", formatScoreValue(null))
        assertEquals("—", formatScoreValue(Double.NaN))
        assertEquals("82", formatScoreValue(82.0))
        assertEquals("82.5", formatScoreValue(82.5))
        assertEquals("82.3", formatScoreValue(82.25))
        assertEquals("暂无", formatScoreWithUnit(null))
        assertEquals("82.5 分", formatScoreWithUnit(82.5))
    }

    @Test
    fun roleDisplayName_handlesPartialFields() {
        assertEquals("MR / 先生", VideoRole("mr", "MR", "先生").displayName)
        assertEquals("先生", VideoRole("mr", "", "先生").displayName)
        assertEquals("MR", VideoRole("mr", "MR", "").displayName)
        assertEquals("mr", VideoRole("mr", "", "").displayName)
    }

    @Test
    fun practiceMode_parsesWireValues() {
        assertEquals(PracticeMode.FOLLOW, PracticeMode.fromWire("follow"))
        assertEquals(PracticeMode.DIALOGUE, PracticeMode.fromWire("dialogue"))
        assertNull(PracticeMode.fromWire("chat"))
        assertNull(PracticeMode.fromWire(""))
    }

    @Test
    fun lessonProgress_completionFractionClamps() {
        assertEquals(0f, LessonProgress(totalTurns = 0).completionFraction(PracticeMode.FOLLOW), 0f)
        val progress = LessonProgress(
            followCompleted = 3,
            dialogueCompleted = 10,
            totalTurns = 6
        )
        assertEquals(0.5f, progress.completionFraction(PracticeMode.FOLLOW), 0.0001f)
        assertEquals(1f, progress.completionFraction(PracticeMode.DIALOGUE), 0.0001f)
    }

    @Test
    fun buildSummaryStats_usesRecomputedProgressAndTotals() {
        val detail = testLesson(
            listOf(
                testTurn("t1", "mr", follow = ModeProgress(true, 80.0, 1)),
                testTurn(
                    "t2",
                    "lady",
                    follow = ModeProgress(true, 90.0, 1),
                    dialogue = ModeProgress(true, 70.0, 1)
                )
            )
        )
        val stats = buildSummaryStats(detail, VideoTotals(spokenTurns = 5, completedLessons = 1))
        assertEquals(2, stats.totalTurns)
        assertEquals(2, stats.followCompleted)
        assertEquals(1, stats.dialogueCompleted)
        assertEquals(85.0, stats.followAvgBest!!, 0.0)
        assertEquals(70.0, stats.dialogueAvgBest!!, 0.0)
        assertEquals(5, stats.spokenTurns)
        assertEquals(1, stats.completedLessons)
        assertFalse(stats.allModesCompleted)
    }

    @Test
    fun summaryRecommendation_guidesWithoutGates() {
        assertEquals(
            "这节课还没有可练习的轮次",
            summaryRecommendation(VideoSummaryStats(totalTurns = 0))
        )
        assertEquals(
            "从跟读或角色对话任选一种开始，每一轮都可以单独练",
            summaryRecommendation(VideoSummaryStats(totalTurns = 4))
        )
        assertEquals(
            "跟读已完成，可以试试角色对话",
            summaryRecommendation(VideoSummaryStats(totalTurns = 4, followCompleted = 4))
        )
        assertEquals(
            "角色对话已完成，跟读还差 2 轮",
            summaryRecommendation(
                VideoSummaryStats(totalTurns = 4, followCompleted = 2, dialogueCompleted = 4)
            )
        )
        assertEquals(
            "跟读和角色对话都已完成，可以回看任意一轮继续巩固",
            summaryRecommendation(
                VideoSummaryStats(totalTurns = 4, followCompleted = 4, dialogueCompleted = 4)
            )
        )
        assertEquals(
            "已完成 3 / 8 个轮次训练，可以继续任意一轮",
            summaryRecommendation(
                VideoSummaryStats(totalTurns = 4, followCompleted = 2, dialogueCompleted = 1)
            )
        )
    }
}

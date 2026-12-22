package com.app.english.domain.model

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class VideoPracticeLogicTest {

    @Test
    fun hintStateMachine_expandsZhThenEnThenCollapses() {
        val first = HintStateMachine.advance(HintStage.HIDDEN)
        assertEquals(HintStage.ZH, first.next)
        assertTrue(first.recordHint)
        assertTrue(HintStateMachine.showsZh(HintStage.ZH))
        assertFalse(HintStateMachine.showsEn(HintStage.ZH))
        assertEquals("提示", HintStateMachine.buttonLabel(HintStage.HIDDEN))

        val second = HintStateMachine.advance(HintStage.ZH)
        assertEquals(HintStage.EN, second.next)
        assertTrue(second.recordHint)
        assertTrue(HintStateMachine.showsZh(HintStage.EN))
        assertTrue(HintStateMachine.showsEn(HintStage.EN))
        assertEquals("下一级提示", HintStateMachine.buttonLabel(HintStage.ZH))

        val third = HintStateMachine.advance(HintStage.EN)
        assertEquals(HintStage.HIDDEN, third.next)
        assertFalse(third.recordHint)
        assertFalse(HintStateMachine.showsZh(HintStage.HIDDEN))
        assertEquals("收起提示", HintStateMachine.buttonLabel(HintStage.EN))
    }

    @Test
    fun playbackPlan_followAlwaysPlaysOriginalEvenIfRoleMatches() {
        assertEquals(
            PlaybackPlan(muted = false, loop = false),
            entryPlaybackPlan(PracticeMode.FOLLOW, turnRoleKey = "mr", userRoleKey = "mr")
        )
    }

    @Test
    fun playbackPlan_dialogueOtherRolePlaysOriginal() {
        assertEquals(
            PlaybackPlan(muted = false, loop = false),
            entryPlaybackPlan(PracticeMode.DIALOGUE, turnRoleKey = "lady", userRoleKey = "mr")
        )
    }

    @Test
    fun playbackPlan_dialogueUserRoleIsMutedLoop() {
        assertEquals(
            PlaybackPlan(muted = true, loop = true),
            entryPlaybackPlan(PracticeMode.DIALOGUE, turnRoleKey = "mr", userRoleKey = "mr")
        )
    }

    @Test
    fun playbackPlan_dialogueWithoutRolePlaysOriginal() {
        assertEquals(
            PlaybackPlan(muted = false, loop = false),
            entryPlaybackPlan(PracticeMode.DIALOGUE, turnRoleKey = "mr", userRoleKey = null)
        )
    }

    @Test
    fun canHearOriginal_matchesModeRules() {
        // 跟读：原声随时可重听。
        assertTrue(canHearOriginal(PracticeMode.FOLLOW, "mr", "mr", submittedThisTurn = false))
        // 角色对话：别人台词可以听；自己那轮提交前不能听、提交后可以听原句。
        assertTrue(canHearOriginal(PracticeMode.DIALOGUE, "lady", "mr", submittedThisTurn = false))
        assertFalse(canHearOriginal(PracticeMode.DIALOGUE, "mr", "mr", submittedThisTurn = false))
        assertTrue(canHearOriginal(PracticeMode.DIALOGUE, "mr", "mr", submittedThisTurn = true))
        // 还没选角色时按别人台词处理（页面本身停在选角色页）。
        assertTrue(canHearOriginal(PracticeMode.DIALOGUE, "mr", null, submittedThisTurn = false))
    }

    @Test
    fun canRecordTurn_onlyFollowOrUserDialogueTurn() {
        assertTrue(canRecordTurn(PracticeMode.FOLLOW, "mr", null))
        assertTrue(canRecordTurn(PracticeMode.DIALOGUE, "mr", "mr"))
        assertFalse(canRecordTurn(PracticeMode.DIALOGUE, "lady", "mr"))
        assertFalse(canRecordTurn(PracticeMode.DIALOGUE, "mr", null))
    }

    @Test
    fun recomputeLessonProgress_countsScoresAndAveragesBestOnly() {
        val turns = listOf(
            testTurn(
                "t1",
                "mr",
                follow = ModeProgress(true, 80.0, 2),
                dialogue = ModeProgress(true, 70.0, 1)
            ),
            testTurn("t2", "lady", follow = ModeProgress(true, 85.0, 1)),
            testTurn(
                "t3",
                "mr",
                follow = ModeProgress(completed = true, bestScore = null, attempts = 1)
            )
        )
        val progress = recomputeLessonProgress(turns)
        assertEquals(3, progress.totalTurns)
        assertEquals(3, progress.followCompleted)
        // 平均分只统计有 best_score 的轮次。
        assertEquals(82.5, progress.followAvgBest!!, 0.0)
        assertEquals(1, progress.dialogueCompleted)
        assertEquals(70.0, progress.dialogueAvgBest!!, 0.0)
    }

    @Test
    fun recomputeLessonProgress_roundsAverageToOneDecimalAndNullWhenEmpty() {
        val turns = listOf(
            testTurn("t1", "mr", follow = ModeProgress(true, 82.0, 1)),
            testTurn("t2", "mr", follow = ModeProgress(true, 82.5, 1))
        )
        val progress = recomputeLessonProgress(turns)
        assertEquals(82.3, progress.followAvgBest!!, 0.0)
        assertNull(progress.dialogueAvgBest)
        assertEquals(0, progress.dialogueCompleted)
    }

    @Test
    fun applyScoreOutcome_updatesOnlyTargetTurnAndMode() {
        val before = testLesson(
            listOf(
                testTurn("t1", "mr"),
                testTurn("t2", "lady", follow = ModeProgress(true, 90.0, 1))
            )
        )
        val outcome = VideoScoreOutcome(
            score = testScored(82.0),
            progress = ModeProgress(completed = true, bestScore = 82.0, attempts = 1)
        )
        val after = applyScoreOutcome(before, "t1", PracticeMode.FOLLOW, outcome)
        val t1 = after.turns[0]
        assertEquals(82.0, t1.progress.follow.bestScore!!, 0.0)
        assertTrue(t1.progress.follow.completed)
        assertEquals(1, t1.progress.follow.attempts)
        assertFalse(t1.progress.dialogue.completed)
        assertNull(t1.progress.dialogue.bestScore)
        // t2 原样保留。
        assertEquals(90.0, after.turns[1].progress.follow.bestScore!!, 0.0)
        // 课程进度重算：跟读平均 (82+90)/2=86，对话无成绩。
        assertEquals(2, after.progress.followCompleted)
        assertEquals(86.0, after.progress.followAvgBest!!, 0.0)
        assertNull(after.progress.dialogueAvgBest)
    }

    @Test
    fun applyScoreOutcome_lowerScoreKeepsBestButAdvancesAttempts() {
        val before = testLesson(
            listOf(testTurn("t1", "mr", follow = ModeProgress(true, 90.0, 2)))
        )
        val outcome = VideoScoreOutcome(
            score = testScored(75.0),
            progress = ModeProgress(completed = true, bestScore = 75.0, attempts = 3)
        )
        val after = applyScoreOutcome(before, "t1", PracticeMode.FOLLOW, outcome)
        val follow = after.turns[0].progress.follow
        assertEquals(90.0, follow.bestScore!!, 0.0)
        assertEquals(3, follow.attempts)
        assertTrue(follow.completed)
    }

    @Test
    fun mergeModeProgress_survivesMissingServerProgressFields() {
        val existing = ModeProgress(completed = true, bestScore = 90.0, attempts = 2)
        val merged = mergeModeProgress(existing, ModeProgress(), testScored(95.0))
        assertEquals(95.0, merged.bestScore!!, 0.0)
        assertEquals(3, merged.attempts)
        assertTrue(merged.completed)
    }

    @Test
    fun mergeModeProgress_unscoredResultNeverFabricatesScore() {
        val merged = mergeModeProgress(
            existing = ModeProgress(),
            incoming = ModeProgress(),
            score = testScored(99.0, source = "stub")
        )
        assertNull(merged.bestScore)
        assertFalse(merged.completed)
        assertEquals(1, merged.attempts)
    }

    @Test
    fun applyScoreOutcome_unknownTurnKeepsLessonUnchanged() {
        val before = testLesson(listOf(testTurn("t1", "mr")))
        val outcome = VideoScoreOutcome(score = testScored(80.0))
        val after = applyScoreOutcome(before, "missing", PracticeMode.DIALOGUE, outcome)
        assertEquals(before, after)
    }
}

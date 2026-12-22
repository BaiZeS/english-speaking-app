package com.app.english.domain.model

import kotlin.math.roundToInt

/**
 * 提示两级状态机：隐藏 -> 中文意思 -> 中文 + 英文台词 -> 收起。
 * 展开到新的一级时需要调用 /hint 记录；收起不记录。
 */
enum class HintStage { HIDDEN, ZH, EN }

data class HintStep(val next: HintStage, val recordHint: Boolean)

object HintStateMachine {
    fun advance(stage: HintStage): HintStep = when (stage) {
        HintStage.HIDDEN -> HintStep(next = HintStage.ZH, recordHint = true)
        HintStage.ZH -> HintStep(next = HintStage.EN, recordHint = true)
        HintStage.EN -> HintStep(next = HintStage.HIDDEN, recordHint = false)
    }

    fun buttonLabel(stage: HintStage): String = when (stage) {
        HintStage.HIDDEN -> "提示"
        HintStage.ZH -> "下一级提示"
        HintStage.EN -> "收起提示"
    }

    fun showsZh(stage: HintStage): Boolean = stage != HintStage.HIDDEN

    fun showsEn(stage: HintStage): Boolean = stage == HintStage.EN
}

/** 进入一轮时的播放计划：跟读/别人台词播原声；角色对话中用户自己的轮次静音循环等待。 */
data class PlaybackPlan(val muted: Boolean, val loop: Boolean)

fun entryPlaybackPlan(mode: PracticeMode, turnRoleKey: String, userRoleKey: String?): PlaybackPlan =
    when {
        isUserDialogueTurn(mode, turnRoleKey, userRoleKey) ->
            PlaybackPlan(muted = true, loop = true)
        else -> PlaybackPlan(muted = false, loop = false)
    }

fun isUserDialogueTurn(mode: PracticeMode, turnRoleKey: String, userRoleKey: String?): Boolean =
    mode == PracticeMode.DIALOGUE && userRoleKey != null && turnRoleKey == userRoleKey

/**
 * 当前是否允许播放该轮原声：
 * - 跟读：始终可以重听；
 * - 角色对话：别人台词始终可以；用户自己的轮次在本次提交前**不能**听原声，提交后可以"听原句"。
 */
fun canHearOriginal(
    mode: PracticeMode,
    turnRoleKey: String,
    userRoleKey: String?,
    submittedThisTurn: Boolean
): Boolean = !isUserDialogueTurn(mode, turnRoleKey, userRoleKey) || submittedThisTurn

/** 当前轮次是否该显示录音入口：跟读始终可录；角色对话只录用户自己的轮次。 */
fun canRecordTurn(mode: PracticeMode, turnRoleKey: String, userRoleKey: String?): Boolean =
    mode == PracticeMode.FOLLOW || isUserDialogueTurn(mode, turnRoleKey, userRoleKey)

/** 一位小数四舍五入（与后端 follow_avg_best / dialogue_avg_best 口径一致）。 */
fun roundOneDecimal(value: Double): Double =
    (value * ONE_DECIMAL_FACTOR).roundToInt() / ONE_DECIMAL_FACTOR

private const val ONE_DECIMAL_FACTOR = 10.0

private fun isCompleted(progress: ModeProgress): Boolean =
    progress.completed || progress.bestScore != null

private fun completedCount(turns: List<VideoTurn>, mode: PracticeMode): Int =
    turns.count { isCompleted(it.progress.forMode(mode)) }

private fun averageBestScore(turns: List<VideoTurn>, mode: PracticeMode): Double? {
    val scores = turns.mapNotNull { turn -> turn.progress.forMode(mode).bestScore }
    if (scores.isEmpty()) return null
    return roundOneDecimal(scores.average())
}

/** 从逐轮进度重算课程级进度：完成 = 有最好成绩；平均分只统计已评分轮次。 */
fun recomputeLessonProgress(turns: List<VideoTurn>): LessonProgress = LessonProgress(
    followCompleted = completedCount(turns, PracticeMode.FOLLOW),
    dialogueCompleted = completedCount(turns, PracticeMode.DIALOGUE),
    totalTurns = turns.size,
    followAvgBest = averageBestScore(turns, PracticeMode.FOLLOW),
    dialogueAvgBest = averageBestScore(turns, PracticeMode.DIALOGUE)
)

/**
 * 合并评分接口返回的该轮进度：最好成绩只升不降；尝试次数至少 +1（即使后端字段缺失也不回退）；
 * 服务端已评出真实分数（score.isScored）时，即使 progress 里没有 best_score 也按本次分数记。
 */
fun mergeModeProgress(
    existing: ModeProgress,
    incoming: ModeProgress,
    score: VideoScore
): ModeProgress {
    val candidates = listOfNotNull(
        existing.bestScore,
        incoming.bestScore,
        score.total.takeIf { score.isScored }
    )
    val best = candidates.maxOrNull()
    return ModeProgress(
        completed = incoming.completed || existing.completed || best != null,
        bestScore = best,
        attempts = maxOf(incoming.attempts, existing.attempts + 1)
    )
}

/** 评分成功后把结果并入本地课程详情（只影响指定轮次与指定模式，并重算课程进度）。 */
fun applyScoreOutcome(
    lesson: VideoLessonDetail,
    turnKey: String,
    mode: PracticeMode,
    outcome: VideoScoreOutcome
): VideoLessonDetail {
    if (lesson.turns.none { it.key == turnKey }) return lesson
    val updatedTurns = lesson.turns.map { turn ->
        if (turn.key != turnKey) {
            turn
        } else {
            val merged =
                mergeModeProgress(turn.progress.forMode(mode), outcome.progress, outcome.score)
            turn.copy(progress = turn.progress.withMode(mode, merged))
        }
    }
    return lesson.copy(turns = updatedTurns, progress = recomputeLessonProgress(updatedTurns))
}

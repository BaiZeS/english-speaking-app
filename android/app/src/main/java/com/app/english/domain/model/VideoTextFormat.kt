package com.app.english.domain.model

import kotlin.math.abs
import kotlin.math.roundToInt

/** 字幕遮罩在视频容器内的归一化位置。 */
data class MaskMetrics(val topFraction: Float = 0f, val bottomFraction: Float = 0f) {
    val heightFraction: Float get() = (bottomFraction - topFraction).coerceAtLeast(0f)
}

/**
 * 把后端 mask.top/bottom 收拢到合法区间：NaN 回默认值；越界夹紧；bottom < top 时视为 0 高度。
 * 遮罩始终不透明、始终启用，不存在"关闭遮罩"的输入。
 */
object VideoMaskGeometry {
    fun metrics(mask: VideoMask): MaskMetrics {
        val top = normalize(mask.top, VideoMask.DEFAULT_TOP)
        val bottom = normalize(mask.bottom, VideoMask.DEFAULT_BOTTOM)
        val safeBottom = if (bottom < top) top else bottom
        return MaskMetrics(topFraction = top.toFloat(), bottomFraction = safeBottom.toFloat())
    }

    private fun normalize(value: Double, fallback: Double): Double {
        if (value.isNaN()) return fallback
        return value.coerceIn(0.0, 1.0)
    }
}

/** 分数展示：0 位或 1 位小数，null/异常值显示占位符 "—"（绝不显示 0 分假成绩）。 */
fun formatScoreValue(score: Double?): String {
    if (score == null || score.isNaN() || score.isInfinite()) return "—"
    val rounded = (score * ONE_DECIMAL_FACTOR).roundToInt() / ONE_DECIMAL_FACTOR
    return if (abs(rounded - rounded.roundToInt()) < EPSILON) {
        rounded.roundToInt().toString()
    } else {
        rounded.toString()
    }
}

/** 带单位的分数；null 时显示"暂无"。 */
fun formatScoreWithUnit(score: Double?): String =
    if (score == null) "暂无" else "${formatScoreValue(score)} 分"

private const val EPSILON = 0.0001
private const val ONE_DECIMAL_FACTOR = 10.0

/** 本课小结的纯数据视图（由课程详情 + 全 App 累计派生）。 */
data class VideoSummaryStats(
    val totalTurns: Int = 0,
    val followCompleted: Int = 0,
    val dialogueCompleted: Int = 0,
    val followAvgBest: Double? = null,
    val dialogueAvgBest: Double? = null,
    val spokenTurns: Int = 0,
    val completedLessons: Int = 0
) {
    val allModesCompleted: Boolean
        get() = totalTurns > 0 && followCompleted >= totalTurns && dialogueCompleted >= totalTurns
}

fun buildSummaryStats(lesson: VideoLessonDetail, totals: VideoTotals): VideoSummaryStats {
    val progress = recomputeLessonProgress(lesson.turns)
    return VideoSummaryStats(
        totalTurns = lesson.turns.size,
        followCompleted = progress.followCompleted,
        dialogueCompleted = progress.dialogueCompleted,
        followAvgBest = progress.followAvgBest,
        dialogueAvgBest = progress.dialogueAvgBest,
        spokenTurns = totals.spokenTurns,
        completedLessons = totals.completedLessons
    )
}

/** 推荐的下一步：只做引导，不设任何门槛。 */
fun summaryRecommendation(stats: VideoSummaryStats): String {
    val total = stats.totalTurns
    if (total <= 0) return "这节课还没有可练习的轮次"
    val followDone = stats.followCompleted >= total
    val dialogueDone = stats.dialogueCompleted >= total
    return when {
        followDone && dialogueDone -> "跟读和角色对话都已完成，可以回看任意一轮继续巩固"
        followDone && stats.dialogueCompleted > 0 ->
            "跟读已完成，角色对话还差 ${total - stats.dialogueCompleted} 轮"
        followDone -> "跟读已完成，可以试试角色对话"
        dialogueDone && stats.followCompleted > 0 ->
            "角色对话已完成，跟读还差 ${total - stats.followCompleted} 轮"
        dialogueDone -> "角色对话已完成，可以试试跟读"
        stats.followCompleted == 0 && stats.dialogueCompleted == 0 ->
            "从跟读或角色对话任选一种开始，每一轮都可以单独练"
        else ->
            "已完成 ${stats.followCompleted + stats.dialogueCompleted} / ${total * 2} 个轮次训练，可以继续任意一轮"
    }
}

package com.app.english.domain.model

/** 学习模式：跟读 / 角色对话。wire 值与后端 mode 字段一致。 */
enum class PracticeMode(val wire: String, val label: String) {
    FOLLOW("follow", "跟读"),
    DIALOGUE("dialogue", "角色对话");

    companion object {
        fun fromWire(value: String): PracticeMode? = values().firstOrNull { it.wire == value }
    }
}

/** 课程角色（如 MR / 先生）。 */
data class VideoRole(val key: String = "", val nameEn: String = "", val nameZh: String = "") {
    /** 界面展示名：英文标签在前、中文在后（如 "MR / 先生"）；缺哪一格就用另一格。 */
    val displayName: String
        get() = when {
            nameEn.isNotBlank() && nameZh.isNotBlank() -> "$nameEn / $nameZh"
            nameZh.isNotBlank() -> nameZh
            nameEn.isNotBlank() -> nameEn
            else -> key
        }
}

/** 字幕遮挡区域：相对视频高度的比例，0 <= top < bottom <= 1。App 始终遮挡、不提供开关。 */
data class VideoMask(val top: Double = DEFAULT_TOP, val bottom: Double = DEFAULT_BOTTOM) {
    companion object {
        const val DEFAULT_TOP = 0.78
        const val DEFAULT_BOTTOM = 1.0
    }
}

/** 某轮某模式的进度；completed 等价于 bestScore 非空（后端定义 best_score IS NOT NULL）。 */
data class ModeProgress(
    val completed: Boolean = false,
    val bestScore: Double? = null,
    val attempts: Int = 0
)

data class TurnProgress(
    val follow: ModeProgress = ModeProgress(),
    val dialogue: ModeProgress = ModeProgress()
) {
    fun forMode(mode: PracticeMode): ModeProgress = when (mode) {
        PracticeMode.FOLLOW -> follow
        PracticeMode.DIALOGUE -> dialogue
    }

    fun withMode(mode: PracticeMode, progress: ModeProgress): TurnProgress = when (mode) {
        PracticeMode.FOLLOW -> copy(follow = progress)
        PracticeMode.DIALOGUE -> copy(dialogue = progress)
    }
}

/** 课程级进度：两种模式的完成轮数 / 总轮次 / 平均最好成绩（无已评分轮次时为 null）。 */
data class LessonProgress(
    val followCompleted: Int = 0,
    val dialogueCompleted: Int = 0,
    val totalTurns: Int = 0,
    val followAvgBest: Double? = null,
    val dialogueAvgBest: Double? = null
) {
    fun completedFor(mode: PracticeMode): Int = when (mode) {
        PracticeMode.FOLLOW -> followCompleted
        PracticeMode.DIALOGUE -> dialogueCompleted
    }

    fun avgBestFor(mode: PracticeMode): Double? = when (mode) {
        PracticeMode.FOLLOW -> followAvgBest
        PracticeMode.DIALOGUE -> dialogueAvgBest
    }

    fun completionFraction(mode: PracticeMode): Float {
        if (totalTurns <= 0) return 0f
        return (completedFor(mode).toFloat() / totalTurns).coerceIn(0f, 1f)
    }
}

data class VideoLessonSummary(
    val id: String,
    val book: String = "",
    val lessonNo: Int = 0,
    val titleEn: String = "",
    val titleZh: String = "",
    val turnCount: Int = 0,
    val roles: List<VideoRole> = emptyList(),
    val progress: LessonProgress = LessonProgress()
) {
    val displayTitle: String
        get() = titleZh.ifBlank { titleEn }.ifBlank { "Lesson $lessonNo" }

    val totalTurns: Int get() = if (turnCount > 0) turnCount else progress.totalTurns
}

data class VideoTurn(
    val key: String = "",
    val roleKey: String = "",
    val textEn: String = "",
    val textZh: String = "",
    val startMs: Long = 0L,
    val endMs: Long = 0L,
    val progress: TurnProgress = TurnProgress()
)

data class VideoLessonDetail(
    val id: String,
    val book: String = "",
    val lessonNo: Int = 0,
    val titleEn: String = "",
    val titleZh: String = "",
    val videoUrl: String = "",
    val mask: VideoMask = VideoMask(),
    val roles: List<VideoRole> = emptyList(),
    val turns: List<VideoTurn> = emptyList(),
    val progress: LessonProgress = LessonProgress()
) {
    val displayTitle: String
        get() = titleZh.ifBlank { titleEn }.ifBlank { "Lesson $lessonNo" }

    fun roleOf(key: String?): VideoRole? = roles.firstOrNull { it.key == key }

    fun roleName(key: String?): String = roleOf(key)?.displayName ?: key.orEmpty()
}

data class VideoTotals(val spokenTurns: Int = 0, val completedLessons: Int = 0)

data class VideoCourseCatalog(
    val lessons: List<VideoLessonSummary> = emptyList(),
    val totals: VideoTotals = VideoTotals()
)

data class VideoWordScore(val word: String = "", val score: Double = 0.0, val ipa: String? = null)

/** 真实 ISE 评分；source != "xunfei" 时 [isScored] 为 false，界面必须按"未评出分"处理。 */
data class VideoScore(
    val source: String = "",
    val total: Double = 0.0,
    val pronunciation: Double = 0.0,
    val fluency: Double = 0.0,
    val completeness: Double = 0.0,
    val wordDetails: List<VideoWordScore> = emptyList(),
    val suggestion: String = ""
) {
    val isScored: Boolean get() = source == SOURCE_XUNFEI

    companion object {
        const val SOURCE_XUNFEI = "xunfei"
    }
}

/** 一次评分提交的完整结果：分数 + 该轮进度 + 课程进度。 */
data class VideoScoreOutcome(
    val score: VideoScore,
    val progress: ModeProgress = ModeProgress(),
    val lessonProgress: LessonProgress = LessonProgress()
)

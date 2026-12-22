package com.app.english.data.remote

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

/**
 * v4 视频课接口 DTO（契约见 docs/compose/spec/video-course-v4-implementation.md §3）。
 *
 * 所有字段都给默认值：后端增删可选字段、老版本字段缺失都不能让解析炸掉；
 * 配合 NetworkModule 里 ignoreUnknownKeys + coerceInputValues 的 Json。
 */

@Serializable
data class VideoRoleDto(
    val key: String = "",
    @SerialName("name_en") val nameEn: String = "",
    @SerialName("name_zh") val nameZh: String = ""
)

@Serializable
data class VideoMaskDto(val top: Double = 0.78, val bottom: Double = 1.0)

@Serializable
data class ModeProgressDto(
    val completed: Boolean = false,
    @SerialName("best_score") val bestScore: Double? = null,
    val attempts: Int = 0
)

@Serializable
data class VideoTurnProgressDto(
    @SerialName("follow") val follow: ModeProgressDto = ModeProgressDto(),
    @SerialName("dialogue") val dialogue: ModeProgressDto = ModeProgressDto()
)

@Serializable
data class VideoLessonProgressDto(
    @SerialName("follow_completed") val followCompleted: Int = 0,
    @SerialName("dialogue_completed") val dialogueCompleted: Int = 0,
    @SerialName("total_turns") val totalTurns: Int = 0,
    @SerialName("follow_avg_best") val followAvgBest: Double? = null,
    @SerialName("dialogue_avg_best") val dialogueAvgBest: Double? = null
)

@Serializable
data class VideoLessonSummaryDto(
    val id: String = "",
    val book: String = "",
    @SerialName("lesson_no") val lessonNo: Int = 0,
    @SerialName("title_en") val titleEn: String = "",
    @SerialName("title_zh") val titleZh: String = "",
    @SerialName("turn_count") val turnCount: Int = 0,
    val roles: List<VideoRoleDto> = emptyList(),
    val progress: VideoLessonProgressDto = VideoLessonProgressDto()
)

@Serializable
data class VideoTotalsDto(
    @SerialName("spoken_turns") val spokenTurns: Int = 0,
    @SerialName("completed_lessons") val completedLessons: Int = 0
)

@Serializable
data class VideoLessonsResponseDto(
    val lessons: List<VideoLessonSummaryDto> = emptyList(),
    val totals: VideoTotalsDto = VideoTotalsDto()
)

@Serializable
data class VideoTurnDto(
    val key: String = "",
    @SerialName("role_key") val roleKey: String = "",
    @SerialName("text_en") val textEn: String = "",
    @SerialName("text_zh") val textZh: String = "",
    @SerialName("start_ms") val startMs: Long = 0L,
    @SerialName("end_ms") val endMs: Long = 0L,
    val progress: VideoTurnProgressDto = VideoTurnProgressDto()
)

@Serializable
data class VideoLessonDetailDto(
    val id: String = "",
    val book: String = "",
    @SerialName("lesson_no") val lessonNo: Int = 0,
    @SerialName("title_en") val titleEn: String = "",
    @SerialName("title_zh") val titleZh: String = "",
    @SerialName("video_url") val videoUrl: String = "",
    val mask: VideoMaskDto = VideoMaskDto(),
    val roles: List<VideoRoleDto> = emptyList(),
    val turns: List<VideoTurnDto> = emptyList(),
    val progress: VideoLessonProgressDto = VideoLessonProgressDto()
)

@Serializable
data class VideoHintRequestDto(@SerialName("device_id") val deviceId: String, val mode: String)

@Serializable
data class VideoHintResponseDto(@SerialName("hints_used") val hintsUsed: Int = 0)

@Serializable
data class VideoScoreRequestDto(
    @SerialName("device_id") val deviceId: String,
    val mode: String,
    @SerialName("audio_b64") val audioB64: String = "",
    @SerialName("hint_used") val hintUsed: Boolean = false
)

@Serializable
data class VideoWordScoreDto(
    val word: String = "",
    val score: Double = 0.0,
    val ipa: String? = null
)

@Serializable
data class VideoScoreDto(
    val total: Double = 0.0,
    val pronunciation: Double = 0.0,
    val fluency: Double = 0.0,
    val completeness: Double = 0.0,
    @SerialName("word_details") val wordDetails: List<VideoWordScoreDto> = emptyList(),
    val suggestion: String = ""
)

@Serializable
data class VideoScoreResponseDto(
    val source: String = "",
    val score: VideoScoreDto = VideoScoreDto(),
    val progress: ModeProgressDto = ModeProgressDto(),
    @SerialName("lesson_progress") val lessonProgress: VideoLessonProgressDto =
        VideoLessonProgressDto()
)

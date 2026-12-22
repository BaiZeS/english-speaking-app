package com.app.english.data.repository

import com.app.english.data.local.SettingsStore
import com.app.english.data.remote.VideoApi
import com.app.english.data.remote.VideoHintRequestDto
import com.app.english.data.remote.VideoScoreRequestDto
import com.app.english.data.remote.toDomain
import com.app.english.domain.model.PracticeMode
import com.app.english.domain.model.VideoCourseCatalog
import com.app.english.domain.model.VideoLessonDetail
import com.app.english.domain.model.VideoScoreOutcome
import javax.inject.Inject
import javax.inject.Singleton

/**
 * v4 视频课数据面。device_id 一律取 SettingsStore.deviceId（沿用现有按设备识别用户的方式）。
 *
 * 评分失败（503 SCORING_UNAVAILABLE / BAD_AUDIO / 网络错误）以异常上抛，由 ViewModel 翻成
 * "本次没有评出分…" 的中文提示 —— 这里绝不构造占位分。
 */
interface VideoRepository {
    suspend fun listLessons(): VideoCourseCatalog
    suspend fun getLesson(lessonId: String): VideoLessonDetail

    /**
     * 提交一轮评分。[hintUsed] 默认 false：App 在打开提示时已调用 [recordHint]，后端评分接口
     * 对 hint_used=true 会再累加一次 hints_used（契约 §3.3/§3.4），因此这里不重复上报。
     */
    suspend fun submitScore(
        lessonId: String,
        turnKey: String,
        mode: PracticeMode,
        audioBase64: String,
        hintUsed: Boolean = false
    ): VideoScoreOutcome

    /** 打开提示时记录；返回后端累计的 hints_used。 */
    suspend fun recordHint(lessonId: String, turnKey: String, mode: PracticeMode): Int
}

@Singleton
class VideoRepositoryImpl @Inject constructor(
    private val api: VideoApi,
    private val settingsStore: SettingsStore
) : VideoRepository {

    private val deviceId: String get() = settingsStore.deviceId

    override suspend fun listLessons(): VideoCourseCatalog = api.listLessons(deviceId).toDomain()

    override suspend fun getLesson(lessonId: String): VideoLessonDetail =
        api.getLesson(lessonId, deviceId).toDomain()

    override suspend fun submitScore(
        lessonId: String,
        turnKey: String,
        mode: PracticeMode,
        audioBase64: String,
        hintUsed: Boolean
    ): VideoScoreOutcome = api.submitScore(
        lessonId = lessonId,
        turnKey = turnKey,
        request = VideoScoreRequestDto(
            deviceId = deviceId,
            mode = mode.wire,
            audioB64 = audioBase64,
            hintUsed = hintUsed
        )
    ).toDomain()

    override suspend fun recordHint(lessonId: String, turnKey: String, mode: PracticeMode): Int =
        api.recordHint(
            lessonId = lessonId,
            turnKey = turnKey,
            request = VideoHintRequestDto(deviceId = deviceId, mode = mode.wire)
        ).hintsUsed
}

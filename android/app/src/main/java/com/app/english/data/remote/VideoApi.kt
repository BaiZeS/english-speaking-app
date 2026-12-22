package com.app.english.data.remote

import retrofit2.http.Body
import retrofit2.http.GET
import retrofit2.http.POST
import retrofit2.http.Path
import retrofit2.http.Query

/**
 * v4 视频课学习端接口（§3）。与管理端 admin 接口完全分开；错误统一走
 * {"error":{"code","message"}}，由 VideoErrors 翻成中文。
 */
interface VideoApi {

    /** 所有已发布课程（按 lesson_no 升序）+ 本设备进度 + 全 App 累计。 */
    @GET("video/lessons")
    suspend fun listLessons(@Query("device_id") deviceId: String): VideoLessonsResponseDto

    /** 课程详情 + 每轮进度。不存在/未发布 404 LESSON_NOT_FOUND。 */
    @GET("video/lessons/{lessonId}")
    suspend fun getLesson(
        @Path("lessonId") lessonId: String,
        @Query("device_id") deviceId: String
    ): VideoLessonDetailDto

    /** 提交一轮录音评分；未配置凭据或调用失败时后端 503 SCORING_UNAVAILABLE，绝不返回假分。 */
    @POST("video/lessons/{lessonId}/turns/{turnKey}/score")
    suspend fun submitScore(
        @Path("lessonId") lessonId: String,
        @Path("turnKey") turnKey: String,
        @Body request: VideoScoreRequestDto
    ): VideoScoreResponseDto

    /** 打开提示时记录一次，不改完成状态与分数。 */
    @POST("video/lessons/{lessonId}/turns/{turnKey}/hint")
    suspend fun recordHint(
        @Path("lessonId") lessonId: String,
        @Path("turnKey") turnKey: String,
        @Body request: VideoHintRequestDto
    ): VideoHintResponseDto
}

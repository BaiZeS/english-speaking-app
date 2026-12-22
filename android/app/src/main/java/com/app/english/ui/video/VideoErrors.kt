package com.app.english.ui.video

import androidx.media3.common.PlaybackException
import com.app.english.data.remote.backendErrorCode
import com.app.english.data.remote.backendErrorMessage
import java.io.IOException
import java.io.InterruptedIOException
import java.net.SocketTimeoutException
import retrofit2.HttpException

/**
 * v4 视频课错误的中文文案表。与 BackendErrorText 同一取值顺序：
 * 1) 按 code 命中中文表（稳定契约，永不出英文）；
 * 2) 后端 message 本身含中文时采纳；
 * 3) 中文兜底。
 */
private val VIDEO_ERROR_TEXT: Map<String, String> = mapOf(
    "IDENTITY_REQUIRED" to "设备身份缺失，请退出 App 后重新进入",
    "LESSON_NOT_FOUND" to "这节课找不到了，可能已下架；请返回首页刷新课程列表",
    "TURN_NOT_FOUND" to "这一轮台词找不到了，请返回课程页重新进入",
    "BAD_AUDIO" to "录音太短或没有录到声音，请重新录一次",
    "SCORING_UNAVAILABLE" to "评分服务暂不可用（未配置评测凭据或调用失败），请稍后重试",
    "ADMIN_UNAUTHORIZED" to "管理接口未授权",
    "ADMIN_DISABLED" to "管理功能未启用",
    "LESSON_INVALID" to "课程内容不完整，暂时无法发布"
)

fun videoErrorCodeText(code: String?, backendMessage: String?, fallback: String): String {
    val mapped = code?.let { VIDEO_ERROR_TEXT[it] }
    if (mapped != null) return mapped
    if (backendMessage != null && backendMessage.containsChinese()) return backendMessage
    return fallback
}

/** 任意异常的清晰中文文案；网络/超时类给出可操作的提示。 */
fun Throwable.videoMessage(fallback: String): String = when (this) {
    is HttpException -> videoErrorCodeText(
        code = backendErrorCode(),
        backendMessage = backendErrorMessage(),
        fallback = fallback
    )
    is SocketTimeoutException -> "服务器响应超时，请稍后重试"
    is InterruptedIOException -> "网络等待超时，请检查网络后重试"
    is IOException -> "连不上服务器，请检查网络或「设置」里的服务器地址"
    else -> message?.takeIf { it.containsChinese() } ?: fallback
}

private fun String.containsChinese(): Boolean = any { ch ->
    ch in '\u4E00'..'\u9FFF' ||
        ch in '\u3400'..'\u4DBF' ||
        ch in '\u3040'..'\u30FF'
}

/** ExoPlayer 错误码 -> 中文视频播放提示（与音频错误文案分开：这里说的是"视频"）。 */
fun videoPlaybackErrorMessage(errorCode: Int): String = when (errorCode) {
    PlaybackException.ERROR_CODE_IO_NETWORK_CONNECTION_FAILED,
    PlaybackException.ERROR_CODE_IO_NETWORK_CONNECTION_TIMEOUT ->
        "连不上服务器，视频加载失败；请检查网络或「设置」里的服务器地址"
    PlaybackException.ERROR_CODE_IO_BAD_HTTP_STATUS,
    PlaybackException.ERROR_CODE_IO_FILE_NOT_FOUND ->
        "服务器上找不到这节课的视频，请稍后重试"
    PlaybackException.ERROR_CODE_PARSING_CONTAINER_UNSUPPORTED,
    PlaybackException.ERROR_CODE_PARSING_CONTAINER_MALFORMED,
    PlaybackException.ERROR_CODE_DECODER_INIT_FAILED,
    PlaybackException.ERROR_CODE_DECODING_FORMAT_UNSUPPORTED ->
        "这台设备无法播放本课视频（错误码 $errorCode），请稍后重试"
    else -> "视频播放失败（错误码 $errorCode），请重试"
}

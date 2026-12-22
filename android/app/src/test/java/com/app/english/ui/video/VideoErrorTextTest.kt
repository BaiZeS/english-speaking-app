package com.app.english.ui.video

import androidx.media3.common.PlaybackException
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class VideoErrorTextTest {
    @Test
    fun knownCodeUsesChineseTableBeforeBackendEnglish() {
        val text = videoErrorCodeText("SCORING_UNAVAILABLE", "scoring unavailable", "兜底")
        assertTrue(text.contains("评分服务暂不可用"))
        assertTrue(text.contains("未配置评测凭据"))
        assertEquals(
            "这节课找不到了，可能已下架；请返回首页刷新课程列表",
            videoErrorCodeText("LESSON_NOT_FOUND", null, "兜底")
        )
        assertTrue(videoErrorCodeText("BAD_AUDIO", null, "兜底").contains("录音太短"))
    }

    @Test
    fun chineseBackendMessageWinsForUnknownCode() {
        assertEquals(
            "音频过短，请重录",
            videoErrorCodeText("UNKNOWN_CODE", "音频过短，请重录", "兜底")
        )
    }

    @Test
    fun englishBackendMessageFallsBackToChineseFallback() {
        assertEquals("兜底", videoErrorCodeText("UNKNOWN_CODE", "raw english", "兜底"))
        assertEquals("兜底", videoErrorCodeText(null, null, "兜底"))
        assertEquals("兜底", videoErrorCodeText("", "", "兜底"))
    }

    @Test
    fun playbackErrorsUseVideoWording() {
        assertTrue(
            videoPlaybackErrorMessage(PlaybackException.ERROR_CODE_IO_BAD_HTTP_STATUS)
                .contains("找不到这节课的视频")
        )
        assertTrue(
            videoPlaybackErrorMessage(PlaybackException.ERROR_CODE_IO_NETWORK_CONNECTION_FAILED)
                .contains("连不上服务器")
        )
        assertTrue(videoPlaybackErrorMessage(99999).contains("视频播放失败"))
    }
}

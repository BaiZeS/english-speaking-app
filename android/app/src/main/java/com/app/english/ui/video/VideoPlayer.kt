package com.app.english.ui.video

import android.graphics.Color as AndroidColor
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LifecycleEventEffect
import androidx.media3.common.MediaItem
import androidx.media3.common.PlaybackException
import androidx.media3.common.Player
import androidx.media3.common.VideoSize
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.ui.AspectRatioFrameLayout
import androidx.media3.ui.PlayerView
import com.app.english.domain.model.VideoMask
import com.app.english.domain.model.VideoMaskGeometry
import timber.log.Timber

/** 未知/占位画面宽高比；真实视频尺寸到达后由 ExoPlayer 的 onVideoSizeChanged 更新。 */
internal const val DEFAULT_VIDEO_ASPECT_WIDTH = 16f
internal const val DEFAULT_VIDEO_ASPECT_HEIGHT = 9f

/**
 * 视频播放区：Media3 ExoPlayer + 始终不透明的字幕遮罩。
 *
 * - [playback] 的 nonce 变化就按该轮 [PlaybackRequest.startMs]..[endMs] 装载片段并播放；
 * - muted 时 player.volume=0（角色对话用户轮次只播画面，不出声）；
 * - loop 时在 STATE_ENDED 后从头重新装载（只循环该轮片段）；
 * - 字幕遮罩层永远覆盖在画面之上，没有关闭开关；
 * - 录音开始（isRecording）立即暂停画面，避免扬声器原声被麦克风录进去。
 */
@Composable
fun VideoPlayerPane(
    videoUrl: String,
    mask: VideoMask,
    playback: PlaybackRequest?,
    isRecording: Boolean,
    modifier: Modifier = Modifier
) {
    val context = LocalContext.current
    val exoPlayer = remember {
        ExoPlayer.Builder(context).build().apply {
            repeatMode = Player.REPEAT_MODE_OFF
        }
    }
    val requestState = rememberUpdatedState(playback)
    val aspectState = remember {
        mutableStateOf(DEFAULT_VIDEO_ASPECT_WIDTH / DEFAULT_VIDEO_ASPECT_HEIGHT)
    }
    val errorState = remember { mutableStateOf<String?>(null) }
    val bufferingState = remember { mutableStateOf(false) }

    DisposableEffect(exoPlayer) {
        val listener = createVideoListener(
            exoPlayer = exoPlayer,
            requestState = requestState,
            aspectState = aspectState,
            bufferingState = bufferingState,
            errorState = errorState
        )
        exoPlayer.addListener(listener)
        onDispose {
            exoPlayer.removeListener(listener)
            exoPlayer.release()
        }
    }

    LaunchedEffect(playback?.nonce) {
        val request = playback ?: return@LaunchedEffect
        if (request.videoUrl.isBlank()) return@LaunchedEffect
        errorState.value = null
        playRequest(exoPlayer, request)
    }

    LaunchedEffect(isRecording) {
        if (isRecording) exoPlayer.pause()
    }

    LifecycleEventEffect(Lifecycle.Event.ON_STOP) {
        exoPlayer.pause()
    }

    Box(
        modifier = modifier
            .fillMaxWidth()
            .aspectRatio(aspectState.value)
            .background(Color.Black)
    ) {
        VideoSurface(exoPlayer = exoPlayer, modifier = Modifier.fillMaxSize())
        SubtitleMask(mask = mask, modifier = Modifier.fillMaxSize())
        PlaybackOverlay(
            error = errorState.value,
            buffering = bufferingState.value && playback != null
        )
    }
}

@Composable
private fun VideoSurface(exoPlayer: ExoPlayer, modifier: Modifier = Modifier) {
    AndroidView(
        factory = { ctx ->
            PlayerView(ctx).apply {
                useController = false
                resizeMode = AspectRatioFrameLayout.RESIZE_MODE_FIT
                setShutterBackgroundColor(AndroidColor.BLACK)
                keepScreenOn = true
                player = exoPlayer
            }
        },
        update = { view -> view.player = exoPlayer },
        modifier = modifier
    )
}

@Composable
private fun PlaybackOverlay(error: String?, buffering: Boolean) {
    when {
        error != null -> Box(
            modifier = Modifier.fillMaxSize().padding(16.dp),
            contentAlignment = Alignment.Center
        ) {
            Text(
                text = error,
                color = Color.White,
                style = MaterialTheme.typography.bodyMedium,
                textAlign = TextAlign.Center
            )
        }
        buffering -> Box(
            modifier = Modifier.fillMaxSize(),
            contentAlignment = Alignment.Center
        ) {
            Text(
                text = "视频加载中…",
                color = Color.White,
                style = MaterialTheme.typography.bodyMedium
            )
        }
    }
}

private fun createVideoListener(
    exoPlayer: ExoPlayer,
    requestState: androidx.compose.runtime.State<PlaybackRequest?>,
    aspectState: androidx.compose.runtime.MutableState<Float>,
    bufferingState: androidx.compose.runtime.MutableState<Boolean>,
    errorState: androidx.compose.runtime.MutableState<String?>
): Player.Listener = object : Player.Listener {
    override fun onVideoSizeChanged(videoSize: VideoSize) {
        if (videoSize.width > 0 && videoSize.height > 0) {
            aspectState.value = videoSize.width * videoSize.pixelWidthHeightRatio /
                videoSize.height
        }
    }

    override fun onPlaybackStateChanged(playbackState: Int) {
        bufferingState.value = playbackState == Player.STATE_BUFFERING
        if (playbackState == Player.STATE_ENDED) {
            val request = requestState.value
            if (request != null && request.loop) {
                playRequest(exoPlayer, request)
            }
        }
    }

    override fun onPlayerError(error: PlaybackException) {
        Timber.e(error, "Video playback error")
        bufferingState.value = false
        errorState.value = videoPlaybackErrorMessage(error.errorCode)
    }
}

/** 按 mask.top/bottom 比例在视频容器上覆盖不透明黑层；始终启用，不提供关闭开关。 */
@Composable
fun SubtitleMask(mask: VideoMask, modifier: Modifier = Modifier) {
    val metrics = VideoMaskGeometry.metrics(mask)
    if (metrics.heightFraction <= 0f) return
    BoxWithConstraints(modifier = modifier) {
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .height(maxHeight * metrics.heightFraction)
                .offset(y = maxHeight * metrics.topFraction)
                .background(Color.Black)
        )
    }
}

private fun playRequest(player: ExoPlayer, request: PlaybackRequest) {
    player.volume = if (request.muted) 0f else 1f
    player.setMediaItem(buildTurnMediaItem(request.videoUrl, request.startMs, request.endMs))
    player.prepare()
    player.playWhenReady = true
}

/** 按轮次 start_ms..end_ms 裁剪播放区间；时间非法时退化为整段播放。 */
internal fun buildTurnMediaItem(videoUrl: String, startMs: Long, endMs: Long): MediaItem {
    val builder = MediaItem.Builder().setUri(videoUrl)
    if (startMs >= 0L && endMs > startMs) {
        builder.setClippingConfiguration(
            MediaItem.ClippingConfiguration.Builder()
                .setStartPositionMs(startMs)
                .setEndPositionMs(endMs)
                .build()
        )
    }
    return builder.build()
}

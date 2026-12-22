@file:OptIn(
    androidx.compose.material3.ExperimentalMaterial3Api::class,
    com.google.accompanist.permissions.ExperimentalPermissionsApi::class
)

package com.app.english.ui.video

import android.Manifest
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.Lightbulb
import androidx.compose.material.icons.filled.Replay
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.app.english.domain.model.HintStage
import com.app.english.domain.model.HintStateMachine
import com.app.english.domain.model.PracticeMode
import com.app.english.domain.model.VideoLessonDetail
import com.app.english.domain.model.VideoRole
import com.app.english.domain.model.VideoTurn
import com.app.english.domain.model.formatScoreValue
import com.app.english.ui.components.ErrorState
import com.app.english.ui.components.HoldToTalkCopy
import com.app.english.ui.components.HoldToTalkRow
import com.app.english.ui.components.HoldToTalkRowUi
import com.app.english.ui.components.LoadingState
import com.app.english.ui.components.RecordingGuard
import com.app.english.ui.theme.Spacings
import com.google.accompanist.permissions.isGranted
import com.google.accompanist.permissions.rememberPermissionState

/**
 * 跟读 / 角色对话练习页（同一状态机按 mode 分派行为）。
 *
 * 页面流：加载 -> （角色对话先选角色）-> 视频（字幕遮罩+按轮次起止播放）-> 提示/录音/评分
 * -> 上一轮/下一轮/跳轮/换角色 -> 最后一轮进入本课小结。
 */
@Composable
fun VideoPracticeScreen(
    onBack: () -> Unit,
    onOpenSummary: (String) -> Unit,
    viewModel: VideoPracticeViewModel = hiltViewModel()
) {
    val state by viewModel.state.collectAsStateWithLifecycle()
    val micPermission = rememberPermissionState(Manifest.permission.RECORD_AUDIO)
    BackHandler {
        viewModel.onExit()
        onBack()
    }
    RecordingGuard(onStop = { viewModel.onBackgrounded() })
    DisposableEffect(Unit) {
        onDispose { viewModel.onExit() }
    }
    Scaffold(
        topBar = {
            PracticeTopBar(
                title = practiceTitle(state),
                onBack = {
                    viewModel.onExit()
                    onBack()
                },
                showRoleSwitch = state.mode == PracticeMode.DIALOGUE &&
                    state.selectedRoleKey != null,
                onSwitchRole = viewModel::openRolePicker
            )
        }
    ) { padding ->
        val modifier = Modifier.fillMaxSize().padding(padding)
        val lesson = state.lesson
        when {
            state.loading && lesson == null -> LoadingState(modifier)
            lesson == null -> ErrorState(
                message = state.loadError ?: "加载课程失败，请稍后重试",
                modifier = modifier,
                onRetry = viewModel::load
            )
            state.needsRoleSelection -> RolePickerContent(
                lesson = lesson,
                onSelect = viewModel::chooseRole,
                modifier = modifier
            )
            else -> PracticeContent(
                state = state,
                viewModel = viewModel,
                micGranted = micPermission.status.isGranted,
                onRequestMic = { micPermission.launchPermissionRequest() },
                onOpenSummary = onOpenSummary,
                onBack = onBack,
                modifier = modifier
            )
        }
    }
    val lessonForDialog = state.lesson
    if (state.rolePickerVisible && lessonForDialog != null) {
        RoleSwitchDialog(
            roles = lessonForDialog.roles,
            selectedKey = state.selectedRoleKey,
            onSelect = viewModel::chooseRole,
            onDismiss = viewModel::dismissRolePicker
        )
    }
}

private fun practiceTitle(state: VideoPracticeUiState): String {
    val lessonTitle = state.lesson?.displayTitle.orEmpty()
    return if (lessonTitle.isBlank()) state.mode.label else "${state.mode.label} · $lessonTitle"
}

@Composable
private fun PracticeTopBar(
    title: String,
    onBack: () -> Unit,
    showRoleSwitch: Boolean,
    onSwitchRole: () -> Unit
) {
    TopAppBar(
        title = {
            Text(text = title, maxLines = 1, overflow = TextOverflow.Ellipsis)
        },
        navigationIcon = {
            IconButton(onClick = onBack) {
                Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "返回")
            }
        },
        actions = {
            if (showRoleSwitch) {
                TextButton(onClick = onSwitchRole) {
                    Text("换角色")
                }
            }
        }
    )
}

@Composable
private fun RolePickerContent(
    lesson: VideoLessonDetail,
    onSelect: (String) -> Unit,
    modifier: Modifier = Modifier
) {
    Column(
        modifier = modifier
            .verticalScroll(rememberScrollState())
            .padding(Spacings.s3),
        verticalArrangement = Arrangement.spacedBy(Spacings.s2)
    ) {
        Text(
            text = "选择你要演的角色",
            style = MaterialTheme.typography.headlineSmall,
            fontWeight = FontWeight.SemiBold
        )
        Text(
            text = "其他角色的台词会播放原声；轮到你时画面静音，等你开口。练习过程中随时可以换角色。",
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant
        )
        if (lesson.roles.isEmpty()) {
            Text(
                text = "这节课还没有配置角色，请返回课程页",
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.error
            )
        }
        lesson.roles.forEach { role ->
            Card(modifier = Modifier.fillMaxWidth().clickable { onSelect(role.key) }) {
                Row(
                    modifier = Modifier.fillMaxWidth().padding(Spacings.s3),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(Spacings.s2)
                ) {
                    Text(
                        text = role.displayName,
                        style = MaterialTheme.typography.titleMedium,
                        fontWeight = FontWeight.SemiBold,
                        modifier = Modifier.weight(1f)
                    )
                    Text(
                        text = "演这个角色",
                        style = MaterialTheme.typography.labelMedium,
                        color = MaterialTheme.colorScheme.primary
                    )
                }
            }
        }
    }
}

@Composable
private fun RoleSwitchDialog(
    roles: List<VideoRole>,
    selectedKey: String?,
    onSelect: (String) -> Unit,
    onDismiss: () -> Unit
) {
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("切换角色") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(Spacings.s1)) {
                Text(
                    text = "切换后当前轮次会按新角色重新开始，已完成的进度不受影响。",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
                roles.forEach { role ->
                    val selected = role.key == selectedKey
                    Surface(
                        modifier = Modifier.fillMaxWidth().clickable { onSelect(role.key) },
                        shape = RoundedCornerShape(Spacings.s1),
                        color = if (selected) {
                            MaterialTheme.colorScheme.primaryContainer
                        } else {
                            MaterialTheme.colorScheme.surfaceVariant
                        }
                    ) {
                        Text(
                            text = role.displayName,
                            style = MaterialTheme.typography.bodyLarge,
                            color = if (selected) {
                                MaterialTheme.colorScheme.onPrimaryContainer
                            } else {
                                MaterialTheme.colorScheme.onSurface
                            },
                            modifier = Modifier.padding(Spacings.s2)
                        )
                    }
                }
            }
        },
        confirmButton = {
            TextButton(onClick = onDismiss) { Text("取消") }
        }
    )
}

@Composable
private fun PracticeContent(
    state: VideoPracticeUiState,
    viewModel: VideoPracticeViewModel,
    micGranted: Boolean,
    onRequestMic: () -> Unit,
    onOpenSummary: (String) -> Unit,
    onBack: () -> Unit,
    modifier: Modifier = Modifier
) {
    val lesson = state.lesson ?: return
    val turn = state.currentTurn
    if (turn == null) {
        EmptyTurnsContent(onBack = onBack, modifier = modifier)
        return
    }
    Column(
        modifier = modifier
            .verticalScroll(rememberScrollState())
            .padding(horizontal = Spacings.s3, vertical = Spacings.s2),
        verticalArrangement = Arrangement.spacedBy(Spacings.s2)
    ) {
        if (lesson.videoUrl.isBlank()) {
            VideoPlaceholder()
        } else {
            VideoPlayerPane(
                videoUrl = lesson.videoUrl,
                mask = lesson.mask,
                playback = state.playback,
                isRecording = state.recording,
                modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(Spacings.s2))
            )
        }
        TurnHeader(state = state, lesson = lesson)
        TurnJumpRow(
            state = state,
            turns = lesson.turns,
            onJump = viewModel::goToTurn,
            modifier = Modifier.fillMaxWidth()
        )
        HintRow(
            state = state,
            onToggleHint = viewModel::toggleHint,
            onPlayOriginal = viewModel::playOriginal
        )
        HintPanel(stage = state.hintStage, textZh = turn.textZh, textEn = turn.textEn)
        RecordingSection(
            state = state,
            viewModel = viewModel,
            micGranted = micGranted,
            onRequestMic = onRequestMic
        )
        state.actionError?.let { message -> ErrorLine(message = message) }
        state.scoreError?.let { message -> ScoreErrorCard(message = message) }
        state.currentScore?.let { score -> VideoScoreCard(score = score) }
        CurrentTurnProgress(state = state, turn = turn)
        NavigationRow(
            state = state,
            onPrevious = viewModel::previousTurn,
            onNext = {
                if (state.isLastTurn) {
                    onOpenSummary(lesson.id)
                } else {
                    viewModel.nextTurn()
                }
            }
        )
        Spacer(Modifier.height(Spacings.s2))
    }
}

@Composable
private fun EmptyTurnsContent(onBack: () -> Unit, modifier: Modifier = Modifier) {
    Column(
        modifier = modifier.padding(Spacings.s3),
        verticalArrangement = Arrangement.spacedBy(Spacings.s2)
    ) {
        Text(
            text = "这节课还没有可练习的轮次",
            style = MaterialTheme.typography.titleMedium
        )
        OutlinedButton(onClick = onBack) {
            Text("返回课程页")
        }
    }
}

@Composable
private fun VideoPlaceholder() {
    Box(
        modifier = Modifier
            .fillMaxWidth()
            .aspectRatio(DEFAULT_VIDEO_ASPECT_WIDTH / DEFAULT_VIDEO_ASPECT_HEIGHT)
            .clip(RoundedCornerShape(Spacings.s2))
            .background(Color.Black),
        contentAlignment = Alignment.Center
    ) {
        Text(
            text = "本课视频暂不可用",
            color = Color.White,
            style = MaterialTheme.typography.bodyMedium
        )
    }
}

@Composable
private fun TurnHeader(state: VideoPracticeUiState, lesson: VideoLessonDetail) {
    val turn = state.currentTurn ?: return
    val promptColor = if (state.mode == PracticeMode.DIALOGUE &&
        state.isUserTurn &&
        !state.submittedThisTurn
    ) {
        MaterialTheme.colorScheme.primary
    } else {
        MaterialTheme.colorScheme.onSurfaceVariant
    }
    Column(verticalArrangement = Arrangement.spacedBy(Spacings.tiny)) {
        Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(Spacings.s1)
        ) {
            Text(
                text = "第 ${state.currentIndex + 1} / ${lesson.turns.size} 轮",
                style = MaterialTheme.typography.titleMedium,
                fontWeight = FontWeight.SemiBold
            )
            Surface(
                shape = RoundedCornerShape(Spacings.half),
                color = MaterialTheme.colorScheme.secondaryContainer
            ) {
                Text(
                    text = lesson.roleName(turn.roleKey),
                    style = MaterialTheme.typography.labelSmall,
                    color = MaterialTheme.colorScheme.onSecondaryContainer,
                    modifier = Modifier.padding(horizontal = Spacings.s1, vertical = 2.dp)
                )
            }
        }
        Text(
            text = turnPromptText(state, lesson),
            style = MaterialTheme.typography.bodyMedium,
            color = promptColor
        )
    }
}

private fun turnPromptText(state: VideoPracticeUiState, lesson: VideoLessonDetail): String {
    val turn = state.currentTurn ?: return ""
    return when {
        state.mode == PracticeMode.FOLLOW && state.submitting -> "正在评分…"
        state.mode == PracticeMode.FOLLOW -> "先听原句，再按住话筒跟读一遍。"
        state.isUserTurn && state.submitting -> "正在评分…"
        state.isUserTurn && state.submittedThisTurn -> "已提交，可点「听原句」对照，也可以重录。"
        state.isUserTurn -> "轮到你了：画面静音播放，请说出这句台词。"
        else -> "这是 ${lesson.roleName(turn.roleKey)} 的台词，正在播放原声；听完点「下一轮」继续。"
    }
}

@Composable
private fun TurnJumpRow(
    state: VideoPracticeUiState,
    turns: List<VideoTurn>,
    onJump: (Int) -> Unit,
    modifier: Modifier = Modifier
) {
    val enabled = !state.recording && !state.submitting
    val mode = state.mode
    LazyRow(
        modifier = modifier,
        horizontalArrangement = Arrangement.spacedBy(Spacings.s1)
    ) {
        itemsIndexed(turns, key = { _, turn -> turn.key }) { index, turn ->
            val current = index == state.currentIndex
            val progress = turn.progress.forMode(mode)
            val done = progress.completed || progress.bestScore != null
            Surface(
                modifier = Modifier.clickable(enabled = enabled) { onJump(index) },
                shape = RoundedCornerShape(Spacings.s1),
                color = if (current) {
                    MaterialTheme.colorScheme.primary
                } else {
                    MaterialTheme.colorScheme.surfaceVariant
                }
            ) {
                Text(
                    text = if (done) "${index + 1} ✓" else "${index + 1}",
                    style = MaterialTheme.typography.labelMedium,
                    color = if (current) {
                        MaterialTheme.colorScheme.onPrimary
                    } else {
                        MaterialTheme.colorScheme.onSurfaceVariant
                    },
                    modifier = Modifier.padding(horizontal = Spacings.s2, vertical = Spacings.half)
                )
            }
        }
    }
}

@Composable
private fun HintRow(
    state: VideoPracticeUiState,
    onToggleHint: () -> Unit,
    onPlayOriginal: () -> Unit
) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.spacedBy(Spacings.s1),
        verticalAlignment = Alignment.CenterVertically
    ) {
        OutlinedButton(
            onClick = onToggleHint,
            modifier = Modifier.weight(1f)
        ) {
            Icon(
                imageVector = Icons.Filled.Lightbulb,
                contentDescription = null,
                modifier = Modifier.size(18.dp)
            )
            Spacer(Modifier.width(Spacings.half))
            Text(HintStateMachine.buttonLabel(state.hintStage))
        }
        if (state.canPlayOriginal()) {
            val playLabel = if (state.mode == PracticeMode.DIALOGUE && state.isUserTurn) {
                "听原句"
            } else {
                "再听一遍"
            }
            OutlinedButton(
                onClick = onPlayOriginal,
                enabled = !state.recording && !state.submitting,
                modifier = Modifier.weight(1f)
            ) {
                Icon(
                    imageVector = Icons.Filled.Replay,
                    contentDescription = null,
                    modifier = Modifier.size(18.dp)
                )
                Spacer(Modifier.width(Spacings.half))
                Text(playLabel)
            }
        }
    }
}

@Composable
private fun HintPanel(stage: HintStage, textZh: String, textEn: String) {
    if (!HintStateMachine.showsZh(stage)) return
    Card(
        modifier = Modifier.fillMaxWidth(),
        colors = CardDefaults.cardColors(
            containerColor = MaterialTheme.colorScheme.tertiaryContainer
        )
    ) {
        Column(
            modifier = Modifier.padding(Spacings.s2),
            verticalArrangement = Arrangement.spacedBy(Spacings.tiny)
        ) {
            Text(
                text = "提示 · 中文意思",
                style = MaterialTheme.typography.labelMedium,
                color = MaterialTheme.colorScheme.onTertiaryContainer
            )
            Text(
                text = textZh.ifBlank { "暂无中文提示" },
                style = MaterialTheme.typography.bodyLarge,
                color = MaterialTheme.colorScheme.onTertiaryContainer
            )
            if (HintStateMachine.showsEn(stage)) {
                Box(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(vertical = Spacings.tiny)
                        .height(1.dp)
                        .background(
                            MaterialTheme.colorScheme.onTertiaryContainer.copy(alpha = 0.2f)
                        )
                )
                Text(
                    text = "提示 · 英文台词",
                    style = MaterialTheme.typography.labelMedium,
                    color = MaterialTheme.colorScheme.onTertiaryContainer
                )
                Text(
                    text = textEn.ifBlank { "暂无英文台词" },
                    style = MaterialTheme.typography.bodyLarge,
                    fontWeight = FontWeight.Medium,
                    color = MaterialTheme.colorScheme.onTertiaryContainer
                )
            }
        }
    }
}

@Composable
private fun RecordingSection(
    state: VideoPracticeUiState,
    viewModel: VideoPracticeViewModel,
    micGranted: Boolean,
    onRequestMic: () -> Unit
) {
    val showRecorder = state.mode == PracticeMode.FOLLOW || state.isUserTurn
    if (!showRecorder) {
        InfoBanner("这是其他角色的轮次，不计分；听完原声点「下一轮」继续。")
        return
    }
    if (state.mode == PracticeMode.DIALOGUE && state.isUserTurn && !state.submittedThisTurn) {
        WaitingBanner()
    } else if (state.mode == PracticeMode.DIALOGUE && state.isUserTurn) {
        InfoBanner("已提交，可点「听原句」对照，也可以按住话筒重录。")
    }
    HoldToTalkRow(
        row = HoldToTalkRowUi(
            level = viewModel.recordingLevel,
            isRecording = state.recording,
            isBusy = state.submitting,
            micGranted = micGranted,
            onRequestPermission = onRequestMic,
            onStart = viewModel::startRecording,
            onStop = viewModel::stopAndScore,
            labels = HoldToTalkCopy(
                idle = if (state.mode == PracticeMode.FOLLOW) {
                    "按住跟读 · 松开发送"
                } else {
                    "按住说出你的台词 · 松开发送"
                },
                holding = "松开完成录音",
                busy = "评分中…"
            )
        )
    )
}

@Composable
private fun WaitingBanner() {
    Surface(
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(Spacings.s2),
        color = MaterialTheme.colorScheme.primaryContainer
    ) {
        Column(
            modifier = Modifier.padding(Spacings.s2),
            verticalArrangement = Arrangement.spacedBy(Spacings.tiny)
        ) {
            Text(
                text = "轮到你了",
                style = MaterialTheme.typography.titleMedium,
                fontWeight = FontWeight.Bold,
                color = MaterialTheme.colorScheme.onPrimaryContainer
            )
            Text(
                text = "画面静音播放，不会播放原声；请按住话筒说出这句台词。",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onPrimaryContainer
            )
        }
    }
}

@Composable
private fun InfoBanner(text: String) {
    Text(
        text = text,
        style = MaterialTheme.typography.bodySmall,
        color = MaterialTheme.colorScheme.onSurfaceVariant
    )
}

@Composable
private fun ErrorLine(message: String) {
    Text(
        text = message,
        style = MaterialTheme.typography.bodyMedium,
        color = MaterialTheme.colorScheme.error
    )
}

@Composable
private fun ScoreErrorCard(message: String) {
    Surface(
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(Spacings.s1),
        color = MaterialTheme.colorScheme.errorContainer
    ) {
        Text(
            text = message,
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onErrorContainer,
            modifier = Modifier.padding(Spacings.s2)
        )
    }
}

@Composable
private fun CurrentTurnProgress(state: VideoPracticeUiState, turn: VideoTurn) {
    val mode = state.mode
    val progress = turn.progress.forMode(mode)
    val bestText = if (progress.bestScore != null) {
        "${formatScoreValue(progress.bestScore)} 分"
    } else {
        "暂无"
    }
    val attemptsText = if (progress.attempts > 0) "（已提交 ${progress.attempts} 次）" else ""
    Text(
        text = "本轮${mode.label}最好成绩：$bestText$attemptsText",
        style = MaterialTheme.typography.bodySmall,
        color = MaterialTheme.colorScheme.onSurfaceVariant
    )
}

@Composable
private fun NavigationRow(state: VideoPracticeUiState, onPrevious: () -> Unit, onNext: () -> Unit) {
    val busy = state.recording || state.submitting
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.spacedBy(Spacings.s2)
    ) {
        OutlinedButton(
            onClick = onPrevious,
            enabled = !busy && state.currentIndex > 0,
            modifier = Modifier.weight(1f)
        ) {
            Text("上一轮")
        }
        Button(
            onClick = onNext,
            enabled = !busy,
            modifier = Modifier.weight(1f)
        ) {
            Text(if (state.isLastTurn) "完成 · 查看小结" else "下一轮")
        }
    }
}

@file:OptIn(ExperimentalMaterial3Api::class)

package com.app.english.ui.video

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.ChevronRight
import androidx.compose.material.icons.filled.Mic
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.filled.RecordVoiceOver
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LifecycleEventEffect
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.app.english.domain.model.LessonProgress
import com.app.english.domain.model.ModeProgress
import com.app.english.domain.model.PracticeMode
import com.app.english.domain.model.VideoLessonDetail
import com.app.english.domain.model.VideoTurn
import com.app.english.domain.model.formatScoreValue
import com.app.english.ui.components.ErrorState
import com.app.english.ui.components.LoadingState
import com.app.english.ui.components.SectionHeader
import com.app.english.ui.theme.Spacings

/**
 * 课程页：标题/角色/轮次数/本课进度 + 跟读与角色对话两个入口（始终可点，无锁、无门槛）
 * + 轮次列表（完成状态与最好成绩，点任意一轮直接选模式进入）。
 */
@Composable
fun VideoLessonScreen(
    onBack: () -> Unit,
    onOpenFollow: (lessonId: String, turnKey: String) -> Unit,
    onOpenDialogue: (lessonId: String, turnKey: String) -> Unit,
    onOpenSummary: (lessonId: String) -> Unit,
    viewModel: VideoLessonViewModel = hiltViewModel()
) {
    val state by viewModel.state.collectAsStateWithLifecycle()
    LifecycleEventEffect(Lifecycle.Event.ON_RESUME) {
        viewModel.refresh()
    }
    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text("课程") },
                navigationIcon = {
                    IconButton(onClick = onBack) {
                        Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "返回")
                    }
                }
            )
        }
    ) { padding ->
        val modifier = Modifier.fillMaxSize().padding(padding)
        val lesson = state.lesson
        when {
            state.loading && lesson == null -> LoadingState(modifier)
            lesson == null -> ErrorState(
                message = state.error ?: "加载课程失败，请稍后重试",
                modifier = modifier,
                onRetry = viewModel::retry
            )
            else -> LessonContent(
                lesson = lesson,
                refreshError = state.error,
                onOpenFollow = onOpenFollow,
                onOpenDialogue = onOpenDialogue,
                onOpenSummary = onOpenSummary,
                onRetry = viewModel::refresh,
                modifier = modifier
            )
        }
    }
}

@Composable
private fun LessonContent(
    lesson: VideoLessonDetail,
    refreshError: String?,
    onOpenFollow: (String, String) -> Unit,
    onOpenDialogue: (String, String) -> Unit,
    onOpenSummary: (String) -> Unit,
    onRetry: () -> Unit,
    modifier: Modifier = Modifier
) {
    var chooserKey by remember { mutableStateOf<String?>(null) }
    Column(
        modifier = modifier
            .verticalScroll(rememberScrollState())
            .padding(Spacings.s3),
        verticalArrangement = Arrangement.spacedBy(Spacings.s3)
    ) {
        LessonHeaderCard(lesson = lesson)
        if (refreshError != null) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(
                    text = refreshError,
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.error,
                    modifier = Modifier.weight(1f)
                )
                TextButton(onClick = onRetry) { Text("重试") }
            }
        }
        LessonModeActions(
            lessonId = lesson.id,
            onOpenFollow = onOpenFollow,
            onOpenDialogue = onOpenDialogue,
            onOpenSummary = onOpenSummary
        )
        SectionHeader(
            title = "轮次列表",
            subtitle = "任意一轮都可以直接进入，不要求按顺序完成"
        )
        if (lesson.turns.isEmpty()) {
            Text(
                text = "这节课还没有可练习的轮次",
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
        } else {
            lesson.turns.forEachIndexed { index, turn ->
                TurnRow(
                    index = index,
                    turn = turn,
                    roleName = lesson.roleName(turn.roleKey),
                    onClick = { chooserKey = turn.key }
                )
            }
        }
    }

    val chooserTurn = lesson.turns.firstOrNull { it.key == chooserKey }
    if (chooserTurn != null) {
        TurnModeDialog(
            index = lesson.turns.indexOf(chooserTurn),
            roleName = lesson.roleName(chooserTurn.roleKey),
            onDismiss = { chooserKey = null },
            onFollow = {
                chooserKey = null
                onOpenFollow(lesson.id, chooserTurn.key)
            },
            onDialogue = {
                chooserKey = null
                onOpenDialogue(lesson.id, chooserTurn.key)
            }
        )
    }
}

@Composable
private fun LessonModeActions(
    lessonId: String,
    onOpenFollow: (String, String) -> Unit,
    onOpenDialogue: (String, String) -> Unit,
    onOpenSummary: (String) -> Unit
) {
    Column(verticalArrangement = Arrangement.spacedBy(Spacings.s2)) {
        Row(horizontalArrangement = Arrangement.spacedBy(Spacings.s2)) {
            Button(
                onClick = { onOpenFollow(lessonId, "") },
                modifier = Modifier.weight(1f)
            ) {
                Icon(Icons.Filled.Mic, contentDescription = null)
                Spacer(Modifier.width(Spacings.s1))
                Text("跟读练习")
            }
            Button(
                onClick = { onOpenDialogue(lessonId, "") },
                modifier = Modifier.weight(1f)
            ) {
                Icon(Icons.Filled.RecordVoiceOver, contentDescription = null)
                Spacer(Modifier.width(Spacings.s1))
                Text("角色对话")
            }
        }
        OutlinedButton(
            onClick = { onOpenSummary(lessonId) },
            modifier = Modifier.fillMaxWidth()
        ) {
            Text("本课小结")
        }
    }
}

@Composable
private fun LessonHeaderCard(lesson: VideoLessonDetail) {
    Card(modifier = Modifier.fillMaxWidth()) {
        Column(
            modifier = Modifier.padding(Spacings.s3),
            verticalArrangement = Arrangement.spacedBy(Spacings.s1)
        ) {
            val bookLabel = if (lesson.book.isNotBlank()) " · ${lesson.book.uppercase()}" else ""
            Text(
                text = "Lesson ${lesson.lessonNo}$bookLabel",
                style = MaterialTheme.typography.labelLarge,
                color = MaterialTheme.colorScheme.primary
            )
            Text(
                text = lesson.titleZh.ifBlank { lesson.titleEn },
                style = MaterialTheme.typography.headlineSmall,
                fontWeight = FontWeight.SemiBold
            )
            if (lesson.titleEn.isNotBlank() && lesson.titleEn != lesson.titleZh) {
                Text(
                    text = lesson.titleEn,
                    style = MaterialTheme.typography.titleMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
            if (lesson.roles.isNotEmpty()) {
                Text(
                    text = "角色：" + lesson.roles.joinToString(" · ") { it.displayName },
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
            Text(
                text = "共 ${lesson.turns.size} 轮",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
            Spacer(Modifier.height(Spacings.s1))
            LessonProgressBlock(progress = lesson.progress, totalTurns = lesson.turns.size)
        }
    }
}

@Composable
private fun LessonProgressBlock(progress: LessonProgress, totalTurns: Int) {
    Column(verticalArrangement = Arrangement.spacedBy(Spacings.s1)) {
        val effective = if (progress.totalTurns >
            0
        ) {
            progress
        } else {
            progress.copy(totalTurns = totalTurns)
        }
        ModeProgressLine(
            mode = PracticeMode.FOLLOW,
            completed = effective.followCompleted,
            total = effective.totalTurns,
            avgBest = effective.followAvgBest
        )
        ModeProgressLine(
            mode = PracticeMode.DIALOGUE,
            completed = effective.dialogueCompleted,
            total = effective.totalTurns,
            avgBest = effective.dialogueAvgBest
        )
    }
}

@Composable
private fun ModeProgressLine(mode: PracticeMode, completed: Int, total: Int, avgBest: Double?) {
    val fraction = if (total > 0) (completed.toFloat() / total).coerceIn(0f, 1f) else 0f
    Column(verticalArrangement = Arrangement.spacedBy(Spacings.tiny)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(
                text = "${mode.label}：已完成 $completed / $total 轮",
                style = MaterialTheme.typography.bodyMedium,
                modifier = Modifier.weight(1f)
            )
            Text(
                text = if (avgBest != null) "平均 ${formatScoreValue(avgBest)} 分" else "暂无平均分",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
        }
        LinearProgressIndicator(
            progress = { fraction },
            modifier = Modifier.fillMaxWidth().height(4.dp),
            color = MaterialTheme.colorScheme.primary,
            trackColor = MaterialTheme.colorScheme.surfaceVariant
        )
    }
}

@Composable
private fun TurnRow(index: Int, turn: VideoTurn, roleName: String, onClick: () -> Unit) {
    Card(modifier = Modifier.fillMaxWidth().clickable(onClick = onClick)) {
        Row(
            modifier = Modifier.fillMaxWidth().padding(Spacings.s2),
            horizontalArrangement = Arrangement.spacedBy(Spacings.s2),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Surface(
                shape = RoundedCornerShape(Spacings.s2),
                color = if (turn.progress.follow.completed || turn.progress.dialogue.completed) {
                    MaterialTheme.colorScheme.primaryContainer
                } else {
                    MaterialTheme.colorScheme.surfaceVariant
                }
            ) {
                Text(
                    text = (index + 1).toString(),
                    style = MaterialTheme.typography.titleSmall,
                    fontWeight = FontWeight.SemiBold,
                    modifier = Modifier.padding(horizontal = Spacings.s2, vertical = Spacings.s1)
                )
            }
            Column(
                modifier = Modifier.weight(1f),
                verticalArrangement = Arrangement.spacedBy(Spacings.tiny)
            ) {
                Text(
                    text = "第 ${index + 1} 轮 · $roleName",
                    style = MaterialTheme.typography.titleSmall,
                    fontWeight = FontWeight.SemiBold,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis
                )
                Row(horizontalArrangement = Arrangement.spacedBy(Spacings.s1)) {
                    ModeTag(label = "跟读", progress = turn.progress.follow)
                    ModeTag(label = "对话", progress = turn.progress.dialogue)
                }
            }
            Icon(Icons.Filled.ChevronRight, contentDescription = "进入这一轮")
        }
    }
}

@Composable
private fun ModeTag(label: String, progress: ModeProgress) {
    val completed = progress.completed || progress.bestScore != null
    val containerColor = if (completed) {
        MaterialTheme.colorScheme.primaryContainer
    } else {
        MaterialTheme.colorScheme.surfaceVariant
    }
    val contentColor = if (completed) {
        MaterialTheme.colorScheme.onPrimaryContainer
    } else {
        MaterialTheme.colorScheme.onSurfaceVariant
    }
    val text = when {
        progress.bestScore != null -> "$label ✓ ${formatScoreValue(progress.bestScore)} 分"
        completed -> "$label ✓ 已完成"
        else -> "$label 未完成"
    }
    Surface(shape = RoundedCornerShape(Spacings.half), color = containerColor) {
        Text(
            text = text,
            style = MaterialTheme.typography.labelSmall,
            color = contentColor,
            modifier = Modifier.padding(horizontal = Spacings.s1, vertical = 2.dp)
        )
    }
}

@Composable
private fun TurnModeDialog(
    index: Int,
    roleName: String,
    onDismiss: () -> Unit,
    onFollow: () -> Unit,
    onDialogue: () -> Unit
) {
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("第 ${index + 1} 轮 · $roleName") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(Spacings.s2)) {
                Text(
                    text = "选择练习模式（两种模式始终开放，不受分数或顺序限制）",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
                Button(onClick = onFollow, modifier = Modifier.fillMaxWidth()) {
                    Icon(Icons.Filled.PlayArrow, contentDescription = null)
                    Spacer(Modifier.width(Spacings.s1))
                    Text("跟读这一轮")
                }
                OutlinedButton(onClick = onDialogue, modifier = Modifier.fillMaxWidth()) {
                    Icon(Icons.Filled.RecordVoiceOver, contentDescription = null)
                    Spacer(Modifier.width(Spacings.s1))
                    Text("角色对话从这一轮开始")
                }
            }
        },
        confirmButton = {},
        dismissButton = {
            TextButton(onClick = onDismiss) { Text("取消") }
        }
    )
}

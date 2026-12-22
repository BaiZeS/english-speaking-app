@file:OptIn(ExperimentalMaterial3Api::class)

package com.app.english.ui.video

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LifecycleEventEffect
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.app.english.domain.model.VideoLessonSummary
import com.app.english.domain.model.VideoTotals
import com.app.english.domain.model.formatScoreValue
import com.app.english.ui.components.ErrorState
import com.app.english.ui.components.LoadingState
import com.app.english.ui.theme.Spacings

/**
 * v4 首页：视频课列表（唯一主界面）。
 *
 * 旧情景对话（场景列表/群聊/自由对话/自定义场景）全部撤出导航；右上角保留设置入口
 * （OTA 更新失败时的逃生门）。每次回到本页（ON_RESUME）静默刷新进度。
 */
@Composable
fun VideoHomeScreen(
    onOpenLesson: (String) -> Unit,
    onOpenSettings: () -> Unit,
    viewModel: VideoHomeViewModel = hiltViewModel()
) {
    val state by viewModel.state.collectAsStateWithLifecycle()
    LifecycleEventEffect(Lifecycle.Event.ON_RESUME) {
        viewModel.refresh()
    }
    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text("视频课") },
                actions = {
                    IconButton(onClick = onOpenSettings) {
                        Icon(Icons.Default.Settings, contentDescription = "设置")
                    }
                }
            )
        }
    ) { padding ->
        VideoHomeContent(
            state = state,
            onRetry = viewModel::refresh,
            onOpenLesson = onOpenLesson,
            modifier = Modifier.fillMaxSize().padding(padding)
        )
    }
}

@Composable
private fun VideoHomeContent(
    state: VideoHomeUiState,
    onRetry: () -> Unit,
    onOpenLesson: (String) -> Unit,
    modifier: Modifier = Modifier
) {
    when {
        state.loading && state.lessons.isEmpty() -> LoadingState(modifier)
        state.error != null && state.lessons.isEmpty() -> ErrorState(
            message = state.error,
            modifier = modifier,
            onRetry = onRetry
        )
        else -> LazyColumn(
            modifier = modifier,
            contentPadding = PaddingValues(Spacings.s3),
            verticalArrangement = Arrangement.spacedBy(Spacings.s2)
        ) {
            item { TotalsCard(totals = state.totals) }
            state.error?.let { message ->
                item { InlineError(message = message, onRetry = onRetry) }
            }
            if (state.lessons.isEmpty()) {
                item { EmptyLessonsCard(onRetry = onRetry) }
            }
            items(state.lessons, key = { it.id }) { lesson ->
                LessonCard(lesson = lesson, onClick = { onOpenLesson(lesson.id) })
            }
        }
    }
}

@Composable
private fun TotalsCard(totals: VideoTotals) {
    val contentColor = MaterialTheme.colorScheme.onPrimaryContainer
    Card(
        modifier = Modifier.fillMaxWidth(),
        colors = CardDefaults.cardColors(
            containerColor = MaterialTheme.colorScheme.primaryContainer
        )
    ) {
        Row(
            modifier = Modifier.fillMaxWidth().padding(Spacings.s3),
            horizontalArrangement = Arrangement.spacedBy(Spacings.s2)
        ) {
            TotalBlock(
                label = "累计已开口",
                value = totals.spokenTurns,
                unit = "轮",
                modifier = Modifier.weight(1f),
                contentColor = contentColor
            )
            TotalBlock(
                label = "已学完课程",
                value = totals.completedLessons,
                unit = "门",
                modifier = Modifier.weight(1f),
                contentColor = contentColor
            )
        }
    }
}

@Composable
private fun TotalBlock(
    label: String,
    value: Int,
    unit: String,
    contentColor: androidx.compose.ui.graphics.Color,
    modifier: Modifier = Modifier
) {
    Column(modifier = modifier, verticalArrangement = Arrangement.spacedBy(Spacings.tiny)) {
        Text(
            text = label,
            style = MaterialTheme.typography.labelMedium,
            color = contentColor.copy(alpha = 0.8f)
        )
        Row(verticalAlignment = Alignment.Bottom) {
            Text(
                text = value.toString(),
                style = MaterialTheme.typography.headlineMedium,
                fontWeight = FontWeight.Bold,
                color = contentColor
            )
            Spacer(Modifier.width(Spacings.tiny))
            Text(
                text = unit,
                style = MaterialTheme.typography.bodySmall,
                color = contentColor,
                modifier = Modifier.padding(bottom = Spacings.tiny)
            )
        }
    }
}

@Composable
private fun LessonCard(lesson: VideoLessonSummary, onClick: () -> Unit) {
    Card(modifier = Modifier.fillMaxWidth().clickable(onClick = onClick)) {
        Row(
            modifier = Modifier.fillMaxWidth().padding(Spacings.s2),
            horizontalArrangement = Arrangement.spacedBy(Spacings.s2),
            verticalAlignment = Alignment.CenterVertically
        ) {
            LessonBadge(lessonNo = lesson.lessonNo)
            Column(
                modifier = Modifier.weight(1f),
                verticalArrangement = Arrangement.spacedBy(Spacings.tiny)
            ) {
                Text(
                    text = lesson.displayTitle,
                    style = MaterialTheme.typography.titleMedium,
                    fontWeight = FontWeight.SemiBold,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis
                )
                if (lesson.titleEn.isNotBlank() && lesson.titleEn != lesson.displayTitle) {
                    Text(
                        text = lesson.titleEn,
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis
                    )
                }
                val rolesText = lesson.roles.joinToString(" · ") { it.displayName }
                if (rolesText.isNotBlank()) {
                    Text(
                        text = rolesText,
                        style = MaterialTheme.typography.labelSmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis
                    )
                }
                val total = lesson.totalTurns
                ProgressLine(
                    label = "跟读",
                    completed = lesson.progress.followCompleted,
                    total = total,
                    avgBest = lesson.progress.followAvgBest
                )
                ProgressLine(
                    label = "对话",
                    completed = lesson.progress.dialogueCompleted,
                    total = total,
                    avgBest = lesson.progress.dialogueAvgBest
                )
            }
        }
    }
}

@Composable
private fun LessonBadge(lessonNo: Int) {
    Box(
        modifier = Modifier
            .size(width = 64.dp, height = 76.dp)
            .clip(RoundedCornerShape(Spacings.s2))
            .background(MaterialTheme.colorScheme.primaryContainer),
        contentAlignment = Alignment.Center
    ) {
        Column(horizontalAlignment = Alignment.CenterHorizontally) {
            Text(
                text = "LESSON",
                style = MaterialTheme.typography.labelSmall,
                color = MaterialTheme.colorScheme.onPrimaryContainer
            )
            Text(
                text = lessonNo.toString(),
                style = MaterialTheme.typography.headlineMedium,
                fontWeight = FontWeight.Bold,
                color = MaterialTheme.colorScheme.onPrimaryContainer
            )
        }
    }
}

@Composable
private fun ProgressLine(label: String, completed: Int, total: Int, avgBest: Double?) {
    val fraction = if (total > 0) (completed.toFloat() / total).coerceIn(0f, 1f) else 0f
    Row(
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(Spacings.s1)
    ) {
        Text(
            text = label,
            style = MaterialTheme.typography.labelSmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            modifier = Modifier.width(28.dp)
        )
        LinearProgressIndicator(
            progress = { fraction },
            modifier = Modifier.weight(1f).height(4.dp),
            color = MaterialTheme.colorScheme.primary,
            trackColor = MaterialTheme.colorScheme.surfaceVariant
        )
        val detail = if (avgBest != null) {
            "$completed/$total · 均分 ${formatScoreValue(avgBest)}"
        } else {
            "$completed/$total"
        }
        Text(
            text = detail,
            style = MaterialTheme.typography.labelSmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant
        )
    }
}

@Composable
private fun InlineError(message: String, onRetry: () -> Unit) {
    Card(
        modifier = Modifier.fillMaxWidth(),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.errorContainer)
    ) {
        Row(
            modifier = Modifier.fillMaxWidth().padding(Spacings.s2),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Text(
                text = message,
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onErrorContainer,
                modifier = Modifier.weight(1f)
            )
            TextButton(onClick = onRetry) {
                Text("重试")
            }
        }
    }
}

@Composable
private fun EmptyLessonsCard(onRetry: () -> Unit) {
    Card(modifier = Modifier.fillMaxWidth()) {
        Column(
            modifier = Modifier.fillMaxWidth().padding(Spacings.s3),
            verticalArrangement = Arrangement.spacedBy(Spacings.s1)
        ) {
            Text("还没有已发布的视频课", style = MaterialTheme.typography.titleMedium)
            Text(
                text = "稍后刷新试试；如果一直为空，请到「设置」检查服务器地址是否可用。",
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
            TextButton(onClick = onRetry) {
                Text("刷新")
            }
        }
    }
}

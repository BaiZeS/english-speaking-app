@file:OptIn(androidx.compose.material3.ExperimentalMaterial3Api::class)

package com.app.english.ui.video

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.app.english.domain.model.PracticeMode
import com.app.english.domain.model.VideoLessonDetail
import com.app.english.domain.model.VideoSummaryStats
import com.app.english.domain.model.formatScoreWithUnit
import com.app.english.domain.model.summaryRecommendation
import com.app.english.ui.components.ErrorState
import com.app.english.ui.components.LoadingState
import com.app.english.ui.theme.Spacings

/**
 * 本课小结：跟读/角色对话各自完成轮数、平均最好成绩、累计已开口轮数，
 * 加一句不设门槛的下一步建议；两个模式入口始终可点。
 */
@Composable
fun VideoSummaryScreen(
    onBack: () -> Unit,
    onPractice: (lessonId: String, mode: PracticeMode) -> Unit,
    viewModel: VideoSummaryViewModel = hiltViewModel()
) {
    val state by viewModel.state.collectAsStateWithLifecycle()
    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text("本课小结") },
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
        val stats = state.stats
        when {
            state.loading && stats == null -> LoadingState(modifier)
            lesson == null || stats == null -> ErrorState(
                message = state.error ?: "加载本课小结失败，请稍后重试",
                modifier = modifier,
                onRetry = viewModel::load
            )
            else -> SummaryContent(
                lesson = lesson,
                stats = stats,
                onPractice = onPractice,
                onBack = onBack,
                modifier = modifier
            )
        }
    }
}

@Composable
private fun SummaryContent(
    lesson: VideoLessonDetail,
    stats: VideoSummaryStats,
    onPractice: (String, PracticeMode) -> Unit,
    onBack: () -> Unit,
    modifier: Modifier = Modifier
) {
    Column(
        modifier = modifier
            .verticalScroll(rememberScrollState())
            .padding(Spacings.s3),
        verticalArrangement = Arrangement.spacedBy(Spacings.s2)
    ) {
        SummaryHeaderCard(lesson = lesson, stats = stats)
        ModeSummaryCard(
            title = "跟读",
            completed = stats.followCompleted,
            total = stats.totalTurns,
            avgBest = stats.followAvgBest
        )
        ModeSummaryCard(
            title = "角色对话",
            completed = stats.dialogueCompleted,
            total = stats.totalTurns,
            avgBest = stats.dialogueAvgBest
        )
        TotalsSummaryCard(stats = stats)
        Card(
            modifier = Modifier.fillMaxWidth(),
            colors = CardDefaults.cardColors(
                containerColor = MaterialTheme.colorScheme.secondaryContainer
            )
        ) {
            Text(
                text = summaryRecommendation(stats),
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSecondaryContainer,
                modifier = Modifier.padding(Spacings.s3)
            )
        }
        Button(
            onClick = { onPractice(lesson.id, PracticeMode.FOLLOW) },
            modifier = Modifier.fillMaxWidth()
        ) {
            Text("继续跟读")
        }
        OutlinedButton(
            onClick = { onPractice(lesson.id, PracticeMode.DIALOGUE) },
            modifier = Modifier.fillMaxWidth()
        ) {
            Text("练习角色对话")
        }
        OutlinedButton(
            onClick = onBack,
            modifier = Modifier.fillMaxWidth()
        ) {
            Text("返回课程页")
        }
    }
}

@Composable
private fun SummaryHeaderCard(lesson: VideoLessonDetail, stats: VideoSummaryStats) {
    Card(
        modifier = Modifier.fillMaxWidth(),
        colors = CardDefaults.cardColors(
            containerColor = MaterialTheme.colorScheme.primaryContainer
        )
    ) {
        Column(
            modifier = Modifier.padding(Spacings.s3),
            verticalArrangement = Arrangement.spacedBy(Spacings.tiny)
        ) {
            Text(
                text = "本课小结",
                style = MaterialTheme.typography.labelLarge,
                color = MaterialTheme.colorScheme.onPrimaryContainer
            )
            Text(
                text = lesson.displayTitle,
                style = MaterialTheme.typography.headlineSmall,
                fontWeight = FontWeight.SemiBold,
                color = MaterialTheme.colorScheme.onPrimaryContainer
            )
            if (lesson.titleEn.isNotBlank() && lesson.titleEn != lesson.titleZh) {
                Text(
                    text = lesson.titleEn,
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onPrimaryContainer
                )
            }
            val statusText = if (stats.allModesCompleted) {
                "跟读和角色对话都已完成，随时可以回看任意一轮继续练。"
            } else {
                "已完成 ${stats.followCompleted + stats.dialogueCompleted} / ${stats.totalTurns * 2} 个轮次训练。"
            }
            Text(
                text = statusText,
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onPrimaryContainer
            )
        }
    }
}

@Composable
private fun ModeSummaryCard(title: String, completed: Int, total: Int, avgBest: Double?) {
    val fraction = if (total > 0) (completed.toFloat() / total).coerceIn(0f, 1f) else 0f
    Card(modifier = Modifier.fillMaxWidth()) {
        Column(
            modifier = Modifier.padding(Spacings.s3),
            verticalArrangement = Arrangement.spacedBy(Spacings.s1)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween
            ) {
                Text(
                    text = title,
                    style = MaterialTheme.typography.titleMedium,
                    fontWeight = FontWeight.SemiBold
                )
                Text(
                    text = "平均最好成绩 ${formatScoreWithUnit(avgBest)}",
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
            Text(
                text = "完成 $completed / $total 轮",
                style = MaterialTheme.typography.bodyLarge
            )
            LinearProgressIndicator(
                progress = { fraction },
                modifier = Modifier.fillMaxWidth().height(6.dp),
                color = MaterialTheme.colorScheme.primary,
                trackColor = MaterialTheme.colorScheme.surfaceVariant
            )
            if (avgBest == null) {
                Text(
                    text = "完成任意一轮评分后会显示平均最好成绩",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
        }
    }
}

@Composable
private fun TotalsSummaryCard(stats: VideoSummaryStats) {
    Card(modifier = Modifier.fillMaxWidth()) {
        Column(
            modifier = Modifier.padding(Spacings.s3),
            verticalArrangement = Arrangement.spacedBy(Spacings.s1)
        ) {
            Text(
                text = "累计成就",
                style = MaterialTheme.typography.titleMedium,
                fontWeight = FontWeight.SemiBold
            )
            Text(
                text = "累计已开口 ${stats.spokenTurns} 轮",
                style = MaterialTheme.typography.bodyLarge
            )
            Text(
                text = "已学完课程 ${stats.completedLessons} 门",
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
        }
    }
}

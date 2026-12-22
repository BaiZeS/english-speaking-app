@file:OptIn(ExperimentalLayoutApi::class)

package com.app.english.ui.video

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Card
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.app.english.domain.ScoreColorMapper
import com.app.english.domain.model.VideoScore
import com.app.english.domain.model.VideoWordScore
import com.app.english.domain.model.formatScoreValue
import com.app.english.ui.theme.Spacings
import com.app.english.ui.theme.color

private const val FULL_SCORE = 100.0

/**
 * 真实 ISE 评分卡：总分 + 发音/流利/完整 + 逐词（词/音标/分数）+ 中文建议。
 * 只有 source=="xunfei" 才会渲染；未评出分的情况由调用方显示错误卡，绝不放占位分。
 */
@Composable
fun VideoScoreCard(score: VideoScore, modifier: Modifier = Modifier, title: String = "本轮评分") {
    if (!score.isScored) return
    val totalColor = ScoreColorMapper.level(score.total).color()
    Card(modifier = modifier.fillMaxWidth()) {
        Column(
            modifier = Modifier.padding(Spacings.s3),
            verticalArrangement = Arrangement.spacedBy(Spacings.s2)
        ) {
            Row(
                verticalAlignment = Alignment.Bottom,
                horizontalArrangement = Arrangement.spacedBy(Spacings.s1)
            ) {
                Text(
                    text = title,
                    style = MaterialTheme.typography.titleMedium,
                    modifier = Modifier.weight(1f)
                )
                Text(
                    text = formatScoreValue(score.total),
                    style = MaterialTheme.typography.headlineMedium,
                    color = totalColor,
                    fontWeight = FontWeight.Bold
                )
                Text(
                    text = "分",
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
            SubScoreRow(label = "发音", value = score.pronunciation)
            SubScoreRow(label = "流利", value = score.fluency)
            SubScoreRow(label = "完整", value = score.completeness)
            if (score.wordDetails.isNotEmpty()) {
                Text(
                    text = "逐词反馈",
                    style = MaterialTheme.typography.titleSmall,
                    fontWeight = FontWeight.SemiBold
                )
                FlowRow(
                    horizontalArrangement = Arrangement.spacedBy(Spacings.s1),
                    verticalArrangement = Arrangement.spacedBy(Spacings.s1)
                ) {
                    score.wordDetails.forEach { word -> WordChip(word) }
                }
            }
            if (score.suggestion.isNotBlank()) {
                Surface(
                    color = MaterialTheme.colorScheme.surfaceVariant,
                    shape = RoundedCornerShape(Spacings.s1)
                ) {
                    Text(
                        text = "建议：${score.suggestion}",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        modifier = Modifier.padding(Spacings.s2)
                    )
                }
            }
        }
    }
}

@Composable
private fun SubScoreRow(label: String, value: Double) {
    val bandColor = ScoreColorMapper.level(value).color()
    Row(
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(Spacings.s1)
    ) {
        Text(
            text = label,
            style = MaterialTheme.typography.labelMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            modifier = Modifier.width(32.dp)
        )
        LinearProgressIndicator(
            progress = { (value / FULL_SCORE).toFloat().coerceIn(0f, 1f) },
            modifier = Modifier.weight(1f).height(6.dp),
            color = bandColor,
            trackColor = MaterialTheme.colorScheme.surfaceVariant
        )
        Text(
            text = formatScoreValue(value),
            style = MaterialTheme.typography.labelMedium,
            color = bandColor,
            fontWeight = FontWeight.SemiBold,
            textAlign = TextAlign.End,
            modifier = Modifier.width(40.dp)
        )
    }
}

@Composable
private fun WordChip(word: VideoWordScore) {
    val bandColor = ScoreColorMapper.level(word.score).color()
    Surface(
        shape = RoundedCornerShape(Spacings.s1),
        color = bandColor.copy(alpha = 0.14f)
    ) {
        Column(
            modifier = Modifier.padding(horizontal = Spacings.s1, vertical = Spacings.half)
        ) {
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(Spacings.tiny)
            ) {
                Text(
                    text = word.word,
                    style = MaterialTheme.typography.labelLarge,
                    fontWeight = FontWeight.SemiBold,
                    color = bandColor
                )
                Text(
                    text = formatScoreValue(word.score),
                    style = MaterialTheme.typography.labelSmall,
                    color = bandColor
                )
            }
            if (!word.ipa.isNullOrBlank()) {
                Text(
                    text = word.ipa.orEmpty(),
                    style = MaterialTheme.typography.labelSmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
        }
    }
}

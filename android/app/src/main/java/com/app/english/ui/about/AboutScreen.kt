package com.app.english.ui.about

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.app.english.BuildConfig

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun AboutScreen(onBack: () -> Unit, modifier: Modifier = Modifier) {
    Scaffold(
        modifier = modifier,
        topBar = {
            TopAppBar(
                title = { Text("关于") },
                navigationIcon = {
                    IconButton(onClick = onBack) {
                        Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "返回")
                    }
                }
            )
        }
    ) { padding ->
        Column(
            modifier = Modifier
                .padding(padding)
                .fillMaxSize()
                .verticalScroll(rememberScrollState())
                .padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp)
        ) {
            AppInfoCard()
            FeatureHighlights()
            TechStackCard()
            DisclaimerCard()
        }
    }
}

@Composable
private fun AppInfoCard() {
    Card(
        modifier = Modifier.fillMaxSize(),
        colors = CardDefaults.cardColors(
            containerColor = MaterialTheme.colorScheme.primaryContainer
        )
    ) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Text(
                text = "English Assistant",
                style = MaterialTheme.typography.headlineMedium,
                color = MaterialTheme.colorScheme.onPrimaryContainer
            )
            Text(
                text = "v${BuildConfig.VERSION_NAME}",
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onPrimaryContainer
            )
            Text(
                text = "跟着课本动画短视频练听说 · 跟读 + 角色对话 + 分级提示 + 真实发音评分",
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onPrimaryContainer,
                modifier = Modifier.padding(top = 6.dp)
            )
        }
    }
}

@Composable
private fun FeatureHighlights() {
    Card(modifier = Modifier.fillMaxSize()) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Text(
                text = "核心功能",
                style = MaterialTheme.typography.titleMedium
            )
            BulletPoint("视频课列表：每门课展示跟读/角色对话完成轮数与平均最好成绩，任意课程、任意轮次直接进入")
            BulletPoint("跟读模式：按轮次播放原声视频，跟着录音，立即得到评分，可重听、重录、跳轮")
            BulletPoint("角色对话：选一个角色来演，其他角色播原声；轮到你时画面静音等你开口，提交后可听原句对照")
            BulletPoint("分级提示：先中文意思、再英文台词，不限次数、不扣分，显示在 App 自己的文字层")
            BulletPoint("字幕遮挡：视频内嵌字幕始终被遮住，没有显示开关")
            BulletPoint("真实评分：讯飞 ISE 总分 + 发音/流利/完整 + 逐词反馈；未评出分时明确告知，不显示假分")
            BulletPoint("进度与小结：保留每轮最好成绩、本课平均分与累计开口轮数，按设备自动保存")
            BulletPoint("OTA 自动更新：旧版本正常提示、可稍后再说，不强制")
        }
    }
}

@Composable
private fun TechStackCard() {
    Card(modifier = Modifier.fillMaxSize()) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Text(
                text = "技术栈",
                style = MaterialTheme.typography.titleMedium
            )
            Text(
                text = "客户端：Kotlin · Jetpack Compose · Hilt · Retrofit · Media3",
                style = MaterialTheme.typography.bodyMedium
            )
            Text(
                text = "后端：FastAPI · PostgreSQL · SQLAlchemy · Alembic",
                style = MaterialTheme.typography.bodyMedium
            )
            Text(
                text = "语音评测：讯飞 ISE",
                style = MaterialTheme.typography.bodyMedium
            )
        }
    }
}

@Composable
private fun DisclaimerCard() {
    Card(
        modifier = Modifier.fillMaxSize(),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceVariant)
    ) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Text(
                text = "免责声明",
                style = MaterialTheme.typography.titleMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
            Text(
                text = "本应用仅供英语学习辅助，发音评分由讯飞 ISE 提供，最终评分以实际课堂或考试为准。" +
                    "视频内容来自课本动画短视频，仅供学习使用。",
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
        }
    }
}

@Composable
private fun BulletPoint(text: String) {
    Text(
        text = "· $text",
        style = MaterialTheme.typography.bodyMedium,
        color = MaterialTheme.colorScheme.onSurface
    )
}

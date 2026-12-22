package com.app.english.ui.video

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.app.english.data.repository.VideoRepository
import com.app.english.domain.model.VideoLessonSummary
import com.app.english.domain.model.VideoTotals
import dagger.hilt.android.lifecycle.HiltViewModel
import javax.inject.Inject
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

data class VideoHomeUiState(
    val loading: Boolean = true,
    val lessons: List<VideoLessonSummary> = emptyList(),
    val totals: VideoTotals = VideoTotals(),
    val error: String? = null
)

@HiltViewModel
class VideoHomeViewModel @Inject constructor(private val repository: VideoRepository) :
    ViewModel() {

    private val _state = MutableStateFlow(VideoHomeUiState())
    val state: StateFlow<VideoHomeUiState> = _state.asStateFlow()

    private var loadJob: Job? = null

    init {
        refresh()
    }

    /** 首页列表刷新：首次显示加载态，返回首页时静默拉取（保留旧列表直到新结果回来）。 */
    fun refresh() {
        if (loadJob?.isActive == true) return
        val hasContent = _state.value.lessons.isNotEmpty()
        _state.update { it.copy(loading = !hasContent, error = null) }
        loadJob = viewModelScope.launch {
            try {
                val catalog = repository.listLessons()
                _state.value = VideoHomeUiState(
                    loading = false,
                    lessons = catalog.lessons,
                    totals = catalog.totals,
                    error = null
                )
            } catch (e: Exception) {
                _state.update {
                    it.copy(
                        loading = false,
                        error = e.videoMessage("加载课程列表失败，请稍后重试")
                    )
                }
            }
        }
    }
}

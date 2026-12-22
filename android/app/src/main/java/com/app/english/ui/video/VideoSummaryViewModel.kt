package com.app.english.ui.video

import androidx.lifecycle.SavedStateHandle
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.app.english.data.repository.VideoRepository
import com.app.english.domain.model.VideoLessonDetail
import com.app.english.domain.model.VideoSummaryStats
import com.app.english.domain.model.buildSummaryStats
import com.app.english.ui.navigation.Route
import dagger.hilt.android.lifecycle.HiltViewModel
import javax.inject.Inject
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

data class VideoSummaryUiState(
    val loading: Boolean = true,
    val lesson: VideoLessonDetail? = null,
    val stats: VideoSummaryStats? = null,
    val error: String? = null
)

@HiltViewModel
class VideoSummaryViewModel @Inject constructor(
    private val repository: VideoRepository,
    savedStateHandle: SavedStateHandle
) : ViewModel() {

    private val lessonId: String =
        savedStateHandle.get<String>(Route.VideoSummary.ARG_LESSON_ID).orEmpty()

    private val _state = MutableStateFlow(VideoSummaryUiState())
    val state: StateFlow<VideoSummaryUiState> = _state.asStateFlow()

    private var loadJob: Job? = null

    init {
        load()
    }

    fun load() {
        if (loadJob?.isActive == true) return
        if (lessonId.isBlank()) {
            _state.update { it.copy(loading = false, error = "课程参数缺失，请返回首页") }
            return
        }
        _state.update { it.copy(loading = true, error = null) }
        loadJob = viewModelScope.launch {
            try {
                val lesson = repository.getLesson(lessonId)
                val catalog = repository.listLessons()
                _state.value = VideoSummaryUiState(
                    loading = false,
                    lesson = lesson,
                    stats = buildSummaryStats(lesson, catalog.totals),
                    error = null
                )
            } catch (e: Exception) {
                _state.update {
                    it.copy(
                        loading = false,
                        error = e.videoMessage("加载本课小结失败，请稍后重试")
                    )
                }
            }
        }
    }
}

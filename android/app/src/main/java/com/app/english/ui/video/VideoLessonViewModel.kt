package com.app.english.ui.video

import androidx.lifecycle.SavedStateHandle
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.app.english.data.repository.VideoRepository
import com.app.english.domain.model.VideoLessonDetail
import com.app.english.ui.navigation.Route
import dagger.hilt.android.lifecycle.HiltViewModel
import javax.inject.Inject
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

data class VideoLessonUiState(
    val loading: Boolean = true,
    val lesson: VideoLessonDetail? = null,
    val error: String? = null
)

@HiltViewModel
class VideoLessonViewModel @Inject constructor(
    private val repository: VideoRepository,
    savedStateHandle: SavedStateHandle
) : ViewModel() {

    private val lessonId: String =
        savedStateHandle.get<String>(Route.VideoLesson.ARG_LESSON_ID).orEmpty()

    private val _state = MutableStateFlow(VideoLessonUiState())
    val state: StateFlow<VideoLessonUiState> = _state.asStateFlow()

    private var loadJob: Job? = null

    init {
        load(showLoading = true)
    }

    /** 返回课程页时刷新进度（不闪加载态）。 */
    fun refresh() {
        load(showLoading = false)
    }

    fun retry() {
        load(showLoading = true)
    }

    private fun load(showLoading: Boolean) {
        if (loadJob?.isActive == true) return
        if (lessonId.isBlank()) {
            _state.update { it.copy(loading = false, error = "课程参数缺失，请返回首页") }
            return
        }
        if (showLoading || _state.value.lesson == null) {
            _state.update { it.copy(loading = true, error = null) }
        } else {
            _state.update { it.copy(error = null) }
        }
        loadJob = viewModelScope.launch {
            try {
                val lesson = repository.getLesson(lessonId)
                _state.update {
                    it.copy(loading = false, lesson = lesson, error = null)
                }
            } catch (e: Exception) {
                _state.update {
                    it.copy(
                        loading = false,
                        error = e.videoMessage("加载课程失败，请稍后重试")
                    )
                }
            }
        }
    }
}

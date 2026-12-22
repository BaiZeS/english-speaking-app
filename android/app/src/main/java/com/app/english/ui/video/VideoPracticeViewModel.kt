package com.app.english.ui.video

import androidx.lifecycle.SavedStateHandle
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.app.english.audio.AudioEncoder
import com.app.english.audio.AudioRecorder
import com.app.english.data.repository.VideoRepository
import com.app.english.domain.model.HintStage
import com.app.english.domain.model.HintStateMachine
import com.app.english.domain.model.PracticeMode
import com.app.english.domain.model.VideoLessonDetail
import com.app.english.domain.model.VideoScore
import com.app.english.domain.model.VideoTurn
import com.app.english.domain.model.applyScoreOutcome
import com.app.english.domain.model.canHearOriginal
import com.app.english.domain.model.canRecordTurn
import com.app.english.domain.model.entryPlaybackPlan
import com.app.english.domain.model.isUserDialogueTurn
import com.app.english.ui.navigation.Route
import dagger.hilt.android.lifecycle.HiltViewModel
import javax.inject.Inject
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import timber.log.Timber

/**
 * 一次播放请求：从 [startMs] 到 [endMs] 的该轮片段，可选静音与循环。
 * [nonce] 每次递增，界面据此重新装载 MediaItem（同一轮"再听一遍"也要重播）。
 */
data class PlaybackRequest(
    val turnKey: String = "",
    val videoUrl: String = "",
    val startMs: Long = 0L,
    val endMs: Long = 0L,
    val muted: Boolean = false,
    val loop: Boolean = false,
    val nonce: Long = 0L
)

data class VideoPracticeUiState(
    val loading: Boolean = true,
    val loadError: String? = null,
    val lesson: VideoLessonDetail? = null,
    val mode: PracticeMode = PracticeMode.FOLLOW,
    val currentIndex: Int = 0,
    val selectedRoleKey: String? = null,
    val rolePickerVisible: Boolean = false,
    val hintStage: HintStage = HintStage.HIDDEN,
    val recording: Boolean = false,
    val submitting: Boolean = false,
    val currentScore: VideoScore? = null,
    val scoreError: String? = null,
    val actionError: String? = null,
    val submittedThisTurn: Boolean = false,
    val playback: PlaybackRequest? = null
) {
    val currentTurn: VideoTurn? get() = lesson?.turns?.getOrNull(currentIndex)

    val isLastTurn: Boolean get() = lesson != null && currentIndex >= lesson.turns.lastIndex

    /** 角色对话还没选角色：先停在角色选择页，不播放、不显示录音。 */
    val needsRoleSelection: Boolean get() = mode == PracticeMode.DIALOGUE && selectedRoleKey == null

    val isUserTurn: Boolean
        get() = currentTurn?.let {
            isUserDialogueTurn(mode, it.roleKey, selectedRoleKey)
        } ?: false

    fun canPlayOriginal(): Boolean {
        val turn = currentTurn ?: return false
        return canHearOriginal(mode, turn.roleKey, selectedRoleKey, submittedThisTurn)
    }
}

/**
 * 跟读 / 角色对话练习页的状态机。
 *
 * 硬约束：
 * - 角色对话中用户自己的轮次在提交前**绝不**播放原声：进入即静音循环画面，只有提交后才能"听原句"；
 * - 评分失败/未配置评测凭据时只显示"本次没有评出分…"，不生成占位分、不改最好成绩；
 * - 任何操作（重录 / 跳轮 / 换角色 / 下一轮）都没有分数或完成度门槛。
 */
@HiltViewModel
@Suppress("TooManyFunctions") // 练习页状态机：加载/角色/轮次/播放/提示/录音评分/生命周期内聚在一处，拆分反而丢状态一致性。
class VideoPracticeViewModel @Inject constructor(
    private val repository: VideoRepository,
    private val audioRecorder: AudioRecorder,
    private val audioEncoder: AudioEncoder,
    savedStateHandle: SavedStateHandle
) : ViewModel() {

    private val lessonId: String =
        savedStateHandle.get<String>(Route.VideoPractice.ARG_LESSON_ID).orEmpty()
    private val mode: PracticeMode =
        PracticeMode.fromWire(savedStateHandle.get<String>(Route.VideoPractice.ARG_MODE).orEmpty())
            ?: PracticeMode.FOLLOW
    private val startTurnKey: String =
        savedStateHandle.get<String>(Route.VideoPractice.ARG_TURN_KEY).let { raw ->
            if (raw.isNullOrBlank() || raw == Route.VideoPractice.TURN_NONE) "" else raw
        }

    private val _state = MutableStateFlow(VideoPracticeUiState(mode = mode))
    val state: StateFlow<VideoPracticeUiState> = _state.asStateFlow()

    /** 录音脉冲直接复用 AudioRecorder 的单例电平流。 */
    val recordingLevel: StateFlow<Float> get() = audioRecorder.levelFlow

    private var loadJob: Job? = null
    private var nonce: Long = 0L

    init {
        load()
    }

    fun load() {
        if (loadJob?.isActive == true) return
        if (lessonId.isBlank()) {
            _state.update { it.copy(loading = false, loadError = "课程参数缺失，请返回首页") }
            return
        }
        _state.update { it.copy(loading = true, loadError = null) }
        loadJob = viewModelScope.launch {
            try {
                val lesson = repository.getLesson(lessonId)
                val requested = lesson.turns.indexOfFirst { it.key == startTurnKey }
                val startIndex = if (requested >= 0) requested else 0
                _state.value = VideoPracticeUiState(
                    loading = false,
                    lesson = lesson,
                    mode = mode,
                    currentIndex = startIndex
                )
                if (mode == PracticeMode.FOLLOW) {
                    startPlaybackForCurrentTurn()
                }
            } catch (e: Exception) {
                _state.update {
                    it.copy(
                        loading = false,
                        loadError = e.videoMessage("加载课程失败，请稍后重试")
                    )
                }
            }
        }
    }

    // ====== 角色 ======

    /** 选择或切换角色（角色对话）。切换后当前轮次按新角色重新判定：轮到用户就静音等待。 */
    fun chooseRole(roleKey: String) {
        val s = _state.value
        val lesson = s.lesson ?: return
        if (s.mode != PracticeMode.DIALOGUE) return
        if (s.recording || s.submitting) return
        if (lesson.roles.none { it.key == roleKey }) return
        _state.update {
            it.copy(
                selectedRoleKey = roleKey,
                rolePickerVisible = false,
                hintStage = HintStage.HIDDEN,
                currentScore = null,
                scoreError = null,
                actionError = null,
                submittedThisTurn = false
            )
        }
        startPlaybackForCurrentTurn()
    }

    fun openRolePicker() {
        val s = _state.value
        if (s.mode != PracticeMode.DIALOGUE || s.selectedRoleKey == null) return
        if (s.recording || s.submitting) return
        _state.update { it.copy(rolePickerVisible = true) }
    }

    fun dismissRolePicker() {
        _state.update { it.copy(rolePickerVisible = false) }
    }

    // ====== 轮次与播放 ======

    fun goToTurn(index: Int) {
        val s = _state.value
        val lesson = s.lesson ?: return
        if (s.recording || s.submitting) return
        if (index !in lesson.turns.indices || index == s.currentIndex) return
        _state.update {
            it.copy(
                currentIndex = index,
                hintStage = HintStage.HIDDEN,
                currentScore = null,
                scoreError = null,
                actionError = null,
                submittedThisTurn = false
            )
        }
        startPlaybackForCurrentTurn()
    }

    fun nextTurn() {
        goToTurn(_state.value.currentIndex + 1)
    }

    fun previousTurn() {
        goToTurn(_state.value.currentIndex - 1)
    }

    /** 再听一遍 / 听原句：只有当前允许听原声时才生效（角色对话用户轮次提交前不可用）。 */
    fun playOriginal() {
        val s = _state.value
        val lesson = s.lesson ?: return
        val turn = s.currentTurn ?: return
        if (s.recording || s.submitting) return
        if (!s.canPlayOriginal()) return
        emitPlayback(lesson, turn, muted = false, loop = false)
    }

    private fun startPlaybackForCurrentTurn() {
        val s = _state.value
        val lesson = s.lesson ?: return
        val turn = s.currentTurn ?: return
        if (s.mode == PracticeMode.DIALOGUE && s.selectedRoleKey == null) return
        if (lesson.videoUrl.isBlank()) return
        val plan = entryPlaybackPlan(s.mode, turn.roleKey, s.selectedRoleKey)
        emitPlayback(lesson, turn, muted = plan.muted, loop = plan.loop)
    }

    private fun emitPlayback(
        lesson: VideoLessonDetail,
        turn: VideoTurn,
        muted: Boolean,
        loop: Boolean
    ) {
        nonce += 1
        _state.update {
            it.copy(
                playback = PlaybackRequest(
                    turnKey = turn.key,
                    videoUrl = lesson.videoUrl,
                    startMs = turn.startMs,
                    endMs = turn.endMs,
                    muted = muted,
                    loop = loop,
                    nonce = nonce
                )
            )
        }
    }

    // ====== 提示 ======

    /** 两级提示：先中文、再英文，再点收起；每次展开新的一级调用 /hint 记录。 */
    fun toggleHint() {
        val s = _state.value
        val turn = s.currentTurn ?: return
        val step = HintStateMachine.advance(s.hintStage)
        _state.update { it.copy(hintStage = step.next) }
        if (step.recordHint) {
            viewModelScope.launch {
                try {
                    repository.recordHint(lessonId, turn.key, s.mode)
                } catch (e: Exception) {
                    // 提示记录只服务内容改进，失败不打断学习，也不扣分。
                    Timber.w(e, "record hint failed")
                }
            }
        }
    }

    // ====== 录音与评分 ======

    fun startRecording() {
        val s = _state.value
        if (s.recording || s.submitting) return
        val turn = s.currentTurn ?: return
        if (!canRecordTurn(s.mode, turn.roleKey, s.selectedRoleKey)) return
        _state.update {
            it.copy(
                recording = true,
                actionError = null,
                scoreError = null,
                currentScore = null
            )
        }
        viewModelScope.launch {
            try {
                audioRecorder.start(
                    maxDurationMs = AudioRecorder.MAX_TAKE_MS,
                    onAutoStop = { viewModelScope.launch { stopAndScore() } }
                )
            } catch (e: SecurityException) {
                _state.update {
                    it.copy(
                        recording = false,
                        actionError = "录音起不来：没有麦克风权限，请授权后再试"
                    )
                }
            } catch (e: Exception) {
                _state.update {
                    it.copy(
                        recording = false,
                        actionError = "录音起不来：请检查麦克风权限后重试"
                    )
                }
            }
        }
    }

    /** 松开话筒：结束录音、编码并提交评分。重复调用安全（自动停止与手动松手可能同时发生）。 */
    fun stopAndScore() {
        if (!_state.value.recording) return
        val turnKey = _state.value.currentTurn?.key ?: return
        val submitMode = _state.value.mode
        _state.update {
            it.copy(recording = false, submitting = true, actionError = null, scoreError = null)
        }
        viewModelScope.launch {
            val pcm = try {
                audioRecorder.stop()
            } catch (e: Exception) {
                Timber.w(e, "stop recorder failed")
                null
            }
            if (pcm == null) {
                _state.update {
                    it.copy(submitting = false, actionError = "没录到声音，请再录一次")
                }
                return@launch
            }
            val encoded = try {
                audioEncoder.encode(pcm)
            } catch (e: Exception) {
                Timber.w(e, "encode recorder failed")
                ""
            }
            runCatching { pcm.delete() }
            if (encoded.isBlank()) {
                _state.update {
                    it.copy(submitting = false, actionError = "没录到声音，请再录一次")
                }
                return@launch
            }
            submitScore(turnKey, submitMode, encoded)
        }
    }

    private suspend fun submitScore(
        turnKey: String,
        submitMode: PracticeMode,
        audioBase64: String
    ) {
        try {
            // hint_used=false：提示已经由 /hint 记录（§3.3/§3.4），评分接口不重复累加。
            val outcome = repository.submitScore(
                lessonId = lessonId,
                turnKey = turnKey,
                mode = submitMode,
                audioBase64 = audioBase64,
                hintUsed = false
            )
            if (outcome.score.isScored) {
                _state.update { current ->
                    val updatedLesson = current.lesson?.let {
                        applyScoreOutcome(it, turnKey, submitMode, outcome)
                    } ?: current.lesson
                    current.copy(
                        submitting = false,
                        currentScore = outcome.score,
                        scoreError = null,
                        submittedThisTurn = true,
                        lesson = updatedLesson
                    )
                }
            } else {
                _state.update {
                    it.copy(
                        submitting = false,
                        currentScore = null,
                        scoreError = "本次没有评出分：评分服务返回了无效结果，请稍后重试",
                        submittedThisTurn = true
                    )
                }
            }
        } catch (e: Exception) {
            val reason = e.videoMessage("评分服务暂时不可用，请稍后重试")
            _state.update {
                it.copy(
                    submitting = false,
                    currentScore = null,
                    scoreError = "本次没有评出分：$reason",
                    submittedThisTurn = true
                )
            }
        }
    }

    // ====== 生命周期 ======

    /** 退出练习页：丢弃在录的一枪，避免占用麦克风。 */
    fun onExit() {
        if (_state.value.recording) {
            audioRecorder.cancel()
            _state.update { it.copy(recording = false) }
        }
    }

    /** App 切后台（ON_STOP）：把正在录的一枪收尾并提交，不丢用户刚说的话。 */
    fun onBackgrounded() {
        if (_state.value.recording) stopAndScore()
    }

    override fun onCleared() {
        if (_state.value.recording) audioRecorder.cancel()
        super.onCleared()
    }
}

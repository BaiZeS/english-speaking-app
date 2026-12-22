package com.app.english.ui.settings

import androidx.lifecycle.ViewModel
import com.app.english.data.local.SettingsStore
import dagger.hilt.android.lifecycle.HiltViewModel
import javax.inject.Inject
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update

data class SettingsUiState(
    val baseUrl: String = "",
    val themeMode: String = SettingsStore.THEME_SYSTEM
)

@HiltViewModel
class SettingsViewModel @Inject constructor(private val settingsStore: SettingsStore) :
    ViewModel() {

    private val _state = MutableStateFlow(
        SettingsUiState(
            baseUrl = settingsStore.getBaseUrl(),
            themeMode = settingsStore.getThemeMode()
        )
    )
    val state: StateFlow<SettingsUiState> = _state.asStateFlow()

    val deviceId: String = settingsStore.deviceId

    fun updateBaseUrl(url: String) {
        _state.update { it.copy(baseUrl = url) }
    }

    fun setThemeMode(mode: String) {
        _state.update { it.copy(themeMode = mode) }
    }

    fun save() {
        val current = _state.value
        settingsStore.setBaseUrl(current.baseUrl)
        settingsStore.setThemeMode(current.themeMode)
    }
}

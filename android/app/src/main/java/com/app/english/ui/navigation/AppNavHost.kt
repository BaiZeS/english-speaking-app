package com.app.english.ui.navigation

import androidx.compose.runtime.Composable
import androidx.navigation.NavGraphBuilder
import androidx.navigation.NavHostController
import androidx.navigation.NavType
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.rememberNavController
import androidx.navigation.navArgument
import com.app.english.domain.model.PracticeMode
import com.app.english.ui.about.AboutScreen
import com.app.english.ui.settings.SettingsScreen
import com.app.english.ui.video.VideoHomeScreen
import com.app.english.ui.video.VideoLessonScreen
import com.app.english.ui.video.VideoPracticeScreen
import com.app.english.ui.video.VideoSummaryScreen

/**
 * 整张导航图（v4.0）：视频课列表 -> 课程页 -> 跟读 / 角色对话 -> 本课小结，外加设置与关于。
 *
 * 旧情景对话屏幕/路由全部从这里移除；没有底部栏、没有 Tab 栈 —— [Route.VideoHome] 就是首页。
 */
@Composable
fun AppNavHost(navController: NavHostController = rememberNavController()) {
    NavHost(navController = navController, startDestination = START_ROUTE) {
        videoHomeDestination(navController)
        videoLessonDestination(navController)
        videoPracticeDestination(navController)
        videoSummaryDestination(navController)
        settingsDestination(navController)
        aboutDestination(navController)
    }
}

private fun NavGraphBuilder.videoHomeDestination(navController: NavHostController) {
    composable(Route.VideoHome.route) {
        VideoHomeScreen(
            onOpenLesson = { lessonId ->
                navController.navigate(Route.VideoLesson.create(lessonId))
            },
            onOpenSettings = { navController.openSettingsScreen() }
        )
    }
}

private fun NavGraphBuilder.videoLessonDestination(navController: NavHostController) {
    composable(
        route = Route.VideoLesson.route,
        arguments = listOf(
            navArgument(Route.VideoLesson.ARG_LESSON_ID) { type = NavType.StringType }
        )
    ) {
        VideoLessonScreen(
            onBack = { navController.popBackStack() },
            onOpenFollow = { lessonId, turnKey ->
                navController.navigate(
                    Route.VideoPractice.create(lessonId, PracticeMode.FOLLOW, turnKey)
                )
            },
            onOpenDialogue = { lessonId, turnKey ->
                navController.navigate(
                    Route.VideoPractice.create(lessonId, PracticeMode.DIALOGUE, turnKey)
                )
            },
            onOpenSummary = { lessonId ->
                navController.navigate(Route.VideoSummary.create(lessonId))
            }
        )
    }
}

private fun NavGraphBuilder.videoPracticeDestination(navController: NavHostController) {
    composable(
        route = Route.VideoPractice.route,
        arguments = listOf(
            navArgument(Route.VideoPractice.ARG_LESSON_ID) { type = NavType.StringType },
            navArgument(Route.VideoPractice.ARG_MODE) { type = NavType.StringType },
            navArgument(Route.VideoPractice.ARG_TURN_KEY) { type = NavType.StringType }
        )
    ) {
        VideoPracticeScreen(
            onBack = { navController.popBackStack() },
            onOpenSummary = { lessonId ->
                navController.navigate(Route.VideoSummary.create(lessonId)) {
                    launchSingleTop = true
                }
            }
        )
    }
}

private fun NavGraphBuilder.videoSummaryDestination(navController: NavHostController) {
    composable(
        route = Route.VideoSummary.route,
        arguments = listOf(
            navArgument(Route.VideoSummary.ARG_LESSON_ID) { type = NavType.StringType }
        )
    ) {
        VideoSummaryScreen(
            onBack = {
                // 从练习页完成进来时把练习页一并弹掉，回到课程页刷新进度。
                if (!navController.popBackStack(Route.VideoLesson.route, inclusive = false)) {
                    navController.popBackStack()
                }
            },
            onPractice = { id, mode ->
                navController.navigate(Route.VideoPractice.create(id, mode)) {
                    popUpTo(Route.VideoLesson.route)
                }
            }
        )
    }
}

private fun NavGraphBuilder.settingsDestination(navController: NavHostController) {
    composable(Route.Settings.route) {
        SettingsScreen(
            onAboutClick = { navController.navigate(Route.About.route) },
            onBack = { navController.popBackStack() }
        )
    }
}

private fun NavGraphBuilder.aboutDestination(navController: NavHostController) {
    composable(Route.About.route) {
        AboutScreen(onBack = { navController.popBackStack() })
    }
}

/**
 * 逃生门的唯一入口：更新检查失败弹窗上的「进入设置」。
 */
fun NavHostController.openSettingsScreen() {
    navigate(Route.Settings.route) { launchSingleTop = true }
}

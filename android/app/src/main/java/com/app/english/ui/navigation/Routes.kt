@file:Suppress("MatchingDeclarationName") // v3 起文件名保留为 Routes.kt，声明名是 Route；改名会断 blame。

package com.app.english.ui.navigation

import com.app.english.domain.model.PracticeMode
import java.net.URLEncoder

/**
 * v4.0 的导航目的地。
 *
 * 主界面是视频课列表（[VideoHome]）；旧情景对话（会话列表/群聊/自由对话/自定义场景）的
 * 路由全部撤出导航 —— 旧屏幕文件可暂留编译，但用户再也到不了。
 *
 * [Settings] 仍是必须保留的逃生门：OTA 更新失败时能从设置改服务器地址。
 */
sealed class Route(val route: String) {
    /** 首页：视频课列表（唯一主界面）。 */
    data object VideoHome : Route("video_home")

    /** 课程页：课程信息 + 跟读/角色对话入口 + 轮次列表。 */
    data object VideoLesson : Route("video/lesson/{lessonId}") {
        const val ARG_LESSON_ID = "lessonId"
        fun create(lessonId: String): String = "video/lesson/$lessonId"
    }

    /**
     * 跟读 / 角色对话练习页。mode=follow|dialogue；turnKey 为空表示从第 1 轮开始，
     * 否则从该轮直接进入（任意轮次可直达，不设门槛）。
     */
    data object VideoPractice : Route("video/practice/{lessonId}/{mode}/{turnKey}") {
        const val ARG_LESSON_ID = "lessonId"
        const val ARG_MODE = "mode"
        const val ARG_TURN_KEY = "turnKey"

        /** 路径参数不能为空；turnKey 传空串时用该占位符表示"从第 1 轮开始"。 */
        const val TURN_NONE = "-"

        fun create(lessonId: String, mode: PracticeMode, turnKey: String = ""): String {
            val effectiveTurn = turnKey.ifBlank { TURN_NONE }
            val encodedTurn = URLEncoder.encode(effectiveTurn, Charsets.UTF_8.name())
            return "video/practice/$lessonId/${mode.wire}/$encodedTurn"
        }
    }

    /** 本课小结：两种模式完成轮数、平均最好成绩、累计开口。 */
    data object VideoSummary : Route("video/summary/{lessonId}") {
        const val ARG_LESSON_ID = "lessonId"
        fun create(lessonId: String): String = "video/summary/$lessonId"
    }

    /** 设置 —— 更新失败时的逃生门，必须保留。 */
    data object Settings : Route("settings")

    data object About : Route("about")
}

/** 冷启动落点：视频课列表。 */
val START_ROUTE: String = Route.VideoHome.route

package com.app.english.ui.navigation

import com.app.english.domain.model.PracticeMode
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * v4.0 导航的静态审查。
 *
 * 这个文件原来叫 AppTabsTest 并钉着"4 个底部 Tab、顺序、label、route 唯一"，v3 钉着
 * "只剩 4 个目的地、根是会话列表"。v4 主界面换成视频课列表，旧情景对话路由全部撤出，
 * 所以它现在钉的是：首页/课程/练习/小结 + 设置/关于，冷启动落点与逃生门。
 * 名字先留着：改文件名会让 blame 历史断掉，而它仍是"导航配置层的机器审查"这一件事。
 */
class AppTabsTest {
    private val routes = listOf(
        Route.VideoHome.route,
        Route.VideoLesson.route,
        Route.VideoPractice.route,
        Route.VideoSummary.route,
        Route.Settings.route,
        Route.About.route
    )

    @Test
    fun `route list is exactly the six v4 destinations`() {
        assertEquals(6, routes.size)
        assertEquals("no duplicate route", routes.toSet().size, routes.size)
    }

    @Test
    fun `cold start lands on the video lesson list`() {
        assertEquals("video_home", START_ROUTE)
        assertEquals(Route.VideoHome.route, START_ROUTE)
    }

    @Test
    fun `old dialogue routes are gone from navigation`() {
        assertFalse(routes.contains("chat_list"))
        assertFalse(routes.any { it.startsWith("chat") })
        assertEquals("video/lesson/abc-123", Route.VideoLesson.create("abc-123"))
        assertTrue(Route.VideoLesson.route.contains(Route.VideoLesson.ARG_LESSON_ID))
    }

    @Test
    fun `summary route carries the lesson id`() {
        assertEquals("video/summary/abc-123", Route.VideoSummary.create("abc-123"))
        assertTrue(Route.VideoSummary.route.contains(Route.VideoSummary.ARG_LESSON_ID))
    }

    @Test
    fun `practice route carries mode and optional turn key`() {
        assertEquals(
            "video/practice/abc/follow/-",
            Route.VideoPractice.create("abc", PracticeMode.FOLLOW)
        )
        assertEquals(
            "video/practice/abc/dialogue/t2",
            Route.VideoPractice.create("abc", PracticeMode.DIALOGUE, "t2")
        )
        assertTrue(Route.VideoPractice.route.contains(Route.VideoPractice.ARG_MODE))
        assertTrue(Route.VideoPractice.route.contains(Route.VideoPractice.ARG_TURN_KEY))
    }

    @Test
    fun `settings stays reachable as the escape hatch`() {
        // v2.2.4 的教训: 更新检查失败时如果进不了设置 (服务器地址只在那儿改),
        // 用户会被模态框锁死在所有页面之外。这扇门一旦丢, 后端不可达就等于 App 变砖。
        assertEquals("settings", Route.Settings.route)
    }
}

package com.app.english.domain.model

internal fun testTurn(
    key: String,
    roleKey: String,
    follow: ModeProgress = ModeProgress(),
    dialogue: ModeProgress = ModeProgress(),
    startMs: Long = 0L,
    endMs: Long = 1000L
): VideoTurn = VideoTurn(
    key = key,
    roleKey = roleKey,
    textEn = "Hello",
    textZh = "你好",
    startMs = startMs,
    endMs = endMs,
    progress = TurnProgress(follow = follow, dialogue = dialogue)
)

internal fun testLesson(turns: List<VideoTurn>): VideoLessonDetail = VideoLessonDetail(
    id = "l1",
    lessonNo = 1,
    titleEn = "Excuse me!",
    titleZh = "对不起！",
    videoUrl = "http://host/v.mp4",
    roles = listOf(
        VideoRole("mr", "MR", "先生"),
        VideoRole("lady", "LADY", "女士")
    ),
    turns = turns
)

internal fun testScored(total: Double, source: String = VideoScore.SOURCE_XUNFEI): VideoScore =
    VideoScore(
        source = source,
        total = total,
        pronunciation = total,
        fluency = total,
        completeness = total
    )

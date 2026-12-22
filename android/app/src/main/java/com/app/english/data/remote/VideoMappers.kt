package com.app.english.data.remote

import com.app.english.domain.model.LessonProgress
import com.app.english.domain.model.ModeProgress
import com.app.english.domain.model.TurnProgress
import com.app.english.domain.model.VideoCourseCatalog
import com.app.english.domain.model.VideoLessonDetail
import com.app.english.domain.model.VideoLessonSummary
import com.app.english.domain.model.VideoMask
import com.app.english.domain.model.VideoRole
import com.app.english.domain.model.VideoScore
import com.app.english.domain.model.VideoScoreOutcome
import com.app.english.domain.model.VideoTotals
import com.app.english.domain.model.VideoTurn
import com.app.english.domain.model.VideoWordScore

fun VideoRoleDto.toDomain(): VideoRole = VideoRole(key = key, nameEn = nameEn, nameZh = nameZh)

fun VideoMaskDto.toDomain(): VideoMask = VideoMask(top = top, bottom = bottom)

fun ModeProgressDto.toDomain(): ModeProgress = ModeProgress(
    completed = completed || bestScore != null,
    bestScore = bestScore,
    attempts = attempts
)

fun VideoTurnProgressDto.toDomain(): TurnProgress = TurnProgress(
    follow = follow.toDomain(),
    dialogue = dialogue.toDomain()
)

fun VideoLessonProgressDto.toDomain(): LessonProgress = LessonProgress(
    followCompleted = followCompleted,
    dialogueCompleted = dialogueCompleted,
    totalTurns = totalTurns,
    followAvgBest = followAvgBest,
    dialogueAvgBest = dialogueAvgBest
)

fun VideoLessonSummaryDto.toDomain(): VideoLessonSummary = VideoLessonSummary(
    id = id,
    book = book,
    lessonNo = lessonNo,
    titleEn = titleEn,
    titleZh = titleZh,
    turnCount = turnCount,
    roles = roles.map { it.toDomain() },
    progress = progress.toDomain()
)

fun VideoTotalsDto.toDomain(): VideoTotals = VideoTotals(
    spokenTurns = spokenTurns,
    completedLessons = completedLessons
)

fun VideoLessonsResponseDto.toDomain(): VideoCourseCatalog = VideoCourseCatalog(
    lessons = lessons.map { it.toDomain() },
    totals = totals.toDomain()
)

fun VideoTurnDto.toDomain(): VideoTurn = VideoTurn(
    key = key,
    roleKey = roleKey,
    textEn = textEn,
    textZh = textZh,
    startMs = startMs,
    endMs = endMs,
    progress = progress.toDomain()
)

fun VideoLessonDetailDto.toDomain(): VideoLessonDetail = VideoLessonDetail(
    id = id,
    book = book,
    lessonNo = lessonNo,
    titleEn = titleEn,
    titleZh = titleZh,
    videoUrl = videoUrl,
    mask = mask.toDomain(),
    roles = roles.map { it.toDomain() },
    turns = turns.map { it.toDomain() },
    progress = progress.toDomain()
)

fun VideoWordScoreDto.toDomain(): VideoWordScore = VideoWordScore(
    word = word,
    score = score,
    ipa = ipa
)

fun VideoScoreDto.toDomain(): VideoScore = VideoScore(
    total = total,
    pronunciation = pronunciation,
    fluency = fluency,
    completeness = completeness,
    wordDetails = wordDetails.map { it.toDomain() },
    suggestion = suggestion
)

fun VideoScoreResponseDto.toDomain(): VideoScoreOutcome = VideoScoreOutcome(
    score = score.toDomain().copy(source = source),
    progress = progress.toDomain(),
    lessonProgress = lessonProgress.toDomain()
)

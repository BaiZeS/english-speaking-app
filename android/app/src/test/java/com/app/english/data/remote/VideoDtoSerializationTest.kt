package com.app.english.data.remote

import com.app.english.domain.model.PracticeMode
import kotlinx.serialization.json.Json
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class VideoDtoSerializationTest {
    private val json = Json {
        ignoreUnknownKeys = true
        coerceInputValues = true
        explicitNulls = false
        encodeDefaults = true
    }

    @Test
    fun lessonsResponse_decodesProgressAndIgnoresUnknownKeys() {
        val payload = """
            {
              "lessons": [{
                "id": "uuid-1", "book": "nce1", "lesson_no": 1,
                "title_en": "Excuse me!", "title_zh": "对不起！",
                "turn_count": 6,
                "roles": [{"key":"mr","name_en":"MR","name_zh":"先生"}],
                "progress": {"follow_completed": 2, "dialogue_completed": 0,
                  "total_turns": 6, "follow_avg_best": 82.5, "dialogue_avg_best": null},
                "cover_url": "https://ignored"
              }],
              "totals": {"spoken_turns": 2, "completed_lessons": 0},
              "server_time": "2026-12-22T00:00:00Z"
            }
        """.trimIndent()
        val dto = json.decodeFromString(VideoLessonsResponseDto.serializer(), payload)
        val catalog = dto.toDomain()
        assertEquals(1, catalog.lessons.size)
        val lesson = catalog.lessons[0]
        assertEquals("uuid-1", lesson.id)
        assertEquals(1, lesson.lessonNo)
        assertEquals("Excuse me!", lesson.titleEn)
        assertEquals("对不起！", lesson.titleZh)
        assertEquals(6, lesson.turnCount)
        assertEquals("MR / 先生", lesson.roles[0].displayName)
        assertEquals(2, lesson.progress.followCompleted)
        assertNull(lesson.progress.dialogueAvgBest)
        assertEquals(82.5, lesson.progress.followAvgBest!!, 0.0)
        assertEquals(2, catalog.totals.spokenTurns)
    }

    @Test
    fun lessonDetail_decodesTurnsMaskAndProgress() {
        val payload = """
            {
              "id":"uuid-1","book":"nce1","lesson_no":1,
              "title_en":"Excuse me!","title_zh":"对不起！",
              "video_url":"http://host/static/video/uuid-1/source.mp4",
              "mask":{"top":0.78,"bottom":1.0},
              "roles":[{"key":"mr","name_en":"MR","name_zh":"先生"},
                       {"key":"lady","name_en":"LADY","name_zh":"女士"}],
              "turns":[{
                "key":"t1","role_key":"mr","text_en":"Excuse me!","text_zh":"对不起。",
                "start_ms":3500,"end_ms":4600,
                "progress":{
                  "follow":{"completed":true,"best_score":82.0,"attempts":1},
                  "dialogue":{"completed":false,"best_score":null,"attempts":0}
                }
              }],
              "progress":{"follow_completed":1,"dialogue_completed":0,
                "total_turns":6,"follow_avg_best":82.0,"dialogue_avg_best":null},
              "status":"published"
            }
        """.trimIndent()
        val detail = json.decodeFromString(VideoLessonDetailDto.serializer(), payload).toDomain()
        assertEquals("http://host/static/video/uuid-1/source.mp4", detail.videoUrl)
        assertEquals(0.78, detail.mask.top, 0.0)
        assertEquals(1.0, detail.mask.bottom, 0.0)
        assertEquals("LADY / 女士", detail.roleName("lady"))
        assertEquals("mr", detail.turns[0].roleKey)
        assertEquals(3500L, detail.turns[0].startMs)
        assertEquals(4600L, detail.turns[0].endMs)
        assertTrue(detail.turns[0].progress.follow.completed)
        assertFalse(detail.turns[0].progress.dialogue.completed)
        assertEquals(82.0, detail.turns[0].progress.follow.bestScore!!, 0.0)
    }

    @Test
    fun missingFields_fallBackToDefaults() {
        val detail = json.decodeFromString(VideoLessonDetailDto.serializer(), """{"id":"x"}""")
            .toDomain()
        assertEquals("", detail.videoUrl)
        assertEquals(0.78, detail.mask.top, 0.0)
        assertEquals(1.0, detail.mask.bottom, 0.0)
        assertEquals(0, detail.turns.size)
        assertTrue(detail.roles.isEmpty())
        val lessons = json.decodeFromString(VideoLessonsResponseDto.serializer(), "{}").toDomain()
        assertTrue(lessons.lessons.isEmpty())
        assertEquals(0, lessons.totals.spokenTurns)
    }

    @Test
    fun scoreResponse_decodesWordDetailsAndNullableIpa() {
        val payload = """
            {
              "source":"xunfei",
              "score":{"total":82.0,"pronunciation":84.0,"fluency":78.0,"completeness":85.0,
                "word_details":[{"word":"Excuse","score":80.0,"ipa":"ɪkˈskjuːz"},
                                 {"word":"me","score":90.0}],
                "suggestion":"注意单词发音"},
              "progress":{"completed":true,"best_score":82.0,"attempts":1},
              "lesson_progress":{"follow_completed":1,"dialogue_completed":0,
                "total_turns":6,"follow_avg_best":82.0,"dialogue_avg_best":null}
            }
        """.trimIndent()
        val outcome = json.decodeFromString(VideoScoreResponseDto.serializer(), payload).toDomain()
        assertTrue(outcome.score.isScored)
        assertEquals(82.0, outcome.score.total, 0.0)
        assertEquals(2, outcome.score.wordDetails.size)
        assertEquals("ɪkˈskjuːz", outcome.score.wordDetails[0].ipa)
        assertNull(outcome.score.wordDetails[1].ipa)
        assertEquals(1, outcome.progress.attempts)
        assertTrue(outcome.progress.completed)
        assertEquals(1, outcome.lessonProgress.followCompleted)
    }

    @Test
    fun scoreResponse_stubSourceIsNotScored() {
        val payload = """
            {"source":"stub","score":{"total":99.0,"pronunciation":99.0,"fluency":99.0,"completeness":99.0}}
        """.trimIndent()
        val outcome = json.decodeFromString(VideoScoreResponseDto.serializer(), payload).toDomain()
        assertFalse(outcome.score.isScored)
        assertEquals("", outcome.score.suggestion)
    }

    @Test
    fun scoreRequest_encodesContractFieldNames() {
        val request = VideoScoreRequestDto(
            deviceId = "dev-1",
            mode = PracticeMode.DIALOGUE.wire,
            audioB64 = "AAAA",
            hintUsed = false
        )
        val encoded = json.encodeToString(VideoScoreRequestDto.serializer(), request)
        assertTrue(encoded.contains("device_id"))
        assertTrue(encoded.contains("dev-1"))
        assertTrue(encoded.contains("mode"))
        assertTrue(encoded.contains("dialogue"))
        assertTrue(encoded.contains("audio_b64"))
        assertTrue(encoded.contains("AAAA"))
        assertTrue(encoded.contains("hint_used"))
    }

    @Test
    fun hintRequest_encodesDeviceAndMode() {
        val request = VideoHintRequestDto(deviceId = "dev-1", mode = PracticeMode.FOLLOW.wire)
        val encoded = json.encodeToString(VideoHintRequestDto.serializer(), request)
        assertTrue(encoded.contains("device_id"))
        assertTrue(encoded.contains("mode"))
        assertTrue(encoded.contains("follow"))
        val response = json.decodeFromString(
            VideoHintResponseDto.serializer(),
            """{"hints_used":2}"""
        )
        assertEquals(2, response.hintsUsed)
    }
}

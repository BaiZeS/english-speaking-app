"""v4.0 学习端视频课 API: 课程列表/详情/评分/提示 (按 device_id 记录进度)。"""

from __future__ import annotations

import base64
import binascii
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query, Request
from loguru import logger
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import get_db
from app.core.errors import AppError
from app.models.db import VideoLesson, VideoProgress
from app.scoring.read_along import score_read_along
from app.services import users as users_service
from app.services import video_courses
from app.services.audio_input import speech_rate_from_recognition
from app.services.interfaces import ASRProvider
from app.services.xunfei_asr import XunfeiASRProvider

router = APIRouter(tags=["video"])

#: 生产评分只用真实讯飞 ISE; 测试通过 monkeypatch 替换该模块属性。
_ISE: ASRProvider = XunfeiASRProvider()

_PCM_BYTES_PER_SECOND = 32000
_MIN_AUDIO_SECONDS = 0.25
_MIN_AUDIO_BYTES = int(_PCM_BYTES_PER_SECOND * _MIN_AUDIO_SECONDS)


class VideoScoreRequest(BaseModel):
    device_id: str = ""
    mode: Literal["follow", "dialogue"]
    audio_b64: str = ""
    hint_used: bool = False


class VideoHintRequest(BaseModel):
    device_id: str = ""
    mode: Literal["follow", "dialogue"]


def _require_device_id(device_id: str | None) -> str:
    raw = (device_id or "").strip()
    if not raw:
        raise AppError(400, "device_id is required", "IDENTITY_REQUIRED")
    return raw


def _absolute_url(request: Request, path: str) -> str:
    if not path:
        return ""
    base = str(request.base_url).rstrip("/")
    if not path.startswith("/"):
        path = "/" + path
    return base + path


async def _get_published_lesson(db: AsyncSession, lesson_id: str) -> VideoLesson:
    row = await db.get(VideoLesson, lesson_id)
    if row is None or row.status != "published":
        raise AppError(404, f"video lesson {lesson_id} not found", "LESSON_NOT_FOUND")
    return row


def _get_turn(doc: dict[str, Any], turn_key: str) -> dict[str, Any]:
    turn = video_courses.find_turn(doc, turn_key)
    if turn is None:
        raise AppError(404, f"turn {turn_key} not found", "TURN_NOT_FOUND")
    return turn


def _decode_pcm(audio_b64: str) -> bytes:
    if not audio_b64:
        raise AppError(400, "audio_b64 is empty", "BAD_AUDIO")
    try:
        pcm = base64.b64decode(audio_b64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise AppError(400, "audio_b64 is not valid base64", "BAD_AUDIO") from exc
    if not pcm:
        raise AppError(400, "audio is empty", "BAD_AUDIO")
    if len(pcm) < _MIN_AUDIO_BYTES:
        raise AppError(400, "audio is too short (min 0.25s)", "BAD_AUDIO")
    return pcm


@router.get("/video/lessons")
async def list_video_lessons(
    db: AsyncSession = Depends(get_db),
    device_id: str | None = Query(default=None),
) -> dict[str, Any]:
    device_id = _require_device_id(device_id)
    res = await db.execute(
        select(VideoLesson)
        .where(VideoLesson.status == "published")
        .order_by(
            VideoLesson.lesson_no.asc(),
            VideoLesson.book.asc(),
            VideoLesson.created_at.asc(),
        )
    )
    lessons = list(res.scalars().all())
    user = await users_service.lookup_user(db, device_id=device_id, create=False)
    rows = await video_courses.list_all_progress(db, user.id) if user is not None else []
    rows_by_lesson: dict[str, list[VideoProgress]] = {}
    for row in rows:
        rows_by_lesson.setdefault(row.lesson_id, []).append(row)

    out: list[dict[str, Any]] = []
    completed_lessons = 0
    for lesson in lessons:
        doc = video_courses.lesson_doc(lesson)
        summary = video_courses.summarize_progress(doc, rows_by_lesson.get(lesson.id, []))
        if (
            summary["total_turns"] > 0
            and summary["follow_completed"] == summary["total_turns"]
            and summary["dialogue_completed"] == summary["total_turns"]
        ):
            completed_lessons += 1
        out.append(
            {
                "id": lesson.id,
                "book": lesson.book,
                "lesson_no": lesson.lesson_no,
                "title_en": lesson.title_en,
                "title_zh": lesson.title_zh,
                "turn_count": summary["total_turns"],
                "roles": video_courses.roles_of(doc),
                "progress": summary,
            }
        )
    spoken_turns = len(
        {(row.lesson_id, row.turn_key) for row in rows if row.best_score is not None}
    )
    return {
        "lessons": out,
        "totals": {"spoken_turns": spoken_turns, "completed_lessons": completed_lessons},
    }


@router.get("/video/lessons/{lesson_id}")
async def get_video_lesson(
    lesson_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
    device_id: str | None = Query(default=None),
) -> dict[str, Any]:
    device_id = _require_device_id(device_id)
    lesson = await _get_published_lesson(db, lesson_id)
    doc = video_courses.lesson_doc(lesson)
    user = await users_service.lookup_user(db, device_id=device_id, create=False)
    rows = (
        await video_courses.list_progress_for_lesson(db, user.id, lesson.id)
        if user is not None
        else []
    )
    progress_by_turn = video_courses.turn_progress_map(doc, rows)
    turns: list[dict[str, Any]] = []
    for turn in video_courses.turns_of(doc):
        turns.append(
            {
                **turn,
                "progress": progress_by_turn[turn["key"]],
            }
        )
    return {
        "id": lesson.id,
        "book": lesson.book,
        "lesson_no": lesson.lesson_no,
        "title_en": lesson.title_en,
        "title_zh": lesson.title_zh,
        "video_url": _absolute_url(request, lesson.video_path),
        "mask": video_courses.mask_of(doc),
        "roles": video_courses.roles_of(doc),
        "turns": turns,
        "progress": video_courses.summarize_progress(doc, rows),
    }


@router.post("/video/lessons/{lesson_id}/turns/{turn_key}/score")
async def score_video_turn(
    lesson_id: str,
    turn_key: str,
    body: VideoScoreRequest,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    device_id = _require_device_id(body.device_id)
    lesson = await _get_published_lesson(db, lesson_id)
    doc = video_courses.lesson_doc(lesson)
    turn = _get_turn(doc, turn_key)
    ref_text = str(turn.get("text_en") or "").strip()
    pcm = _decode_pcm(body.audio_b64)

    try:
        asr = await _ISE.recognize(pcm, ref_text, category="read_sentence")
    except Exception as exc:  # noqa: BLE001 - 任何评分失败都按不可用处理
        logger.warning("video ISE scoring failed: {}: {}", type(exc).__name__, exc)
        raise AppError(503, "scoring service unavailable", "SCORING_UNAVAILABLE") from exc
    if asr is None or asr.source != "xunfei":
        logger.warning("video scoring unavailable | source={}", getattr(asr, "source", None))
        raise AppError(503, "scoring service unavailable", "SCORING_UNAVAILABLE")

    wpm = speech_rate_from_recognition(asr.recognized, pcm)
    scored = score_read_along(
        ref_text=ref_text, asr=asr, speech_rate_wpm=wpm, pause_count=0
    )
    score_payload: dict[str, Any] = {
        "total": scored.total,
        "pronunciation": scored.pronunciation,
        "fluency": scored.fluency,
        "completeness": scored.completeness,
        "word_details": [w.model_dump() for w in scored.word_details],
        "suggestion": scored.suggestion,
    }

    user = await users_service.lookup_user(db, device_id=device_id, create=True)
    if user is None:
        raise AppError(500, "failed to resolve user", "INTERNAL")
    await db.commit()
    row = await video_courses.record_score(
        db,
        user_id=user.id,
        lesson_id=lesson.id,
        turn_key=turn_key,
        mode=body.mode,
        total=float(scored.total),
        detail=score_payload,
        hint_used=bool(body.hint_used),
    )
    rows = await video_courses.list_progress_for_lesson(db, user.id, lesson.id)
    lesson_progress = video_courses.summarize_progress(doc, rows)
    return {
        "source": "xunfei",
        "score": score_payload,
        "progress": {
            "completed": True,
            "best_score": float(row.best_score) if row.best_score is not None else None,
            "attempts": int(row.attempts or 0),
        },
        "lesson_progress": lesson_progress,
    }


@router.post("/video/lessons/{lesson_id}/turns/{turn_key}/hint")
async def record_video_hint(
    lesson_id: str,
    turn_key: str,
    body: VideoHintRequest,
    db: AsyncSession = Depends(get_db),
) -> dict[str, int]:
    device_id = _require_device_id(body.device_id)
    lesson = await _get_published_lesson(db, lesson_id)
    doc = video_courses.lesson_doc(lesson)
    _get_turn(doc, turn_key)
    user = await users_service.lookup_user(db, device_id=device_id, create=True)
    if user is None:
        raise AppError(500, "failed to resolve user", "INTERNAL")
    await db.commit()
    hints_used = await video_courses.record_hint(
        db,
        user_id=user.id,
        lesson_id=lesson.id,
        turn_key=turn_key,
        mode=body.mode,
    )
    return {"hints_used": hints_used}

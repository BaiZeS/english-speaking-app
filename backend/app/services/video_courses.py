"""视频课共享服务: doc 归一化、进度汇总与原子写库。

路由层 (学习端 / 管理端) 只做校验与 DTO 组装; 进度表的读写口径统一收口在这里,
保证 follow/dialogue 两种模式的完成/最好成绩/平均分/totals 只有一份实现。
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.db import VideoLesson, VideoProgress

MODES: tuple[str, ...] = ("follow", "dialogue")
DEFAULT_MASK: dict[str, float] = {"top": 0.78, "bottom": 1.0}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)  # noqa: UP017


def lesson_doc(row: VideoLesson) -> dict[str, Any]:
    raw = row.doc
    return raw if isinstance(raw, dict) else {}


def roles_of(doc: dict[str, Any]) -> list[dict[str, str]]:
    raw = doc.get("roles")
    if not isinstance(raw, list):
        return []
    out: list[dict[str, str]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        key = str(item.get("key") or "")
        if not key:
            continue
        out.append(
            {
                "key": key,
                "name_en": str(item.get("name_en") or ""),
                "name_zh": str(item.get("name_zh") or ""),
            }
        )
    return out


def mask_of(doc: dict[str, Any]) -> dict[str, float]:
    raw = doc.get("mask")
    if isinstance(raw, dict):
        top = raw.get("top")
        bottom = raw.get("bottom")
        if (
            isinstance(top, (int, float))
            and not isinstance(top, bool)
            and isinstance(bottom, (int, float))
            and not isinstance(bottom, bool)
            and 0.0 <= float(top) < float(bottom) <= 1.0
        ):
            return {"top": float(top), "bottom": float(bottom)}
    return dict(DEFAULT_MASK)


def turns_of(doc: dict[str, Any]) -> list[dict[str, Any]]:
    raw = doc.get("turns")
    if not isinstance(raw, list):
        return []
    out: list[dict[str, Any]] = []
    for idx, item in enumerate(raw):
        if not isinstance(item, dict):
            continue
        key = str(item.get("key") or f"t{idx + 1}")
        start = item.get("start_ms")
        end = item.get("end_ms")
        out.append(
            {
                "key": key,
                "role_key": str(item.get("role_key") or ""),
                "text_en": str(item.get("text_en") or ""),
                "text_zh": str(item.get("text_zh") or ""),
                "start_ms": int(start) if isinstance(start, (int, float)) else 0,
                "end_ms": int(end) if isinstance(end, (int, float)) else 0,
            }
        )
    return out


def find_turn(doc: dict[str, Any], turn_key: str) -> dict[str, Any] | None:
    for turn in turns_of(doc):
        if turn["key"] == turn_key:
            return turn
    return None


def resolve_video_file(row: VideoLesson) -> Path | None:
    """把库里的视频路径 (如 /static/video/{id}/source.mp4) 映射到磁盘绝对路径。"""
    raw = (row.video_path or "").strip()
    if not raw:
        return None
    base = Path(settings.video_dir)
    prefix = "/static/video/"
    if raw.startswith(prefix):
        return base / raw[len(prefix) :]
    path = Path(raw)
    return path if path.is_absolute() else base / path


# ====== 进度读侧 ======


def _avg_best(values: list[float]) -> float | None:
    if not values:
        return None
    avg = sum(float(v) for v in values) / len(values)
    return float(Decimal(str(avg)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def summarize_progress(
    doc: dict[str, Any], rows: list[VideoProgress]
) -> dict[str, Any]:
    turns = turns_of(doc)
    valid_keys = {t["key"] for t in turns}
    by_mode: dict[str, dict[str, float]] = {mode: {} for mode in MODES}
    for row in rows:
        if row.mode not in by_mode or row.turn_key not in valid_keys:
            continue
        if row.best_score is None:
            continue
        by_mode[row.mode][row.turn_key] = float(row.best_score)
    follow = list(by_mode["follow"].values())
    dialogue = list(by_mode["dialogue"].values())
    return {
        "follow_completed": len(follow),
        "dialogue_completed": len(dialogue),
        "total_turns": len(turns),
        "follow_avg_best": _avg_best(follow),
        "dialogue_avg_best": _avg_best(dialogue),
    }


def turn_progress_map(
    doc: dict[str, Any], rows: list[VideoProgress]
) -> dict[str, dict[str, dict[str, Any]]]:
    out: dict[str, dict[str, dict[str, Any]]] = {}
    for turn in turns_of(doc):
        out[turn["key"]] = {
            mode: {"completed": False, "best_score": None, "attempts": 0}
            for mode in MODES
        }
    for row in rows:
        if row.mode not in MODES or row.turn_key not in out:
            continue
        out[row.turn_key][row.mode] = {
            "completed": row.best_score is not None,
            "best_score": float(row.best_score) if row.best_score is not None else None,
            "attempts": int(row.attempts or 0),
        }
    return out


async def list_progress_for_lesson(
    db: AsyncSession, user_id: str, lesson_id: str
) -> list[VideoProgress]:
    res = await db.execute(
        select(VideoProgress).where(
            VideoProgress.user_id == user_id,
            VideoProgress.lesson_id == lesson_id,
        )
    )
    return list(res.scalars().all())


async def list_all_progress(db: AsyncSession, user_id: str) -> list[VideoProgress]:
    res = await db.execute(select(VideoProgress).where(VideoProgress.user_id == user_id))
    return list(res.scalars().all())


# ====== 进度写侧 (原子 upsert) ======


async def _select_progress_row(
    db: AsyncSession, user_id: str, lesson_id: str, turn_key: str, mode: str
) -> VideoProgress | None:
    stmt = (
        select(VideoProgress)
        .where(
            VideoProgress.user_id == user_id,
            VideoProgress.lesson_id == lesson_id,
            VideoProgress.turn_key == turn_key,
            VideoProgress.mode == mode,
        )
        .with_for_update()
    )
    res = await db.execute(stmt)
    return res.scalar_one_or_none()


async def record_score(
    db: AsyncSession,
    *,
    user_id: str,
    lesson_id: str,
    turn_key: str,
    mode: str,
    total: float,
    detail: dict[str, Any],
    hint_used: bool,
) -> VideoProgress:
    """成功评分后原子更新进度 (attempts+1, last_score, 单调 best_score/best_detail)。"""
    for attempt in range(3):
        try:
            row = await _select_progress_row(db, user_id, lesson_id, turn_key, mode)
            now = _utcnow()
            if row is None:
                row = VideoProgress(
                    user_id=user_id,
                    lesson_id=lesson_id,
                    turn_key=turn_key,
                    mode=mode,
                    attempts=0,
                    hints_used=0,
                )
                db.add(row)
            row.attempts = int(row.attempts or 0) + 1
            row.last_score = float(total)
            if row.best_score is None or float(total) > float(row.best_score):
                row.best_score = float(total)
                row.best_detail = dict(detail)
            if hint_used:
                row.hints_used = int(row.hints_used or 0) + 1
            row.updated_at = now
            await db.commit()
            return row
        except IntegrityError:
            await db.rollback()
            if attempt == 2:
                raise
    raise RuntimeError("unreachable")


async def record_hint(
    db: AsyncSession, *, user_id: str, lesson_id: str, turn_key: str, mode: str
) -> int:
    """记录一次提示使用; 不改变完成状态/最好成绩/尝试次数。返回该格累计次数。"""
    for attempt in range(3):
        try:
            row = await _select_progress_row(db, user_id, lesson_id, turn_key, mode)
            now = _utcnow()
            if row is None:
                row = VideoProgress(
                    user_id=user_id,
                    lesson_id=lesson_id,
                    turn_key=turn_key,
                    mode=mode,
                    attempts=0,
                    hints_used=0,
                )
                db.add(row)
            row.hints_used = int(row.hints_used or 0) + 1
            row.updated_at = now
            await db.commit()
            return int(row.hints_used)
        except IntegrityError:
            await db.rollback()
            if attempt == 2:
                raise
    raise RuntimeError("unreachable")


async def delete_progress_for_lesson(db: AsyncSession, lesson_id: str) -> None:
    await db.execute(delete(VideoProgress).where(VideoProgress.lesson_id == lesson_id))

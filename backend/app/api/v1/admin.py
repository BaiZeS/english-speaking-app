"""v4.0 管理端 API: 登录/会话、视频课 CRUD、视频上传、自动对齐与发布。"""

from __future__ import annotations

import hashlib
import hmac
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, Query, Request, Response
from loguru import logger
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import get_db
from app.config import settings
from app.core.errors import AppError
from app.models.db import VideoLesson
from app.services import video_alignment, video_courses

router = APIRouter(tags=["admin"])

COOKIE_NAME = "english_admin_session"
COOKIE_MAX_AGE = 604800


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)  # noqa: UP017


# ====== 鉴权 ======


def _session_token(password: str) -> str:
    return hmac.new(
        password.encode("utf-8"), b"english-admin-session:v1", hashlib.sha256
    ).hexdigest()


def _is_authenticated(request: Request) -> bool:
    password = settings.admin_password
    if not password:
        return False
    header = request.headers.get("X-Admin-Token")
    if header is not None and hmac.compare_digest(
        header.encode("utf-8"), password.encode("utf-8")
    ):
        return True
    cookie = request.cookies.get(COOKIE_NAME)
    if cookie and hmac.compare_digest(
        cookie.encode("utf-8"), _session_token(password).encode("utf-8")
    ):
        return True
    return False


async def require_admin(request: Request) -> None:
    if not _is_authenticated(request):
        raise AppError(401, "admin authentication required", "ADMIN_UNAUTHORIZED")


class LoginBody(BaseModel):
    password: str = ""


@router.post("/admin/login")
async def admin_login(body: LoginBody, response: Response) -> dict[str, bool]:
    password = settings.admin_password
    if not password:
        raise AppError(503, "admin access is not configured", "ADMIN_DISABLED")
    if not hmac.compare_digest(
        (body.password or "").encode("utf-8"), password.encode("utf-8")
    ):
        raise AppError(401, "invalid admin password", "ADMIN_UNAUTHORIZED")
    response.set_cookie(
        key=COOKIE_NAME,
        value=_session_token(password),
        max_age=COOKIE_MAX_AGE,
        httponly=True,
        samesite="lax",
        path="/",
    )
    return {"ok": True}


@router.post("/admin/logout")
async def admin_logout(response: Response) -> dict[str, bool]:
    response.delete_cookie(key=COOKIE_NAME, path="/")
    return {"ok": True}


@router.get("/admin/session")
async def admin_session(request: Request) -> dict[str, bool]:
    return {"authenticated": _is_authenticated(request)}


# ====== 输入模型与校验 ======


class RoleIn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    key: str = Field(min_length=1, max_length=64)
    name_en: str = Field(default="", max_length=128)
    name_zh: str = Field(default="", max_length=128)


class TurnIn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    key: str = Field(min_length=1, max_length=64)
    role_key: str = Field(min_length=1, max_length=64)
    text_en: str = Field(default="", max_length=2000)
    text_zh: str = Field(default="", max_length=2000)
    start_ms: int | None = None
    end_ms: int | None = None


class LessonCreateBody(BaseModel):
    model_config = ConfigDict(extra="ignore")

    book: str = Field(min_length=1, max_length=32)
    lesson_no: int = Field(ge=1)
    title_en: str = Field(default="", max_length=256)
    title_zh: str = Field(default="", max_length=256)
    roles: list[RoleIn] = Field(default_factory=list)
    turns: list[TurnIn] = Field(default_factory=list)
    mask: dict[str, Any] | None = None


class LessonUpdateBody(BaseModel):
    model_config = ConfigDict(extra="ignore")

    title_en: str | None = Field(default=None, max_length=256)
    title_zh: str | None = Field(default=None, max_length=256)
    roles: list[RoleIn] | None = None
    turns: list[TurnIn] | None = None
    mask: dict[str, Any] | None = None


def _lesson_invalid(message: str) -> AppError:
    return AppError(422, message, "LESSON_INVALID")


def _validate_roles(roles_in: list[RoleIn]) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    seen: set[str] = set()
    for role in roles_in:
        key = role.key.strip()
        if not key:
            raise _lesson_invalid("role key must not be empty")
        if key in seen:
            raise _lesson_invalid(f"duplicate role key: {key}")
        seen.add(key)
        out.append(
            {
                "key": key,
                "name_en": role.name_en.strip(),
                "name_zh": role.name_zh.strip(),
            }
        )
    return out


def _normalize_turns(
    raw_turns: list[TurnIn],
    roles: list[dict[str, str]],
    *,
    allow_missing_times: bool,
) -> list[dict[str, Any]]:
    role_keys = {r["key"] for r in roles}
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for turn in raw_turns:
        key = turn.key.strip()
        if not key:
            raise _lesson_invalid("turn key must not be empty")
        if key in seen:
            raise _lesson_invalid(f"duplicate turn key: {key}")
        seen.add(key)
        role_key = turn.role_key.strip()
        if role_key not in role_keys:
            raise _lesson_invalid(f"turn {key} references unknown role: {role_key}")
        start = turn.start_ms
        end = turn.end_ms
        if start is None and end is None:
            if allow_missing_times:
                start, end = 0, 0
            else:
                raise _lesson_invalid(f"turn {key} requires start_ms/end_ms")
        else:
            start = 0 if start is None else int(start)
            end = 0 if end is None else int(end)
            unaligned_ok = allow_missing_times and start == 0 and end == 0
            if not unaligned_ok and not (0 <= start < end):
                raise _lesson_invalid(f"turn {key} requires 0 <= start_ms < end_ms")
        out.append(
            {
                "key": key,
                "role_key": role_key,
                "text_en": turn.text_en.strip(),
                "text_zh": turn.text_zh.strip(),
                "start_ms": int(start),
                "end_ms": int(end),
            }
        )
    return out


def _validate_mask(raw: Any) -> dict[str, float]:
    if not isinstance(raw, dict):
        raise _lesson_invalid("mask must be an object with top/bottom")
    top = raw.get("top", video_courses.DEFAULT_MASK["top"])
    bottom = raw.get("bottom", video_courses.DEFAULT_MASK["bottom"])
    if (
        isinstance(top, bool)
        or isinstance(bottom, bool)
        or not isinstance(top, (int, float))
        or not isinstance(bottom, (int, float))
    ):
        raise _lesson_invalid("mask top/bottom must be numbers")
    top_f = float(top)
    bottom_f = float(bottom)
    if not (0.0 <= top_f < bottom_f <= 1.0):
        raise _lesson_invalid("mask requires 0 <= top < bottom <= 1")
    return {"top": top_f, "bottom": bottom_f}


# ====== DTO ======


def _iso(dt: datetime | None) -> str:
    if dt is None:
        return ""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.isoformat()


def _abs_url(request: Request, path: str) -> str:
    if not path:
        return ""
    base = str(request.base_url).rstrip("/")
    if not path.startswith("/"):
        path = "/" + path
    return base + path


def _admin_detail(
    row: VideoLesson, request: Request, *, align_warning: str | None = None
) -> dict[str, Any]:
    doc = video_courses.lesson_doc(row)
    payload: dict[str, Any] = {
        "id": row.id,
        "book": row.book,
        "lesson_no": row.lesson_no,
        "title_en": row.title_en,
        "title_zh": row.title_zh,
        "status": row.status,
        "video_url": _abs_url(request, row.video_path),
        "mask": video_courses.mask_of(doc),
        "roles": video_courses.roles_of(doc),
        "turns": video_courses.turns_of(doc),
        "created_at": _iso(row.created_at),
        "updated_at": _iso(row.updated_at),
    }
    if align_warning:
        payload["align_warning"] = align_warning
    return payload


async def _get_lesson_or_404(db: AsyncSession, lesson_id: str) -> VideoLesson:
    row = await db.get(VideoLesson, lesson_id)
    if row is None:
        raise AppError(404, f"video lesson {lesson_id} not found", "LESSON_NOT_FOUND")
    return row


# ====== 管理接口 ======


@router.get("/admin/lessons", dependencies=[Depends(require_admin)])
async def admin_list_lessons(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    res = await db.execute(
        select(VideoLesson).order_by(
            VideoLesson.book.asc(),
            VideoLesson.lesson_no.asc(),
            VideoLesson.created_at.asc(),
        )
    )
    rows = list(res.scalars().all())
    lessons: list[dict[str, Any]] = []
    for row in rows:
        doc = video_courses.lesson_doc(row)
        lessons.append(
            {
                "id": row.id,
                "book": row.book,
                "lesson_no": row.lesson_no,
                "title_en": row.title_en,
                "title_zh": row.title_zh,
                "status": row.status,
                "turn_count": len(video_courses.turns_of(doc)),
                "role_count": len(video_courses.roles_of(doc)),
                "updated_at": _iso(row.updated_at),
            }
        )
    return {"lessons": lessons}


@router.post("/admin/lessons", dependencies=[Depends(require_admin)])
async def admin_create_lesson(
    body: LessonCreateBody, request: Request, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    book = body.book.strip()
    if not book:
        raise _lesson_invalid("book must not be empty")
    existing = await db.execute(
        select(VideoLesson).where(
            VideoLesson.book == book, VideoLesson.lesson_no == body.lesson_no
        )
    )
    if existing.scalar_one_or_none() is not None:
        raise AppError(409, f"lesson {book}-{body.lesson_no} already exists", "LESSON_EXISTS")
    roles = _validate_roles(body.roles)
    turns = _normalize_turns(body.turns, roles, allow_missing_times=True)
    mask = _validate_mask(body.mask) if body.mask is not None else dict(video_courses.DEFAULT_MASK)
    doc = {"roles": roles, "turns": turns, "mask": mask}
    row = VideoLesson(
        book=book,
        lesson_no=body.lesson_no,
        title_en=body.title_en.strip(),
        title_zh=body.title_zh.strip(),
        doc=doc,
        video_path="",
        status="draft",
    )
    db.add(row)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(409, f"lesson {book}-{body.lesson_no} already exists", "LESSON_EXISTS") from exc
    return _admin_detail(row, request)


@router.get("/admin/lessons/{lesson_id}", dependencies=[Depends(require_admin)])
async def admin_get_lesson(
    lesson_id: str, request: Request, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    row = await _get_lesson_or_404(db, lesson_id)
    return _admin_detail(row, request)


@router.put("/admin/lessons/{lesson_id}", dependencies=[Depends(require_admin)])
async def admin_update_lesson(
    lesson_id: str,
    body: LessonUpdateBody,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    row = await _get_lesson_or_404(db, lesson_id)
    doc = video_courses.lesson_doc(row)
    roles = video_courses.roles_of(doc)
    turns = video_courses.turns_of(doc)
    mask = video_courses.mask_of(doc)
    fields = body.model_fields_set
    if "title_en" in fields:
        if body.title_en is None:
            raise _lesson_invalid("title_en must be a string")
        row.title_en = body.title_en.strip()
    if "title_zh" in fields:
        if body.title_zh is None:
            raise _lesson_invalid("title_zh must be a string")
        row.title_zh = body.title_zh.strip()
    roles_changed = "roles" in fields
    if roles_changed:
        if body.roles is None:
            raise _lesson_invalid("roles must be a list")
        roles = _validate_roles(body.roles)
    if "turns" in fields:
        if body.turns is None:
            raise _lesson_invalid("turns must be a list")
        turns = _normalize_turns(body.turns, roles, allow_missing_times=False)
    elif roles_changed:
        role_keys = {r["key"] for r in roles}
        for turn in turns:
            if turn.get("role_key") not in role_keys:
                raise _lesson_invalid(
                    f"turn {turn.get('key')} references unknown role: {turn.get('role_key')}"
                )
    if "mask" in fields:
        if body.mask is None:
            raise _lesson_invalid("mask must be an object")
        mask = _validate_mask(body.mask)
    row.doc = {"roles": roles, "turns": turns, "mask": mask}
    row.updated_at = _utcnow()
    await db.commit()
    return _admin_detail(row, request)


@router.put("/admin/lessons/{lesson_id}/video", dependencies=[Depends(require_admin)])
async def admin_upload_video(
    lesson_id: str,
    request: Request,
    filename: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    row = await _get_lesson_or_404(db, lesson_id)
    data = await request.body()
    if not data:
        raise AppError(400, "video body is empty", "BAD_VIDEO")
    target_dir = Path(settings.video_dir) / row.id
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / "source.mp4"
    tmp = target_dir / "source.mp4.tmp"
    tmp.write_bytes(data)
    tmp.replace(target)
    row.video_path = f"/static/video/{row.id}/source.mp4"
    row.updated_at = _utcnow()
    await db.commit()
    return _admin_detail(row, request)


@router.post("/admin/lessons/{lesson_id}/align", dependencies=[Depends(require_admin)])
async def admin_align_lesson(
    lesson_id: str, request: Request, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    row = await _get_lesson_or_404(db, lesson_id)
    video_file = video_courses.resolve_video_file(row)
    if video_file is None or not video_file.is_file():
        raise AppError(400, "video is required before alignment", "VIDEO_REQUIRED")
    doc = dict(video_courses.lesson_doc(row))
    turns = video_courses.turns_of(doc)
    warning: str | None = None
    if not turns:
        warning = "no turns to align"
    else:
        try:
            aligned_turns = await video_alignment.align_video_turns(video_file, turns)
        except video_alignment.VideoAlignmentError as exc:
            warning = str(exc) or "alignment failed"
        except Exception as exc:  # noqa: BLE001 - 对齐始终 200, 失败保留原时间并给 warning
            logger.exception("video alignment failed unexpectedly")
            warning = f"alignment failed: {exc}"
        else:
            if len(aligned_turns) != len(turns):
                warning = "alignment returned inconsistent turn count"
            else:
                doc["turns"] = aligned_turns
                row.doc = doc
                row.updated_at = _utcnow()
                await db.commit()
    return _admin_detail(row, request, align_warning=warning)


def _publish_errors(row: VideoLesson) -> list[str]:
    errors: list[str] = []
    if not (row.video_path or "").strip():
        errors.append("video is required")
    doc = video_courses.lesson_doc(row)
    roles = video_courses.roles_of(doc)
    role_keys = {r["key"] for r in roles}
    turns = video_courses.turns_of(doc)
    if not turns:
        errors.append("at least one turn is required")
    seen: set[str] = set()
    for turn in turns:
        key = turn["key"]
        if key in seen:
            errors.append(f"duplicate turn key: {key}")
        seen.add(key)
        if not turn["text_en"].strip():
            errors.append(f"turn {key} text_en is empty")
        if turn["role_key"] not in role_keys:
            errors.append(f"turn {key} role is invalid")
        if not (0 <= turn["start_ms"] < turn["end_ms"]):
            errors.append(f"turn {key} time range is invalid")
    return errors


@router.post("/admin/lessons/{lesson_id}/publish", dependencies=[Depends(require_admin)])
async def admin_publish_lesson(
    lesson_id: str, request: Request, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    row = await _get_lesson_or_404(db, lesson_id)
    errors = _publish_errors(row)
    if errors:
        raise AppError(400, "; ".join(errors), "LESSON_INVALID")
    row.status = "published"
    row.updated_at = _utcnow()
    await db.commit()
    return _admin_detail(row, request)


@router.post("/admin/lessons/{lesson_id}/unpublish", dependencies=[Depends(require_admin)])
async def admin_unpublish_lesson(
    lesson_id: str, request: Request, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    row = await _get_lesson_or_404(db, lesson_id)
    row.status = "draft"
    row.updated_at = _utcnow()
    await db.commit()
    return _admin_detail(row, request)


@router.delete("/admin/lessons/{lesson_id}", dependencies=[Depends(require_admin)])
async def admin_delete_lesson(
    lesson_id: str, db: AsyncSession = Depends(get_db)
) -> dict[str, bool]:
    row = await _get_lesson_or_404(db, lesson_id)
    await video_courses.delete_progress_for_lesson(db, row.id)
    await db.delete(row)
    await db.commit()
    return {"deleted": True}

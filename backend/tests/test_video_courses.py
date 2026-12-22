# ruff: noqa: RUF001
"""v4.0 学习端视频课 API 测试 (列表/详情/评分/提示/进度)。"""

from __future__ import annotations

import base64
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1 import video as video_api
from app.models.db import User, VideoLesson, VideoProgress
from app.services.interfaces import AsrResult, AsrWord


def _audio_b64(seconds: float = 0.5) -> str:
    # PCM L16 16k mono = 32000 B/s
    return base64.b64encode(b"\x01\x00" * int(16000 * seconds)).decode()


def _doc(
    turns: list[dict[str, Any]] | None = None,
    roles: list[dict[str, str]] | None = None,
    mask: dict[str, float] | None = None,
) -> dict[str, Any]:
    return {
        "roles": roles
        or [
            {"key": "mr", "name_en": "MR", "name_zh": "先生"},
            {"key": "lady", "name_en": "LADY", "name_zh": "女士"},
        ],
        "turns": turns
        or [
            {
                "key": "t1",
                "role_key": "mr",
                "text_en": "Excuse me",
                "text_zh": "对不起。",
                "start_ms": 1000,
                "end_ms": 2000,
            },
            {
                "key": "t2",
                "role_key": "lady",
                "text_en": "Yes",
                "text_zh": "是的。",
                "start_ms": 2500,
                "end_ms": 3200,
            },
        ],
        "mask": mask or {"top": 0.78, "bottom": 1.0},
    }


async def _seed_lesson(
    db: AsyncSession,
    *,
    book: str = "nce1",
    lesson_no: int = 1,
    title_en: str = "Excuse me!",
    title_zh: str = "对不起！",
    status: str = "published",
    video_path: str | None = None,
    doc: dict[str, Any] | None = None,
) -> VideoLesson:
    row = VideoLesson(
        book=book,
        lesson_no=lesson_no,
        title_en=title_en,
        title_zh=title_zh,
        doc=doc or _doc(),
        video_path=("/static/video/PLACEHOLDER/source.mp4" if video_path is None else video_path),
        status=status,
    )
    if video_path is None:
        row.video_path = f"/static/video/{row.id}/source.mp4"
    db.add(row)
    await db.commit()
    return row


class _FakeISE:
    def __init__(
        self,
        recognized: str = "Excuse me",
        words: list[tuple[str, float]] | None = None,
        *,
        source: str = "xunfei",
        error: Exception | None = None,
    ) -> None:
        self.recognized = recognized
        self.words = words or [("Excuse", 80.0), ("me", 84.0)]
        self.source = source
        self.error = error
        self.calls: list[tuple[bytes, str, str]] = []

    async def recognize(
        self, audio: bytes, ref_text: str, category: str = "read_sentence"
    ) -> AsrResult:
        self.calls.append((audio, ref_text, category))
        if self.error is not None:
            raise self.error
        return AsrResult(
            recognized=self.recognized,
            word_scores=[AsrWord(w, s, None) for w, s in self.words],
            source=self.source,
        )


async def test_list_lessons_requires_device_id(client: AsyncClient) -> None:
    r = await client.get("/api/v1/video/lessons")
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "IDENTITY_REQUIRED"
    r = await client.get("/api/v1/video/lessons?device_id=")
    assert r.status_code == 400


async def test_list_lessons_published_only_sorted_and_read_does_not_create_user(
    client: AsyncClient, db: AsyncSession
) -> None:
    draft = await _seed_lesson(db, lesson_no=2, status="draft", title_en="Draft")
    l3 = await _seed_lesson(db, lesson_no=3, title_en="Sorry, sir.")
    l1 = await _seed_lesson(db, lesson_no=1, title_en="Excuse me!")

    r = await client.get("/api/v1/video/lessons?device_id=dev-new")
    assert r.status_code == 200
    body = r.json()
    assert [x["id"] for x in body["lessons"]] == [l1.id, l3.id]
    assert draft.id not in [x["id"] for x in body["lessons"]]
    first = body["lessons"][0]
    assert first["turn_count"] == 2
    assert first["roles"][0] == {"key": "mr", "name_en": "MR", "name_zh": "先生"}
    assert first["progress"] == {
        "follow_completed": 0,
        "dialogue_completed": 0,
        "total_turns": 2,
        "follow_avg_best": None,
        "dialogue_avg_best": None,
    }
    assert body["totals"] == {"spoken_turns": 0, "completed_lessons": 0}
    users = (await db.execute(select(func.count()).select_from(User))).scalar_one()
    assert users == 0


async def test_detail_published_draft_and_missing(client: AsyncClient, db: AsyncSession) -> None:
    published = await _seed_lesson(db, lesson_no=1)
    draft = await _seed_lesson(db, lesson_no=2, status="draft")

    r = await client.get(f"/api/v1/video/lessons/{published.id}")
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "IDENTITY_REQUIRED"

    r = await client.get(f"/api/v1/video/lessons/{draft.id}?device_id=dev-a")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "LESSON_NOT_FOUND"

    r = await client.get("/api/v1/video/lessons/not-exist?device_id=dev-a")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "LESSON_NOT_FOUND"

    r = await client.get(f"/api/v1/video/lessons/{published.id}?device_id=dev-a")
    assert r.status_code == 200
    body = r.json()
    assert body["id"] == published.id
    assert body["book"] == "nce1"
    assert body["lesson_no"] == 1
    assert body["title_en"] == "Excuse me!"
    assert body["title_zh"] == "对不起！"
    assert body["video_url"] == f"http://t/static/video/{published.id}/source.mp4"
    assert body["mask"] == {"top": 0.78, "bottom": 1.0}
    assert [r["key"] for r in body["roles"]] == ["mr", "lady"]
    assert [t["key"] for t in body["turns"]] == ["t1", "t2"]
    assert body["turns"][0]["progress"] == {
        "follow": {"completed": False, "best_score": None, "attempts": 0},
        "dialogue": {"completed": False, "best_score": None, "attempts": 0},
    }
    assert body["progress"]["total_turns"] == 2


async def test_score_success_progress_best_and_lesson_average(
    client: AsyncClient, db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    lesson = await _seed_lesson(db, lesson_no=1)
    lesson_id = lesson.id
    fake = _FakeISE()
    monkeypatch.setattr(video_api, "_ISE", fake)

    payload = {
        "device_id": "dev-score",
        "mode": "follow",
        "audio_b64": _audio_b64(0.5),
        "hint_used": False,
    }
    r = await client.post(f"/api/v1/video/lessons/{lesson_id}/turns/t1/score", json=payload)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["source"] == "xunfei"
    first_total = body["score"]["total"]
    assert body["score"]["pronunciation"] == 82.0
    assert body["score"]["completeness"] == 100.0
    assert len(body["score"]["word_details"]) == 2
    assert body["score"]["word_details"][0]["word"] == "Excuse"
    assert body["progress"] == {
        "completed": True,
        "best_score": first_total,
        "attempts": 1,
    }
    assert body["lesson_progress"]["follow_completed"] == 1
    assert body["lesson_progress"]["dialogue_completed"] == 0
    assert body["lesson_progress"]["total_turns"] == 2
    assert body["lesson_progress"]["follow_avg_best"] == first_total
    assert body["lesson_progress"]["dialogue_avg_best"] is None
    assert len(fake.calls) == 1
    assert fake.calls[0][1] == "Excuse me"
    assert fake.calls[0][2] == "read_sentence"

    db.expire_all()
    rows = (
        (
            await db.execute(
                select(VideoProgress).where(
                    VideoProgress.lesson_id == lesson_id, VideoProgress.turn_key == "t1"
                )
            )
        )
        .scalars()
        .all()
    )
    assert len(rows) == 1
    row = rows[0]
    assert row.attempts == 1
    assert row.mode == "follow"
    assert row.best_score == first_total
    assert row.last_score == first_total
    assert row.best_detail is not None
    assert row.best_detail["total"] == first_total
    assert len(row.best_detail["word_details"]) == 2

    # 第二次更低: attempts+1, last 更新, best/best_detail 不回退
    fake_low = _FakeISE(words=[("Excuse", 40.0), ("me", 50.0)])
    monkeypatch.setattr(video_api, "_ISE", fake_low)
    r = await client.post(f"/api/v1/video/lessons/{lesson_id}/turns/t1/score", json=payload)
    assert r.status_code == 200
    low_body = r.json()
    assert low_body["score"]["total"] < first_total
    assert low_body["progress"]["attempts"] == 2
    assert low_body["progress"]["best_score"] == first_total
    db.expire_all()
    row = (
        await db.execute(
            select(VideoProgress).where(
                VideoProgress.lesson_id == lesson_id, VideoProgress.turn_key == "t1"
            )
        )
    ).scalar_one()
    assert row.attempts == 2
    assert row.best_score == first_total
    assert row.last_score == low_body["score"]["total"]
    assert row.best_detail["total"] == first_total

    # 第三次更高: best 刷新; 对话模式同一轮另起一行
    fake_high = _FakeISE(words=[("Excuse", 96.0), ("me", 96.0)])
    monkeypatch.setattr(video_api, "_ISE", fake_high)
    r = await client.post(f"/api/v1/video/lessons/{lesson_id}/turns/t1/score", json=payload)
    assert r.status_code == 200
    high_body = r.json()
    high_total = high_body["score"]["total"]
    assert high_total > first_total
    assert high_body["progress"]["best_score"] == high_total
    assert high_body["progress"]["attempts"] == 3

    dialogue_payload = {**payload, "mode": "dialogue", "hint_used": True}
    r = await client.post(
        f"/api/v1/video/lessons/{lesson_id}/turns/t1/score", json=dialogue_payload
    )
    assert r.status_code == 200
    d_body = r.json()
    assert d_body["lesson_progress"]["follow_completed"] == 1
    assert d_body["lesson_progress"]["dialogue_completed"] == 1
    assert d_body["lesson_progress"]["follow_avg_best"] == high_total
    assert d_body["lesson_progress"]["dialogue_avg_best"] == high_total
    assert d_body["progress"]["attempts"] == 1
    db.expire_all()
    rows = (
        (await db.execute(select(VideoProgress).where(VideoProgress.lesson_id == lesson_id)))
        .scalars()
        .all()
    )
    assert len(rows) == 2
    dialogue_row = next(r for r in rows if r.mode == "dialogue")
    assert dialogue_row.hints_used == 1
    assert dialogue_row.best_score == high_total

    # 列表 totals: 同一轮两种模式只算一个 spoken_turn
    r = await client.get("/api/v1/video/lessons?device_id=dev-score")
    assert r.status_code == 200
    listed = r.json()
    assert listed["totals"] == {"spoken_turns": 1, "completed_lessons": 0}


async def test_score_unavailable_returns_503_without_writing_progress(
    client: AsyncClient, db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    lesson = await _seed_lesson(db, lesson_no=1)
    payload = {
        "device_id": "dev-fail",
        "mode": "follow",
        "audio_b64": _audio_b64(0.5),
        "hint_used": False,
    }
    for fake in (
        _FakeISE(source="stub"),
        _FakeISE(error=RuntimeError("ise down")),
    ):
        monkeypatch.setattr(video_api, "_ISE", fake)
        r = await client.post(f"/api/v1/video/lessons/{lesson.id}/turns/t1/score", json=payload)
        assert r.status_code == 503
        assert r.json()["error"]["code"] == "SCORING_UNAVAILABLE"
    db.expire_all()
    progress_count = (
        await db.execute(select(func.count()).select_from(VideoProgress))
    ).scalar_one()
    assert progress_count == 0
    user_count = (await db.execute(select(func.count()).select_from(User))).scalar_one()
    assert user_count == 0


async def test_score_without_credentials_returns_503(client: AsyncClient, db: AsyncSession) -> None:
    """默认单例讯飞 provider 在本测试环境无凭据 -> stub -> 必须 503, 不能回假分。"""
    lesson = await _seed_lesson(db, lesson_no=1)
    payload = {
        "device_id": "dev-real-stub",
        "mode": "follow",
        "audio_b64": _audio_b64(0.5),
    }
    r = await client.post(f"/api/v1/video/lessons/{lesson.id}/turns/t1/score", json=payload)
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "SCORING_UNAVAILABLE"
    db.expire_all()
    assert (await db.execute(select(func.count()).select_from(VideoProgress))).scalar_one() == 0


async def test_score_validation_errors(
    client: AsyncClient, db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    published = await _seed_lesson(db, lesson_no=1)
    draft = await _seed_lesson(db, lesson_no=2, status="draft")
    fake = _FakeISE()
    monkeypatch.setattr(video_api, "_ISE", fake)
    base = {"device_id": "dev-v", "mode": "follow", "audio_b64": _audio_b64(0.5)}
    url = f"/api/v1/video/lessons/{published.id}/turns/t1/score"

    r = await client.post(url, json={**base, "audio_b64": ""})
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "BAD_AUDIO"

    r = await client.post(
        url, json={**base, "audio_b64": base64.b64encode(b"\x00" * 4000).decode()}
    )
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "BAD_AUDIO"

    r = await client.post(url, json={**base, "audio_b64": "***not-b64***"})
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "BAD_AUDIO"

    r = await client.post(url, json={**base, "device_id": ""})
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "IDENTITY_REQUIRED"

    r = await client.post(url, json={**base, "mode": "other"})
    assert r.status_code == 422

    r = await client.post(f"/api/v1/video/lessons/{published.id}/turns/zzz/score", json=base)
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "TURN_NOT_FOUND"

    r = await client.post(f"/api/v1/video/lessons/{draft.id}/turns/t1/score", json=base)
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "LESSON_NOT_FOUND"
    assert fake.calls == []


async def test_hint_endpoint_counts_without_completing(
    client: AsyncClient, db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    lesson = await _seed_lesson(db, lesson_no=1)
    draft = await _seed_lesson(db, lesson_no=2, status="draft")
    lesson_id = lesson.id
    draft_id = draft.id
    url = f"/api/v1/video/lessons/{lesson_id}/turns/t1/hint"
    payload = {"device_id": "dev-hint", "mode": "follow"}

    r = await client.post(url, json=payload)
    assert r.status_code == 200
    assert r.json() == {"hints_used": 1}
    r = await client.post(url, json=payload)
    assert r.status_code == 200
    assert r.json() == {"hints_used": 2}

    detail = await client.get(f"/api/v1/video/lessons/{lesson_id}?device_id=dev-hint")
    assert detail.status_code == 200
    t1 = detail.json()["turns"][0]
    assert t1["progress"]["follow"] == {
        "completed": False,
        "best_score": None,
        "attempts": 0,
    }
    assert detail.json()["progress"]["follow_completed"] == 0
    assert detail.json()["progress"]["follow_avg_best"] is None

    # 之后评分复用同一行, 不再新建重复行, 且不丢 hints_used
    monkeypatch.setattr(video_api, "_ISE", _FakeISE())
    r = await client.post(
        f"/api/v1/video/lessons/{lesson_id}/turns/t1/score",
        json={
            "device_id": "dev-hint",
            "mode": "follow",
            "audio_b64": _audio_b64(0.5),
            "hint_used": True,
        },
    )
    assert r.status_code == 200
    db.expire_all()
    rows = (
        (await db.execute(select(VideoProgress).where(VideoProgress.lesson_id == lesson_id)))
        .scalars()
        .all()
    )
    assert len(rows) == 1
    assert rows[0].attempts == 1
    assert rows[0].hints_used == 3

    r = await client.post(url, json={**payload, "device_id": ""})
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "IDENTITY_REQUIRED"
    r = await client.post(f"/api/v1/video/lessons/{lesson_id}/turns/zzz/hint", json=payload)
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "TURN_NOT_FOUND"
    r = await client.post(f"/api/v1/video/lessons/{draft_id}/turns/t1/hint", json=payload)
    assert r.status_code == 404


async def test_progress_aggregation_rounding_and_completed_lessons(
    client: AsyncClient, db: AsyncSession
) -> None:
    lesson = await _seed_lesson(db, lesson_no=1)
    user = User(device_id="dev-agg")
    db.add(user)
    await db.flush()
    db.add_all(
        [
            VideoProgress(
                user_id=user.id,
                lesson_id=lesson.id,
                turn_key="t1",
                mode="follow",
                attempts=1,
                best_score=82.2,
                last_score=82.2,
                hints_used=0,
            ),
            VideoProgress(
                user_id=user.id,
                lesson_id=lesson.id,
                turn_key="t2",
                mode="follow",
                attempts=1,
                best_score=82.3,
                last_score=82.3,
                hints_used=0,
            ),
        ]
    )
    await db.commit()

    r = await client.get(f"/api/v1/video/lessons/{lesson.id}?device_id=dev-agg")
    assert r.status_code == 200
    body = r.json()
    # (82.2+82.3)/2 = 82.25 -> 四舍五入 1 位 = 82.3
    assert body["progress"]["follow_avg_best"] == 82.3
    assert body["progress"]["follow_completed"] == 2
    assert body["progress"]["dialogue_completed"] == 0
    assert body["turns"][0]["progress"]["follow"]["best_score"] == 82.2
    assert body["turns"][1]["progress"]["follow"]["completed"] is True

    r = await client.get("/api/v1/video/lessons?device_id=dev-agg")
    assert r.status_code == 200
    listed = r.json()
    assert listed["totals"] == {"spoken_turns": 2, "completed_lessons": 0}
    assert listed["lessons"][0]["progress"]["follow_avg_best"] == 82.3

    # 补齐 dialogue 两个轮次 -> completed_lessons=1
    db.add_all(
        [
            VideoProgress(
                user_id=user.id,
                lesson_id=lesson.id,
                turn_key="t1",
                mode="dialogue",
                attempts=1,
                best_score=70.0,
                last_score=70.0,
                hints_used=0,
            ),
            VideoProgress(
                user_id=user.id,
                lesson_id=lesson.id,
                turn_key="t2",
                mode="dialogue",
                attempts=1,
                best_score=80.0,
                last_score=80.0,
                hints_used=0,
            ),
        ]
    )
    await db.commit()
    r = await client.get("/api/v1/video/lessons?device_id=dev-agg")
    listed = r.json()
    assert listed["totals"] == {"spoken_turns": 2, "completed_lessons": 1}
    assert listed["lessons"][0]["progress"]["dialogue_avg_best"] == 75.0

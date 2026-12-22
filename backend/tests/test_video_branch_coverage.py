"""补充 v4 视频课边界分支测试 (覆盖率提升; 全部通过公开接口或纯函数验证)。"""

from __future__ import annotations

import base64
import subprocess
from array import array
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.requests import Request

from app.api.v1 import admin as admin_api
from app.api.v1 import video as video_api
from app.config import settings
from app.core.errors import AppError
from app.models.db import VideoLesson, VideoProgress
from app.services import video_alignment as va
from app.services import video_courses as vc
from app.services.interfaces import AsrResult, AsrWord

ADMIN_PASSWORD = "branch-test-pass"
HEADERS = {"X-Admin-Token": ADMIN_PASSWORD}


def _req() -> Request:
    return Request(
        {
            "type": "http",
            "scheme": "http",
            "server": ("t", 80),
            "path": "/",
            "headers": [],
            "query_string": b"",
        }
    )


def _pcm(duration_ms: int, bursts: list[tuple[int, int]], amplitude: int = 9000) -> bytes:
    import math

    total = int(16000 * duration_ms / 1000)
    samples = array("h", [0]) * total
    for start_ms, end_ms in bursts:
        start = int(16000 * start_ms / 1000)
        end = min(total, int(16000 * end_ms / 1000))
        for idx in range(start, end):
            samples[idx] = int(amplitude * math.sin(2 * math.pi * 440 * (idx - start) / 16000))
    return samples.tobytes()


def _turns(*texts: str) -> list[dict[str, Any]]:
    return [{"key": f"t{i + 1}", "text_en": text} for i, text in enumerate(texts)]


def _lesson_doc() -> dict[str, Any]:
    return {
        "roles": [{"key": "mr", "name_en": "MR", "name_zh": "先生"}],
        "turns": [
            {
                "key": "t1",
                "role_key": "mr",
                "text_en": "Excuse me",
                "text_zh": "对不起",
                "start_ms": 100,
                "end_ms": 500,
            }
        ],
        "mask": {"top": 0.78, "bottom": 1.0},
    }


async def _seed_published_lesson(db: AsyncSession) -> VideoLesson:
    row = VideoLesson(
        book="nce1",
        lesson_no=1,
        title_en="Excuse me!",
        title_zh="对不起！",  # noqa: RUF001
        doc=_lesson_doc(),
        video_path="/static/video/placeholder/source.mp4",
        status="published",
    )
    row.video_path = f"/static/video/{row.id}/source.mp4"
    db.add(row)
    await db.commit()
    return row


# ====== video_courses.py 分支 ======


def test_doc_helpers_fallback() -> None:
    assert vc.lesson_doc(SimpleNamespace(doc=["not", "dict"])) == {}  # type: ignore[arg-type]
    assert vc.roles_of({}) == []
    assert vc.roles_of({"roles": "bad"}) == []
    roles = vc.roles_of({"roles": [1, {"key": ""}, {"key": "mr", "name_en": "MR"}]})
    assert roles == [{"key": "mr", "name_en": "MR", "name_zh": ""}]
    assert vc.mask_of({}) == dict(vc.DEFAULT_MASK)
    assert vc.mask_of({"mask": {"top": 0.9, "bottom": 0.5}}) == dict(vc.DEFAULT_MASK)
    assert vc.mask_of({"mask": {"top": True, "bottom": 1.0}}) == dict(vc.DEFAULT_MASK)
    assert vc.mask_of({"mask": {"top": "bad", "bottom": 1.0}}) == dict(vc.DEFAULT_MASK)
    assert vc.mask_of({"mask": {"top": 0.7, "bottom": 0.9}}) == {"top": 0.7, "bottom": 0.9}
    assert vc.turns_of({}) == []
    assert vc.turns_of({"turns": "bad"}) == []
    turns = vc.turns_of({"turns": [1, {"role_key": "mr", "text_en": "Hi", "end_ms": 12}]})
    assert turns == [
        {
            "key": "t2",
            "role_key": "mr",
            "text_en": "Hi",
            "text_zh": "",
            "start_ms": 0,
            "end_ms": 12,
        }
    ]


def test_resolve_video_file_variants(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "video_dir", str(tmp_path))
    assert vc.resolve_video_file(SimpleNamespace(video_path="")) is None  # type: ignore[arg-type]
    abs_path = tmp_path / "abs.mp4"
    assert vc.resolve_video_file(SimpleNamespace(video_path=str(abs_path))) == abs_path  # type: ignore[arg-type]
    rel = vc.resolve_video_file(SimpleNamespace(video_path="sub/x.mp4"))  # type: ignore[arg-type]
    assert rel == tmp_path / "sub/x.mp4"
    static = vc.resolve_video_file(SimpleNamespace(video_path="/static/video/x/source.mp4"))  # type: ignore[arg-type]
    assert static == tmp_path / "x/source.mp4"


def test_progress_helpers_skip_invalid_rows() -> None:
    doc = _lesson_doc()
    rows = [
        VideoProgress(mode="unknown", turn_key="t1", best_score=90.0),
        VideoProgress(mode="follow", turn_key="ghost", best_score=90.0),
        VideoProgress(mode="follow", turn_key="t1", best_score=None, attempts=0),
        VideoProgress(mode="follow", turn_key="t1", best_score=80.0, attempts=2),
    ]
    summary = vc.summarize_progress(doc, rows)
    assert summary == {
        "follow_completed": 1,
        "dialogue_completed": 0,
        "total_turns": 1,
        "follow_avg_best": 80.0,
        "dialogue_avg_best": None,
    }
    mapping = vc.turn_progress_map(doc, rows)
    assert mapping["t1"]["follow"] == {
        "completed": True,
        "best_score": 80.0,
        "attempts": 2,
    }
    assert mapping["t1"]["dialogue"] == {
        "completed": False,
        "best_score": None,
        "attempts": 0,
    }


class _NoRowResult:
    def scalar_one_or_none(self) -> None:
        return None


class _FlakySession:
    def __init__(self, failures: int) -> None:
        self.failures = failures
        self.commits = 0
        self.rollbacks = 0
        self.added: list[Any] = []

    def add(self, obj: Any) -> None:
        self.added.append(obj)

    async def execute(self, _stmt: Any) -> _NoRowResult:
        return _NoRowResult()

    async def commit(self) -> None:
        self.commits += 1
        if self.failures > 0:
            self.failures -= 1
            raise IntegrityError("stmt", {}, Exception("unique"))

    async def rollback(self) -> None:
        self.rollbacks += 1


async def test_record_score_integrity_error_retries() -> None:
    session = _FlakySession(failures=2)
    row = await vc.record_score(
        session,  # type: ignore[arg-type]
        user_id="u1",
        lesson_id="l1",
        turn_key="t1",
        mode="follow",
        total=88.0,
        detail={"total": 88.0},
        hint_used=True,
    )
    assert session.commits == 3
    assert session.rollbacks == 2
    assert row.attempts == 1
    assert row.best_score == 88.0
    assert row.hints_used == 1

    exhausted = _FlakySession(failures=3)
    with pytest.raises(IntegrityError):
        await vc.record_score(
            exhausted,  # type: ignore[arg-type]
            user_id="u1",
            lesson_id="l1",
            turn_key="t1",
            mode="follow",
            total=88.0,
            detail={"total": 88.0},
            hint_used=False,
        )
    assert exhausted.commits == 3
    assert exhausted.rollbacks == 3


async def test_record_hint_integrity_error_retries() -> None:
    session = _FlakySession(failures=2)
    count = await vc.record_hint(
        session,  # type: ignore[arg-type]
        user_id="u1",
        lesson_id="l1",
        turn_key="t1",
        mode="follow",
    )
    assert count == 1
    assert session.commits == 3
    assert session.rollbacks == 2

    exhausted = _FlakySession(failures=3)
    with pytest.raises(IntegrityError):
        await vc.record_hint(
            exhausted,  # type: ignore[arg-type]
            user_id="u1",
            lesson_id="l1",
            turn_key="t1",
            mode="follow",
        )
    assert exhausted.rollbacks == 3


# ====== video.py 错误分支 ======


def test_absolute_url_and_decode_pcm_branches() -> None:
    req = _req()
    assert video_api._absolute_url(req, "") == ""
    assert video_api._absolute_url(req, "static/x.mp4") == "http://t/static/x.mp4"
    assert video_api._absolute_url(req, "/static/x.mp4") == "http://t/static/x.mp4"
    with pytest.raises(AppError) as exc:
        video_api._decode_pcm("=")
    assert exc.value.code == "BAD_AUDIO"
    with pytest.raises(AppError) as exc2:
        video_api._decode_pcm(base64.b64encode(b"\x00" * 10).decode())
    assert exc2.value.code == "BAD_AUDIO"


class _FakeISE:
    async def recognize(
        self, audio: bytes, ref_text: str, category: str = "read_sentence"
    ) -> AsrResult:
        return AsrResult(
            recognized="Excuse me",
            word_scores=[AsrWord("Excuse", 80.0, None), AsrWord("me", 80.0, None)],
            source="xunfei",
        )


async def test_score_and_hint_user_resolution_none(
    client: AsyncClient, db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    lesson = await _seed_published_lesson(db)
    lesson_id = lesson.id

    async def _no_user(*_args: Any, **_kwargs: Any) -> None:
        return None

    monkeypatch.setattr(video_api.users_service, "lookup_user", _no_user)
    monkeypatch.setattr(video_api, "_ISE", _FakeISE())
    audio = base64.b64encode(b"\x01\x00" * 16000).decode()
    r = await client.post(
        f"/api/v1/video/lessons/{lesson_id}/turns/t1/score",
        json={"device_id": "dev-u", "mode": "follow", "audio_b64": audio},
    )
    assert r.status_code == 500
    assert r.json()["error"]["code"] == "INTERNAL"
    r = await client.post(
        f"/api/v1/video/lessons/{lesson_id}/turns/t1/hint",
        json={"device_id": "dev-u", "mode": "follow"},
    )
    assert r.status_code == 500
    assert r.json()["error"]["code"] == "INTERNAL"


# ====== admin.py 校验与错误分支 ======


def test_admin_validation_helpers() -> None:
    assert admin_api._iso(None) == ""
    assert admin_api._abs_url(_req(), "") == ""
    assert admin_api._abs_url(_req(), "rel.mp4") == "http://t/rel.mp4"

    roles = admin_api._validate_roles([admin_api.RoleIn(key="mr", name_en="MR", name_zh="先生")])
    assert roles == [{"key": "mr", "name_en": "MR", "name_zh": "先生"}]
    with pytest.raises(AppError) as exc:
        admin_api._validate_roles([admin_api.RoleIn(key="  ")])
    assert exc.value.code == "LESSON_INVALID"
    with pytest.raises(AppError):
        admin_api._validate_roles([admin_api.RoleIn(key="mr"), admin_api.RoleIn(key="mr")])

    with pytest.raises(AppError):
        admin_api._normalize_turns(
            [admin_api.TurnIn(key="  ", role_key="mr")], roles, allow_missing_times=True
        )

    with pytest.raises(AppError) as mask_exc:
        admin_api._validate_mask("not-a-dict")
    assert mask_exc.value.code == "LESSON_INVALID"
    with pytest.raises(AppError):
        admin_api._validate_mask({"top": True, "bottom": 1.0})
    assert admin_api._validate_mask({"top": 0.2, "bottom": 0.4}) == {
        "top": 0.2,
        "bottom": 0.4,
    }


def test_publish_errors_collects_all_invalid_reasons() -> None:
    row = VideoLesson(
        book="nce1",
        lesson_no=1,
        doc={
            "roles": [{"key": "mr", "name_en": "MR", "name_zh": "先生"}],
            "turns": [
                {
                    "key": "t1",
                    "role_key": "ghost",
                    "text_en": "",
                    "text_zh": "",
                    "start_ms": 0,
                    "end_ms": 0,
                },
                {
                    "key": "t1",
                    "role_key": "mr",
                    "text_en": "Hi",
                    "text_zh": "",
                    "start_ms": 0,
                    "end_ms": 0,
                },
            ],
            "mask": {"top": 0.78, "bottom": 1.0},
        },
        video_path="",
    )
    errors = admin_api._publish_errors(row)
    assert "video is required" in errors
    assert any("text_en is empty" in item for item in errors)
    assert any("role is invalid" in item for item in errors)
    assert any("time range is invalid" in item for item in errors)
    assert any("duplicate turn key" in item for item in errors)

    no_turns = VideoLesson(
        book="nce1",
        lesson_no=2,
        doc={"roles": [], "turns": [], "mask": {"top": 0.78, "bottom": 1.0}},
        video_path="/static/video/x/source.mp4",
    )
    assert admin_api._publish_errors(no_turns) == ["at least one turn is required"]


class _CreateRaceResult:
    def scalar_one_or_none(self) -> None:
        return None


class _CreateRaceSession:
    def __init__(self) -> None:
        self.rolled_back = False

    def add(self, _obj: Any) -> None:
        return None

    async def execute(self, _stmt: Any) -> _CreateRaceResult:
        return _CreateRaceResult()

    async def commit(self) -> None:
        raise IntegrityError("insert", {}, Exception("dup"))

    async def rollback(self) -> None:
        self.rolled_back = True


async def test_admin_create_commit_race_maps_to_409() -> None:
    session = _CreateRaceSession()
    body = admin_api.LessonCreateBody(
        book="nce1",
        lesson_no=5,
        title_en="Race",
        title_zh="并发",
        roles=[{"key": "mr", "name_en": "MR", "name_zh": "先生"}],
        turns=[],
        mask={"top": 0.78, "bottom": 1.0},
    )
    with pytest.raises(AppError) as exc:
        await admin_api.admin_create_lesson(
            body,
            _req(),
            session,  # type: ignore[arg-type]
        )
    assert exc.value.status_code == 409
    assert exc.value.code == "LESSON_EXISTS"
    assert session.rolled_back is True


async def test_admin_create_blank_book_and_update_null_fields(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(settings, "admin_password", ADMIN_PASSWORD)
    monkeypatch.setattr(settings, "video_dir", str(tmp_path / "video"))
    monkeypatch.setattr(settings, "admin_dir", str(tmp_path / "admin"))

    r = await client.post(
        "/api/v1/admin/lessons",
        json={"book": "   ", "lesson_no": 1, "roles": [], "turns": []},
        headers=HEADERS,
    )
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "LESSON_INVALID"

    create_body = {
        "book": "nce1",
        "lesson_no": 1,
        "title_en": "Excuse me!",
        "title_zh": "对不起！",  # noqa: RUF001
        "roles": [{"key": "mr", "name_en": "MR", "name_zh": "先生"}],
        "turns": [{"key": "t1", "role_key": "mr", "text_en": "Hi", "start_ms": 0, "end_ms": 100}],
        "mask": {"top": 0.78, "bottom": 1.0},
    }
    r = await client.post("/api/v1/admin/lessons", json=create_body, headers=HEADERS)
    assert r.status_code == 200
    lesson_id = r.json()["id"]
    for payload in (
        {"title_en": None},
        {"title_zh": None},
        {"roles": None},
        {"turns": None},
        {"mask": None},
    ):
        r = await client.put(f"/api/v1/admin/lessons/{lesson_id}", json=payload, headers=HEADERS)
        assert r.status_code == 422
        assert r.json()["error"]["code"] == "LESSON_INVALID"


async def test_admin_align_empty_turns_generic_error_and_inconsistent_count(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(settings, "admin_password", ADMIN_PASSWORD)
    monkeypatch.setattr(settings, "video_dir", str(tmp_path / "video"))
    monkeypatch.setattr(settings, "admin_dir", str(tmp_path / "admin"))

    r = await client.post(
        "/api/v1/admin/lessons",
        json={"book": "nce1", "lesson_no": 2, "roles": [], "turns": []},
        headers=HEADERS,
    )
    assert r.status_code == 200
    empty_id = r.json()["id"]
    r = await client.put(
        f"/api/v1/admin/lessons/{empty_id}/video",
        content=b"fake-video",
        headers={**HEADERS, "Content-Type": "application/octet-stream"},
    )
    assert r.status_code == 200
    r = await client.post(f"/api/v1/admin/lessons/{empty_id}/align", headers=HEADERS)
    assert r.status_code == 200
    assert r.json()["align_warning"] == "no turns to align"

    create_body = {
        "book": "nce1",
        "lesson_no": 3,
        "title_en": "Align",
        "title_zh": "对齐",
        "roles": [{"key": "mr", "name_en": "MR", "name_zh": "先生"}],
        "turns": [{"key": "t1", "role_key": "mr", "text_en": "Hi", "start_ms": 0, "end_ms": 100}],
        "mask": {"top": 0.78, "bottom": 1.0},
    }
    r = await client.post("/api/v1/admin/lessons", json=create_body, headers=HEADERS)
    assert r.status_code == 200
    lesson_id = r.json()["id"]
    r = await client.put(
        f"/api/v1/admin/lessons/{lesson_id}/video",
        content=b"fake-video",
        headers={**HEADERS, "Content-Type": "application/octet-stream"},
    )
    assert r.status_code == 200

    async def _boom(*_args: Any, **_kwargs: Any) -> list[dict[str, Any]]:
        raise RuntimeError("align boom")

    monkeypatch.setattr(admin_api.video_alignment, "align_video_turns", _boom)
    r = await client.post(f"/api/v1/admin/lessons/{lesson_id}/align", headers=HEADERS)
    assert r.status_code == 200
    assert "align boom" in r.json()["align_warning"]

    async def _short(*_args: Any, **_kwargs: Any) -> list[dict[str, Any]]:
        return []

    monkeypatch.setattr(admin_api.video_alignment, "align_video_turns", _short)
    r = await client.post(f"/api/v1/admin/lessons/{lesson_id}/align", headers=HEADERS)
    assert r.status_code == 200
    assert r.json()["align_warning"] == "alignment returned inconsistent turn count"


# ====== video_alignment.py 分支 ======


def test_alignment_sample_and_similarity_edge_cases(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(va.sys, "byteorder", "big")
    assert len(va._to_samples(b"\x01\x00\x02\x00")) == 2
    monkeypatch.undo()

    orig_rms = va._rms_frames
    monkeypatch.setattr(va, "_rms_frames", lambda *_args: [])
    assert va.detect_speech_segments(b"\x00\x00" * 10) == []
    monkeypatch.setattr(va, "_rms_frames", orig_rms)

    quiet = array("h", [90]) * 1600
    assert va.detect_speech_segments(quiet.tobytes()) == []

    rising = _pcm(1000, [(100, 1000)])
    segs = va.detect_speech_segments(rising)
    assert len(segs) == 1 and segs[0][1] == 1000

    merged = va.detect_speech_segments(_pcm(900, [(100, 300), (380, 700)]))
    assert len(merged) == 1
    dropped = va.detect_speech_segments(_pcm(1000, [(100, 180), (400, 800)]))
    assert len(dropped) == 1

    assert va._pearson([1.0], [1.0]) == 0.0
    assert va._pearson([1.0, 2.0], [1.0]) == 0.0
    assert va._pearson([1.0, 1.0, 1.0], [1.0, 2.0, 3.0]) == 0.0
    assert va._pearson([1.0, 2.0, 3.0], [1.0, 2.0, 3.0]) == pytest.approx(1.0)

    assert va.detect_cycle_ms(b"") is None
    assert va.detect_cycle_ms(_pcm(500, [])) is None

    assert va._trim_to_first_cycle([], 100) == []
    assert va._trim_to_first_cycle([(0, 10)], 0) == [(0, 10)]

    with pytest.raises(va.VideoAlignmentError):
        va._split_by_weights([(100, 100)], _turns("one", "two"))
    tiny = va._split_by_weights([(0, 1)], _turns("a", "b", "c", "d", "e"))
    assert len(tiny) == 5
    assert all(e > s for s, e in tiny)

    assert va.assign_segments_to_turns([(0, 10)], []) == []
    with pytest.raises(va.VideoAlignmentError):
        va.assign_segments_to_turns([], _turns("one"))

    assert va.text_similarity("", "Hello") == 0.0
    assert va.text_similarity("Hello", "!!!") == 0.0
    assert va._dp_align(["a"], []) is None
    assert va._dp_align(["a"], ["a", "b"]) is None
    assert va._dp_align(["zzz", "zzz"], ["aaa", "bbb"]) is None

    dense = va._enforce_times([(0, 1000), (0, 100)], 2000)
    assert dense[0][1] < dense[1][0]
    tiny_times = va._enforce_times([(0, 1), (0, 1)], 1)
    assert len(tiny_times) == 2
    assert all(0 <= s < e <= 1 for s, e in tiny_times)


async def test_align_turns_edge_cases_and_transcriber_failure() -> None:
    assert await va.align_turns_in_pcm(_pcm(500, []), []) == []
    with pytest.raises(va.VideoAlignmentError):
        await va.align_turns_in_pcm(b"", _turns("Hi"), duration_ms=0)

    async def _bad_transcriber(_chunk: bytes) -> str:
        raise RuntimeError("asr failed")

    result = await va.align_turns_in_pcm(
        _pcm(1500, [(200, 600), (900, 1300)]),
        _turns("Excuse me"),
        transcriber=_bad_transcriber,
    )
    assert len(result) == 1
    assert 0 <= result[0]["start_ms"] < result[0]["end_ms"] <= 1500


def test_extract_pcm_branches(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    video = tmp_path / "v.mp4"
    video.write_bytes(b"x")

    def _run_ok(*_args: Any, **_kwargs: Any) -> SimpleNamespace:
        return SimpleNamespace(returncode=0, stdout=b"\x01\x02\x03", stderr=b"")

    monkeypatch.setattr(va.subprocess, "run", _run_ok)
    assert va._extract_pcm(video) == b"\x01\x02"

    def _run_fail(*_args: Any, **_kwargs: Any) -> SimpleNamespace:
        return SimpleNamespace(returncode=1, stdout=b"", stderr=b"first\nerror line\n")

    monkeypatch.setattr(va.subprocess, "run", _run_fail)
    with pytest.raises(va.VideoAlignmentError, match="error line"):
        va._extract_pcm(video)

    def _run_fail_empty(*_args: Any, **_kwargs: Any) -> SimpleNamespace:
        return SimpleNamespace(returncode=2, stdout=b"", stderr=b"")

    monkeypatch.setattr(va.subprocess, "run", _run_fail_empty)
    with pytest.raises(va.VideoAlignmentError, match="exit code 2"):
        va._extract_pcm(video)

    def _run_no_audio(*_args: Any, **_kwargs: Any) -> SimpleNamespace:
        return SimpleNamespace(returncode=0, stdout=b"", stderr=b"")

    monkeypatch.setattr(va.subprocess, "run", _run_no_audio)
    with pytest.raises(va.VideoAlignmentError, match="no audio track"):
        va._extract_pcm(video)

    def _run_missing(*_args: Any, **_kwargs: Any) -> Any:
        raise FileNotFoundError("ffmpeg")

    monkeypatch.setattr(va.subprocess, "run", _run_missing)
    with pytest.raises(va.VideoAlignmentError, match="not installed"):
        va._extract_pcm(video)

    def _run_timeout(*_args: Any, **_kwargs: Any) -> Any:
        raise subprocess.TimeoutExpired(cmd=["ffmpeg"], timeout=180)

    monkeypatch.setattr(va.subprocess, "run", _run_timeout)
    with pytest.raises(va.VideoAlignmentError, match="timed out"):
        va._extract_pcm(video)


async def test_auto_transcriber_branches(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "xunfei_app_id", "app")
    monkeypatch.setattr(settings, "xunfei_api_key", "key")
    monkeypatch.setattr(settings, "xunfei_api_secret", "secret")
    transcriber = va._auto_transcriber()
    assert transcriber is not None

    from app.services.xunfei_iat import XunfeiIatProvider

    async def _ok(self: Any, chunk: bytes, *, language: str = "en_us") -> str:
        return "hello"

    monkeypatch.setattr(XunfeiIatProvider, "transcribe", _ok)
    assert await transcriber(b"pcm") == "hello"

    async def _fail(self: Any, chunk: bytes, *, language: str = "en_us") -> str:
        raise RuntimeError("iat down")

    monkeypatch.setattr(XunfeiIatProvider, "transcribe", _fail)
    assert await transcriber(b"pcm") is None


async def test_align_video_turns_empty_turns_and_success(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    video = tmp_path / "v.mp4"
    video.write_bytes(b"x")
    assert await va.align_video_turns(video, []) == []

    pcm = _pcm(1500, [(200, 700), (900, 1400)])
    monkeypatch.setattr(va, "_extract_pcm", lambda _path: pcm)
    result = await va.align_video_turns(video, _turns("Excuse me"))
    assert len(result) == 1
    assert 0 <= result[0]["start_ms"] < result[0]["end_ms"] <= 1500

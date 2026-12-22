# ruff: noqa: RUF001
"""v4.0 管理端 API 测试: 登录鉴权、CRUD、上传、对齐、发布、管理页与静态挂载。"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.main import app
from app.models.db import User, VideoLesson, VideoProgress
from app.services import video_alignment

ADMIN_PASSWORD = "test-admin-pass"
HEADERS = {"X-Admin-Token": ADMIN_PASSWORD}


def _lesson_body(**overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "book": "nce1",
        "lesson_no": 1,
        "title_en": "Excuse me!",
        "title_zh": "对不起！",
        "roles": [
            {"key": "mr", "name_en": "MR", "name_zh": "先生"},
            {"key": "lady", "name_en": "LADY", "name_zh": "女士"},
        ],
        "turns": [
            {
                "key": "t1",
                "role_key": "mr",
                "text_en": "Excuse me!",
                "text_zh": "对不起。",
                "start_ms": 1000,
                "end_ms": 2000,
            },
            {
                "key": "t2",
                "role_key": "lady",
                "text_en": "Yes?",
                "text_zh": "怎么了？",
                "start_ms": 2500,
                "end_ms": 3200,
            },
        ],
        "mask": {"top": 0.78, "bottom": 1.0},
    }
    body.update(overrides)
    return body


@pytest.fixture
def admin_enabled(monkeypatch: pytest.MonkeyPatch) -> str:
    monkeypatch.setattr(settings, "admin_password", ADMIN_PASSWORD)
    return ADMIN_PASSWORD


@pytest.fixture
def media_dirs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    video_dir = tmp_path / "video"
    admin_dir = tmp_path / "admin"
    monkeypatch.setattr(settings, "video_dir", str(video_dir))
    monkeypatch.setattr(settings, "admin_dir", str(admin_dir))
    return tmp_path


# ====== 鉴权 ======


async def test_admin_disabled_when_password_unset(client: AsyncClient) -> None:
    r = await client.post("/api/v1/admin/login", json={"password": "anything"})
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "ADMIN_DISABLED"

    r = await client.get("/api/v1/admin/session")
    assert r.status_code == 200
    assert r.json() == {"authenticated": False}

    r = await client.get("/api/v1/admin/lessons")
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "ADMIN_UNAUTHORIZED"

    r = await client.get("/api/v1/admin/lessons", headers={"X-Admin-Token": ""})
    assert r.status_code == 401

    r = await client.post("/api/v1/admin/logout")
    assert r.status_code == 200
    assert r.json() == {"ok": True}


async def test_admin_login_cookie_session_token_and_logout(
    client: AsyncClient, admin_enabled: str
) -> None:
    r = await client.post("/api/v1/admin/login", json={"password": "wrong"})
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "ADMIN_UNAUTHORIZED"

    r = await client.post("/api/v1/admin/login", json={})
    assert r.status_code == 401

    r = await client.post("/api/v1/admin/login", json={"password": admin_enabled})
    assert r.status_code == 200
    assert r.json() == {"ok": True}
    set_cookie = r.headers.get("set-cookie", "")
    lowered = set_cookie.lower()
    assert "english_admin_session=" in set_cookie
    assert "httponly" in lowered
    assert "samesite=lax" in lowered
    assert "path=/" in lowered
    assert "max-age=604800" in lowered

    # httpx AsyncClient 自动保存 cookie -> session 为 true
    r = await client.get("/api/v1/admin/session")
    assert r.status_code == 200
    assert r.json() == {"authenticated": True}
    r = await client.get("/api/v1/admin/lessons")
    assert r.status_code == 200
    assert r.json() == {"lessons": []}

    # 无 cookie 客户端: 只靠 X-Admin-Token 也可访问
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://t") as bare:
        r = await bare.get("/api/v1/admin/lessons")
        assert r.status_code == 401
        r = await bare.get("/api/v1/admin/lessons", headers={"X-Admin-Token": "nope"})
        assert r.status_code == 401
        r = await bare.get("/api/v1/admin/lessons", headers={"X-Admin-Token": admin_enabled})
        assert r.status_code == 200
        r = await bare.get("/api/v1/admin/session", headers={"X-Admin-Token": admin_enabled})
        assert r.status_code == 200
        assert r.json() == {"authenticated": True}

    r = await client.post("/api/v1/admin/logout")
    assert r.status_code == 200
    assert r.json() == {"ok": True}
    r = await client.get("/api/v1/admin/session")
    assert r.status_code == 200
    assert r.json() == {"authenticated": False}
    r = await client.get("/api/v1/admin/lessons")
    assert r.status_code == 401


# ====== CRUD / 上传 / 发布 ======


async def test_admin_lesson_create_list_get_update_and_validation(
    client: AsyncClient, db: AsyncSession, admin_enabled: str, media_dirs: Path
) -> None:
    r = await client.post("/api/v1/admin/lessons", json=_lesson_body(), headers=HEADERS)
    assert r.status_code == 200, r.text
    created = r.json()
    lesson_id = created["id"]
    assert created["status"] == "draft"
    assert created["book"] == "nce1"
    assert created["lesson_no"] == 1
    assert created["title_en"] == "Excuse me!"
    assert created["title_zh"] == "对不起！"
    assert created["video_url"] == ""
    assert created["mask"] == {"top": 0.78, "bottom": 1.0}
    assert [t["key"] for t in created["turns"]] == ["t1", "t2"]
    assert "progress" not in created["turns"][0]
    assert created["turns"][0]["start_ms"] == 1000

    # 重复 book+lesson_no -> 409
    r = await client.post("/api/v1/admin/lessons", json=_lesson_body(), headers=HEADERS)
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "LESSON_EXISTS"

    # 列表含草稿与计数
    r = await client.get("/api/v1/admin/lessons", headers=HEADERS)
    assert r.status_code == 200
    lessons = r.json()["lessons"]
    assert len(lessons) == 1
    item = lessons[0]
    assert item["id"] == lesson_id
    assert item["status"] == "draft"
    assert item["turn_count"] == 2
    assert item["role_count"] == 2
    assert item["updated_at"]
    assert "roles" not in item

    # 详情
    r = await client.get(f"/api/v1/admin/lessons/{lesson_id}", headers=HEADERS)
    assert r.status_code == 200
    assert r.json()["id"] == lesson_id

    # 创建允许 turns 无 start/end -> 存 0/0
    body_no_times = _lesson_body(
        lesson_no=2,
        title_en="No times",
        turns=[{"key": "t1", "role_key": "mr", "text_en": "Hello", "text_zh": "你好"}],
    )
    r = await client.post("/api/v1/admin/lessons", json=body_no_times, headers=HEADERS)
    assert r.status_code == 200
    assert r.json()["turns"][0]["start_ms"] == 0
    assert r.json()["turns"][0]["end_ms"] == 0

    # PUT 只改标题: 其余保留
    r = await client.put(
        f"/api/v1/admin/lessons/{lesson_id}",
        json={"title_en": "Excuse me?", "title_zh": "打扰一下？"},
        headers=HEADERS,
    )
    assert r.status_code == 200
    updated = r.json()
    assert updated["title_en"] == "Excuse me?"
    assert updated["title_zh"] == "打扰一下？"
    assert len(updated["turns"]) == 2
    assert updated["mask"] == {"top": 0.78, "bottom": 1.0}

    # PUT 校验: 未知角色 / 非法时间 / 重复 key / 非法 mask
    r = await client.put(
        f"/api/v1/admin/lessons/{lesson_id}",
        json={
            "turns": [
                {"key": "t1", "role_key": "ghost", "text_en": "x", "start_ms": 0, "end_ms": 10}
            ]
        },
        headers=HEADERS,
    )
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "LESSON_INVALID"

    r = await client.put(
        f"/api/v1/admin/lessons/{lesson_id}",
        json={
            "turns": [
                {"key": "t1", "role_key": "mr", "text_en": "x", "start_ms": 100, "end_ms": 100}
            ]
        },
        headers=HEADERS,
    )
    assert r.status_code == 422

    r = await client.put(
        f"/api/v1/admin/lessons/{lesson_id}",
        json={
            "turns": [
                {"key": "t1", "role_key": "mr", "text_en": "a", "start_ms": 0, "end_ms": 100},
                {"key": "t1", "role_key": "lady", "text_en": "b", "start_ms": 200, "end_ms": 300},
            ]
        },
        headers=HEADERS,
    )
    assert r.status_code == 422

    r = await client.put(
        f"/api/v1/admin/lessons/{lesson_id}",
        json={"mask": {"top": 0.9, "bottom": 0.5}},
        headers=HEADERS,
    )
    assert r.status_code == 422

    # 改 roles 但不传 turns: 旧 turns 引用已删除角色 -> 422
    r = await client.put(
        f"/api/v1/admin/lessons/{lesson_id}",
        json={"roles": [{"key": "lady", "name_en": "LADY", "name_zh": "女士"}]},
        headers=HEADERS,
    )
    assert r.status_code == 422

    # 合法 PUT 替换 turns + mask
    new_turns = [
        {
            "key": "t1",
            "role_key": "lady",
            "text_en": "Hello",
            "text_zh": "你好",
            "start_ms": 500,
            "end_ms": 900,
        }
    ]
    r = await client.put(
        f"/api/v1/admin/lessons/{lesson_id}",
        json={"turns": new_turns, "mask": {"top": 0.7, "bottom": 0.95}},
        headers=HEADERS,
    )
    assert r.status_code == 200
    assert r.json()["turns"] == new_turns
    assert r.json()["mask"] == {"top": 0.7, "bottom": 0.95}

    # PUT 缺省时间 -> 422 (编辑时 turns 必须带合法时间)
    r = await client.put(
        f"/api/v1/admin/lessons/{lesson_id}",
        json={"turns": [{"key": "t1", "role_key": "lady", "text_en": "Hi"}]},
        headers=HEADERS,
    )
    assert r.status_code == 422

    # 不存在的课程 -> 404
    r = await client.get("/api/v1/admin/lessons/does-not-exist", headers=HEADERS)
    assert r.status_code == 404


async def test_admin_upload_video_publish_unpublish_delete(
    client: AsyncClient, db: AsyncSession, admin_enabled: str, media_dirs: Path
) -> None:
    r = await client.post("/api/v1/admin/lessons", json=_lesson_body(), headers=HEADERS)
    assert r.status_code == 200
    lesson_id = r.json()["id"]

    # 发布校验: 没有 video_path -> 400 LESSON_INVALID
    r = await client.post(f"/api/v1/admin/lessons/{lesson_id}/publish", headers=HEADERS)
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "LESSON_INVALID"

    # 空视频体 -> 400
    r = await client.put(
        f"/api/v1/admin/lessons/{lesson_id}/video?filename=lesson1.mp4",
        content=b"",
        headers={**HEADERS, "Content-Type": "application/octet-stream"},
    )
    assert r.status_code == 400

    # 上传视频 -> 保存并返回完整详情 (绝对 video_url)
    video_bytes = b"\x00\x00\x00\x18ftypmp42fake-video-bytes"
    r = await client.put(
        f"/api/v1/admin/lessons/{lesson_id}/video?filename=lesson1.mp4",
        content=video_bytes,
        headers={**HEADERS, "Content-Type": "application/octet-stream"},
    )
    assert r.status_code == 200, r.text
    uploaded = r.json()
    assert uploaded["video_url"] == f"http://t/static/video/{lesson_id}/source.mp4"
    saved = media_dirs / "video" / lesson_id / "source.mp4"
    assert saved.read_bytes() == video_bytes

    # 静态挂载 /static/video 能直出刚上传的视频
    r = await client.get(f"/static/video/{lesson_id}/source.mp4")
    assert r.status_code == 200
    assert r.content == video_bytes

    # 发布前校验: 某轮 text_en 空 / 时间非法 -> 400 LESSON_INVALID
    r = await client.post(
        "/api/v1/admin/lessons",
        json=_lesson_body(
            lesson_no=9,
            turns=[
                {
                    "key": "t1",
                    "role_key": "mr",
                    "text_en": "  ",
                    "text_zh": "空",
                    "start_ms": 100,
                    "end_ms": 200,
                }
            ],
        ),
        headers=HEADERS,
    )
    assert r.status_code == 200
    bad_id = r.json()["id"]
    r = await client.put(
        f"/api/v1/admin/lessons/{bad_id}/video",
        content=b"video",
        headers={**HEADERS, "Content-Type": "application/octet-stream"},
    )
    assert r.status_code == 200
    r = await client.post(f"/api/v1/admin/lessons/{bad_id}/publish", headers=HEADERS)
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "LESSON_INVALID"

    # 正课发布 -> published; 学习端可见
    r = await client.post(f"/api/v1/admin/lessons/{lesson_id}/publish", headers=HEADERS)
    assert r.status_code == 200
    assert r.json()["status"] == "published"
    r = await client.get("/api/v1/video/lessons?device_id=dev-pub")
    assert [x["id"] for x in r.json()["lessons"]] == [lesson_id]

    # 下架 -> draft; 学习端详情 404
    r = await client.post(f"/api/v1/admin/lessons/{lesson_id}/unpublish", headers=HEADERS)
    assert r.status_code == 200
    assert r.json()["status"] == "draft"
    r = await client.get(f"/api/v1/video/lessons/{lesson_id}?device_id=dev-pub")
    assert r.status_code == 404

    # 删除课程连带删进度
    owner = User(device_id="progress-owner")
    db.add(owner)
    await db.flush()
    db.add(
        VideoProgress(
            user_id=owner.id,
            lesson_id=lesson_id,
            turn_key="t1",
            mode="follow",
            attempts=1,
            best_score=80.0,
            last_score=80.0,
            hints_used=0,
        )
    )
    await db.commit()
    r = await client.delete(f"/api/v1/admin/lessons/{lesson_id}", headers=HEADERS)
    assert r.status_code == 200
    assert r.json() == {"deleted": True}
    db.expire_all()
    assert (
        await db.execute(select(func.count()).select_from(VideoLesson))
    ).scalar_one() == 1  # 只剩 bad_id
    assert (
        await db.execute(
            select(func.count())
            .select_from(VideoProgress)
            .where(VideoProgress.lesson_id == lesson_id)
        )
    ).scalar_one() == 0
    r = await client.delete(f"/api/v1/admin/lessons/{lesson_id}", headers=HEADERS)
    assert r.status_code == 404


# ====== 自动对齐接口 ======


async def test_admin_align_video_required_and_failure_warning(
    client: AsyncClient, admin_enabled: str, media_dirs: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    r = await client.post("/api/v1/admin/lessons", json=_lesson_body(), headers=HEADERS)
    lesson_id = r.json()["id"]

    # 无视频 -> 400 VIDEO_REQUIRED
    r = await client.post(f"/api/v1/admin/lessons/{lesson_id}/align", headers=HEADERS)
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "VIDEO_REQUIRED"

    # 上传视频
    r = await client.put(
        f"/api/v1/admin/lessons/{lesson_id}/video",
        content=b"fake-video",
        headers={**HEADERS, "Content-Type": "application/octet-stream"},
    )
    assert r.status_code == 200

    # 对齐失败: 始终 200, 保留原时间, 带 align_warning
    async def _boom(path: Path, turns: list[dict[str, Any]], **kwargs: Any) -> list[dict[str, Any]]:
        raise video_alignment.VideoAlignmentError("ffmpeg is not installed")

    monkeypatch.setattr(video_alignment, "align_video_turns", _boom)
    r = await client.post(f"/api/v1/admin/lessons/{lesson_id}/align", headers=HEADERS)
    assert r.status_code == 200
    body = r.json()
    assert body["align_warning"] == "ffmpeg is not installed"
    assert body["turns"][0]["start_ms"] == 1000
    assert body["turns"][0]["end_ms"] == 2000

    # 对齐成功: 回写 start/end, 不返回 align_warning
    captured: dict[str, Any] = {}

    async def _ok(path: Path, turns: list[dict[str, Any]], **kwargs: Any) -> list[dict[str, Any]]:
        captured["path"] = Path(path)
        captured["turns"] = turns
        out = []
        for idx, turn in enumerate(turns):
            out.append({**turn, "start_ms": 100 + idx * 1000, "end_ms": 600 + idx * 1000})
        return out

    monkeypatch.setattr(video_alignment, "align_video_turns", _ok)
    r = await client.post(f"/api/v1/admin/lessons/{lesson_id}/align", headers=HEADERS)
    assert r.status_code == 200
    body = r.json()
    assert "align_warning" not in body
    assert captured["path"] == media_dirs / "video" / lesson_id / "source.mp4"
    assert [t["key"] for t in captured["turns"]] == ["t1", "t2"]
    assert [t["start_ms"] for t in body["turns"]] == [100, 1100]
    assert [t["end_ms"] for t in body["turns"]] == [600, 1600]

    # 落库后再取详情确认
    r = await client.get(f"/api/v1/admin/lessons/{lesson_id}", headers=HEADERS)
    assert r.json()["turns"][0]["start_ms"] == 100
    assert r.json()["turns"][1]["end_ms"] == 1600


# ====== 管理页与静态资源挂载 ======


async def test_admin_page_and_static_missing_dirs_do_not_500(
    client: AsyncClient, media_dirs: Path
) -> None:
    r = await client.get("/admin")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "ADMIN_UI_NOT_FOUND"
    r = await client.get("/admin/")
    assert r.status_code == 404
    r = await client.get("/admin/static/app.js")
    assert r.status_code == 404
    r = await client.get("/static/video/nope/source.mp4")
    assert r.status_code == 404


async def test_admin_page_and_static_served_from_configured_dir(
    client: AsyncClient, media_dirs: Path
) -> None:
    admin_dir = media_dirs / "admin"
    (admin_dir / "static").mkdir(parents=True)
    (admin_dir / "index.html").write_text("<!doctype html><title>Admin</title>", encoding="utf-8")
    (admin_dir / "static" / "app.js").write_text("console.log('ok');", encoding="utf-8")

    r = await client.get("/admin")
    assert r.status_code == 200
    assert "<title>Admin</title>" in r.text
    assert "text/html" in r.headers.get("content-type", "")
    r = await client.get("/admin/")
    assert r.status_code == 200
    assert "<title>Admin</title>" in r.text

    r = await client.get("/admin/static/app.js")
    assert r.status_code == 200
    assert r.text == "console.log('ok');"
    r = await client.get("/admin/static/nope.js")
    assert r.status_code == 404
    # 路径穿越不外泄
    r = await client.get("/admin/static/../../index.html")
    assert r.status_code == 404

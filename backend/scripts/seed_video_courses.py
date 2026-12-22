"""把 backend/data/video_courses 下的两课脚本 + data/ 里的视频导入线上管理端.

用法（在仓库根目录）:
    python3 backend/scripts/seed_video_courses.py \
        --base-url http://118.89.58.84:5173/api/v1 \
        --admin-token "$ADMIN_PASSWORD" \
        --video-map "1=data/lesson-1-1.mp4,3=data/lesson1-3.mp4"

幂等：按 (book, lesson_no) 找已有课程，有则覆盖脚本与视频再发布。
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = ROOT / "backend" / "data" / "video_courses"


def request(
    base_url: str,
    method: str,
    path: str,
    token: str,
    body: bytes | None = None,
    content_type: str = "application/json",
) -> dict:
    url = base_url.rstrip("/") + path
    req = urllib.request.Request(url, data=body, method=method)
    req.add_header("X-Admin-Token", token)
    if body is not None:
        req.add_header("Content-Type", content_type)
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:  # noqa: S310
            raw = resp.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise SystemExit(f"{method} {path} -> HTTP {exc.code}: {detail}") from exc
    if not raw:
        return {}
    return json.loads(raw)


def parse_video_map(raw: str) -> dict[int, Path]:
    out: dict[int, Path] = {}
    for item in raw.split(","):
        if not item.strip():
            continue
        key, _, value = item.partition("=")
        out[int(key.strip())] = (ROOT / value.strip()).resolve()
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:5173/api/v1")
    parser.add_argument("--admin-token", required=True)
    parser.add_argument(
        "--video-map",
        default="1=data/lesson-1-1.mp4,3=data/lesson1-3.mp4",
        help="课号=本地视频路径，逗号分隔",
    )
    parser.add_argument("--scripts-dir", default=str(SCRIPTS_DIR))
    args = parser.parse_args()

    videos = parse_video_map(args.video_map)
    scripts = sorted(Path(args.scripts_dir).glob("*.json"))
    if not scripts:
        raise SystemExit(f"no lesson scripts under {args.scripts_dir}")

    existing = {
        (row["book"], int(row["lesson_no"])): row
        for row in request(args.base_url, "GET", "/admin/lessons", args.admin_token)[
            "lessons"
        ]
    }

    for script_path in scripts:
        payload = json.loads(script_path.read_text(encoding="utf-8"))
        book = payload["book"]
        lesson_no = int(payload["lesson_no"])
        video = videos.get(lesson_no)
        if video is None or not video.is_file():
            raise SystemExit(f"missing video for lesson {lesson_no}: {video}")
        key = (book, lesson_no)
        if key in existing:
            lesson_id = existing[key]["id"]
            request(
                args.base_url,
                "PUT",
                f"/admin/lessons/{lesson_id}",
                args.admin_token,
                json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            )
            action = "updated"
        else:
            detail = request(
                args.base_url,
                "POST",
                "/admin/lessons",
                args.admin_token,
                json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            )
            lesson_id = detail["id"]
            action = "created"
        request(
            args.base_url,
            "PUT",
            f"/admin/lessons/{lesson_id}/video?filename={video.name}",
            args.admin_token,
            video.read_bytes(),
            content_type="application/octet-stream",
        )
        detail = request(
            args.base_url, "POST", f"/admin/lessons/{lesson_id}/publish", args.admin_token
        )
        print(
            f"{action} {book} lesson {lesson_no}: id={lesson_id} "
            f"turns={len(detail.get('turns', []))} status={detail.get('status')}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())

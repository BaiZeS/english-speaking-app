#!/usr/bin/env python3
"""清洗脚本自检：输出每轮时间/时长/文本，并校验结构、时间区间与（可选）音频能量。

用法：
    python3 data/clean/verify_video_courses.py
    python3 data/clean/verify_video_courses.py --audio-dir .dsh/scratch/fd06175d/probe

--audio-dir 下放 l1.wav / l3.wav（16k mono）时，额外检查每轮起止点前后的口播能量；
不传则只做结构与时间校验。脚本不依赖第三方库（标准库 + 可选 wave/numpy）。
"""
from __future__ import annotations

import argparse
import json
import sys
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COURSES = [
    ("nce1_lesson1.json", "l1"),
    ("nce1_lesson3.json", "l3"),
]
# 视频第一遍必须结束在第二遍开始之前（由音频自相关/字幕抽查得到）
FIRST_COPY_LIMIT_MS = {"nce1_lesson1.json": 27500, "nce1_lesson3.json": 49500}
VIDEO_DURATION_MS = {"nce1_lesson1.json": 55800, "nce1_lesson3.json": 101560}


def load(path: Path):
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def check_course(fname: str, doc: dict) -> list[str]:
    errors: list[str] = []
    for k in ("book", "lesson_no", "title_en", "title_zh", "roles", "turns", "mask"):
        if k not in doc:
            errors.append(f"missing top-level key {k}")
    roles = doc.get("roles") or []
    role_keys = [r.get("key") for r in roles]
    if len(role_keys) != len(set(role_keys)):
        errors.append("duplicate role keys")
    for r in roles:
        for k in ("key", "name_en", "name_zh"):
            if not r.get(k):
                errors.append(f"role missing {k}: {r}")
    turns = doc.get("turns") or []
    keys = [t.get("key") for t in turns]
    if len(keys) != len(set(keys)):
        errors.append("duplicate turn keys")
    mask = doc.get("mask") or {}
    top, bottom = mask.get("top"), mask.get("bottom")
    if not (isinstance(top, (int, float)) and isinstance(bottom, (int, float)) and 0 <= top < bottom <= 1):
        errors.append(f"invalid mask: {mask}")
    prev_end = -1
    limit = FIRST_COPY_LIMIT_MS.get(fname, VIDEO_DURATION_MS.get(fname, 10**9))
    for i, t in enumerate(turns):
        if t.get("key") != f"t{i + 1}":
            errors.append(f"turn order/key mismatch at index {i}: {t.get('key')}")
        if t.get("role_key") not in role_keys:
            errors.append(f"{t.get('key')}: unknown role_key {t.get('role_key')}")
        for k in ("text_en", "text_zh"):
            if not (t.get(k) or "").strip():
                errors.append(f"{t.get('key')}: empty {k}")
        s, e = t.get("start_ms"), t.get("end_ms")
        if not (isinstance(s, int) and isinstance(e, int) and 0 <= s < e):
            errors.append(f"{t.get('key')}: bad interval {s}-{e}")
            continue
        if s < prev_end:
            errors.append(f"{t.get('key')}: overlaps previous turn ({s} < {prev_end})")
        if e > limit:
            errors.append(f"{t.get('key')}: end_ms {e} exceeds first-copy limit {limit}")
        prev_end = e
    return errors


def rms_db(samples, sr: int, a_ms: int, b_ms: int, win_ms: int = 20) -> float:
    try:
        import numpy as np
    except Exception:
        return float("nan")
    a, b = max(0, int(a_ms * sr / 1000)), min(len(samples), int(b_ms * sr / 1000))
    if b <= a:
        return float("-inf")
    seg = samples[a:b]
    w = max(1, int(sr * win_ms / 1000))
    vals = []
    for i in range(0, len(seg) - w + 1, max(1, w // 2)):
        chunk = seg[i : i + w]
        vals.append(float(np.sqrt(np.mean(chunk * chunk) + 1e-12)))
    return 20 * float(np.log10(max(vals) + 1e-9)) if vals else float("-inf")


def audio_check(doc: dict, wav_path: Path) -> None:
    try:
        import numpy as np
    except Exception:
        print("  [audio] numpy unavailable, skipped")
        return
    with wave.open(str(wav_path)) as wf:
        sr = wf.getframerate()
        raw = wf.readframes(wf.getnframes())
    x = np.frombuffer(raw, dtype=np.int16).astype("float32") / 32768.0
    print(f"  [audio] {wav_path.name}: sr={sr}, dur={len(x)/sr:.3f}s, peak={abs(20*np.log10(max(1e-9, float(np.max(np.abs(x)))))):.1f}dBFS")
    turns = doc["turns"]
    for i, t in enumerate(turns):
        s, e = t["start_ms"], t["end_ms"]
        prev_e = turns[i - 1]["end_ms"] if i else 0
        next_s = turns[i + 1]["start_ms"] if i + 1 < len(turns) else e + 500
        seg_db = rms_db(x, sr, s, e)
        pre_db = rms_db(x, sr, max(prev_e, s - 300), s)
        post_db = rms_db(x, sr, e, min(next_s, e + 300))
        onset_db = rms_db(x, sr, s, min(e, s + 120))
        offset_db = rms_db(x, sr, max(s, e - 120), e)
        gap_ms = (next_s - e) if i + 1 < len(turns) else 0
        print(
            f"  {t['key']:>3} {s:>6}-{e:>6}ms ({e-s:>5}ms) gap_after={gap_ms:>5}ms | "
            f"onset={onset_db:5.1f} body={seg_db:5.1f} offset={offset_db:5.1f} pre-gap={pre_db:5.1f} post-gap={post_db:5.1f} dB | "
            f"{t['role_key']}: {t['text_en']}"
        )


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--audio-dir", default="", help="directory containing l1.wav and l3.wav")
    args = ap.parse_args()
    base = ROOT / "backend" / "data" / "video_courses"
    ok = True
    for fname, wavname in COURSES:
        path = base / fname
        doc = load(path)
        print(f"=== {fname} | {doc['book']} Lesson {doc['lesson_no']} | {doc['title_en']} / {doc['title_zh']}")
        print(f"    roles: " + ", ".join(f"{r['key']}={r['name_en']}/{r['name_zh']}" for r in doc["roles"]))
        print(f"    mask: {doc['mask']} | turns: {len(doc['turns'])}")
        for i, t in enumerate(doc["turns"], 1):
            print(
                f"  {t['key']:>3} [{t['role_key']:>9}] {t['start_ms']:>5}-{t['end_ms']:>5}ms "
                f"({t['end_ms']-t['start_ms']:>4}ms, {t['start_ms']/1000:.2f}-{t['end_ms']/1000:.2f}s) "
                f"{t['text_en']} / {t['text_zh']}"
            )
        errs = check_course(fname, doc)
        if errs:
            ok = False
            print("  [verify] ERRORS:")
            for e in errs:
                print("   -", e)
        else:
            print("  [verify] structure/time checks OK")
        if args.audio_dir:
            wav = Path(args.audio_dir) / f"{wavname}.wav"
            if wav.exists():
                audio_check(doc, wav)
            else:
                print(f"  [audio] {wav} not found, skipped")
        print()
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

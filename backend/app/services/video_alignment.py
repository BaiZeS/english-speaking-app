"""视频课自动对齐 (ffmpeg 抽音轨 + 能量 VAD + 可选讯飞 IAT 文本对齐)。

输入: 视频绝对路径 + turns (含 text_en); 输出: 每轮 start_ms/end_ms, 升序不重叠,
夹紧在视频时长内。无 ASR 凭据时退化为「语音段 -> 轮次」的顺序分组, 仍能给出
尽力而为的结果供管理页人工修正。视频里完整重复两遍时只保留第一遍。
"""

from __future__ import annotations

import asyncio
import math
import re
import subprocess
import sys
from array import array
from collections.abc import Awaitable, Callable
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

from loguru import logger

from app.config import settings

SAMPLE_RATE = 16000
BYTES_PER_MS = SAMPLE_RATE * 2 // 1000  # 32
FRAME_MS = 20
FRAME_SAMPLES = SAMPLE_RATE * FRAME_MS // 1000  # 320
MIN_SPEECH_MS = 150
MIN_SILENCE_MS = 180
TURN_GAP_MS = 100
CYCLE_ENV_MS = 50

_WORD_RE = re.compile(r"[a-z0-9']+")


class VideoAlignmentError(RuntimeError):
    """对齐失败 (无 ffmpeg / 无音轨 / 无语音等); 路由保留原时间并返回 align_warning。"""


def pcm_duration_ms(pcm: bytes) -> int:
    return int(round(len(pcm) / (SAMPLE_RATE * 2) * 1000))


def _to_samples(pcm: bytes) -> array:
    even = len(pcm) - (len(pcm) % 2)
    samples = array("h")
    samples.frombytes(pcm[:even])
    if sys.byteorder == "big":
        samples.byteswap()
    return samples


def _rms_frames(samples: array, frame_samples: int) -> list[float]:
    frames: list[float] = []
    for i in range(0, len(samples), frame_samples):
        chunk = samples[i : i + frame_samples]
        if not chunk:
            break
        total = 0
        for value in chunk:
            total += value * value
        frames.append(math.sqrt(total / len(chunk)))
    return frames


def detect_speech_segments(pcm: bytes, *, frame_ms: int = FRAME_MS) -> list[tuple[int, int]]:
    """能量 VAD: 返回按时间升序的语音段 (毫秒), 合并短停顿、丢弃过短噪声。"""
    samples = _to_samples(pcm)
    if not samples:
        return []
    frame_samples = max(1, SAMPLE_RATE * frame_ms // 1000)
    rms = _rms_frames(samples, frame_samples)
    if not rms:
        return []
    duration_ms = int(round(len(samples) * 1000 / SAMPLE_RATE))
    ordered = sorted(rms)
    n = len(ordered)
    floor = ordered[int(0.1 * (n - 1))]
    high = ordered[int(0.95 * (n - 1))]
    if high < 80.0:
        return []
    threshold = max(floor * 2.5, high * 0.12, 100.0)
    voiced = [value >= threshold for value in rms]
    runs: list[list[int]] = []
    start: int | None = None
    for idx, flag in enumerate(voiced):
        if flag and start is None:
            start = idx
        elif not flag and start is not None:
            runs.append([start, idx - 1])
            start = None
    if start is not None:
        runs.append([start, len(voiced) - 1])
    if not runs:
        return []
    max_gap_frames = max(1, int(round(MIN_SILENCE_MS / frame_ms)))
    merged: list[list[int]] = [runs[0]]
    for s, e in runs[1:]:
        if s - merged[-1][1] - 1 <= max_gap_frames:
            merged[-1][1] = e
        else:
            merged.append([s, e])
    min_frames = max(1, int(round(MIN_SPEECH_MS / frame_ms)))
    segments: list[tuple[int, int]] = []
    for s, e in merged:
        if e - s + 1 < min_frames:
            continue
        start_ms = s * frame_ms
        end_ms = min(duration_ms, (e + 1) * frame_ms)
        if end_ms > start_ms:
            segments.append((start_ms, end_ms))
    return segments


def _pearson(a: list[float], b: list[float]) -> float:
    n = len(a)
    if n < 2 or len(b) != n:
        return 0.0
    mean_a = sum(a) / n
    mean_b = sum(b) / n
    num = 0.0
    da = 0.0
    db = 0.0
    for x, y in zip(a, b):
        dx = x - mean_a
        dy = y - mean_b
        num += dx * dy
        da += dx * dx
        db += dy * dy
    if da <= 1e-9 or db <= 1e-9:
        return 0.0
    return num / math.sqrt(da * db)


def detect_cycle_ms(pcm: bytes) -> int | None:
    """检测视频重复播放的周期长度 (毫秒); 无显著重复返回 None。"""
    samples = _to_samples(pcm)
    if not samples:
        return None
    env_samples = SAMPLE_RATE * CYCLE_ENV_MS // 1000
    env = _rms_frames(samples, env_samples)
    n = len(env)
    if n < 20:
        return None
    min_lag = max(4, int(round(n * 0.3)))
    max_lag = int(round(n * 0.7))
    if max_lag <= min_lag:
        return None
    best_corr = -2.0
    best_lag: int | None = None
    for lag in range(min_lag, max_lag + 1):
        overlap = n - lag
        # 重复播放的周期应覆盖约一半时长 (片头/片尾可略有偏移);
        # 只拿很短的重叠窗口做相关容易把两句节奏相似的语音误判成重复。
        if overlap < 0.8 * lag:
            continue
        corr = _pearson(env[:overlap], env[lag:])
        if corr > best_corr:
            best_corr = corr
            best_lag = lag
    if best_lag is None or best_corr < 0.75:
        return None
    return best_lag * CYCLE_ENV_MS


def _trim_to_first_cycle(
    segments: list[tuple[int, int]], cycle_ms: int
) -> list[tuple[int, int]]:
    if not segments or cycle_ms <= 0:
        return list(segments)
    cycle_end = segments[0][0] + cycle_ms
    trimmed: list[tuple[int, int]] = []
    for s, e in segments:
        if s >= cycle_end - 100:
            continue
        trimmed.append((s, min(e, cycle_end)))
    return trimmed or list(segments)


def _split_by_weights(
    segments: list[tuple[int, int]], turns: list[dict[str, Any]]
) -> list[tuple[int, int]]:
    weights = [max(1, len(str(t.get("text_en") or "").split())) for t in turns]
    total_w = sum(weights) or 1
    durations = [e - s for s, e in segments]
    total_speech = sum(durations)
    if total_speech <= 0:
        raise VideoAlignmentError("no speech duration to split")
    cum: list[tuple[int, int]] = []
    acc = 0
    for d in durations:
        cum.append((acc, acc + d))
        acc += d

    def start_at(c: float) -> int:
        for (s, _e), (cs, ce) in zip(segments, cum):
            if ce > c:
                return int(round(s + (c - cs)))
        return int(segments[-1][1])

    def end_at(c: float) -> int:
        for (s, e), (cs, ce) in zip(segments, cum):
            if ce >= c:
                return int(round(s + min(c - cs, e - s)))
        return int(segments[-1][1])

    bounds = [0.0]
    accw = 0
    for w in weights[:-1]:
        accw += w
        bounds.append(total_speech * accw / total_w)
    bounds.append(float(total_speech))
    times: list[tuple[int, int]] = []
    for i in range(len(turns)):
        s = start_at(bounds[i])
        e = end_at(bounds[i + 1])
        if e <= s:
            e = s + 1
        times.append((s, e))
    return times


def assign_segments_to_turns(
    segments: list[tuple[int, int]], turns: list[dict[str, Any]]
) -> list[tuple[int, int]]:
    """把语音段按顺序分给 turns: 段多按最大间隙切分, 段少按台词长度比例拆。"""
    n = len(turns)
    if n == 0:
        return []
    if not segments:
        raise VideoAlignmentError("no speech segments to assign")
    if len(segments) == n:
        return [(int(s), int(e)) for s, e in segments]
    if len(segments) > n:
        gaps = [
            (segments[i + 1][0] - segments[i][1], i)
            for i in range(len(segments) - 1)
        ]
        split_after = sorted(
            idx for _, idx in sorted(gaps, key=lambda item: (-item[0], item[1]))[: n - 1]
        )
        groups: list[tuple[int, int]] = []
        start = 0
        for idx in split_after:
            groups.append((segments[start][0], segments[idx][1]))
            start = idx + 1
        groups.append((segments[start][0], segments[-1][1]))
        return [(int(s), int(e)) for s, e in groups]
    return _split_by_weights(segments, turns)


def _norm_words(text: str) -> list[str]:
    return _WORD_RE.findall(text.lower())


def text_similarity(recognized: str, reference: str) -> float:
    a = _norm_words(recognized)
    b = _norm_words(reference)
    if not a or not b:
        return 0.0
    sequence = SequenceMatcher(None, a, b).ratio()
    set_a = set(a)
    set_b = set(b)
    common = len(set_a & set_b)
    recall = common / max(1, len(set_b))
    precision = common / max(1, len(set_a))
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    return 0.6 * f1 + 0.4 * sequence


def _dp_align(
    texts: list[str], turn_texts: list[str]
) -> list[tuple[int, int]] | None:
    """动态规划: 把有序语音段划分为 N 组 (可跳过段), 最大化与各轮台词的相似度。"""
    seg_count = len(texts)
    turn_count = len(turn_texts)
    if turn_count == 0 or seg_count < turn_count:
        return None
    neg = -1e9
    dp = [[neg] * (seg_count + 1) for _ in range(turn_count + 1)]
    back: list[list[tuple[int, int] | None]] = [
        [None] * (seg_count + 1) for _ in range(turn_count + 1)
    ]
    for j in range(1, seg_count + 1):
        best = neg
        best_i = 0
        for i in range(0, j):
            group = " ".join(t for t in texts[i:j] if t).strip()
            sim = text_similarity(group, turn_texts[0]) if group else 0.0
            if sim > best:
                best = sim
                best_i = i
        dp[1][j] = best
        back[1][j] = (best_i, 0)
    for k in range(2, turn_count + 1):
        prev_best = [neg] * (seg_count + 1)
        prev_arg = [0] * (seg_count + 1)
        best = neg
        arg = 0
        for i in range(0, seg_count + 1):
            if dp[k - 1][i] > best:
                best = dp[k - 1][i]
                arg = i
            prev_best[i] = best
            prev_arg[i] = arg
        for j in range(k, seg_count + 1):
            bestv = neg
            best_pair: tuple[int, int] | None = None
            for i in range(k - 1, j):
                if prev_best[i] <= neg / 2:
                    continue
                group = " ".join(t for t in texts[i:j] if t).strip()
                sim = text_similarity(group, turn_texts[k - 1]) if group else 0.0
                val = prev_best[i] + sim
                if val > bestv:
                    bestv = val
                    best_pair = (i, prev_arg[i])
            if best_pair is not None:
                dp[k][j] = bestv
                back[k][j] = best_pair
    best_total = neg
    best_j: int | None = None
    for j in range(turn_count, seg_count + 1):
        if dp[turn_count][j] > best_total:
            best_total = dp[turn_count][j]
            best_j = j
    if best_j is None or best_total <= 0:
        return None
    groups: list[tuple[int, int]] = []
    k = turn_count
    j = best_j
    while k >= 1:
        entry = back[k][j]
        if entry is None:
            return None
        i, prev_j = entry
        if i < 0 or i >= j:
            return None
        groups.append((i, j))
        j = prev_j
        k -= 1
    groups.reverse()
    return groups


def _enforce_times(
    times: list[tuple[int, int]], duration_ms: int, *, gap_ms: int = TURN_GAP_MS
) -> list[tuple[int, int]]:
    dur = max(1, int(duration_ms))
    out: list[list[int]] = []
    for s, e in times:
        s = max(0, min(int(s), dur - 1))
        e = max(s + 1, min(int(e), dur))
        out.append([s, e])
    n = len(out)
    for i in range(n - 1):
        s, e = out[i]
        ns, ne = out[i + 1]
        if e > ns - gap_ms:
            max_end = ns - gap_ms
            if max_end >= s + 1:
                e = max_end
                out[i][1] = e
            else:
                min_start = e + gap_ms
                if min_start < ne:
                    ns = min_start
                    out[i + 1][0] = ns
                else:
                    ns = min(dur - 1, e + 1)
                    out[i + 1][0] = ns
                    if ne <= ns:
                        ne = min(dur, ns + 1)
                        out[i + 1][1] = ne
        if out[i][1] <= out[i][0]:
            out[i][1] = min(dur, out[i][0] + 1)
        if out[i + 1][0] <= out[i][1]:
            out[i + 1][0] = min(dur - 1, out[i][1] + 1)
            if out[i + 1][1] <= out[i + 1][0]:
                out[i + 1][1] = min(dur, out[i + 1][0] + 1)
    for pair in out:
        pair[0] = max(0, min(pair[0], dur - 1))
        pair[1] = max(pair[0] + 1, min(pair[1], dur))
    return [(s, e) for s, e in out]


async def align_turns_in_pcm(
    pcm: bytes,
    turns: list[dict[str, Any]],
    *,
    duration_ms: int | None = None,
    transcriber: Callable[[bytes], Awaitable[str | None]] | None = None,
) -> list[dict[str, Any]]:
    """对齐核心: 可在测试中直接喂 PCM + 假 transcriber, 不依赖 ffmpeg。"""
    if not turns:
        return []
    dur = int(duration_ms) if duration_ms is not None else pcm_duration_ms(pcm)
    if dur <= 0:
        raise VideoAlignmentError("video has no audio duration")
    segments = detect_speech_segments(pcm)
    if not segments:
        raise VideoAlignmentError("no speech detected in video audio")
    cycle_ms = detect_cycle_ms(pcm)
    if cycle_ms:
        segments = _trim_to_first_cycle(segments, cycle_ms)
    if not segments:
        raise VideoAlignmentError("no speech detected in first cycle")
    times: list[tuple[int, int]] | None = None
    if transcriber is not None and len(segments) >= len(turns):
        texts: list[str] = []
        for s, e in segments:
            chunk = pcm[s * BYTES_PER_MS : e * BYTES_PER_MS]
            try:
                text = await transcriber(chunk)
            except Exception as exc:  # noqa: BLE001 - 单段转写失败退化为无语义对齐
                logger.warning("video alignment transcribe failed: {}", exc)
                text = None
            texts.append((text or "").strip())
        if any(texts):
            groups = _dp_align(texts, [str(t.get("text_en") or "") for t in turns])
            if groups:
                times = [(segments[i][0], segments[j - 1][1]) for i, j in groups]
    if times is None:
        times = assign_segments_to_turns(segments, turns)
    times = _enforce_times(times, dur)
    return [
        {**turn, "start_ms": int(s), "end_ms": int(e)}
        for turn, (s, e) in zip(turns, times, strict=True)
    ]


def _extract_pcm(video_path: Path) -> bytes:
    cmd = [
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-i",
        str(video_path),
        "-vn",
        "-ac",
        "1",
        "-ar",
        str(SAMPLE_RATE),
        "-f",
        "s16le",
        "-acodec",
        "pcm_s16le",
        "pipe:1",
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=180.0, check=False)
    except FileNotFoundError as exc:
        raise VideoAlignmentError("ffmpeg is not installed") from exc
    except subprocess.TimeoutExpired as exc:
        raise VideoAlignmentError("ffmpeg timed out while extracting audio") from exc
    if proc.returncode != 0:
        lines = proc.stderr.decode("utf-8", errors="replace").strip().splitlines()
        detail = lines[-1][:300] if lines else f"exit code {proc.returncode}"
        raise VideoAlignmentError(f"ffmpeg failed: {detail}")
    data = proc.stdout[: len(proc.stdout) - (len(proc.stdout) % 2)]
    if not data:
        raise VideoAlignmentError("video has no audio track")
    return data


def _auto_transcriber() -> Callable[[bytes], Awaitable[str | None]] | None:
    if not (settings.xunfei_app_id and settings.xunfei_api_key and settings.xunfei_api_secret):
        return None
    from app.services.xunfei_iat import XunfeiIatProvider

    provider = XunfeiIatProvider()

    async def transcribe(chunk: bytes) -> str | None:
        try:
            return await asyncio.wait_for(
                provider.transcribe(chunk, language="en_us"),
                timeout=settings.xunfei_iat_timeout_s,
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("video alignment iat failed: {}", exc)
            return None

    return transcribe


async def align_video_turns(
    video_path: str | Path,
    turns: list[dict[str, Any]],
    *,
    transcriber: Callable[[bytes], Awaitable[str | None]] | None = None,
) -> list[dict[str, Any]]:
    """从视频文件抽 16k 单声道 PCM 并对齐; 失败抛 VideoAlignmentError。"""
    path = Path(video_path)
    if not path.is_file():
        raise VideoAlignmentError(f"video file not found: {path}")
    if not turns:
        return []
    if transcriber is None:
        transcriber = _auto_transcriber()
    pcm = await asyncio.to_thread(_extract_pcm, path)
    return await align_turns_in_pcm(pcm, turns, transcriber=transcriber)

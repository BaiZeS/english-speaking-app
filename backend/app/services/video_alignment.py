"""视频课自动对齐 (ffmpeg 抽音轨 + 本地 Whisper 词级时间戳 + 能量 VAD 贴合)。

输入: 视频绝对路径 + turns (含 text_en); 输出: 每轮 start_ms/end_ms, 升序不重叠,
夹紧在视频时长内。主路径用 faster-whisper 转写并带精确时间戳, 按台词相似度动态
规划分组, 再用能量 VAD 把每轮边界贴合到实际语音起止; 模型不可用时退回
「能量 VAD + 讯飞 IAT 文本相似度」, 再无凭据时按语音段/轮次数顺序分配。结果始终
是尽力建议, 管理页保存前需要人工逐轮试看核对。视频重复两遍时只保留第一遍。
"""

from __future__ import annotations

import asyncio
import io
import math
import re
import subprocess
import sys
import threading
import wave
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
VAD_HIGH_FACTOR = 0.35

# Whisper 片段与 VAD 语音段的贴合窗口: 句首允许更早 (Whisper 对短句开头常晚 0.3-0.6s),
# 句尾只取紧邻的语音, 避免把下一句或音乐尾音并进来。
WHISPER_LEAD_MS = 650
WHISPER_TAIL_MS = 250
WHISPER_START_PAD_MS = 40
WHISPER_END_PAD_MS = 150

_WORD_RE = re.compile(r"[a-z0-9']+")


class VideoAlignmentError(RuntimeError):
    """对齐失败 (无 ffmpeg / 无音轨 / 无语音等); 路由保留原时间并返回 align_warning。"""


def pcm_duration_ms(pcm: bytes) -> int:
    return round(len(pcm) / (SAMPLE_RATE * 2) * 1000)


def _to_samples(pcm: bytes) -> array[int]:
    even = len(pcm) - (len(pcm) % 2)
    samples: array[int] = array("h")
    samples.frombytes(pcm[:even])
    if sys.byteorder == "big":
        samples.byteswap()
    return samples


def _rms_frames(samples: array[int], frame_samples: int) -> list[float]:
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
    duration_ms = round(len(samples) * 1000 / SAMPLE_RATE)
    ordered = sorted(rms)
    n = len(ordered)
    floor = ordered[int(0.1 * (n - 1))]
    high = ordered[int(0.95 * (n - 1))]
    if high < 80.0:
        return []
    threshold = max(floor * 2.5, high * VAD_HIGH_FACTOR, 100.0)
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
    max_gap_frames = max(1, round(MIN_SILENCE_MS / frame_ms))
    merged: list[list[int]] = [runs[0]]
    for s, e in runs[1:]:
        if s - merged[-1][1] - 1 <= max_gap_frames:
            merged[-1][1] = e
        else:
            merged.append([s, e])
    min_frames = max(1, round(MIN_SPEECH_MS / frame_ms))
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
    for x, y in zip(a, b, strict=True):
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
    min_lag = max(4, round(n * 0.3))
    max_lag = round(n * 0.7)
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


def _trim_to_first_cycle(segments: list[tuple[int, int]], cycle_ms: int) -> list[tuple[int, int]]:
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
        for (s, _e), (cs, ce) in zip(segments, cum, strict=True):
            if ce > c:
                return round(s + (c - cs))
        return int(segments[-1][1])

    def end_at(c: float) -> int:
        for (s, e), (cs, ce) in zip(segments, cum, strict=True):
            if ce >= c:
                return round(s + min(c - cs, e - s))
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
        gaps = [(segments[i + 1][0] - segments[i][1], i) for i in range(len(segments) - 1)]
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
    texts: list[str],
    turn_texts: list[str],
    *,
    times: list[tuple[int, int]] | None = None,
    gap_penalty_per_s: float = 0.01,
    gap_free_ms: int = 2500,
) -> list[tuple[int, int]] | None:
    """动态规划: 把有序语音段划分为 N 组 (前后及组间都可跳段), 最大化台词相似度。

    ``times`` 给出每段起止毫秒时, 轮次之间超过 ``gap_free_ms`` 的空档按秒扣分: 既避免
    把两遍重复播放里的第二遍误配到第一轮, 也抑制把中间越过的无关段硬塞进某一轮。
    """
    seg_count = len(texts)
    turn_count = len(turn_texts)
    if turn_count == 0 or seg_count < turn_count:
        return None
    neg = -1e9
    sim_cache: dict[tuple[int, int, int], float] = {}

    def similarity(turn_idx: int, start: int, end: int) -> float:
        key = (turn_idx, start, end)
        if key not in sim_cache:
            group = " ".join(t for t in texts[start:end] if t).strip()
            sim_cache[key] = text_similarity(group, turn_texts[turn_idx]) if group else 0.0
        return sim_cache[key]

    dp = [[neg] * (seg_count + 1) for _ in range(turn_count + 1)]
    back: list[list[tuple[int, int] | None]] = [
        [None] * (seg_count + 1) for _ in range(turn_count + 1)
    ]
    for j in range(1, seg_count + 1):
        for i in range(0, j):
            sim = similarity(0, i, j)
            if sim > dp[1][j]:
                dp[1][j] = sim
                back[1][j] = (i, 0)
    for k in range(2, turn_count + 1):
        for j in range(k, seg_count + 1):
            best = dp[k][j]
            best_pair = back[k][j]
            for i in range(k - 1, j):
                sim = similarity(k - 1, i, j)
                if sim <= 0.0:
                    continue
                prev_best = neg
                prev_arg = 0
                for p in range(k - 1, i + 1):
                    if dp[k - 1][p] <= neg / 2:
                        continue
                    penalty = 0.0
                    if times is not None:
                        gap = times[i][0] - times[p - 1][1]
                        if gap > gap_free_ms:
                            penalty = gap_penalty_per_s * (gap - gap_free_ms) / 1000.0
                    candidate = dp[k - 1][p] - penalty
                    if candidate > prev_best:
                        prev_best = candidate
                        prev_arg = p
                if prev_best <= neg / 2:
                    continue
                value = prev_best + sim
                if value > best:
                    best = value
                    best_pair = (i, prev_arg)
            dp[k][j] = best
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


_WHISPER_MODEL: Any | None = None
_WHISPER_MODEL_DIR: str | None = None
_WHISPER_LOCK = threading.Lock()


def _get_whisper_model() -> Any | None:
    """惰性加载本地 faster-whisper 模型; 未配置目录/目录不存在/依赖缺失时返回 None。"""
    global _WHISPER_MODEL, _WHISPER_MODEL_DIR
    directory = (settings.whisper_model_dir or "").strip()
    if not directory or not Path(directory).is_dir():
        return None
    if _WHISPER_MODEL is not None and directory == _WHISPER_MODEL_DIR:
        return _WHISPER_MODEL
    with _WHISPER_LOCK:
        if _WHISPER_MODEL is not None and directory == _WHISPER_MODEL_DIR:
            return _WHISPER_MODEL
        try:
            from faster_whisper import WhisperModel  # type: ignore[import-not-found]

            _WHISPER_MODEL = WhisperModel(directory, device="cpu", compute_type="int8")
            _WHISPER_MODEL_DIR = directory
        except Exception as exc:
            logger.warning("video alignment whisper unavailable: {}", exc)
            return None
    return _WHISPER_MODEL


def _wav_bytes(pcm: bytes) -> io.BytesIO:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(SAMPLE_RATE)
        wav.writeframes(pcm)
    buffer.seek(0)
    return buffer


def _whisper_segments(pcm: bytes) -> list[tuple[int, int, str]]:
    """用本地 Whisper 转写整段音频, 返回 (start_ms, end_ms, text) 列表。

    过滤掉含 ``lesson`` 的标题卡片播报; 其余标题/片头/Hallucination 段由后面的动态
    规划按台词相似度与时间空档自动跳过。转写失败时返回空列表, 由上层回退。
    """
    model = _get_whisper_model()
    if model is None:
        return []
    try:
        raw_segments, _info = model.transcribe(
            _wav_bytes(pcm),
            language="en",
            vad_filter=False,
            beam_size=1,
            word_timestamps=True,
        )
        segments: list[tuple[int, int, str]] = []
        for raw in raw_segments:
            text = str(getattr(raw, "text", "") or "").strip()
            if not text or "lesson" in text.lower():
                continue
            start_ms = round(float(getattr(raw, "start", 0.0)) * 1000)
            end_ms = round(float(getattr(raw, "end", 0.0)) * 1000)
            if end_ms <= start_ms:
                continue
            segments.append((start_ms, end_ms, text))
    except Exception as exc:
        logger.warning("video alignment whisper transcribe failed: {}", exc)
        return []
    segments.sort(key=lambda item: item[0])
    return segments


def _snap_whisper_group(
    group: list[tuple[int, int, str]], speech_segments: list[tuple[int, int]]
) -> tuple[int, int]:
    """把一组 Whisper 片段贴合到能量 VAD 检测到的实际语音起止。"""
    matched: list[tuple[int, int]] = []
    for start_ms, end_ms, _text in group:
        low = start_ms - WHISPER_LEAD_MS
        high = end_ms + WHISPER_TAIL_MS
        for speech_start, speech_end in speech_segments:
            midpoint = (speech_start + speech_end) / 2
            if low <= midpoint <= high:
                matched.append((speech_start, speech_end))
    if matched:
        start = min(item[0] for item in matched)
        end = max(item[1] for item in matched)
    else:
        start = min(item[0] for item in group)
        end = max(item[1] for item in group)
    return max(0, start - WHISPER_START_PAD_MS), end + WHISPER_END_PAD_MS


def _align_with_whisper(
    whisper_segments: list[tuple[int, int, str]],
    turns: list[dict[str, Any]],
    speech_segments: list[tuple[int, int]],
    duration_ms: int,
) -> list[tuple[int, int]] | None:
    groups = _dp_align(
        [text for _start, _end, text in whisper_segments],
        [str(t.get("text_en") or "") for t in turns],
        times=[(start, end) for start, end, _text in whisper_segments],
    )
    if groups is None:
        return None
    raw_times = [_snap_whisper_group(whisper_segments[i:j], speech_segments) for i, j in groups]
    return _enforce_times(raw_times, duration_ms)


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
    speech_segments = detect_speech_segments(pcm)
    if not speech_segments:
        raise VideoAlignmentError("no speech detected in video audio")
    segments = speech_segments
    cycle_ms = detect_cycle_ms(pcm)
    if cycle_ms:
        segments = _trim_to_first_cycle(segments, cycle_ms)
    if not segments:
        raise VideoAlignmentError("no speech detected in first cycle")
    times: list[tuple[int, int]] | None = None
    whisper_segments = _whisper_segments(pcm)
    if whisper_segments:
        times = _align_with_whisper(whisper_segments, turns, speech_segments, dur)
    if times is None and transcriber is not None and len(segments) >= len(turns):
        texts: list[str] = []
        for s, e in segments:
            chunk = pcm[s * BYTES_PER_MS : e * BYTES_PER_MS]
            try:
                text = await transcriber(chunk)
            except Exception as exc:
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
        except Exception as exc:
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

"""v4.0 自动对齐服务单元测试 (合成 PCM: 能量 VAD / 重复周期 / 分组 / DP / 夹紧)。"""

from __future__ import annotations

import math
from array import array
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from app.services import video_alignment as va


def _pcm(duration_ms: int, bursts: list[tuple[int, int]], amplitude: int = 9000) -> bytes:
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


def test_detect_speech_segments_finds_bursts_without_silence_padding() -> None:
    pcm = _pcm(4000, [(500, 1500), (2500, 3500)])
    segments = va.detect_speech_segments(pcm)
    assert len(segments) == 2
    assert 480 <= segments[0][0] <= 540
    assert 1460 <= segments[0][1] <= 1540
    assert 2480 <= segments[1][0] <= 2540
    assert 3460 <= segments[1][1] <= 3540
    assert segments[0][1] <= segments[1][0]


def test_detect_speech_segments_silence_returns_empty() -> None:
    assert va.detect_speech_segments(_pcm(2000, [])) == []
    assert va.detect_speech_segments(b"") == []


def test_detect_cycle_ms_detects_repeated_copy() -> None:
    pcm = _pcm(4000, [(500, 1200), (2500, 3200)])
    assert va.detect_cycle_ms(pcm) == 2000


def test_detect_cycle_ms_none_for_non_repeating_audio() -> None:
    pcm = _pcm(3000, [(200, 700), (1300, 1800), (2100, 2600)])
    assert va.detect_cycle_ms(pcm) is None


async def test_align_single_turn_trims_second_repeat() -> None:
    pcm = _pcm(4000, [(500, 1200), (2500, 3200)])
    result = await va.align_turns_in_pcm(pcm, _turns("Excuse me"))
    assert len(result) == 1
    assert result[0]["key"] == "t1"
    assert 450 <= result[0]["start_ms"] <= 550
    assert 1150 <= result[0]["end_ms"] <= 1250
    assert result[0]["end_ms"] <= 2500


async def test_align_two_turns_ascending_non_overlapping_and_bounded() -> None:
    pcm = _pcm(4400, [(400, 900), (1400, 1900), (2400, 2900), (3400, 3900)])
    result = await va.align_turns_in_pcm(pcm, _turns("Excuse me", "Yes, sir"), duration_ms=4400)
    assert [t["key"] for t in result] == ["t1", "t2"]
    t1, t2 = result
    assert 350 <= t1["start_ms"] <= 450
    assert 850 <= t1["end_ms"] <= 950
    assert 1350 <= t2["start_ms"] <= 1450
    assert 1850 <= t2["end_ms"] <= 1950
    assert t1["end_ms"] <= t2["start_ms"]
    assert t2["end_ms"] <= 4400
    # 第二轮副本 (2400ms 之后) 没有被收进来
    assert t2["end_ms"] < 2400


async def test_align_handles_gap_and_clamps_to_duration() -> None:
    # 两段紧贴的语音 (按段分配后需要留出 80-150ms 间隙)
    pcm = _pcm(2000, [(200, 800), (800, 1800)])
    result = await va.align_turns_in_pcm(pcm, _turns("First part", "Second part"), duration_ms=2000)
    t1, t2 = result
    assert 0 <= t1["start_ms"] < t1["end_ms"] <= 2000
    assert 0 <= t2["start_ms"] < t2["end_ms"] <= 2000
    assert t2["start_ms"] - t1["end_ms"] >= 80


async def test_align_raises_on_no_speech() -> None:
    with pytest.raises(va.VideoAlignmentError):
        await va.align_turns_in_pcm(_pcm(1500, []), _turns("Hello"))


def test_assign_segments_merges_more_segments_than_turns_by_largest_gap() -> None:
    segments = [(300, 500), (520, 800), (2000, 2300)]
    times = va.assign_segments_to_turns(segments, _turns("one two", "three"))
    assert times == [(300, 800), (2000, 2300)]


def test_assign_segments_splits_fewer_segments_than_turns() -> None:
    segments = [(500, 2500)]
    turns = _turns("Hello there", "General Kenobi")
    times = va.assign_segments_to_turns(segments, turns)
    assert len(times) == 2
    assert times[0][0] == 500
    assert times[1][1] == 2500
    assert times[0][1] <= times[1][0]


def test_dp_align_skips_non_script_segment() -> None:
    groups = va._dp_align(
        ["welcome to the channel", "Excuse me", "Yes sir"],
        ["Excuse me", "Yes sir"],
    )
    assert groups == [(1, 2), (2, 3)]


async def test_align_with_transcriber_uses_dp() -> None:
    pcm = _pcm(3000, [(200, 700), (1300, 1800), (2100, 2600)])
    transcripts = iter(["welcome to the channel", "Excuse me", "Yes sir"])
    calls: list[int] = []

    async def fake_transcriber(chunk: bytes) -> str:
        calls.append(len(chunk))
        return next(transcripts)

    result = await va.align_turns_in_pcm(
        pcm, _turns("Excuse me", "Yes sir"), transcriber=fake_transcriber
    )
    assert len(calls) == 3
    assert 1250 <= result[0]["start_ms"] <= 1350
    assert 2050 <= result[1]["start_ms"] <= 2150
    assert result[0]["end_ms"] <= result[1]["start_ms"]


def test_text_similarity_prefers_matching_transcript() -> None:
    assert va.text_similarity("Excuse me!", "Excuse me") > va.text_similarity(
        "Good morning", "Excuse me"
    )


def test_enforce_times_inserts_gap_and_clamps() -> None:
    times = va._enforce_times([(-50, 500), (450, 900), (950, 1200)], 1000)
    assert times[0][0] == 0
    assert times[1][0] - times[0][1] >= 80
    assert times[2][0] - times[1][1] >= 80
    assert all(0 <= s < e <= 1000 for s, e in times)


async def test_align_video_turns_missing_file_raises(tmp_path: Path) -> None:
    with pytest.raises(va.VideoAlignmentError):
        await va.align_video_turns(tmp_path / "missing.mp4", _turns("Hello"))


async def test_align_video_turns_extract_error_propagates(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    video = tmp_path / "x.mp4"
    video.write_bytes(b"fake")

    def _no_ffmpeg(_path: Path) -> bytes:
        raise va.VideoAlignmentError("ffmpeg is not installed")

    monkeypatch.setattr(va, "_extract_pcm", _no_ffmpeg)
    with pytest.raises(va.VideoAlignmentError, match="ffmpeg"):
        await va.align_video_turns(video, _turns("Hello"))


class _FakeWhisperModel:
    def __init__(self, segments: list[SimpleNamespace], *, fail: bool = False) -> None:
        self.segments = segments
        self.fail = fail
        self.kwargs: dict[str, Any] = {}

    def transcribe(self, _audio: Any, **kwargs: Any) -> tuple[list[SimpleNamespace], None]:
        self.kwargs = kwargs
        if self.fail:
            raise RuntimeError("whisper boom")
        return self.segments, None


def _ws(start: float, end: float, text: str) -> SimpleNamespace:
    return SimpleNamespace(start=start, end=end, text=text)


def test_whisper_segments_filters_lessons_and_sorts(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _FakeWhisperModel(
        [
            _ws(2.0, 2.6, " Yes. "),
            _ws(0.0, 1.0, "Lesson 1. Excuse me."),
            _ws(1.0, 1.6, "Excuse me?"),
            _ws(3.0, 3.0, "bad timestamps"),
            _ws(4.0, 4.5, ""),
        ]
    )
    monkeypatch.setattr(va, "_get_whisper_model", lambda: fake)
    segments = va._whisper_segments(b"\x00\x00" * 10)
    assert segments == [(1000, 1600, "Excuse me?"), (2000, 2600, "Yes.")]
    assert fake.kwargs["word_timestamps"] is True
    assert fake.kwargs["language"] == "en"


def test_whisper_segments_transcribe_failure_returns_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _FakeWhisperModel([], fail=True)
    monkeypatch.setattr(va, "_get_whisper_model", lambda: fake)
    assert va._whisper_segments(b"\x00\x00" * 10) == []


def test_get_whisper_model_returns_none_without_directory(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(va.settings, "whisper_model_dir", "")
    assert va._get_whisper_model() is None
    monkeypatch.setattr(va.settings, "whisper_model_dir", str(tmp_path / "missing"))
    assert va._get_whisper_model() is None


async def test_align_prefers_whisper_and_snaps_to_vad(monkeypatch: pytest.MonkeyPatch) -> None:
    pcm = _pcm(4000, [(500, 1500), (2500, 3300)])
    fake = _FakeWhisperModel(
        [
            _ws(0.0, 0.8, "Lesson 1. Excuse me."),
            _ws(0.45, 1.55, "Excuse me?"),
            _ws(2.45, 3.35, "Yes sir"),
        ]
    )
    monkeypatch.setattr(va, "_get_whisper_model", lambda: fake)

    async def _transcriber(_chunk: bytes) -> str:
        raise AssertionError("whisper path should not call IAT fallback")

    result = await va.align_turns_in_pcm(
        pcm, _turns("Excuse me", "Yes sir"), transcriber=_transcriber
    )
    assert [t["key"] for t in result] == ["t1", "t2"]
    assert 440 <= result[0]["start_ms"] <= 520
    assert 1560 <= result[0]["end_ms"] <= 1680
    assert 2440 <= result[1]["start_ms"] <= 2520
    assert 3360 <= result[1]["end_ms"] <= 3480
    assert result[0]["end_ms"] <= result[1]["start_ms"]


async def test_align_whisper_insufficient_segments_falls_back_to_vad(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pcm = _pcm(4000, [(500, 1500), (2500, 3300)])
    monkeypatch.setattr(
        va, "_get_whisper_model", lambda: _FakeWhisperModel([_ws(0.5, 1.5, "Excuse me")])
    )
    result = await va.align_turns_in_pcm(pcm, _turns("Excuse me", "Yes sir"))
    assert len(result) == 2
    assert result[0]["end_ms"] <= result[1]["start_ms"]


def test_auto_transcriber_disabled_without_credentials() -> None:
    assert va._auto_transcriber() is None

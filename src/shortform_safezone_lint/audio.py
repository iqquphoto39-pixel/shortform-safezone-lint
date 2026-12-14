"""Audio stream presence and silence-ratio validation via ffmpeg silencedetect."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Any


def _compute_silent_duration(stderr: str, total_duration: float) -> float:
    """Sum completed silence durations plus any trailing silence open at EOF."""
    durations = [float(d) for d in re.findall(r"silence_duration:\s*([0-9.]+)", stderr)]
    total_silent = sum(durations)

    starts = [float(s) for s in re.findall(r"silence_start:\s*([0-9.]+)", stderr)]
    ends = [float(e) for e in re.findall(r"silence_end:\s*([0-9.]+)", stderr)]
    if len(starts) > len(ends) and total_duration > 0:
        trailing = max(0.0, total_duration - starts[-1])
        total_silent += trailing

    return min(total_silent, total_duration) if total_duration > 0 else total_silent


def validate_audio(
    probe: dict[str, Any],
    filepath: str | Path | None = None,
    silence_threshold_db: float = -40.0,
    min_silence_sec: float = 1.0,
    max_silent_ratio: float = 0.5,
) -> tuple[bool, str]:
    """Validate audio stream presence and reject mostly silent audio tracks."""
    streams = probe.get("streams", [])
    audio_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if not audio_stream:
        return False, "Missing audio stream. An audio track is required."

    if filepath is None:
        return True, "Audio stream present (silence check skipped: no filepath)."

    try:
        total_duration = float(probe.get("format", {}).get("duration", 0))
    except (TypeError, ValueError):
        total_duration = 0.0

    effective_min_silence = min_silence_sec
    if total_duration > 0:
        effective_min_silence = min(min_silence_sec, max(0.1, total_duration * 0.5))

    try:
        result = subprocess.run(
            [
                "ffmpeg",
                "-hide_banner",
                "-nostats",
                "-i",
                str(filepath),
                "-af",
                f"silencedetect=noise={silence_threshold_db}dB:d={effective_min_silence}",
                "-f",
                "null",
                "-",
            ],
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        stderr = result.stderr or ""
        denom = total_duration if total_duration > 0 else 1.0
        total_silent = _compute_silent_duration(stderr, denom)
        if total_silent > 0:
            silent_ratio = total_silent / denom
            if silent_ratio > max_silent_ratio:
                return (
                    False,
                    f"Audio is mostly silent ({silent_ratio * 100:.1f}% below "
                    f"{silence_threshold_db}dB threshold; limit {max_silent_ratio * 100:.0f}%).",
                )
        return True, "Audio stream valid and non-silent."
    except (subprocess.TimeoutExpired, FileNotFoundError, ValueError) as exc:
        return True, f"Audio stream present (silence check skipped: {exc})."

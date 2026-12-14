"""Inspect media files directly via the ffprobe CLI."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any


class ProbeError(RuntimeError):
    """Raised when ffprobe cannot run or fails to inspect a media file."""


def probe_video(filepath: str | Path, timeout: int = 30) -> dict[str, Any]:
    """Run ffprobe and return parsed streams and format metadata."""
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-print_format",
        "json",
        "-show_streams",
        "-show_format",
        str(filepath),
    ]
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except FileNotFoundError as exc:
        raise ProbeError(
            "ffprobe executable not found on PATH. Install FFmpeg to inspect video files."
        ) from exc
    except subprocess.TimeoutExpired as exc:
        raise ProbeError(f"ffprobe timed out after {timeout}s.") from exc

    if result.returncode != 0:
        detail = result.stderr.strip() or f"exit code {result.returncode}"
        raise ProbeError(f"ffprobe failed for '{filepath}': {detail}")

    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise ProbeError(f"Failed to parse ffprobe JSON output: {exc}") from exc

    if not isinstance(data, dict) or "streams" not in data or "format" not in data:
        raise ProbeError("ffprobe output is missing required 'streams' or 'format' keys.")

    return data

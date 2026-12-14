"""Integration tests running the CLI against real synthesized MP4 clips via ffmpeg."""

import json
import shutil
import subprocess
import sys

import pytest

from shortform_safezone_lint.cli import EXIT_LINT_FAILED, EXIT_OK, main

HAS_FFMPEG = shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None

pytestmark = pytest.mark.skipif(
    not HAS_FFMPEG,
    reason="ffmpeg and ffprobe are required for integration tests",
)


def _synthesize_video(output_path, silent: bool = False) -> None:
    audio_input = "anullsrc=r=44100:cl=mono" if silent else "sine=frequency=440:sample_rate=44100"
    cmd = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "lavfi",
        "-i",
        "testsrc=duration=1:size=1080x1920:rate=30",
        "-f",
        "lavfi",
        "-i",
        audio_input,
        "-t",
        "1",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-shortest",
        str(output_path),
    ]
    subprocess.run(cmd, check=True)


def test_integration_valid_video_passes(tmp_path, capsys):
    video = tmp_path / "valid_shorts.mp4"
    _synthesize_video(video, silent=False)

    rc = main([str(video), "--platform", "shorts", "--json"])
    assert rc == EXIT_OK
    payload = json.loads(capsys.readouterr().out)
    assert payload["passed"] is True
    assert payload["checks"]["resolution"]["actual"] == "1080x1920"
    assert payload["checks"]["audio"]["passed"] is True


def test_integration_silent_video_fails(tmp_path, capsys):
    video = tmp_path / "silent_shorts.mp4"
    _synthesize_video(video, silent=True)

    rc = main([str(video), "--platform", "shorts", "--json"])
    assert rc == EXIT_LINT_FAILED
    payload = json.loads(capsys.readouterr().out)
    assert payload["passed"] is False
    assert payload["checks"]["audio"]["passed"] is False
    assert any("silent" in issue.lower() for issue in payload["issues"])


def test_integration_python_module_invocation_and_overlays(tmp_path):
    video = tmp_path / "overlay_test.mp4"
    _synthesize_video(video, silent=False)

    safe_overlays = tmp_path / "safe.json"
    safe_overlays.write_text(
        json.dumps([{"id": "title", "x": 100, "y": 200, "width": 700, "height": 100}]),
        encoding="utf-8",
    )
    proc_ok = subprocess.run(
        [
            sys.executable,
            "-m",
            "shortform_safezone_lint",
            str(video),
            "--platform",
            "shorts",
            "--overlays",
            str(safe_overlays),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc_ok.returncode == EXIT_OK
    assert "[OK]" in proc_ok.stdout

    unsafe_overlays = tmp_path / "unsafe.json"
    unsafe_overlays.write_text(
        json.dumps([{"id": "bottom_cta", "x": 50, "y": 1750, "width": 980, "height": 120}]),
        encoding="utf-8",
    )
    proc_fail = subprocess.run(
        [
            sys.executable,
            "-m",
            "shortform_safezone_lint",
            str(video),
            "--platform",
            "shorts",
            "--overlays",
            str(unsafe_overlays),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc_fail.returncode == EXIT_LINT_FAILED
    assert "[FAIL]" in proc_fail.stdout
    assert "bottom_cta" in proc_fail.stdout

"""Unit and CLI-level tests with mocked ffprobe/ffmpeg subprocess calls."""

import json
from unittest.mock import MagicMock, patch

import pytest

from shortform_safezone_lint.cli import (
    EXIT_INPUT_ERROR,
    EXIT_LINT_FAILED,
    EXIT_OK,
    check_video,
    main,
)
from shortform_safezone_lint.probe import ProbeError, probe_video
from shortform_safezone_lint.rules import get_platform_rules, load_rules
from shortform_safezone_lint.upload_limits import check_upload_limits


def _make_probe(
    width=1080,
    height=1920,
    duration="30.0",
    format_name="mov,mp4,m4a,3gp,3g2,mj2",
    has_audio=True,
):
    streams = [{"codec_type": "video", "width": width, "height": height}]
    if has_audio:
        streams.append({"codec_type": "audio"})
    return {
        "streams": streams,
        "format": {
            "duration": duration,
            "format_name": format_name,
        },
    }


def _make_subprocess_result(stdout="", stderr="", returncode=0):
    result = MagicMock()
    result.stdout = stdout
    result.stderr = stderr
    result.returncode = returncode
    return result


# TC1: valid video passes all checks
@patch("shortform_safezone_lint.upload_limits.os.path.getsize", return_value=50 * 1024 * 1024)
@patch("shortform_safezone_lint.audio.subprocess.run")
@patch("shortform_safezone_lint.cli.probe_video")
def test_valid_video_passes(mock_probe, mock_subprocess, _mock_getsize):
    mock_probe.return_value = _make_probe()
    mock_subprocess.return_value = _make_subprocess_result(stderr="")

    rules = load_rules()
    assert check_video("dummy.mp4", "shorts", rules) is True


# TC2: resolution mismatch is rejected
@patch("shortform_safezone_lint.upload_limits.os.path.getsize", return_value=10 * 1024 * 1024)
@patch("shortform_safezone_lint.audio.subprocess.run")
@patch("shortform_safezone_lint.cli.probe_video")
def test_resolution_mismatch_rejected(mock_probe, mock_subprocess, _mock_getsize):
    mock_probe.return_value = _make_probe(width=720, height=1280)
    mock_subprocess.return_value = _make_subprocess_result(stderr="")

    rules = load_rules()
    assert check_video("dummy.mp4", "tiktok", rules) is False


# TC3: missing audio stream detected
@patch("shortform_safezone_lint.upload_limits.os.path.getsize", return_value=10 * 1024 * 1024)
@patch("shortform_safezone_lint.cli.probe_video")
def test_missing_audio_stream_detected(mock_probe, _mock_getsize):
    mock_probe.return_value = _make_probe(has_audio=False)

    rules = load_rules()
    assert check_video("dummy.mp4", "ig", rules) is False


# TC4: mostly silent audio is detected
@patch("shortform_safezone_lint.upload_limits.os.path.getsize", return_value=10 * 1024 * 1024)
@patch("shortform_safezone_lint.audio.subprocess.run")
@patch("shortform_safezone_lint.cli.probe_video")
def test_silent_audio_detected(mock_probe, mock_subprocess, _mock_getsize):
    mock_probe.return_value = _make_probe(duration="10.0")
    mock_subprocess.return_value = _make_subprocess_result(
        stderr="silence_start: 0.5\nsilence_end: 9.5 | silence_duration: 9.0\n"
    )

    rules = load_rules()
    assert check_video("dummy.mp4", "shorts", rules) is False


# TC5: duration exceeds platform limit (shorts = 180s)
@patch("shortform_safezone_lint.upload_limits.os.path.getsize", return_value=10 * 1024 * 1024)
@patch("shortform_safezone_lint.audio.subprocess.run")
@patch("shortform_safezone_lint.cli.probe_video")
def test_duration_over_limit_rejected(mock_probe, mock_subprocess, _mock_getsize):
    mock_probe.return_value = _make_probe(duration="181.0")
    mock_subprocess.return_value = _make_subprocess_result(stderr="")

    rules = load_rules()
    assert check_video("dummy.mp4", "shorts", rules) is False


# TC6: platform-specific duration thresholds (shorts=180s / tiktok=600s / ig=900s)
@patch("shortform_safezone_lint.upload_limits.os.path.getsize", return_value=10 * 1024 * 1024)
def test_platform_duration_thresholds(_mock_getsize):
    rules = load_rules()
    shorts_rules = get_platform_rules(rules, "shorts")
    tiktok_rules = get_platform_rules(rules, "tiktok")
    ig_rules = get_platform_rules(rules, "ig")

    def _fmt_probe(dur):
        return {"format": {"duration": str(dur), "format_name": "mp4"}, "streams": []}

    ok, msg = check_upload_limits("x.mp4", _fmt_probe(181), shorts_rules, "shorts")
    assert ok is False
    assert "shorts" in msg

    ok, _ = check_upload_limits("x.mp4", _fmt_probe(181), tiktok_rules, "tiktok")
    assert ok is True

    ok, msg = check_upload_limits("x.mp4", _fmt_probe(601), tiktok_rules, "tiktok")
    assert ok is False
    assert "tiktok" in msg

    ok, _ = check_upload_limits("x.mp4", _fmt_probe(601), ig_rules, "ig")
    assert ok is True

    ok, msg = check_upload_limits("x.mp4", _fmt_probe(901), ig_rules, "ig")
    assert ok is False
    assert "ig" in msg


# TC7: invalid container format rejected
@patch("shortform_safezone_lint.upload_limits.os.path.getsize", return_value=10 * 1024 * 1024)
@patch("shortform_safezone_lint.audio.subprocess.run")
@patch("shortform_safezone_lint.cli.probe_video")
def test_invalid_container_format_rejected(mock_probe, mock_subprocess, _mock_getsize):
    mock_probe.return_value = _make_probe(format_name="webm,matroska")
    mock_subprocess.return_value = _make_subprocess_result(stderr="")

    rules = load_rules()
    assert check_video("dummy.webm", "ig", rules) is False


def test_cli_json_and_custom_rules(tmp_path, capsys):
    video = tmp_path / "sample.mp4"
    video.write_bytes(b"0" * 1024)

    custom_rules = tmp_path / "custom_rules.json"
    custom_rules.write_text(
        json.dumps(
            {
                "platforms": {
                    "custom": {
                        "resolution": "1080x1920",
                        "upload_limits": {
                            "max_duration_sec": 15,
                            "max_file_size_bytes": 10 * 1024 * 1024,
                            "allowed_containers": ["mp4"],
                        },
                        "unsafe_areas": {
                            "top": "5%",
                            "bottom": "10%",
                            "left": "0%",
                            "right": "5%",
                        },
                    }
                }
            }
        ),
        encoding="utf-8",
    )

    with (
        patch("shortform_safezone_lint.cli.probe_video", return_value=_make_probe(duration="10.0")),
        patch("shortform_safezone_lint.audio.subprocess.run", return_value=_make_subprocess_result()),
    ):
        rc = main([str(video), "--platform", "custom", "--rules", str(custom_rules), "--json"])
        assert rc == EXIT_OK
        payload = json.loads(capsys.readouterr().out)
        assert payload["passed"] is True
        assert payload["platform"] == "custom"

    with (
        patch("shortform_safezone_lint.cli.probe_video", return_value=_make_probe(duration="20.0")),
        patch("shortform_safezone_lint.audio.subprocess.run", return_value=_make_subprocess_result()),
    ):
        rc = main([str(video), "--platform", "custom", "--rules", str(custom_rules), "--json"])
        assert rc == EXIT_LINT_FAILED
        payload = json.loads(capsys.readouterr().out)
        assert payload["passed"] is False
        assert any("Duration" in issue for issue in payload["issues"])


def test_cli_input_errors_return_exit_2(tmp_path, capsys):
    # Missing video file
    rc = main([str(tmp_path / "missing.mp4"), "--platform", "shorts", "--json"])
    assert rc == EXIT_INPUT_ERROR
    payload = json.loads(capsys.readouterr().out)
    assert payload["passed"] is False
    assert "not found" in payload["error"].lower()

    # Unknown platform
    video = tmp_path / "present.mp4"
    video.write_bytes(b"0" * 16)
    rc = main([str(video), "--platform", "unknown_platform", "--json"])
    assert rc == EXIT_INPUT_ERROR
    payload = json.loads(capsys.readouterr().out)
    assert "Unknown platform" in payload["error"]

    # Invalid overlays JSON
    bad_overlays = tmp_path / "bad.json"
    bad_overlays.write_text("{not-json", encoding="utf-8")
    rc = main([str(video), "--platform", "shorts", "--overlays", str(bad_overlays)])
    assert rc == EXIT_INPUT_ERROR

    # Probe failure
    with patch("shortform_safezone_lint.cli.probe_video", side_effect=ProbeError("ffprobe failed")):
        rc = main([str(video), "--platform", "shorts", "--json"])
        assert rc == EXIT_INPUT_ERROR
        payload = json.loads(capsys.readouterr().out)
        assert "ffprobe failed" in payload["error"]


def test_probe_video_subprocess_wrapper():
    sample = _make_probe()
    with patch(
        "shortform_safezone_lint.probe.subprocess.run",
        return_value=_make_subprocess_result(stdout=json.dumps(sample), returncode=0),
    ):
        data = probe_video("video.mp4")
        assert data["streams"][0]["width"] == 1080

    with patch(
        "shortform_safezone_lint.probe.subprocess.run",
        side_effect=FileNotFoundError("ffprobe"),
    ):
        with pytest.raises(ProbeError, match="ffprobe executable not found"):
            probe_video("video.mp4")

    with patch(
        "shortform_safezone_lint.probe.subprocess.run",
        return_value=_make_subprocess_result(stderr="invalid data", returncode=1),
    ):
        with pytest.raises(ProbeError, match="ffprobe failed"):
            probe_video("corrupt.mp4")

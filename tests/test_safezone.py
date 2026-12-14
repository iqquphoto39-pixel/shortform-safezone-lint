"""Unit tests for safe-zone geometry, audio stream checks, and upload limits."""

from unittest.mock import patch

from shortform_safezone_lint.audio import validate_audio
from shortform_safezone_lint.rules import get_platform_rules, load_rules
from shortform_safezone_lint.safezone import parse_percentage, validate_safezone
from shortform_safezone_lint.upload_limits import check_upload_limits


def test_parse_percentage():
    assert parse_percentage("10%") == 0.1
    assert parse_percentage("5.5%") == 0.055
    assert parse_percentage("0%") == 0.0


def test_validate_safezone_safe():
    rules = {
        "unsafe_areas": {
            "top": "10%",
            "bottom": "20%",
            "left": "5%",
            "right": "5%",
        }
    }
    overlays = [{"id": "text1", "x": 100, "y": 200, "width": 800, "height": 100}]
    # width=1000, height=1000 -> safe rect x: 50-950, y: 100-800
    violations = validate_safezone(1000, 1000, rules, overlays)
    assert len(violations) == 0


def test_validate_safezone_violation():
    rules = {
        "unsafe_areas": {
            "top": "10%",
            "bottom": "20%",
            "left": "5%",
            "right": "5%",
        }
    }
    overlays = [{"id": "text1", "x": 0, "y": 900, "width": 100, "height": 100}]
    violations = validate_safezone(1000, 1000, rules, overlays)
    assert len(violations) == 1
    assert "falls outside safe zone" in violations[0]


def test_validate_audio_valid():
    probe = {
        "streams": [
            {"codec_type": "video"},
            {"codec_type": "audio"},
        ]
    }
    is_valid, _msg = validate_audio(probe)
    assert is_valid is True


def test_validate_audio_missing():
    probe = {
        "streams": [
            {"codec_type": "video"},
        ]
    }
    is_valid, msg = validate_audio(probe)
    assert is_valid is False
    assert "Missing audio stream" in msg


@patch("shortform_safezone_lint.upload_limits.os.path.getsize")
def test_upload_limits_invalid_size(mock_getsize):
    rules = load_rules()
    ig_rules = get_platform_rules(rules, "ig")
    mock_getsize.return_value = 2 * 1024 * 1024 * 1024  # 2 GB > ig 300 MB limit
    probe = {
        "format": {
            "duration": "30",
            "format_name": "mp4",
        }
    }
    is_valid, msg = check_upload_limits("dummy.mp4", probe, ig_rules, platform_name="ig")
    assert is_valid is False
    assert "exceeds ig limit" in msg

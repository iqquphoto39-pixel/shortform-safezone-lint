"""Command-line interface for shortform-safezone-lint."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Sequence

from shortform_safezone_lint.audio import validate_audio
from shortform_safezone_lint.probe import ProbeError, probe_video
from shortform_safezone_lint.rules import (
    RulesError,
    extract_unsafe_areas,
    get_audio_defaults,
    get_platform_rules,
    load_rules,
    unwrap_value,
)
from shortform_safezone_lint.safezone import validate_safezone
from shortform_safezone_lint.upload_limits import check_upload_limits

EXIT_OK = 0
EXIT_LINT_FAILED = 1
EXIT_INPUT_ERROR = 2


def _load_overlays(overlays_path: str | Path) -> list[dict[str, Any]]:
    path = Path(overlays_path)
    if not path.is_file():
        raise ValueError(f"Overlays file not found: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Failed to read overlays file '{path}': {exc}") from exc
    if not isinstance(data, list) or not all(isinstance(item, dict) for item in data):
        raise ValueError("Overlays JSON must be a list of overlay objects.")
    return data


def lint_video(
    filepath: str | Path,
    platform: str,
    rules: dict[str, Any],
    overlays: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Run all lint checks on a video and return a structured result dict."""
    platform_rules = get_platform_rules(rules, platform)
    audio_defaults = get_audio_defaults(rules)
    unsafe_areas = extract_unsafe_areas(platform_rules)

    probe = probe_video(filepath)

    streams = probe.get("streams", [])
    video_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    if not video_stream:
        return {
            "passed": False,
            "platform": platform,
            "video": str(filepath),
            "issues": ["No video stream found."],
            "checks": {
                "video_stream": {"passed": False, "message": "No video stream found."}
            },
            "unsafe_areas": unsafe_areas,
        }

    width = int(video_stream.get("width", 0))
    height = int(video_stream.get("height", 0))

    expected_res = str(unwrap_value(platform_rules.get("resolution", "1080x1920")))
    exp_w, exp_h = map(int, expected_res.lower().split("x"))

    issues: list[str] = []

    res_ok = width == exp_w and height == exp_h
    if not res_ok:
        issues.append(
            f"Resolution mismatch. Expected {exp_w}x{exp_h}, got {width}x{height}."
        )

    audio_ok, audio_msg = validate_audio(
        probe,
        filepath,
        silence_threshold_db=audio_defaults["silence_threshold_db"],
        min_silence_sec=audio_defaults["min_silence_sec"],
        max_silent_ratio=audio_defaults["max_silent_ratio"],
    )
    if not audio_ok:
        issues.append(f"Audio issue: {audio_msg}")

    limits_ok, limits_msg = check_upload_limits(
        filepath, probe, platform_rules, platform_name=platform
    )
    if not limits_ok:
        issues.append(f"Upload limit issue: {limits_msg}")

    if overlays is not None:
        sz_violations = validate_safezone(width, height, platform_rules, overlays)
        issues.extend(sz_violations)
        safezone_check: dict[str, Any] = {
            "passed": len(sz_violations) == 0,
            "skipped": False,
            "violations": sz_violations,
        }
    else:
        safezone_check = {
            "passed": True,
            "skipped": True,
            "violations": [],
        }

    return {
        "passed": len(issues) == 0,
        "platform": platform,
        "video": str(filepath),
        "issues": issues,
        "checks": {
            "resolution": {
                "passed": res_ok,
                "expected": f"{exp_w}x{exp_h}",
                "actual": f"{width}x{height}",
            },
            "audio": {
                "passed": audio_ok,
                "message": audio_msg,
            },
            "upload_limits": {
                "passed": limits_ok,
                "message": limits_msg,
            },
            "safezone": safezone_check,
        },
        "unsafe_areas": unsafe_areas,
    }


def check_video(
    filepath: str | Path,
    platform: str,
    rules: dict[str, Any],
    overlays_path: str | Path | None = None,
) -> bool:
    """Convenience boolean wrapper around lint_video()."""
    overlays = _load_overlays(overlays_path) if overlays_path is not None else None
    result = lint_video(filepath, platform, rules, overlays=overlays)
    return bool(result["passed"])


def _emit_error(message: str, as_json: bool) -> None:
    if as_json:
        print(json.dumps({"passed": False, "error": message}, indent=2))
    else:
        print(f"[ERROR] {message}", file=sys.stderr)


def _emit_result(result: dict[str, Any], as_json: bool) -> None:
    if as_json:
        print(json.dumps(result, indent=2))
        return

    platform = result["platform"]
    if result["passed"]:
        print(f"[OK] Video passed validation for {platform}.")
        return

    print(f"[FAIL] Video failed validation for {platform}:")
    for issue in result["issues"]:
        print(f"  - {issue}")
    print(f"[WARN] Safe zone constraints (approximate): {result['unsafe_areas']}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="shortform-safezone-lint",
        description=(
            "Pre-upload CLI linter for vertical short-form videos "
            "(TikTok, Instagram Reels, YouTube Shorts)."
        ),
    )
    parser.add_argument("video", help="Path to the video file to inspect.")
    parser.add_argument(
        "--platform",
        required=True,
        help="Target platform key defined in rules (built-in: tiktok, ig, shorts).",
    )
    parser.add_argument(
        "--overlays",
        default=None,
        help="Path to JSON file listing overlay bounding boxes for safe-zone checking.",
    )
    parser.add_argument(
        "--rules",
        default=None,
        help="Path to a custom rules JSON file to override built-in platform limits.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Emit machine-readable JSON output to stdout.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    video_path = Path(args.video)
    if not video_path.is_file():
        _emit_error(f"Video file not found: {video_path}", args.as_json)
        return EXIT_INPUT_ERROR

    try:
        rules = load_rules(args.rules)
        get_platform_rules(rules, args.platform)
    except RulesError as exc:
        _emit_error(str(exc), args.as_json)
        return EXIT_INPUT_ERROR

    overlays: list[dict[str, Any]] | None = None
    if args.overlays is not None:
        try:
            overlays = _load_overlays(args.overlays)
        except ValueError as exc:
            _emit_error(str(exc), args.as_json)
            return EXIT_INPUT_ERROR

    try:
        result = lint_video(video_path, args.platform, rules, overlays=overlays)
    except (ProbeError, RulesError, ValueError) as exc:
        _emit_error(str(exc), args.as_json)
        return EXIT_INPUT_ERROR

    _emit_result(result, args.as_json)
    return EXIT_OK if result["passed"] else EXIT_LINT_FAILED


if __name__ == "__main__":
    sys.exit(main())

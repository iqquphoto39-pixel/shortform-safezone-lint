"""Load and normalize platform lint rules."""

from __future__ import annotations

import json
from importlib import resources
from pathlib import Path
from typing import Any


class RulesError(ValueError):
    """Raised when a rules file cannot be loaded or is invalid."""


def unwrap_value(entry: Any) -> Any:
    """Extract the raw value from a metadata-wrapped rule entry."""
    if isinstance(entry, dict) and "value" in entry:
        return entry["value"]
    return entry


def load_rules(rules_path: str | Path | None = None) -> dict[str, Any]:
    """Load bundled rules.json or a user-supplied JSON file."""
    if rules_path is None:
        raw_text = (
            resources.files("shortform_safezone_lint")
            .joinpath("rules.json")
            .read_text(encoding="utf-8")
        )
        data = json.loads(raw_text)
    else:
        path = Path(rules_path)
        if not path.is_file():
            raise RulesError(f"Rules file not found: {path}")
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise RulesError(f"Failed to read rules file '{path}': {exc}") from exc

    if not isinstance(data, dict):
        raise RulesError("Rules JSON root must be an object.")
    return data


def get_platforms_map(rules: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Return the mapping of platform key -> platform rules dict."""
    if "platforms" in rules and isinstance(rules["platforms"], dict):
        return rules["platforms"]
    # Support simplified flat custom rules where top-level keys are platforms.
    return {
        k: v
        for k, v in rules.items()
        if isinstance(v, dict) and k not in {"defaults", "schema_version"}
    }


def get_platform_rules(rules: dict[str, Any], platform: str) -> dict[str, Any]:
    """Look up rules for a single platform or raise RulesError."""
    platforms = get_platforms_map(rules)
    if platform not in platforms or not isinstance(platforms[platform], dict):
        available = ", ".join(sorted(platforms.keys()))
        raise RulesError(
            f"Unknown platform '{platform}'. Available platforms: {available or '(none)'}."
        )
    return platforms[platform]


def get_audio_defaults(rules: dict[str, Any]) -> dict[str, float]:
    """Return audio silence-detection defaults from rules."""
    audio_cfg = {}
    defaults = rules.get("defaults")
    if isinstance(defaults, dict) and isinstance(defaults.get("audio"), dict):
        audio_cfg = defaults["audio"]
    return {
        "silence_threshold_db": float(
            unwrap_value(audio_cfg.get("silence_threshold_db", -40.0))
        ),
        "min_silence_sec": float(
            unwrap_value(audio_cfg.get("min_silence_sec", 1.0))
        ),
        "max_silent_ratio": float(
            unwrap_value(audio_cfg.get("max_silent_ratio", 0.5))
        ),
    }


def extract_unsafe_areas(platform_rules: dict[str, Any]) -> dict[str, str]:
    """Return only the directional margin percentages (top/bottom/left/right)."""
    raw = platform_rules.get("unsafe_areas", {})
    if not isinstance(raw, dict):
        return {"top": "0%", "bottom": "0%", "left": "0%", "right": "0%"}
    return {
        side: str(unwrap_value(raw.get(side, "0%")))
        for side in ("top", "bottom", "left", "right")
    }

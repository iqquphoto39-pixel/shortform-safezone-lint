"""Verify every numeric/rule value in bundled rules.json carries provenance metadata."""

import re

from shortform_safezone_lint.rules import load_rules

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
ESTIMATE_MARKERS = ("community estimate", "estimate")


def _has_valid_provenance(node: dict) -> bool:
    source_url = node.get("source_url")
    checked_on = node.get("checked_on")
    if (
        isinstance(source_url, str)
        and source_url.startswith("https://")
        and isinstance(checked_on, str)
        and DATE_RE.match(checked_on)
    ):
        return True

    source_label = node.get("source")
    if isinstance(source_label, str) and any(
        marker in source_label.lower() for marker in ESTIMATE_MARKERS
    ):
        return True

    return False


def _is_numeric_like(value) -> bool:
    if isinstance(value, bool):
        return False
    if isinstance(value, (int, float)):
        return True
    if isinstance(value, str):
        # Catch percentage strings ("15%"), resolutions ("1080x1920"), aspect ratios ("9:16")
        if re.fullmatch(r"\d+(\.\d+)?%", value.strip()):
            return True
        if re.fullmatch(r"\d+x\d+", value.strip().lower()):
            return True
        if re.fullmatch(r"\d+:\d+", value.strip()):
            return True
    return False


def test_all_rules_numeric_values_have_source_or_estimate():
    rules = load_rules()
    missing_provenance: list[str] = []

    def _walk(obj, path: str, parent_dict: dict | None = None):
        if isinstance(obj, dict):
            for key, val in obj.items():
                if key in {"schema_version", "source_url", "checked_on", "source", "note", "description"}:
                    continue
                child_path = f"{path}.{key}" if path else key
                if _is_numeric_like(val):
                    if not _has_valid_provenance(obj):
                        missing_provenance.append(child_path)
                else:
                    _walk(val, child_path, parent_dict=obj)
        elif isinstance(obj, list):
            for idx, item in enumerate(obj):
                child_path = f"{path}[{idx}]"
                if _is_numeric_like(item):
                    if parent_dict is None or not _has_valid_provenance(parent_dict):
                        missing_provenance.append(child_path)
                else:
                    _walk(item, child_path, parent_dict=parent_dict)

    _walk(rules, "")
    assert missing_provenance == [], (
        f"Rules entries missing source_url+checked_on or estimate marker: {missing_provenance}"
    )


def test_bundled_platforms_present():
    rules = load_rules()
    platforms = rules.get("platforms", {})
    assert set(platforms.keys()) == {"tiktok", "ig", "shorts"}
    for name, cfg in platforms.items():
        assert _has_valid_provenance(cfg["resolution"]), f"{name}.resolution missing provenance"
        assert _has_valid_provenance(cfg["aspect_ratio"]), f"{name}.aspect_ratio missing provenance"
        assert _has_valid_provenance(cfg["unsafe_areas"]), f"{name}.unsafe_areas missing provenance"
        limits = cfg["upload_limits"]
        for field in ("max_duration_sec", "max_file_size_bytes", "allowed_containers"):
            assert _has_valid_provenance(limits[field]), f"{name}.upload_limits.{field} missing provenance"

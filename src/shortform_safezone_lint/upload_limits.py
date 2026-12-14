"""Platform upload-limit validation (file size, duration, container format)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from shortform_safezone_lint.rules import unwrap_value


def _format_bytes(num_bytes: int) -> str:
    """Format a byte count for human-readable diagnostic messages."""
    gib = 1024**3
    mib = 1024**2
    if num_bytes >= gib and num_bytes % gib == 0:
        return f"{num_bytes // gib} GB"
    if num_bytes >= mib and num_bytes % mib == 0:
        return f"{num_bytes // mib} MB"
    return f"{num_bytes} bytes"


def check_upload_limits(
    filepath: str | Path,
    probe: dict[str, Any],
    platform_rules: dict[str, Any],
    platform_name: str = "target platform",
) -> tuple[bool, str]:
    """Validate file size, duration, and container format against platform rules."""
    limits = platform_rules.get("upload_limits", {})
    if not isinstance(limits, dict):
        return True, "No upload limits configured."

    errors: list[str] = []

    max_size_raw = unwrap_value(limits.get("max_file_size_bytes"))
    if max_size_raw is not None:
        max_size = int(max_size_raw)
        file_size = os.path.getsize(filepath)
        if file_size > max_size:
            errors.append(
                f"File size ({file_size} bytes) exceeds {platform_name} limit "
                f"({_format_bytes(max_size)})."
            )

    max_dur_raw = unwrap_value(limits.get("max_duration_sec"))
    if max_dur_raw is not None:
        max_dur = float(max_dur_raw)
        duration = float(probe.get("format", {}).get("duration", 0))
        if duration > max_dur:
            errors.append(
                f"Duration ({duration:.1f}s) exceeds {platform_name} limit ({max_dur:g}s)."
            )

    containers_raw = unwrap_value(limits.get("allowed_containers"))
    if containers_raw is not None:
        allowed = [str(c).lower() for c in containers_raw]
        format_name = str(probe.get("format", {}).get("format_name", "")).lower()
        tokens = {tok.strip() for tok in format_name.split(",") if tok.strip()}
        if not any(c in tokens or c in format_name for c in allowed):
            allowed_label = "/".join(c.upper() for c in allowed)
            errors.append(
                f"Container format '{format_name}' is not in allowed formats ({allowed_label})."
            )

    if errors:
        return False, "; ".join(errors)

    return True, "Upload limit checks passed."

"""Safe-zone coordinate validation for on-screen overlays."""

from __future__ import annotations

from typing import Any

from shortform_safezone_lint.rules import extract_unsafe_areas


def parse_percentage(pct_str: str | int | float) -> float:
    """Convert a percentage string (e.g. '10%') into a fractional float (0.1)."""
    if isinstance(pct_str, (int, float)):
        return float(pct_str) / 100.0
    return float(str(pct_str).strip().rstrip("%")) / 100.0


def validate_safezone(
    width: int,
    height: int,
    platform_rules: dict[str, Any],
    overlays: list[dict[str, Any]],
) -> list[str]:
    """Check whether all overlay boxes lie within the platform safe rectangle."""
    unsafe_areas = extract_unsafe_areas(platform_rules)

    top_margin = int(height * parse_percentage(unsafe_areas.get("top", "0%")))
    bottom_margin = int(height * parse_percentage(unsafe_areas.get("bottom", "0%")))
    left_margin = int(width * parse_percentage(unsafe_areas.get("left", "0%")))
    right_margin = int(width * parse_percentage(unsafe_areas.get("right", "0%")))

    safe_x_min = left_margin
    safe_x_max = width - right_margin
    safe_y_min = top_margin
    safe_y_max = height - bottom_margin

    violations: list[str] = []

    for overlay in overlays:
        ox = overlay.get("x", 0)
        oy = overlay.get("y", 0)
        ow = overlay.get("width", 0)
        oh = overlay.get("height", 0)
        o_id = overlay.get("id", "unknown")

        is_safe = (
            ox >= safe_x_min
            and (ox + ow) <= safe_x_max
            and oy >= safe_y_min
            and (oy + oh) <= safe_y_max
        )

        if not is_safe:
            violations.append(
                f"Overlay '{o_id}' [x:{ox}, y:{oy}, w:{ow}, h:{oh}] falls outside safe zone "
                f"(Safe rect: x:{safe_x_min}-{safe_x_max}, y:{safe_y_min}-{safe_y_max})"
            )

    return violations

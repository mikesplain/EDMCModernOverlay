"""Pure Gamescope environment detection and XWayland display selection."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable, Dict, Mapping, Optional, Sequence, Tuple

GAMESCOPE_ENABLE_ENV = "EDMC_OVERLAY_GAMESCOPE"
GAMESCOPE_DISPLAY_ENV = "EDMC_OVERLAY_GAMESCOPE_DISPLAY"
GAMESCOPE_HOST_UNSET_KEYS = ("XAUTHORITY", "WAYLAND_DISPLAY")
GAMESCOPE_HOST_ENV_PATH = "/usr/bin/env"
GAMESCOPE_HOST_XPROP_PATH = "/usr/bin/xprop"
_TRUTHY_VALUES = frozenset({"1", "true", "yes", "on", "enabled"})
_FALSY_VALUES = frozenset({"0", "false", "no", "off", "disabled"})
_SERVER_ID_PATTERN = re.compile(r"GAMESCOPE_XWAYLAND_SERVER_ID[^=]*=\s*(\d+)")

DisplayProbe = Callable[[str], Optional[int]]


@dataclass(frozen=True)
class GamescopeDetection:
    """Result of deciding whether Gamescope launch policy should be used."""

    enabled: bool
    reason: str


def build_flatpak_gamescope_probe_command(
    flatpak_spawn_path: str,
    display: str,
) -> list[str]:
    """Build a host probe without resolving host tools through the sandbox PATH."""

    return [
        str(flatpak_spawn_path),
        "--host",
        GAMESCOPE_HOST_ENV_PATH,
        "-u",
        "XAUTHORITY",
        "-u",
        "WAYLAND_DISPLAY",
        f"DISPLAY={display}",
        GAMESCOPE_HOST_XPROP_PATH,
        "-root",
        "GAMESCOPE_XWAYLAND_SERVER_ID",
    ]


def detect_gamescope(environment: Mapping[str, str]) -> GamescopeDetection:
    """Detect Gamescope from an explicit override or positive session evidence."""

    explicit = str(environment.get(GAMESCOPE_ENABLE_ENV, "")).strip().lower()
    if explicit in _FALSY_VALUES:
        return GamescopeDetection(False, f"{GAMESCOPE_ENABLE_ENV}=0")
    if explicit in _TRUTHY_VALUES:
        return GamescopeDetection(True, f"{GAMESCOPE_ENABLE_ENV}=1")
    if environment.get("GAMESCOPE_WAYLAND_DISPLAY"):
        return GamescopeDetection(True, "GAMESCOPE_WAYLAND_DISPLAY")
    for key in ("XDG_SESSION_DESKTOP", "XDG_CURRENT_DESKTOP"):
        value = str(environment.get(key, "")).strip().lower()
        if "gamescope" in value:
            return GamescopeDetection(True, key)
    return GamescopeDetection(False, "no Gamescope runtime evidence")


def gamescope_display_candidates(
    environment: Mapping[str, str],
    *,
    scan_limit: int = 8,
) -> Tuple[str, ...]:
    """Return stable, de-duplicated X11 displays to probe for server index zero."""

    candidates = []

    def _append(value: object) -> None:
        display = str(value or "").strip()
        if display and display not in candidates:
            candidates.append(display)

    _append(environment.get(GAMESCOPE_DISPLAY_ENV))
    _append(environment.get("DISPLAY"))
    for index in range(max(0, int(scan_limit))):
        _append(f":{index}")
    return tuple(candidates)


def parse_gamescope_xwayland_server_id(output: str) -> Optional[int]:
    """Parse the server index reported by ``xprop -root``."""

    match = _SERVER_ID_PATTERN.search(str(output or ""))
    if match is None:
        return None
    try:
        return int(match.group(1))
    except ValueError:
        return None


def select_gamescope_root_display(
    candidates: Sequence[str],
    probe: DisplayProbe,
) -> Optional[str]:
    """Return the first candidate positively identified as XWayland server zero."""

    seen = set()
    for candidate in candidates:
        display = str(candidate or "").strip()
        if not display or display in seen:
            continue
        seen.add(display)
        try:
            server_id = probe(display)
        except Exception:
            continue
        if server_id == 0:
            return display
    return None


def build_gamescope_launch_environment(
    environment: Mapping[str, str],
    root_display: str,
) -> Dict[str, str]:
    """Build the normalized client environment for Gamescope's root XWayland."""

    display = str(root_display or "").strip()
    if not display:
        raise ValueError("Gamescope root display is required")
    resolved = dict(environment)
    for key in GAMESCOPE_HOST_UNSET_KEYS:
        resolved.pop(key, None)
    resolved["DISPLAY"] = display
    resolved[GAMESCOPE_ENABLE_ENV] = "1"
    resolved[GAMESCOPE_DISPLAY_ENV] = display
    resolved["EDMC_OVERLAY_SESSION_TYPE"] = "x11"
    resolved["EDMC_OVERLAY_COMPOSITOR"] = "gamescope"
    resolved["EDMC_OVERLAY_FORCE_XWAYLAND"] = "1"
    resolved["QT_QPA_PLATFORM"] = "xcb"
    return resolved


def build_gamescope_bootstrap_environment(environment: Mapping[str, str]) -> Dict[str, str]:
    """Prepare a host client to resolve the root display before importing Qt."""

    resolved = dict(environment)
    for key in GAMESCOPE_HOST_UNSET_KEYS:
        resolved.pop(key, None)
    resolved[GAMESCOPE_ENABLE_ENV] = "1"
    resolved["EDMC_OVERLAY_SESSION_TYPE"] = "x11"
    resolved["EDMC_OVERLAY_COMPOSITOR"] = "gamescope"
    resolved["EDMC_OVERLAY_FORCE_XWAYLAND"] = "1"
    resolved["QT_QPA_PLATFORM"] = "xcb"
    return resolved

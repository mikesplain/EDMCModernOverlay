"""Best-effort X11 property integration for Gamescope overlay surfaces."""
from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from typing import Any, Callable, Optional, Tuple

GAMESCOPE_EXTERNAL_OVERLAY_ATOM = "GAMESCOPE_EXTERNAL_OVERLAY"

CommandRunner = Callable[..., Any]
CommandLookup = Callable[[str], Optional[str]]


@dataclass(frozen=True)
class GamescopePropertyResult:
    applied: bool
    reason: str
    command: Tuple[str, ...] = ()


def build_gamescope_property_command(xprop_path: str, window_id: int) -> Tuple[str, ...]:
    """Build the exact xprop command Gamescope expects for an external overlay."""

    if int(window_id) <= 0:
        raise ValueError("A positive X11 window id is required")
    return (
        str(xprop_path),
        "-id",
        hex(int(window_id)),
        "-f",
        GAMESCOPE_EXTERNAL_OVERLAY_ATOM,
        "32c",
        "-set",
        GAMESCOPE_EXTERNAL_OVERLAY_ATOM,
        "1",
    )


def apply_gamescope_external_overlay(
    window_id: int,
    *,
    command_lookup: CommandLookup = shutil.which,
    command_runner: CommandRunner = subprocess.run,
) -> GamescopePropertyResult:
    """Apply the Gamescope atom without allowing missing tools or failures to crash."""

    xprop_path = command_lookup("xprop")
    if not xprop_path:
        return GamescopePropertyResult(False, "xprop not found")
    try:
        command = build_gamescope_property_command(xprop_path, window_id)
    except (TypeError, ValueError) as exc:
        return GamescopePropertyResult(False, str(exc))
    try:
        completed = command_runner(
            list(command),
            check=False,
            capture_output=True,
            text=True,
            timeout=1.0,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return GamescopePropertyResult(False, f"xprop execution failed: {exc}", command)
    return_code = int(getattr(completed, "returncode", 1))
    if return_code != 0:
        stderr = str(getattr(completed, "stderr", "") or "").strip()
        reason = f"xprop exited with status {return_code}"
        if stderr:
            reason = f"{reason}: {stderr}"
        return GamescopePropertyResult(False, reason, command)
    return GamescopePropertyResult(True, "applied", command)

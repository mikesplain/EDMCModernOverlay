"""Resolve Gamescope's root XWayland display before importing the Qt client."""
from __future__ import annotations

import logging
import os
import subprocess
import sys
import time
from typing import Callable, Mapping, MutableMapping, Optional

from overlay_plugin.gamescope_environment import (
    GAMESCOPE_DISPLAY_ENV,
    build_gamescope_launch_environment,
    gamescope_display_candidates,
    parse_gamescope_xwayland_server_id,
    select_gamescope_root_display,
)

LOGGER = logging.getLogger(__name__)
ProbeRunner = Callable[..., subprocess.CompletedProcess[str]]


def _probe_server_id(
    display: str,
    *,
    environment: Mapping[str, str],
    runner: ProbeRunner,
) -> Optional[int]:
    probe_env = dict(environment)
    probe_env.pop("XAUTHORITY", None)
    probe_env.pop("WAYLAND_DISPLAY", None)
    probe_env["DISPLAY"] = display
    try:
        result = runner(
            ["/usr/bin/xprop", "-root", "GAMESCOPE_XWAYLAND_SERVER_ID"],
            check=False,
            capture_output=True,
            text=True,
            timeout=3.0,
            env=probe_env,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    return parse_gamescope_xwayland_server_id(result.stdout)


def prepare_gamescope_environment(
    environment: MutableMapping[str, str],
    *,
    runner: ProbeRunner = subprocess.run,
    attempts: int = 5,
    retry_delay: float = 0.25,
    sleep: Callable[[float], None] = time.sleep,
) -> Optional[str]:
    """Resolve and apply Gamescope's server-zero display to a host environment."""

    candidates = gamescope_display_candidates(environment)
    for attempt in range(max(1, int(attempts))):
        selected = select_gamescope_root_display(
            candidates,
            lambda display: _probe_server_id(display, environment=environment, runner=runner),
        )
        if selected:
            resolved = build_gamescope_launch_environment(environment, selected)
            environment.clear()
            environment.update(resolved)
            return selected
        if attempt + 1 < max(1, int(attempts)):
            sleep(max(0.0, float(retry_delay)))
    return None


def main() -> None:
    selected = prepare_gamescope_environment(os.environ)
    if selected is None:
        requested = os.environ.get(GAMESCOPE_DISPLAY_ENV, "auto")
        LOGGER.error("Gamescope root XWayland display was not found (requested=%s)", requested)
        raise SystemExit(1)
    os.execv(
        sys.executable,
        [sys.executable, "-m", "overlay_client.overlay_client", *sys.argv[1:]],
    )


if __name__ == "__main__":
    main()

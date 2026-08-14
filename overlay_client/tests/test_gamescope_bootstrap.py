from __future__ import annotations

import subprocess

from overlay_client.gamescope_bootstrap import prepare_gamescope_environment


def test_prepare_gamescope_environment_selects_root_before_qt() -> None:
    environment = {
        "DISPLAY": ":1",
        "XAUTHORITY": "/run/flatpak/Xauthority",
        "WAYLAND_DISPLAY": "gamescope-0",
        "EDMC_OVERLAY_GAMESCOPE": "1",
    }
    probed: list[str] = []

    def _run(_command, **kwargs):
        display = kwargs["env"]["DISPLAY"]
        probed.append(display)
        server_id = 0 if display == ":0" else 1
        return subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout=f"GAMESCOPE_XWAYLAND_SERVER_ID(CARDINAL) = {server_id}\n",
            stderr="",
        )

    selected = prepare_gamescope_environment(environment, runner=_run, attempts=1)

    assert selected == ":0"
    assert probed[:2] == [":1", ":0"]
    assert environment["DISPLAY"] == ":0"
    assert environment["QT_QPA_PLATFORM"] == "xcb"
    assert environment["EDMC_OVERLAY_COMPOSITOR"] == "gamescope"
    assert "XAUTHORITY" not in environment
    assert "WAYLAND_DISPLAY" not in environment


def test_prepare_gamescope_environment_retries_transient_failure() -> None:
    environment = {"DISPLAY": ":1", "EDMC_OVERLAY_GAMESCOPE": "1"}
    rounds = 0
    sleeps: list[float] = []

    def _run(_command, **kwargs):
        nonlocal rounds
        if kwargs["env"]["DISPLAY"] == ":1":
            rounds += 1
        if rounds == 1:
            return subprocess.CompletedProcess(args=[], returncode=1, stdout="", stderr="not ready")
        server_id = 0 if kwargs["env"]["DISPLAY"] == ":0" else 1
        return subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout=f"GAMESCOPE_XWAYLAND_SERVER_ID(CARDINAL) = {server_id}\n",
            stderr="",
        )

    selected = prepare_gamescope_environment(
        environment,
        runner=_run,
        attempts=2,
        retry_delay=0.25,
        sleep=sleeps.append,
    )

    assert selected == ":0"
    assert sleeps == [0.25]


def test_prepare_gamescope_environment_preserves_state_when_unresolved() -> None:
    environment = {"DISPLAY": ":1", "EDMC_OVERLAY_GAMESCOPE": "1"}
    original = dict(environment)

    result = prepare_gamescope_environment(
        environment,
        runner=lambda *_args, **_kwargs: subprocess.CompletedProcess(
            args=[], returncode=1, stdout="", stderr="unavailable"
        ),
        attempts=1,
    )

    assert result is None
    assert environment == original

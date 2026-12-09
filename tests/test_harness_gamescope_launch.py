from __future__ import annotations

from pathlib import Path
from typing import Any, Iterator

import pytest

try:
    import tkinter  # noqa: F401
except ModuleNotFoundError:
    pytest.skip("Gamescope launch harness requires Tk", allow_module_level=True)

import load
from tests.harness_fixtures import harness_runtime_context

pytestmark = pytest.mark.harness


@pytest.fixture
def harness_runtime(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[Any]:
    with harness_runtime_context(monkeypatch, tmp_path, register_journal=False) as (
        _harness,
        runtime,
        _adapter,
    ):
        yield runtime


def test_gamescope_flatpak_launch_targets_root_xwayland(
    harness_runtime: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime = harness_runtime
    monkeypatch.setattr(load.sys, "platform", "linux")
    monkeypatch.setenv("GAMESCOPE_WAYLAND_DISPLAY", "gamescope-0")
    monkeypatch.setenv("DISPLAY", ":1")
    monkeypatch.setenv("XAUTHORITY", "/run/flatpak/Xauthority")
    monkeypatch.setenv("WAYLAND_DISPLAY", "gamescope-0")
    monkeypatch.setenv("XDG_SESSION_TYPE", "x11")
    runtime._flatpak_context = {
        "is_flatpak": True,
        "app_id": "io.edcd.EDMarketConnector",
    }
    runtime._gamescope_display_resolved = False
    runtime._gamescope_root_display = None
    probes: list[str] = []

    def _probe(display: str):
        probes.append(display)
        return {":1": 1, ":0": 0}.get(display)

    monkeypatch.setattr(runtime, "_probe_gamescope_xwayland_server", _probe)

    environment = runtime._build_overlay_environment()

    assert probes[:2] == [":1", ":0"]
    assert environment["DISPLAY"] == ":0"
    assert environment["QT_QPA_PLATFORM"] == "xcb"
    assert environment["EDMC_OVERLAY_GAMESCOPE"] == "1"
    assert environment["EDMC_OVERLAY_FORCE_XWAYLAND"] == "1"
    assert "XAUTHORITY" not in environment
    assert "WAYLAND_DISPLAY" not in environment


def test_flatpak_host_command_unsets_sandbox_display_credentials(
    harness_runtime: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime = harness_runtime
    runtime._flatpak_context = {"is_flatpak": True}
    monkeypatch.setattr(load.shutil, "which", lambda name: "/usr/bin/flatpak-spawn" if name == "flatpak-spawn" else None)
    monkeypatch.setattr(runtime, "_flatpak_host_python_path", lambda: "/plugin/overlay_client/.venv/bin/python")
    environment = {
        "DISPLAY": ":0",
        "EDMC_OVERLAY_GAMESCOPE": "1",
        "EDMC_OVERLAY_GAMESCOPE_DISPLAY": ":0",
        "QT_QPA_PLATFORM": "xcb",
    }

    command = runtime._flatpak_host_command(environment)

    assert command is not None
    assert "--env=DISPLAY=:0" in command
    assert "--env=EDMC_OVERLAY_GAMESCOPE=1" in command
    assert command[-6:] == [
        "/usr/bin/env",
        "-u",
        "XAUTHORITY",
        "-u",
        "WAYLAND_DISPLAY",
        "/plugin/overlay_client/.venv/bin/python",
    ]


def test_non_gamescope_environment_preserves_existing_display(
    harness_runtime: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime = harness_runtime
    monkeypatch.setattr(load.sys, "platform", "linux")
    monkeypatch.delenv("GAMESCOPE_WAYLAND_DISPLAY", raising=False)
    monkeypatch.delenv("EDMC_OVERLAY_GAMESCOPE", raising=False)
    monkeypatch.delenv("EDMC_OVERLAY_GAMESCOPE_DISPLAY", raising=False)
    monkeypatch.setenv("DISPLAY", ":42")
    monkeypatch.setenv("XDG_SESSION_TYPE", "x11")
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "KDE")

    environment = runtime._build_overlay_environment()

    assert environment["DISPLAY"] == ":42"
    assert "EDMC_OVERLAY_GAMESCOPE" not in environment


def test_gamescope_root_probe_failure_is_not_cached(
    harness_runtime: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime = harness_runtime
    monkeypatch.setattr(load.sys, "platform", "linux")
    monkeypatch.setenv("GAMESCOPE_WAYLAND_DISPLAY", "gamescope-0")
    monkeypatch.setenv("DISPLAY", ":1")
    runtime._flatpak_context = {"is_flatpak": True, "app_id": "io.edcd.EDMarketConnector"}
    probe_round = 0

    def _probe(display: str):
        nonlocal probe_round
        if display == ":1":
            probe_round += 1
        if probe_round >= 2:
            return {":1": 1, ":0": 0}.get(display)
        return None

    monkeypatch.setattr(runtime, "_probe_gamescope_xwayland_server", _probe)

    first_environment = runtime._build_overlay_environment()
    second_environment = runtime._build_overlay_environment()

    assert first_environment["DISPLAY"] == ":1"
    assert first_environment["EDMC_OVERLAY_GAMESCOPE"] == "1"
    assert first_environment["QT_QPA_PLATFORM"] == "xcb"
    assert "EDMC_OVERLAY_GAMESCOPE_DISPLAY" not in first_environment
    assert second_environment["DISPLAY"] == ":0"
    assert second_environment["EDMC_OVERLAY_GAMESCOPE_DISPLAY"] == ":0"


def test_gamescope_watchdog_launches_pre_qt_host_bootstrap(
    harness_runtime: Any,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    runtime = harness_runtime
    overlay_root = tmp_path / "overlay_client"
    overlay_root.mkdir()
    captured: dict[str, Any] = {}

    class _Watchdog:
        def __init__(self, command, working_dir, **kwargs):
            captured["command"] = list(command)
            captured["working_dir"] = working_dir
            captured["kwargs"] = kwargs

        def start(self) -> None:
            captured["started"] = True

    launch_environment = {
        "DISPLAY": ":1",
        "EDMC_OVERLAY_GAMESCOPE": "1",
        "EDMC_OVERLAY_COMPOSITOR": "gamescope",
        "QT_QPA_PLATFORM": "xcb",
    }
    monkeypatch.setattr(load, "OverlayWatchdog", _Watchdog)
    monkeypatch.setattr(runtime, "_locate_overlay_client", lambda: overlay_root)
    monkeypatch.setattr(runtime, "_build_overlay_environment", lambda: dict(launch_environment))
    monkeypatch.setattr(runtime, "_locate_overlay_python", lambda _environment: ["/host/python"])

    assert runtime._start_watchdog() is True
    assert captured["command"] == [
        "/host/python",
        "-m",
        "overlay_client.gamescope_bootstrap",
    ]
    assert captured["started"] is True
    assert callable(captured["kwargs"]["launch_resolver"])

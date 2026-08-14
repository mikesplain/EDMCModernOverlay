from __future__ import annotations

import logging
from types import SimpleNamespace

import pytest
from PyQt6.QtWidgets import QApplication, QWidget

from overlay_client.gamescope_x11 import (
    GAMESCOPE_EXTERNAL_OVERLAY_ATOM,
    apply_gamescope_external_overlay,
    build_gamescope_property_command,
)
from overlay_client.platform_integration import (
    PlatformContext,
    _GamescopeXcbIntegration,
)


def test_property_command_uses_cardinal_32_and_value_one() -> None:
    command = build_gamescope_property_command("/usr/bin/xprop", 0x5000007)

    assert command == (
        "/usr/bin/xprop",
        "-id",
        "0x5000007",
        "-f",
        GAMESCOPE_EXTERNAL_OVERLAY_ATOM,
        "32c",
        "-set",
        GAMESCOPE_EXTERNAL_OVERLAY_ATOM,
        "1",
    )


def test_property_command_rejects_invalid_window_id() -> None:
    with pytest.raises(ValueError, match="positive X11 window id"):
        build_gamescope_property_command("xprop", 0)


def test_apply_property_reports_missing_xprop() -> None:
    result = apply_gamescope_external_overlay(42, command_lookup=lambda _name: None)

    assert result.applied is False
    assert result.reason == "xprop not found"


def test_apply_property_runs_injected_command() -> None:
    calls = []

    def _run(command, **kwargs):
        calls.append((command, kwargs))
        return SimpleNamespace(returncode=0, stderr="")

    result = apply_gamescope_external_overlay(
        42,
        command_lookup=lambda _name: "/usr/bin/xprop",
        command_runner=_run,
    )

    assert result.applied is True
    assert calls[0][0][-1] == "1"
    assert calls[0][1] == {
        "check": False,
        "capture_output": True,
        "text": True,
        "timeout": 1.0,
    }


def test_apply_property_reports_command_failure() -> None:
    result = apply_gamescope_external_overlay(
        42,
        command_lookup=lambda _name: "/usr/bin/xprop",
        command_runner=lambda *_args, **_kwargs: SimpleNamespace(
            returncode=1,
            stderr="BadWindow",
        ),
    )

    assert result.applied is False
    assert result.reason == "xprop exited with status 1: BadWindow"


class _FakeWidget:
    def __init__(self, window_id: int) -> None:
        self.window_id = window_id

    def winId(self) -> int:
        return self.window_id


class _FakeLogger:
    def __init__(self) -> None:
        self.info_calls = []
        self.warning_calls = []

    def info(self, *args) -> None:
        self.info_calls.append(args)

    def warning(self, *args) -> None:
        self.warning_calls.append(args)


def test_gamescope_integration_applies_once_per_native_window(monkeypatch) -> None:
    widget = _FakeWidget(0x100)
    logger = _FakeLogger()
    applied = []

    def _apply(window_id: int):
        applied.append(window_id)
        return SimpleNamespace(applied=True, reason="applied")

    monkeypatch.setattr("overlay_client.platform_integration.apply_gamescope_external_overlay", _apply)
    integration = _GamescopeXcbIntegration(
        widget,
        logger,
        PlatformContext(gamescope=True, force_xwayland=True),
    )

    integration.prepare_window(object())
    integration.prepare_window(object())
    widget.window_id = 0x200
    integration.prepare_window(object())

    assert applied == [0x100, 0x200]
    assert len(logger.info_calls) == 2


@pytest.mark.pyqt_required
def test_gamescope_integration_applies_to_realized_qt_window(monkeypatch) -> None:
    app = QApplication.instance() or QApplication([])
    widget = QWidget()
    applied = []

    def _apply(window_id: int):
        applied.append(window_id)
        return SimpleNamespace(applied=True, reason="applied")

    monkeypatch.setattr("overlay_client.platform_integration.apply_gamescope_external_overlay", _apply)
    integration = _GamescopeXcbIntegration(
        widget,
        logging.getLogger("test.gamescope.integration"),
        PlatformContext(gamescope=True, force_xwayland=True),
    )
    try:
        widget.show()
        app.processEvents()

        integration.prepare_window(widget.windowHandle())

        assert applied == [int(widget.winId())]
    finally:
        widget.close()

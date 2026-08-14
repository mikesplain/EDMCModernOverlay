from __future__ import annotations

import logging

import pytest
from PyQt6.QtWidgets import QApplication

from overlay_client.client_config import InitialClientSettings
from overlay_client.debug_config import DebugConfig
from overlay_client.gamescope_geometry import select_gamescope_output
from overlay_client.overlay_client import OverlayWindow
from overlay_client.window_tracking import (
    GamescopeFixedOutputTracker,
    create_elite_window_tracker,
)


def test_select_output_prefers_origin_over_larger_offset_monitor() -> None:
    selected = select_gamescope_output(
        [
            ("external", 1280, 0, 2560, 1440),
            ("gamescope", 0, 0, 1280, 800),
        ]
    )

    assert selected == ("gamescope", 0, 0, 1280, 800)


def test_select_output_ignores_invalid_geometry() -> None:
    assert select_gamescope_output([("invalid", 0, 0, 0, 800)]) is None


def test_fixed_output_tracker_reports_visible_foreground_geometry() -> None:
    tracker = GamescopeFixedOutputTracker(
        logging.getLogger("test.gamescope.geometry"),
        lambda: [("gamescope", 0, 0, 1280, 800)],
    )

    state = tracker.poll()

    assert state is not None
    assert (state.x, state.y, state.width, state.height) == (0, 0, 1280, 800)
    assert state.is_visible is True
    assert state.is_foreground is True


def test_factory_bypasses_wmctrl_in_gamescope(monkeypatch) -> None:
    monkeypatch.setattr("overlay_client.window_tracking.sys.platform", "linux")
    monkeypatch.setenv("EDMC_OVERLAY_GAMESCOPE", "1")

    tracker = create_elite_window_tracker(
        logging.getLogger("test.gamescope.factory"),
        monitor_provider=lambda: [("gamescope", 0, 0, 1280, 800)],
    )

    assert isinstance(tracker, GamescopeFixedOutputTracker)


@pytest.mark.pyqt_required
def test_fixed_tracker_sizes_and_shows_real_overlay_window() -> None:
    app = QApplication.instance() or QApplication([])
    screen = app.primaryScreen()
    assert screen is not None
    screen_geometry = screen.geometry()
    expected = (
        screen_geometry.x(),
        screen_geometry.y(),
        screen_geometry.width(),
        screen_geometry.height(),
    )
    window = OverlayWindow(InitialClientSettings(), DebugConfig())
    tracker = GamescopeFixedOutputTracker(
        logging.getLogger("test.gamescope.qt_geometry"),
        lambda: [("gamescope", *expected)],
    )
    try:
        window.set_window_tracker(tracker)
        app.processEvents()

        geometry = window.geometry()
        assert (geometry.x(), geometry.y(), geometry.width(), geometry.height()) == expected
        assert window.isVisible() is True
    finally:
        window._legacy_timer.stop()
        window._modifier_timer.stop()
        window._tracking_timer.stop()
        window.close()

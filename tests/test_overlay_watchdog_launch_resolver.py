from __future__ import annotations

from pathlib import Path

from overlay_plugin.overlay_watchdog import OverlayWatchdog


def test_launch_resolver_defers_without_consuming_process_restart() -> None:
    calls = 0
    messages: list[str] = []

    def _resolve_launch():
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError("display not ready")
        return (["/resolved/python", "-m", "overlay"], {"DISPLAY": ":0"})

    watchdog = OverlayWatchdog(
        ["/initial/python"],
        Path("/plugin/overlay_client"),
        log=messages.append,
        launch_resolver=_resolve_launch,
    )

    assert watchdog._refresh_launch_spec() is False
    assert list(watchdog._restart_times) == []
    assert watchdog._refresh_launch_spec() is True
    assert watchdog._command == ["/resolved/python", "-m", "overlay"]
    assert watchdog._env == {"DISPLAY": ":0"}
    assert messages == [
        "Overlay launch preparation deferred: display not ready",
        "Overlay launch preparation resumed",
    ]

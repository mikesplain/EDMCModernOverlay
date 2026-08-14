from __future__ import annotations

from overlay_plugin.gamescope_environment import (
    build_flatpak_gamescope_probe_command,
    build_gamescope_bootstrap_environment,
    build_gamescope_launch_environment,
    detect_gamescope,
    gamescope_display_candidates,
    parse_gamescope_xwayland_server_id,
    select_gamescope_root_display,
)


def test_flatpak_probe_uses_absolute_host_tool_paths() -> None:
    command = build_flatpak_gamescope_probe_command("/usr/bin/flatpak-spawn", ":0")

    assert command == [
        "/usr/bin/flatpak-spawn",
        "--host",
        "/usr/bin/env",
        "-u",
        "XAUTHORITY",
        "-u",
        "WAYLAND_DISPLAY",
        "DISPLAY=:0",
        "/usr/bin/xprop",
        "-root",
        "GAMESCOPE_XWAYLAND_SERVER_ID",
    ]


def test_detect_gamescope_from_wayland_display() -> None:
    detection = detect_gamescope({"GAMESCOPE_WAYLAND_DISPLAY": "gamescope-0"})

    assert detection.enabled is True
    assert detection.reason == "GAMESCOPE_WAYLAND_DISPLAY"


def test_detect_gamescope_explicit_disable_wins_over_session_evidence() -> None:
    detection = detect_gamescope(
        {
            "EDMC_OVERLAY_GAMESCOPE": "0",
            "GAMESCOPE_WAYLAND_DISPLAY": "gamescope-0",
            "XDG_CURRENT_DESKTOP": "gamescope",
        }
    )

    assert detection.enabled is False
    assert detection.reason == "EDMC_OVERLAY_GAMESCOPE=0"


def test_detect_gamescope_explicit_enable_without_session_evidence() -> None:
    detection = detect_gamescope({"EDMC_OVERLAY_GAMESCOPE": "yes"})

    assert detection.enabled is True
    assert detection.reason == "EDMC_OVERLAY_GAMESCOPE=1"


def test_detect_gamescope_does_not_use_steamos_identity_alone() -> None:
    detection = detect_gamescope({"ID": "steamos", "VARIANT_ID": "steamdeck"})

    assert detection.enabled is False


def test_display_candidates_prefer_override_then_inherited_display() -> None:
    candidates = gamescope_display_candidates(
        {
            "EDMC_OVERLAY_GAMESCOPE_DISPLAY": ":7",
            "DISPLAY": ":1",
        },
        scan_limit=3,
    )

    assert candidates == (":7", ":1", ":0", ":2")


def test_parse_gamescope_xwayland_server_id() -> None:
    output = "GAMESCOPE_XWAYLAND_SERVER_ID(CARDINAL) = 0\n"

    assert parse_gamescope_xwayland_server_id(output) == 0
    assert parse_gamescope_xwayland_server_id("xprop: unable to open display") is None


def test_select_root_display_uses_positive_server_zero_probe() -> None:
    server_ids = {":1": 1, ":0": 0}

    selected = select_gamescope_root_display(
        (":1", ":0", ":2"),
        server_ids.get,
    )

    assert selected == ":0"


def test_select_root_display_ignores_probe_failures() -> None:
    def _probe(display: str):
        if display == ":1":
            raise OSError("display unavailable")
        return None

    assert select_gamescope_root_display((":1", ":2"), _probe) is None


def test_build_launch_environment_targets_root_xwayland_and_xcb() -> None:
    original = {
        "DISPLAY": ":1",
        "XAUTHORITY": "/run/flatpak/Xauthority",
        "WAYLAND_DISPLAY": "wayland-0",
        "QT_QPA_PLATFORM": "wayland",
        "UNCHANGED": "value",
    }

    resolved = build_gamescope_launch_environment(original, ":0")

    assert resolved["DISPLAY"] == ":0"
    assert resolved["EDMC_OVERLAY_GAMESCOPE"] == "1"
    assert resolved["EDMC_OVERLAY_GAMESCOPE_DISPLAY"] == ":0"
    assert resolved["EDMC_OVERLAY_SESSION_TYPE"] == "x11"
    assert resolved["EDMC_OVERLAY_COMPOSITOR"] == "gamescope"
    assert resolved["EDMC_OVERLAY_FORCE_XWAYLAND"] == "1"
    assert resolved["QT_QPA_PLATFORM"] == "xcb"
    assert resolved["UNCHANGED"] == "value"
    assert "XAUTHORITY" not in resolved
    assert "WAYLAND_DISPLAY" not in resolved
    assert original["DISPLAY"] == ":1"


def test_build_launch_environment_requires_a_display() -> None:
    try:
        build_gamescope_launch_environment({}, "")
    except ValueError as exc:
        assert str(exc) == "Gamescope root display is required"
    else:
        raise AssertionError("missing display should fail")


def test_build_bootstrap_environment_marks_gamescope_without_changing_display() -> None:
    resolved = build_gamescope_bootstrap_environment(
        {
            "DISPLAY": ":1",
            "XAUTHORITY": "/run/flatpak/Xauthority",
            "WAYLAND_DISPLAY": "gamescope-0",
        }
    )

    assert resolved["DISPLAY"] == ":1"
    assert resolved["EDMC_OVERLAY_GAMESCOPE"] == "1"
    assert resolved["EDMC_OVERLAY_COMPOSITOR"] == "gamescope"
    assert resolved["QT_QPA_PLATFORM"] == "xcb"
    assert "XAUTHORITY" not in resolved
    assert "WAYLAND_DISPLAY" not in resolved

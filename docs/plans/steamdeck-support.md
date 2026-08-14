# Steam Deck / Gamescope Support Plan

## Goal

Make EDMC Modern Overlay work reliably in Steam Deck Gaming Mode without
unlocking or modifying the immutable SteamOS base image. Preserve existing
Windows, mutable Linux, Bazzite, Desktop Mode, and generic Wayland behavior.

The preferred design is a dedicated Gamescope/XWayland integration:

- launch the Qt overlay on Gamescope's XWayland display;
- identify its window with the `GAMESCOPE_EXTERNAL_OVERLAY` X11 property;
- size it to the Gamescope output without relying on `wmctrl`; and
- keep the Flatpak EDMC to host overlay-client launch boundary explicit.

## Status

| Phase | Description | Status |
| --- | --- | --- |
| Phase 0 | Prove the Gamescope contract on a physical Steam Deck. | Completed |
| Phase 1 | Extract and test Gamescope environment detection and launch policy. | Completed |
| Phase 2 | Add Gamescope X11 window integration and external-overlay property. | Completed |
| Phase 3 | Add fixed-output Gamescope geometry and visibility behavior. | Completed |
| Phase 4 | Make the SteamOS installer immutable-host aware. | In Progress |
| Phase 5 | Complete regression, GUI, and physical-device validation. | Not Started |

## Current Findings

- Gamescope recognizes `GAMESCOPE_EXTERNAL_OVERLAY` as a 32-bit X11
  `CARDINAL`, excludes external overlays from normal focus selection, and
  composites an external overlay above the game.
- Discover uses the same approach on SteamOS: connect to Gamescope's XWayland
  `DISPLAY`, remove `WAYLAND_DISPLAY`, and set `GAMESCOPE_EXTERNAL_OVERLAY` on
  the realized overlay window.
- The current overlay client already has an XCB integration seam and calls
  `PlatformController.prepare_window()` after the Qt native window exists.
- The current Flatpak host-launch path forwards Qt and EDMC overlay variables,
  but does not explicitly forward `DISPLAY` or Gamescope indicators and cannot
  currently express removal of `WAYLAND_DISPLAY`.
- The current Linux X11 tracker depends on `wmctrl`. SteamOS provides `xprop`
  and `xwininfo` in the reported environment but not `wmctrl`.
- SteamOS now has a dedicated immutable, validation-first installer profile
  with no package-manager command; mutable Arch behavior remains separate.
- The prototype branch linked from issue #146 is useful research but is not
  merge-ready: it contains an inverted `xprop` availability check, an undefined
  logging variable, inconsistent atom names, and no tests.

## Behavior Contracts

### Unchanged behavior

- Non-Gamescope sessions select the same platform integrations as before.
- Windows behavior and flags remain unchanged.
- Desktop Linux keeps its existing X11 or Wayland tracker.
- Bazzite retains its existing rpm-ostree handling.
- User environment overrides remain authoritative unless a documented
  Gamescope safety rule requires a conflict warning.
- The controller remains a separate process and must not be marked as a
  Gamescope external overlay.

### Gamescope invariants

- Gamescope mode is opt-in through positive runtime evidence or an explicit
  override; SteamOS identity alone must not force it in Desktop Mode.
- The overlay client uses the Gamescope XWayland display and the Qt XCB backend.
- The overlay window receives `GAMESCOPE_EXTERNAL_OVERLAY`, not
  `STEAM_EXTERNAL_OVERLAY`.
- Setting the X11 property is best-effort, observable, and safe to repeat after
  native-window recreation.
- Gamescope mode does not require `wmctrl`.
- The overlay occupies the active Gamescope output and remains click-through.
- No implementation step invokes a SteamOS package manager automatically.
- Missing display, `xprop`, or atom application produces a useful log message
  and a safe fallback rather than a crash or restart loop.

## Risks and Escape Hatches

| Risk | Mitigation / escape hatch |
| --- | --- |
| The inherited `DISPLAY` is not Gamescope's display. | Prefer inherited positive evidence, support `EDMC_OVERLAY_GAMESCOPE_DISPLAY`, and log the selected source. |
| Qt chooses Wayland before overrides are applied. | Resolve environment policy before choosing `QT_QPA_PLATFORM`; assert the final environment in tests. |
| Qt recreates the X11 window after changing flags. | Make atom application idempotent and call it from the established native-window preparation path. |
| The window appears but covers only part of the Deck output. | Use a Gamescope-specific fixed-output tracker based on `QScreen` geometry. |
| Focus-follow behavior hides the overlay. | Report the fixed Gamescope surface as visible/foreground and bypass normal Elite window tracking. |
| Steam/MangoHud performance overlays compete for the external-overlay slot. | Include performance-overlay on/off device tests and document any confirmed limitation. |
| Flatpak host launch leaks an outer Wayland display. | Explicitly clear or blank `WAYLAND_DISPLAY` in the spawned host process and test the command construction. |
| Automatic detection regresses Desktop Mode. | Require Gamescope runtime evidence; retain an environment disable override. |

## Phase 0: Physical Steam Deck Contract Probe

### Goal

Confirm the runtime facts that determine the implementation before changing
the launcher or window-management code.

### Test type selection

This phase is a manual system probe. Unit and harness tests cannot observe the
Steam Deck Gaming Mode compositor or its XWayland server.

| Stage | Description | Status |
| --- | --- | --- |
| 0.0 | Install EDMC and Modern Overlay, then prove the client launches in Desktop Mode. | Completed |
| 0.1 | Capture EDMC/overlay environment and Gamescope display evidence. | Completed |
| 0.2 | Locate the overlay X11 window and inspect its current properties/geometry. | Completed |
| 0.3 | Set `GAMESCOPE_EXTERNAL_OVERLAY` manually and record whether it becomes visible. | Completed |
| 0.4 | Record output geometry, transparency, focus, and performance-overlay interaction. | Completed |

### Stage 0.0: Establish a baseline installation

Before probing Gamescope, install EDMC and EDMC Modern Overlay and confirm that
the plugin can launch its external Qt client in Desktop Mode.

Minimum setup:

- EDMarketConnector is installed and starts successfully (the Flatpak build is
  the expected Steam Deck path).
- `EDMCModernOverlay` is present in EDMC's plugins directory and appears in
  EDMC Settings after restart.
- `overlay_client/.venv` exists inside the installed plugin and contains the
  client requirements.
- The Flatpak has permission to use `org.freedesktop.Flatpak` so the plugin can
  launch the client on the host.
- Clicking **Test Overlay** in the EDMCModernOverlay settings starts or reaches
  the overlay client. Other overlay-producing EDMC plugins are not required.

SteamOS safety rule: do not approve a `pacman` operation, disable SteamOS
read-only mode, or unlock the base image. Historical installers mapped SteamOS
to mutable Arch and listed `wmctrl`; use the new validation-only `steamos`
profile for subsequent probes.

Desktop Mode success is helpful but not a Gaming Mode acceptance criterion.
For Phase 0, the essential baseline is that EDMC loads the plugin and the
`overlay_client.overlay_client` process exists; a Desktop Mode rendering defect
should be recorded but does not block the Gamescope atom experiment.

### Stage 0.1: Capture environment

Run EDMC in Gaming Mode using the same launch path intended for normal use.
From an SSH session or terminal, capture the EDMC and overlay-client process
environment without publishing tokens or unrelated environment values.

Record only these variables:

```text
DISPLAY
XAUTHORITY
WAYLAND_DISPLAY
GAMESCOPE_WAYLAND_DISPLAY
XDG_SESSION_TYPE
XDG_CURRENT_DESKTOP
FLATPAK_ID
QT_QPA_PLATFORM
```

Also record:

```bash
command -v xprop
command -v xwininfo
command -v wmctrl
flatpak-spawn --version
```

Do not assume a display number such as `:0`; record the value inherited by the
actual processes. An SSH shell does not inherit the graphical session's X11
authentication, so use the overlay process's `XAUTHORITY` value for the
`xwininfo`/`xprop` commands when one is present. Do not disable X11 access
control as a workaround.

### Stage 0.2: Inspect the current window

Using the Gamescope XWayland display found in Stage 0.1:

```bash
DISPLAY=:X xwininfo -root -tree
DISPLAY=:X xprop -root
```

Find the `EDMC Modern Overlay` window ID, then capture:

```bash
DISPLAY=:X xwininfo -id <overlay-xid>
DISPLAY=:X xprop -id <overlay-xid>
```

Record its XID, position, size, map state, window type, opacity, and whether it
already has either `GAMESCOPE_EXTERNAL_OVERLAY` or `STEAM_EXTERNAL_OVERLAY`.

Physical-device result (2026-07-31): the manually launched XCB client created
an override-redirect X11 window named `EDMC Modern Overlay`. With no active
payload, the main window was withdrawn/unmapped at `44x169+0+0`, confirming
that client liveness alone is not a visibility test and that Gamescope geometry
still needs a dedicated policy.

### Stage 0.3: Prove the Gamescope property

Apply the property manually:

```bash
DISPLAY=:X xprop -id <overlay-xid> \
  -f GAMESCOPE_EXTERNAL_OVERLAY 32c \
  -set GAMESCOPE_EXTERNAL_OVERLAY 1
```

Verify it:

```bash
DISPLAY=:X xprop -id <overlay-xid> GAMESCOPE_EXTERNAL_OVERLAY
```

Record whether the window becomes visible over Elite. A visible but incorrectly
sized overlay proves the composition path and moves the remaining problem to
geometry/focus handling.

Physical-device result (2026-07-31): applying
`GAMESCOPE_EXTERNAL_OVERLAY` as a 32-bit `CARDINAL` to the main overlay window
succeeded, and `xprop` read it back as `1`. A localhost compatibility payload
alone left the window unmapped because normal focus-follow visibility remained
active. Sending a transient force-render override and a payload through the
primary broadcast server changed the window to `IsViewable` while the atom
remained `1`. This proves client command transport and X11 map/property behavior;
visual Gamescope composition still needs confirmation because the test surface
was only `44x169`. A corrected Xlib probe then resized the mapped surface to
`1280x800`, but no overlay was visible. Gamescope candidate selection and
competing external-overlay windows must therefore be checked before treating
this as a Qt rendering failure. An X11 inventory with Steam's performance
overlay disabled found no competing candidate: the EDMC window was the only
window carrying `GAMESCOPE_EXTERNAL_OVERLAY=1`. It had no explicit
`_NET_WM_WINDOW_OPACITY`, so Gamescope's normal opaque default applies.
- A standalone opaque `1280x800` PyQt/XCB surface also remained invisible on
  `DISPLAY=:1`, ruling out Modern Overlay payload rendering and transparency.
  Gamescope reports that display as XWayland server index `1`. Current
  Gamescope global-focus code sources its X11 external-overlay candidate from
  XWayland server index `0`, so the next probe must locate and target that root
  display rather than the game/EDMC display.
- The physical device confirmed `DISPLAY=:0` is Gamescope XWayland server index
  `0` and `DISPLAY=:1` is index `1`; no X server was available on `:2` or `:3`.
- A standalone opaque PyQt/XCB window on `DISPLAY=:0`, sized from Qt's primary
  screen and marked `GAMESCOPE_EXTERNAL_OVERLAY=1`, was visibly composited over
  Elite. This proves the root-XWayland external-overlay contract on the
  physical Steam Deck.
- The real Modern Overlay client was then launched on `DISPLAY=:0`, marked as
  an external overlay, resized to `1280x800`, and sent a private legacy payload
  through EDMC's primary broadcast server. The text rendered visibly over
  Elite with the expected transparent background. The test surface remained
  visible after the short probe, so explicit force-render cleanup and normal
  Gamescope visibility semantics still need validation.

### Stage 0.4: Capture geometry and conflicts

Record results for:

- Steam Deck internal display resolution;
- overlay X11 window geometry before and after setting the atom;
- transparent versus black background;
- click-through behavior;
- overlay behavior after switching focus away from and back to Elite; and
- Steam performance overlay disabled and enabled.

Attach the relevant overlay-client and EDMC log excerpts to issue #146 or the
implementation PR when one exists.

### Phase 0 exit criteria

- The correct Gamescope XWayland display source is known.
- Atom behavior is confirmed or disproved with command output.
- Expected fixed-output geometry is recorded.
- Any conflict with Steam's performance overlay is recorded.

Physical-device result (2026-07-31): the Modern Overlay is visible over Elite
when Steam's Performance Overlay is disabled. Enabling the Performance Overlay
suppresses Modern Overlay; disabling it restores Modern Overlay without a
restart. Opening either the Steam menu or Quick Access menu also suppresses
Modern Overlay, and closing the menu restores it. Menu suppression is correct
Gamescope focus behavior. The Performance Overlay interaction is a confirmed
single-external-overlay limitation and should be documented for users.

### Phase 0 observed results

#### Stage 0.1

Captured from Flatpak EDMC in Steam Deck Gaming Mode on 2026-07-31:

```text
GAMESCOPE_WAYLAND_DISPLAY=gamescope-0
DISPLAY=:1
XAUTHORITY=/run/flatpak/Xauthority
XDG_SESSION_DESKTOP=gamescope
XDG_SESSION_TYPE=x11
XDG_CURRENT_DESKTOP=gamescope
FLATPAK_ID=io.edcd.EDMarketConnector
```

The Desktop Mode client reached a working 1280x800 window. After switching to
Gaming Mode, the original client disconnected and new client processes logged
startup but exited before logging a running window. The current Flatpak
host-launch allowlist does not forward `DISPLAY`, `XAUTHORITY`,
`GAMESCOPE_WAYLAND_DISPLAY`, or the Gamescope desktop indicators. This is
consistent with a Qt display-connection failure during host client startup.

`XAUTHORITY=/run/flatpak/Xauthority` is a sandbox path and must not be forwarded
to the host without verifying that it resolves there. Stage 0.2 must determine
whether Gamescope's `:1` accepts a same-user host X11 connection without an
explicit authority file or identify the correct host-side authority path.

Host-side probe result:

- `env -u XAUTHORITY DISPLAY=:1 xprop -root` succeeded.
- The root window reports `GAMESCOPE_PID`,
  `GAMESCOPE_XWAYLAND_SERVER_ID=1`, and other Gamescope properties.
- `env -u XAUTHORITY DISPLAY=:1 xwininfo -root -tree` succeeded and reported
  Elite at 1280x800 on the Gamescope XWayland display.
- `/run/flatpak/Xauthority` does not exist on the host.
- `xprop` and `xwininfo` are already available at `/usr/bin`.

The first probe established that the host launch policy must explicitly remove
the sandbox `XAUTHORITY`; it must not copy `/run/flatpak/Xauthority` into the
host client environment. Later root-server testing superseded the initial
`:1` display assumption: `:1` is the game-specific XWayland server, while the
rendered external overlay must launch on the dynamically discovered server
whose `GAMESCOPE_XWAYLAND_SERVER_ID` is `0` (`:0` on this device).

Manual client launch result:

- The installed client was launched from its existing host virtualenv with
  `DISPLAY=:1`, `QT_QPA_PLATFORM=xcb`, `WAYLAND_DISPLAY` unset, and
  `XAUTHORITY` unset.
- The client remained running instead of exiting during Qt initialization.
- Gamescope XWayland created a main `EDMC Modern Overlay` window at
  `44x169+0+0` plus a 1x1 auxiliary window.

This proves the first runtime defect is the Flatpak-to-host launch environment.
The 44x169 main window independently confirms that Gamescope needs a
fixed-output geometry provider rather than the current `wmctrl` tracker.

## Phase 1: Gamescope Environment Policy

### Goal

Create a pure, testable environment policy and wire it into the EDMC plugin's
overlay-client launch path.

### Test type selection

- Unit tests are required for detection and environment resolution.
- Harness tests are required because `load.py` launch orchestration changes.

| Stage | Description | Status |
| --- | --- | --- |
| 1.1 | Add a pure Gamescope context/detection helper. | Completed |
| 1.2 | Resolve XCB, display, and Wayland environment ordering. | Completed |
| 1.3 | Forward the resolved environment through `flatpak-spawn --host`. | Completed |
| 1.4 | Add unit and harness coverage for host and Flatpak launch paths. | Completed |

### Planned touch points

- `load.py`
- a small pure helper under `overlay_plugin/` or `overlay_client/`
- `overlay_client/platform_context.py`
- `tests/` launch-environment tests
- a `pytest.mark.harness` startup/launch contract test

### Planned behavior

- Detect Gaming Mode from `GAMESCOPE_WAYLAND_DISPLAY` or an explicit enable
  override, not from `/etc/os-release` alone.
- Support `EDMC_OVERLAY_GAMESCOPE_DISPLAY` as a display override.
- Support a disable override for diagnosis and rollback.
- In Gamescope mode, set `EDMC_OVERLAY_GAMESCOPE=1`, force
  `EDMC_OVERLAY_FORCE_XWAYLAND=1`, and set `QT_QPA_PLATFORM=xcb`.
- Preserve or explicitly forward the selected `DISPLAY` across the Flatpak
  boundary.
- Remove or blank `WAYLAND_DISPLAY` for the host overlay-client process.
- Apply file-based environment overrides before final Qt backend selection, or
  normalize the dependent Qt variables afterward, so the final environment
  cannot contain a force-XWayland/Wayland-backend contradiction.

### Deck probe correction

The first automatic launch retained `DISPLAY=:1` because the Flatpak-host probe
resolved `env` and `xprop` through the sandbox-provided `PATH`. A matching probe
using the immutable SteamOS host paths succeeded for both Gamescope servers:
server ID `0` on `:0` and server ID `1` on `:1`. The probe now calls
`/usr/bin/env` and `/usr/bin/xprop` explicitly, removes both `XAUTHORITY` and
`WAYLAND_DISPLAY`, and logs failed-probe diagnostics at debug level. A pure
command-contract test anchors those arguments; the lifecycle harness remains
the required wiring check on a Tk-capable test environment.

A follow-up Deck probe showed that the identical installed helper resolves
server ID `0` reliably from a host client process, while the same operation is
unreliable during EDMC's Flatpak plugin startup. Final display selection is now
performed by a small host bootstrap before any Qt import. The bootstrap retries
direct host `xprop` probes, normalizes the environment, and then replaces itself
with the normal client process. The Flatpak-side result is no longer trusted as
the final authority, failed results are not cached, and the client cannot import
Qt while still targeting `:1`. Unit tests cover pre-Qt selection and retries;
the lifecycle harness anchors the Gamescope bootstrap module in the watchdog
launch command.

The physical no-override milestone passed: after removing
`EDMC_OVERLAY_GAMESCOPE_DISPLAY`, EDMC automatically launched the host client
with `DISPLAY=:0`, `EDMC_OVERLAY_GAMESCOPE=1`, and compositor `gamescope`. The
real `1280x800` window appeared on the root display and visible overlay content
rendered as Elite started.

### Phase 1 test commands

```bash
source .venv/bin/activate
python -m pytest tests/test_gamescope_launch_environment.py
python -m pytest -m harness -k gamescope
python -m pytest tests/test_env_overrides.py tests/test_controller_launcher.py
```

## Phase 2: Gamescope X11 Window Integration

### Goal

Mark only the rendered overlay window as a Gamescope external overlay.

### Test type selection

The atom command builder and result handling are deterministic and require unit
tests. Qt integration requires GUI-enabled tests because it depends on native
window realization.

| Stage | Description | Status |
| --- | --- | --- |
| 2.1 | Add an injectable, best-effort X11 property helper. | Completed |
| 2.2 | Add a Gamescope integration selected from `PlatformContext`. | Completed |
| 2.3 | Apply the property after native-window creation and recreation. | Completed |
| 2.4 | Add unit and PyQt integration tests. | Completed |

### Planned touch points

- `overlay_client/platform_context.py`
- `overlay_client/platform_integration.py`
- a small `overlay_client/gamescope_x11.py` helper
- `overlay_client/setup_surface.py` only if the existing preparation hook is
  insufficient
- `overlay_client/tests/`

### Planned behavior

- Use the exact property name `GAMESCOPE_EXTERNAL_OVERLAY`.
- Set it to value `1` with type `CARDINAL` and format `32`.
- Prefer the existing `xprop` binary to avoid adding a Python X11 dependency.
- Inject command lookup/execution into the helper for deterministic tests.
- Log success once and log missing tools or command failures without crashing.
- Never apply the property to the Overlay Controller window.

### Phase 2 test commands

```bash
source .venv/bin/activate
python -m pytest overlay_client/tests/test_gamescope_integration.py
PYQT_TESTS=1 python -m pytest overlay_client/tests/test_setup_surface.py \
  overlay_client/tests/test_gamescope_integration.py
```

## Phase 3: Gamescope Geometry and Visibility

### Goal

Fill the Gamescope output with a transparent, click-through overlay without
tracking the Elite X11 window through `wmctrl`.

### Test type selection

- Unit tests are required for fixed-output geometry decisions.
- PyQt tests are required for screen geometry and window application.
- Physical Deck validation is required for final composition behavior.

| Stage | Description | Status |
| --- | --- | --- |
| 3.1 | Add a Gamescope fixed-output tracker/provider. | Completed |
| 3.2 | Bypass `wmctrl` and foreground hiding in Gamescope mode. | Completed |
| 3.3 | Preserve click-through, transparency, scaling, and controller behavior. | Completed |
| 3.4 | Add unit, PyQt, and Deck milestone tests. | Completed |

### Planned behavior

- Derive `(x, y, width, height)` from the active Qt screen exposed by the
  Gamescope XWayland server.
- Report the fixed surface as visible and foreground so normal focus-follow
  logic does not hide it.
- Keep the existing rendering coordinate system and scale modes unchanged.
- Do not use `showFullScreen()` if it causes Gamescope to classify or focus the
  window as a game; prefer explicit screen geometry behind the external-overlay
  property.

### Physical Deck result

With the temporary `EDMC_OVERLAY_GAMESCOPE_DISPLAY=:0` override, the installed
client launched with XCB on Gamescope server ID `0`. Its real overlay window was
`1280x800+0+0`, `IsViewable`, transparent, and carried
`GAMESCOPE_EXTERNAL_OVERLAY(CARDINAL) = 1`. A private `LegacyOverlay` TCP probe
rendered visibly over Elite in Gaming Mode. This proves the client integration,
transport, geometry, mapping, transparency, atom, and Gamescope composition
contracts. Automatic root-display discovery inside the live EDMC Flatpak still
needs correction before the override can be removed.

### Phase 3 test commands

```bash
source .venv/bin/activate
python -m pytest overlay_client/tests/test_gamescope_geometry.py \
  overlay_client/tests/test_window_controller.py \
  overlay_client/tests/test_follow_surface_mixin.py
PYQT_TESTS=1 python -m pytest overlay_client/tests/test_gamescope_geometry.py \
  overlay_client/tests/test_setup_surface.py
```

## Phase 4: Immutable SteamOS Installer Path

### Goal

Install or validate the overlay on SteamOS without unlocking the root filesystem
or treating the machine as mutable Arch Linux.

### Test type selection

Installer selection, package classification, and generated commands are
deterministic and require unit tests. A physical Deck dry run is also required.

| Stage | Description | Status |
| --- | --- | --- |
| 4.1 | Split `steamos` into a dedicated installer profile. | Completed |
| 4.2 | Add a validation-first, non-mutating dependency flow. | Completed |
| 4.3 | Remove `wmctrl` from Gamescope requirements and verify `xprop`. | Completed |
| 4.4 | Document Flatpak EDMC, host venv, and Gaming Mode launch steps. | Completed |
| 4.5 | Add installer tests and run a physical Deck dry run. | In Progress |

### Planned touch points

- `scripts/install_matrix.json`
- `scripts/install_linux.sh`
- `tests/test_install_linux.py`
- `README.md`
- `docs/wiki/Installation.md`
- troubleshooting documentation

### Installer invariants

- Never run `pacman`, `steamos-readonly`, or an equivalent base-system mutation
  automatically on SteamOS.
- Reuse the host Python when it can create `overlay_client/.venv` successfully.
- Provide actionable guidance if Python cannot create a venv; do not silently
  continue with a client that cannot launch.
- Keep mutable Arch behavior unchanged.
- Keep Bazzite rpm-ostree behavior unchanged.

### Phase 4 test commands

```bash
source .venv/bin/activate
python -m pytest tests/test_install_linux.py -k 'steamos or gamescope'
scripts/install_linux.sh --dry-run --profile steamos
```

## Phase 5: Regression and Release Validation

### Goal

Prove the new path without regressing existing platforms and capture the
remaining device-specific limitations.

### Test type selection

This mixed milestone requires unit, harness, GUI, installer, and physical
system tests.

| Stage | Description | Status |
| --- | --- | --- |
| 5.1 | Run targeted Gamescope unit and harness tests. | Not Started |
| 5.2 | Run the complete headless and project check suites. | Not Started |
| 5.3 | Run the GUI-enabled suite. | Not Started |
| 5.4 | Run the Steam Deck validation matrix. | Not Started |
| 5.5 | Update installation/troubleshooting docs with confirmed behavior. | Not Started |

### Steam Deck validation matrix

| Mode | Display | EDMC packaging | Steam performance overlay | Expected result |
| --- | --- | --- | --- | --- |
| Gaming | Internal LCD/OLED | Flatpak | Off | Overlay visible, transparent, full-output, click-through. |
| Gaming | Internal LCD/OLED | Flatpak | On | Same result or a documented compositor conflict. |
| Gaming | External display | Flatpak | Off | Correct output selection and geometry. |
| Desktop | Internal | Flatpak | N/A | Existing Desktop Mode behavior unchanged. |

Also verify:

- Elite fullscreen and borderless modes;
- overlay restart after client failure;
- controller launch does not create a Gamescope overlay;
- focus changes and Steam/QAM opening/closing;
- display resolution changes;
- global opacity and fully transparent backgrounds; and
- uninstall/reinstall without SteamOS base modifications.

### Full milestone commands

```bash
source .venv/bin/activate
python -m pytest
make check
make test
PYQT_TESTS=1 python -m pytest
python scripts/check_edmc_python.py
```

## EDMC Compliance Follow-up

Steam Deck work must not broaden the EDMC plugin runtime's dependency surface.
Keep X11/Gamescope operations in the external overlay client wherever possible.

Before a release containing this work:

- update `docs/compliance/edmc_python_version.txt` to the current Python version
  documented by EDMC core `docs/Releasing`;
- run `python scripts/check_edmc_python.py` in the supported parity environment;
- confirm all `load.py` launch changes have harness coverage;
- confirm the external client still runs network/window work outside the Tk
  main thread; and
- record the EDMC Releases/Discussions review for the release.

## Implementation Order

Start with Phase 0 on a physical Steam Deck. If setting
`GAMESCOPE_EXTERNAL_OVERLAY` makes the existing window visible, implement
Phases 1-3 as the first behavior-scoped milestone. Keep the installer changes
in Phase 4 separate so compositor behavior can be reviewed and reverted without
mixing it with distribution/package-manager changes.

## References

- Issue #146: <https://github.com/SweetJonnySauce/EDMCModernOverlay/issues/146>
- Discover SteamOS instructions: <https://github.com/trigg/Discover/blob/master/README.md>
- Discover X11 property implementation: <https://github.com/trigg/Discover/blob/master/discover_overlay/overlay.py>
- Gamescope compositor source: <https://github.com/ValveSoftware/gamescope/blob/master/src/steamcompmgr.cpp>
- Flatpak spawn reference: <https://docs.flatpak.org/en/latest/flatpak-command-reference.html#flatpak-spawn>
- EDMC plugin documentation: <https://github.com/EDCD/EDMarketConnector/blob/main/PLUGINS.md>
- EDMC releasing environment: <https://github.com/EDCD/EDMarketConnector/blob/main/docs/Releasing.md>

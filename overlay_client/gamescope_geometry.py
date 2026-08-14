"""Pure fixed-output geometry selection for Gamescope sessions."""
from __future__ import annotations

from typing import Optional, Sequence, Tuple

MonitorSnapshot = Tuple[str, int, int, int, int]


def select_gamescope_output(monitors: Sequence[MonitorSnapshot]) -> Optional[MonitorSnapshot]:
    """Choose the root Gamescope output, preferring the origin then largest area."""

    valid = [monitor for monitor in monitors if monitor[3] > 0 and monitor[4] > 0]
    if not valid:
        return None
    origin_outputs = [monitor for monitor in valid if monitor[1] == 0 and monitor[2] == 0]
    candidates = origin_outputs or valid
    return max(candidates, key=lambda monitor: monitor[3] * monitor[4])

"""version.py — single source of truth for the ABCD version identifier.

TBJ habit: every app identifies its running build. ABCD has no screen,
so the identifier surfaces in the startup log line (see bot.main).
BUILD_SHA is injected at deploy time via the BUILD_SHA environment
variable (short commit hash); local runs report "dev".
"""

from __future__ import annotations

import os

VERSION = "0.1.0"
BUILD_SHA = os.environ.get("BUILD_SHA", "dev")


def version_string() -> str:
    """e.g. 'ABCD v0.1.0 (c751e5d)' or 'ABCD v0.1.0 (dev)'."""
    return f"ABCD v{VERSION} ({BUILD_SHA})"

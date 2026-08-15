"""Platform dispatch for permission status queries."""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from livetranslate.platform.permissions import PermissionStatus


def create_permission_status() -> PermissionStatus:
    if sys.platform == "darwin":
        from livetranslate.platform.permission_backends.macos import (
            MacPermissionStatus,
        )

        return MacPermissionStatus()
    from livetranslate.platform.permissions import NullPermissionStatus

    return NullPermissionStatus()

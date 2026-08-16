"""Dependency integrity gate (SelfServe P1-B6, KISS).

The app may only enter the main UI when the selected engine's dependencies
are complete: engine-venn variant installed AND model files present. This
module is the fast (<1s) check; the app layer turns a failed report into
the forced download flow.

Placed in asr/ (not core/) because the check needs modeling/cache.py
(model presence) alongside core/engine_runtime (venv presence) — asr may
depend on both.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from livetranslate.core import engine_runtime

if TYPE_CHECKING:
    from collections.abc import Callable

# Engines whose backends live in the engine venv (not the frozen bundle).
VENV_BACKED_ENGINES = ("whisper", "funasr", "anime-whisper")


@dataclass(frozen=True)
class IntegrityReport:
    ok: bool
    engine_type: str
    missing_variant: bool = False
    missing_models: tuple[str, ...] = ()
    detail: str = ""

    @property
    def problems(self) -> list[str]:
        out: list[str] = []
        if self.missing_variant:
            out.append(self.detail)
        out.extend(self.missing_models)
        return out


def check(
    engine_type: str,
    *,
    missing_models_fn: Callable[[], tuple[str, ...]],
    variant_probe: Callable[[], str | None] = engine_runtime.active_variant,
) -> IntegrityReport:
    """Fast integrity check for one engine selection.

    `missing_models_fn` returns human-readable names of missing model
    artifacts (app layer wires get_missing_models from modeling). Returns ok
    only when both the venv-backed dependency (if any) and the models exist.
    """
    if engine_type in VENV_BACKED_ENGINES and variant_probe() is None:
        return IntegrityReport(
            ok=False,
            engine_type=engine_type,
            missing_variant=True,
            detail=f"engine_runtime_missing::{engine_type}",
        )
    missing = tuple(missing_models_fn())
    return IntegrityReport(ok=not missing, engine_type=engine_type, missing_models=missing)

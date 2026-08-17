"""Architecture guard: enforce the package layering rules from
docs/development/ARCHITECTURE_PLAN.md so dependency direction cannot
silently rot.

Rules are encoded as import-path allow/deny checks over an AST scan of
every module in livetranslate/ (vendored code excluded) plus the root
entry shim. Zero third-party dependencies.
"""

import ast
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PACKAGE = PROJECT_ROOT / "src" / "livetranslate"
VENDOR = PACKAGE / "asr" / "vendor"


def _python_files(directory: Path):
    for path in sorted(directory.rglob("*.py")):
        if VENDOR in path.parents or path == VENDOR:
            continue
        yield path


def _imports_of(path: Path):
    """Yield every imported module name (import x.y / from x.y import ...)."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield alias.name
        elif isinstance(node, ast.ImportFrom) and node.module:
            yield node.module


def _relative(path: Path) -> str:
    # Package-relative ("livetranslate/core/...") so layer prefixes below
    # don't depend on the src/ layout.
    return path.relative_to(PACKAGE.parent).as_posix()


def _has_import(path: Path, prefix: str) -> bool:
    return any(name == prefix or name.startswith(prefix + ".") for name in _imports_of(path))


# ── Root whitelist ───────────────────────────────────────────────────────


def test_root_is_module_free():
    # The only entry point is src/livetranslate/__main__.py; the repository
    # root must contain no importable modules at all.
    root_modules = sorted(p.name for p in PROJECT_ROOT.glob("*.py"))
    assert root_modules == [], (
        "the repository root must contain no .py modules; "
        "new modules belong inside src/livetranslate/"
    )


def test_entry_shim_owns_the_import_order():
    shim = PACKAGE / "__main__.py"
    lines = shim.read_text(encoding="utf-8").splitlines()
    cache_env_line = next(i for i, line in enumerate(lines) if "apply_cache_env()" in line)
    torch_line = next(i for i, line in enumerate(lines) if line.strip().startswith("import torch"))
    assert cache_env_line < torch_line, "apply_cache_env() must run before import torch"
    qt_imports = [n for n in _imports_of(shim) if n.startswith("PyQt6")]
    assert not qt_imports, "the shim must not import Qt; livetranslate.app owns the Qt imports"


def test_package_init_files_are_empty():
    empty = [
        _relative(path)
        for path in _python_files(PACKAGE)
        if path.name == "__init__.py" and path.read_text(encoding="utf-8").strip()
    ]
    assert not empty, f"__init__.py files must stay empty (no import cascades): {empty}"


# ── Layer rules ──────────────────────────────────────────────────────────

# PyQt6 must never leak below the UI layer (and the composition root).
QT_FORBIDDEN_PREFIXES = (
    "livetranslate/core",
    "livetranslate/modeling",
    "livetranslate/audio",
    "livetranslate/asr",
)


def test_no_qt_below_the_ui_layer():
    offenders = [
        _relative(p)
        for p in _python_files(PACKAGE)
        if _relative(p).startswith(QT_FORBIDDEN_PREFIXES) and _has_import(p, "PyQt6")
    ]
    assert not offenders, f"PyQt6 must not be imported below livetranslate.ui: {offenders}"


def test_layers_do_not_reach_up():
    rules = {
        "livetranslate/core": ("livetranslate/ui", "livetranslate/audio", "livetranslate/asr"),
        "livetranslate/modeling": ("livetranslate/ui", "livetranslate/audio", "livetranslate/asr"),
        "livetranslate/audio": ("livetranslate/ui", "livetranslate/asr", "livetranslate/modeling"),
        "livetranslate/asr": ("livetranslate/ui",),
    }
    offenders = [
        f"{_relative(p)} -> {prefix}"
        for layer, forbidden in rules.items()
        for p in _python_files(PACKAGE)
        if _relative(p).startswith(layer)
        for prefix in forbidden
        if _has_import(p, prefix)
    ]
    assert not offenders, f"upward cross-layer imports: {offenders}"


def test_platform_layer_stays_below_the_ui():
    """platform/ must never reach up into ui/ or the engine backends."""
    offenders = [
        f"{_relative(p)} -> {prefix}"
        for p in _python_files(PACKAGE / "platform")
        for prefix in ("livetranslate.ui", "livetranslate.asr.engines")
        if _has_import(p, prefix)
    ]
    assert not offenders, f"platform layer may not import ui/engines: {offenders}"


def test_only_window_module_may_import_qt():
    """Qt is allowed in platform/window.py only (native window tweaks)."""
    offenders = []
    for p in _python_files(PACKAGE / "platform"):
        if p.name == "window.py":
            continue
        if _has_import(p, "PyQt6"):
            offenders.append(_relative(p))
    assert not offenders, f"only platform/window.py may import Qt: {offenders}"


def test_engines_stay_behind_the_contract():
    """asr/engines may only depend on protocol/i18n/paths/modeling/vendor."""
    forbidden = (
        "PyQt6",
        "livetranslate.ui",
        "livetranslate.core.translator",
        "livetranslate.core.pipeline",
    )
    offenders = [
        f"{_relative(p)} -> {prefix}"
        for p in _python_files(PACKAGE / "asr" / "engines")
        for prefix in forbidden
        if _has_import(p, prefix)
    ]
    assert not offenders, f"engine backends must stay behind the contract: {offenders}"


def test_gui_process_never_imports_engine_backends():
    """Only the ASR worker may import asr/engines (GUI must not load models)."""
    offenders = []
    for p in _python_files(PACKAGE):
        rel = _relative(p)
        if rel.startswith("livetranslate/asr/") or not _has_import(p, "livetranslate.asr.engines"):
            continue
        offenders.append(rel)
    assert not offenders, f"only the ASR worker may import engine backends: {offenders}"


def test_engine_venv_injection_lives_only_in_the_worker():
    """Engine-venv sys.path injection (SelfServe P1-B3) stays inside asr/
    (the worker process space; vendored funasr_nano has its own legacy
    insertion). GUI layers may compute/pass pythonpaths but never mutate
    sys.path to load engines."""
    offenders = [
        _relative(p)
        for p in _python_files(PACKAGE)
        if not _relative(p).startswith("livetranslate/asr/")
        and _has_import(p, "sys")
        and "sys.path.insert" in p.read_text(encoding="utf-8")
    ]
    assert not offenders, f"sys.path.insert must stay inside asr/ (worker space): {offenders}"


def test_composition_root_is_not_imported_by_the_package():
    offenders = [
        _relative(p)
        for p in _python_files(PACKAGE)
        if p.name not in ("app.py", "__main__.py") and _has_import(p, "livetranslate.app")
    ]
    assert not offenders, f"livetranslate.app is the composition root: {offenders}"

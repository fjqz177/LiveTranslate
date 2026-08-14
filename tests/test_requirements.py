from pathlib import Path

import pytest


INSTALL_ENTRYPOINTS = ("install.ps1", "update.bat", "build_release.ps1")


def _pyproject() -> str:
    return Path("pyproject.toml").read_text(encoding="utf-8").lower()


def test_funasr_uses_published_dependency_metadata():
    """Install a current FunASR normally instead of copying its dependencies."""
    deps = _pyproject()

    assert "funasr==1.4.1" in deps
    assert "hydra-core>=1.3.2" in deps
    assert "soundfile>=0.12.1" in deps
    assert "editdistance-s" not in deps


def test_critical_dependency_pins():
    """torch/torchaudio stay a matched pair; major-version drift is blocked."""
    deps = _pyproject()

    assert "torch==2.11.0" in deps
    assert "torchaudio==2.11.0" in deps
    assert "transformers>=5.0,<6" in deps
    assert "openai>=1.40.0,<4" in deps


def test_numpy_numba_versions_support_python_312_resolution():
    deps = _pyproject()

    assert "numpy>=1.24.0,<2.3" in deps
    assert "numba>=0.59.0" in deps


@pytest.mark.parametrize("path", INSTALL_ENTRYPOINTS)
def test_install_entrypoints_sync_dependencies_via_uv(path: str):
    installer = Path(path).read_text(encoding="utf-8").lower()

    # update.bat addresses uv as %uvcmd% (PATH or the .\tools copy); the
    # release builder delegates its `uv sync` to the bootstrap template.
    if path == "build_release.ps1":
        bootstrap = Path("release_templates/bootstrap.ps1.tpl").read_text(
            encoding="utf-8"
        ).lower()
        assert "uv sync" in bootstrap
        return
    assert "uv sync" in installer or "%uvcmd% sync" in installer
    assert "-r requirements.txt" not in installer


def test_update_stops_when_dependency_installation_fails():
    updater = Path("update.bat").read_text(encoding="utf-8").lower()
    dependency_block = updater.split("%uvcmd% sync", 1)[1]

    assert "exit /b 1" in dependency_block


def test_readmes_do_not_describe_the_removed_editdistance_workaround():
    for path in (Path("README.md"), Path("README_zh.md")):
        text = path.read_text(encoding="utf-8").lower()
        assert "--no-deps" not in text
        assert "editdistance-s" not in text

from pathlib import Path


def _read(path: str) -> str:
    return Path(path).read_text(encoding="utf-8").lower()


def test_pyproject_pins_python_below_3_13():
    # 3.13+ rejected: no ctranslate2 cp313 wheels (#15), strict SSL breaks torch.hub (#20)
    p = _read("pyproject.toml")
    assert "requires-python" in p
    assert "<3.13" in p


def test_torch_is_routed_to_the_named_pytorch_index():
    # PyPI's Windows torch wheels are CPU-only; CUDA variants must come from
    # the PyTorch index, selected at sync time via --index "pytorch=..."
    p = _read("pyproject.toml")
    assert 'name = "pytorch"' in p
    assert "[tool.uv.sources]" in p
    assert 'index = "pytorch"' in p


def test_all_dependencies_are_declared_in_pyproject():
    # pysbd and the remote-server deps used to live outside requirements.txt
    p = _read("pyproject.toml")
    assert '"pysbd' in p
    assert '"fastapi' in p
    assert '"uvicorn' in p


def test_dev_launcher_goes_through_uv():
    launcher = _read("start.bat")
    assert "%uvcmd% run --all-groups" in launcher
    assert "main.py" in launcher


def test_installer_syncs_with_uv_and_verifies_torch():
    installer = _read("install.ps1")
    assert "uv sync" in installer
    assert "pytorch=https://download.pytorch.org/whl/" in installer
    assert "uv run python" in installer


def test_updater_syncs_with_uv():
    updater = _read("update.bat")
    assert "%uvcmd% sync" in updater


def test_portable_launcher_uses_bundled_uv_and_repairs_interrupted_bootstraps():
    # The ready marker gates launch, and bootstrap re-runs uv sync (idempotent)
    # whenever the marker is missing. Launcher scripts live as template files
    # (release_templates/*.tpl) that the builder injects into the zip.
    start_tpl = _read("release_templates/start.bat.tpl")
    bootstrap_tpl = _read("release_templates/bootstrap.ps1.tpl")
    builder = _read("build_release.ps1")
    assert "tools\\uv.exe" in start_tpl
    assert "uv sync" in bootstrap_tpl
    assert ".venv\\.livetranslate-ready" in start_tpl
    assert bootstrap_tpl.rindex("set-content -literalpath $ready") > bootstrap_tpl.rindex("uv sync")
    # Builder consumes the templates instead of embedding the scripts
    assert "release_templates" in builder
    assert "get-content -raw" in builder


def test_launcher_preserves_the_installed_torch_variant():
    # Without passing the recorded index back to uv run, uv would re-resolve
    # the lockfile to the project default (cu126) and silently reinstall torch.
    launcher = _read("start.bat")
    assert ".venv\\.torch-index" in launcher
    assert "pytorch=https://download.pytorch.org/whl/%torchidx%" in launcher


def test_installer_records_the_torch_variant_after_sync():
    installer = _read("install.ps1")
    assert ".venv\\.torch-index" in installer
    assert installer.rindex(".venv\\.torch-index") > installer.rindex("uv sync")


def test_updater_keeps_variant_and_avoids_lock_conflicts():
    # A locally re-resolved uv.lock (variant switch) would make `git pull`
    # conflict; update.bat discards it first, then re-applies the variant.
    updater = _read("update.bat")
    assert "git checkout -- uv.lock" in updater
    assert updater.rindex("git checkout -- uv.lock") < updater.rindex("git pull")
    assert ".venv\\.torch-index" in updater
    assert "pytorch=https://download.pytorch.org/whl/%torchidx%" in updater


def test_portable_launcher_records_and_replays_torch_variant():
    start_tpl = _read("release_templates/start.bat.tpl")
    bootstrap_tpl = _read("release_templates/bootstrap.ps1.tpl")
    assert ".venv\\.torch-index" in bootstrap_tpl
    assert "pytorch=https://download.pytorch.org/whl/%torchidx%" in start_tpl
    assert bootstrap_tpl.rindex("set-content -literalpath $ready") > bootstrap_tpl.rindex(".torch-index")


def test_bootstrap_ready_marker_is_stamped_with_build_sha():
    # The builder injects the commit sha into the ready marker so a code /
    # environment mismatch from a zip-overwrite upgrade is detectable.
    template = _read("release_templates/bootstrap.ps1.tpl")
    builder = _read("build_release.ps1")
    assert "__expected_sha__" in template  # _read lowercases content
    assert '$bootstrap.replace("__expected_sha__", $sha)' in builder
    assert "tools\\uv.exe run --all-groups --index" in builder


def test_installer_can_bootstrap_uv_without_github():
    # GitHub-hosted installs (winget / official script) are the fast path, but
    # blocked networks need the mirror chain: PyPI mirrors for the uv wheel,
    # and a python.org mirror for the pip host.
    installer = _read("install.ps1")
    assert "pypi.tuna.tsinghua.edu.cn" in installer
    assert "mirrors.huaweicloud.com/python" in installer
    assert "--target" in installer
    assert "tools\\bin\\uv.exe" in installer


def test_launchers_find_uv_installed_via_the_mirror_route():
    # install.bat's pip route drops uv.exe into .\tools\bin; launchers must
    # fall back to it when uv is not on PATH.
    for path in ("start.bat", "update.bat"):
        launcher = _read(path)
        assert "tools\\bin\\uv.exe" in launcher

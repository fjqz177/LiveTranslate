"""AUD-1 regression: macOS startup must not crash on the missing miniaudio
binding. The import is lazy (first use), failures surface as a structured
AudioBackendUnavailable, and backend construction degrades to the null
backend instead of taking the app down before the UI appears."""

import sys
import types

import pytest

from livetranslate.audio.backend import AudioBackendUnavailable
from livetranslate.audio.backends.coreaudio import CoreAudioBackend, _MiniaudioAdapter
from livetranslate.audio.backends.null import NullAudioBackend
from livetranslate.audio.registry import create_audio_backend


@pytest.fixture()
def no_miniaudio(monkeypatch):
    """Guarantee `import miniaudio` fails, regardless of environment."""
    monkeypatch.setitem(sys.modules, "miniaudio", None)


@pytest.mark.usefixtures("no_miniaudio")
def test_adapter_construction_never_imports():
    # Construction used to `import miniaudio` eagerly and crashed every
    # macOS startup (miniaudio is not a project dependency until D13).
    _MiniaudioAdapter()
    CoreAudioBackend()


@pytest.mark.usefixtures("no_miniaudio")
def test_adapter_module_raises_structured_error():
    with pytest.raises(AudioBackendUnavailable, match="miniaudio"):
        _MiniaudioAdapter().list_devices()


@pytest.mark.usefixtures("no_miniaudio")
def test_backend_start_degrades_instead_of_raising():
    backend = CoreAudioBackend()
    backend.start()  # must not raise
    assert not backend._running
    assert backend._last_error is not None
    assert "miniaudio" in backend._last_error
    # Diagnostics tell the truth (detect → degrade → guide).
    diag = backend.diagnostics()
    assert diag["status"] == "stopped"
    assert diag["last_error"]


def _fake_miniaudio_with_blackhole():
    """miniaudio module stub exposing one BlackHole input, so tier selection
    picks the blackhole tier and actually reaches the D13 open_capture stub."""
    fake = types.ModuleType("miniaudio")

    class _Dev:
        name = "BlackHole 2ch"
        max_input_channels = 2
        max_output_channels = 0
        native_sample_rate = 48000
        is_default = False

    fake.Devices = lambda: [_Dev()]  # type: ignore[attr-defined]
    return fake


def test_backend_start_degrades_when_miniaudio_present_but_unwired(monkeypatch):
    """miniaudio installed but D13 stream wiring still pending: start()
    records the NotImplementedError message instead of propagating it."""
    monkeypatch.setitem(sys.modules, "miniaudio", _fake_miniaudio_with_blackhole())
    backend = CoreAudioBackend()
    backend.start()
    assert not backend._running
    assert backend._last_error is not None
    assert "D13" in backend._last_error


def test_mac_ver_release_is_parsed_as_string(monkeypatch):
    """platform.mac_ver() returns (release, versioninfo, machine); the
    backend must parse the release string, not the versioninfo tuple."""
    fake = types.ModuleType("miniaudio")
    fake.Devices = lambda: []  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "miniaudio", fake)
    monkeypatch.setattr(
        "livetranslate.audio.backends.coreaudio.platform.mac_ver",
        lambda: ("15.3.1", ("", "", ""), "arm64"),
    )
    backend = CoreAudioBackend()
    backend.start()
    # Tier selection ran without an AttributeError on the version string.
    assert backend._tier is not None


@pytest.mark.usefixtures("no_miniaudio")
def test_registry_degrades_on_construction_failure(monkeypatch):
    """Any backend whose construction fails degrades to the null backend."""
    monkeypatch.setattr(sys, "platform", "darwin")

    def _broken_init(_self):
        raise AudioBackendUnavailable("simulated construction failure")

    monkeypatch.setattr(
        "livetranslate.audio.backends.coreaudio.CoreAudioBackend.__init__", _broken_init
    )
    backend = create_audio_backend()
    assert isinstance(backend, NullAudioBackend)


@pytest.mark.usefixtures("no_miniaudio")
def test_registry_darwin_construction_is_safe(monkeypatch):
    """The darwin branch constructs without the binding present (the lazy
    import means the backend object exists; capture degrades on start)."""
    monkeypatch.setattr(sys, "platform", "darwin")
    backend = create_audio_backend()
    assert isinstance(backend, CoreAudioBackend)

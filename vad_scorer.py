"""Confidence scorers used by SpeechSegmenter (see vad_segmenter.py).

Scorer protocol:
    score(chunk) -> float in [0, 1]: how "speech-like" the chunk is
    onset_threshold -> float: boundary used by the segmenter for onset,
    valley and density decisions

Only SileroConfidenceScorer touches torch; the other two are pure numpy so
the segmenter state machine can be exercised without any model.
"""

import logging

import numpy as np

log = logging.getLogger("LiveTranslate.VAD")


class AlwaysSpeechScorer:
    """'disabled' VAD mode: everything counts as speech."""

    onset_threshold = 0.5

    def score(self, audio_chunk: np.ndarray) -> float:
        return 1.0


class EnergyConfidenceScorer:
    """RMS-energy scorer with saturation mapping ('energy' VAD mode)."""

    onset_threshold = 0.5

    def __init__(self, energy_threshold: float = 0.02):
        self.energy_threshold = energy_threshold

    def score(self, audio_chunk: np.ndarray) -> float:
        rms = float(np.sqrt(np.mean(audio_chunk**2)))
        return min(1.0, rms / (self.energy_threshold * 2))


class SileroConfidenceScorer:
    """Silero VAD model scorer ('silero' mode)."""

    def __init__(self, threshold: float = 0.50, sample_rate: int = 16000):
        self.threshold = threshold
        self.sample_rate = sample_rate

        import torch

        # Keep VAD inference on a single thread regardless of torch defaults
        # (the segmenter runs in the capture thread of the GUI process).
        torch.set_num_threads(1)

        # Silero v5 ships its model inside the `silero-vad` PyPI package, so load
        # it from there (zero network). Only fall back to the torch.hub cache
        # (pinned branch -> offline when already cached) if the package is
        # missing, since torch.hub otherwise probes/downloads from GitHub.
        try:
            from silero_vad import load_silero_vad
        except ImportError:
            self._model, _ = torch.hub.load(
                repo_or_dir="snakers4/silero-vad:master",
                model="silero_vad",
                trust_repo=True,
            )
        else:
            self._model = load_silero_vad()
        self._model.eval()

    @property
    def onset_threshold(self) -> float:
        return self.threshold

    def score(self, audio_chunk: np.ndarray) -> float:
        window_size = 512 if self.sample_rate == 16000 else 256
        chunk = audio_chunk[:window_size]
        if len(chunk) < window_size:
            chunk = np.pad(chunk, (0, window_size - len(chunk)))

        import torch

        with torch.inference_mode():
            tensor = torch.from_numpy(chunk).float()
            return float(self._model(tensor, self.sample_rate).item())

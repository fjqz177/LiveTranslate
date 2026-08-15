"""Realtime pipeline: capture -> VAD -> ASR -> translation -> outputs.

Owns the two worker threads (capture + ASR), the incremental-ASR state
machine, translation dispatch and the message/stat counters. UI and
persistence side effects go to the injected overlay/subtitle-window/panel/
transcript objects, so the pipeline itself has no Qt dependencies beyond
those references.

Lifecycle hooks (start_hook / stop_hook) let the app layer keep its
memory-diagnostics bookkeeping in the exact same order as before.
"""

import contextlib
import logging
import queue
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import numpy as np

from livetranslate.core.i18n import t
from livetranslate.core.segment_text import (
    is_short_utterance,
    split_sentences,
    strip_committed_overlap,
)
from livetranslate.core.translator import RepetitionError

log = logging.getLogger("LiveTranslate.Pipeline")


class Pipeline:
    """Capture/VAD/ASR/translation orchestration."""

    def __init__(
        self,
        config,
        vad,
        audio,
        asr_ctl,
        translator,
        transcript,
        start_hook=None,
        stop_hook=None,
    ):
        self._config = config
        self._vad = vad
        self._audio = audio
        self._asr_ctl = asr_ctl
        self._translator = translator
        self._transcript = transcript
        self._start_hook = start_hook or (lambda: None)
        self._stop_hook = stop_hook or (lambda: None)

        self._overlay = None
        self._subwin = None
        self._panel = None

        self._running = False
        self._paused = False
        self._capture_thread = None
        self._asr_thread = None
        self._asr_queue = queue.Queue(maxsize=16)
        self._tl_executor = ThreadPoolExecutor(max_workers=8)

        self._target_language = config["translation"]["target_language"]

        self._asr_count = 0
        self._translate_count = 0
        self._total_prompt_tokens = 0
        self._total_completion_tokens = 0
        self._input_price = 0.0
        self._output_price = 0.0
        self._msg_id = 0
        self._last_original = ""
        self._last_msg_id = 0

        # Incremental ASR state
        self._incremental_enabled = False
        self._interim_interval = 2.0
        self._interim_pending = ""
        self._interim_active = False
        self._last_interim_samples = 0
        self._last_interim_check_time = 0.0
        self._interim_committed_tail = ""

    # --- Accessors for the app layer ---

    @property
    def running(self) -> bool:
        return self._running

    @property
    def vad(self):
        return self._vad

    @property
    def audio(self):
        return self._audio

    @property
    def translator(self):
        return self._translator

    @property
    def transcript(self):
        return self._transcript

    @property
    def asr_count(self) -> int:
        return self._asr_count

    @property
    def translate_count(self) -> int:
        return self._translate_count

    @property
    def target_language(self) -> str:
        return self._target_language

    # --- Wiring ---

    def set_overlay(self, overlay):
        self._overlay = overlay

    def set_subtitle_window(self, subwin):
        self._subwin = subwin

    def set_panel(self, panel):
        self._panel = panel

    def set_translator(self, translator):
        self._translator = translator

    def set_prices(self, input_price: float, output_price: float):
        self._input_price = input_price
        self._output_price = output_price

    def set_target_language(self, lang: str):
        self._target_language = lang
        if self._translator:
            self._translator.set_target_language(lang)

    def set_incremental(self, enabled: bool):
        self._incremental_enabled = bool(enabled)

    def set_interim_interval(self, seconds: float):
        self._interim_interval = seconds

    # --- Lifecycle ---

    def start(self):
        if self._running:
            return
        n = len(self._subwin.get_target_languages()) if self._subwin else 1
        self._tl_executor = ThreadPoolExecutor(max_workers=max(8, n + 1))
        self._asr_queue = queue.Queue(maxsize=16)
        self._running = True
        self._paused = False
        self._audio.start()
        self._capture_thread = threading.Thread(target=self._capture_loop, daemon=True)
        self._asr_thread = threading.Thread(target=self._asr_loop, daemon=True)
        self._capture_thread.start()
        self._asr_thread.start()
        self._start_hook()
        log.info("Pipeline started (capture + ASR threads)")

    def stop(self):
        self._running = False
        self._audio.stop()
        if self._capture_thread:
            self._capture_thread.join(timeout=3)
            self._capture_thread = None
        self._asr_queue.put(None)
        if self._asr_thread:
            self._asr_thread.join(timeout=10)
            if self._asr_thread.is_alive():
                log.warning("ASR thread still running after timeout, proceeding with cleanup")
            self._asr_thread = None
        # Flush remaining VAD buffer after pipeline threads are done
        if self._interim_active:
            remaining = self._vad.force_flush()
            if remaining is not None and self._asr_ctl.ready:
                self._process_interim_final(remaining)
        else:
            remaining = self._vad.flush()
            if remaining is not None and self._asr_ctl.ready:
                self._process_segment(remaining)
        self._interim_active = False
        self._interim_pending = ""
        self._last_interim_samples = 0
        self._last_interim_check_time = 0.0
        self._interim_committed_tail = ""
        self._tl_executor.shutdown(wait=True)
        self._transcript.close()
        self._stop_hook()
        self._asr_ctl.shutdown_worker()
        log.info("Pipeline stopped")

    def pause(self):
        self._paused = True
        self._interim_active = False
        self._interim_pending = ""
        self._last_interim_samples = 0
        self._last_interim_check_time = 0.0
        self._interim_committed_tail = ""
        if self._overlay:
            self._overlay.update_monitor(0.0, 0.0)
        log.info("Pipeline paused")

    def resume(self):
        self._paused = False
        log.info("Pipeline resumed")

    # --- Segment processing (ASR thread) ---

    def _process_segment(self, speech_segment):
        """Run ASR + translation on a speech segment. Called from ASR thread and stop()."""
        seg_len = len(speech_segment) / 16000
        log.info(f"Speech segment: {seg_len:.1f}s")

        try:
            result, asr_ms = self._asr_ctl.transcribe(speech_segment, "segment")
        except Exception as e:
            log.error(f"ASR error: {e}", exc_info=True)
            return
        if asr_ms == 0:
            return
        if asr_ms > 10000:
            log.warning(f"ASR took {asr_ms:.0f}ms, possible hang")
        if result is None:
            return

        original_text = result.text.strip()
        # Skip empty or punctuation-only ASR results
        if not original_text or not any(c.isalnum() for c in original_text):
            log.debug(f"ASR returned empty/punctuation-only, skipping: '{result.text}'")
            return

        # Skip suspiciously short text from long segments (likely noise)
        alnum_chars = sum(1 for c in original_text if c.isalnum())
        if seg_len >= 2.0 and alnum_chars <= 3:
            log.debug(
                f"Noise filter: {seg_len:.1f}s segment produced only '{original_text}', skipping"
            )
            return

        source_lang = result.language
        asr_lang_setting = (
            self._panel.get_settings().get("asr_language", "auto") if self._panel else "auto"
        )
        if asr_lang_setting != "auto" and source_lang != asr_lang_setting:
            log.info(
                f"Language filter: expected '{asr_lang_setting}' but got '{source_lang}', "
                f"discarding: {original_text[:60]}"
            )
            return

        self._asr_count += 1
        self._msg_id += 1
        msg_id = self._msg_id
        timestamp = datetime.now().strftime("%H:%M:%S")
        log.info(f"ASR [{source_lang}] ({asr_ms:.0f}ms): {original_text}")

        if self._overlay:
            self._overlay.add_message(msg_id, timestamp, original_text, source_lang, asr_ms)
        self._transcript.write_original(msg_id, timestamp, original_text)

        # Store for subtitle window (translation will be added later)
        self._last_original = original_text
        self._last_msg_id = msg_id

        target_lang = self._target_language

        # Collect extra languages needed by subtitle window (beyond the primary target)
        extra_langs = set()
        if self._subwin and self._subwin.isVisible():
            subwin_langs = self._subwin.get_target_languages()
            # Remove primary target and source (no need to translate those)
            extra_langs = subwin_langs - {target_lang, source_lang}

        if source_lang == target_lang:
            log.info(f"Same language ({source_lang}), no translation")
            self._transcript.finalize_no_translation(msg_id)
            if self._overlay:
                self._overlay.update_translation(msg_id, "", 0)
                self._overlay.update_stats(
                    self._asr_count,
                    self._translate_count,
                    self._total_prompt_tokens,
                    self._total_completion_tokens,
                    self._compute_cost(),
                )
            if self._subwin and self._subwin.isVisible():
                # Primary is same language; still need to translate extra langs
                if extra_langs:
                    with contextlib.suppress(RuntimeError):
                        self._tl_executor.submit(
                            self._translate_subwin_only, original_text, source_lang, extra_langs
                        )
                else:
                    self._subwin.update_text(original_text, {target_lang: original_text})
        else:
            try:
                self._tl_executor.submit(
                    self._translate_async,
                    msg_id,
                    original_text,
                    source_lang,
                    extra_langs or None,
                )
            except RuntimeError:
                log.warning("Translation executor shut down, skipping")

    def _do_interim_asr(self) -> bool:
        """Run ASR on current VAD buffer, output complete sentences, trim consumed audio.
        Returns True if any sentences were committed."""
        peek = self._vad.peek_buffer()
        if peek is None:
            return False
        audio, duration = peek

        # Don't bother with very short buffers
        if duration < 1.5:
            return False

        try:
            result, asr_ms = self._asr_ctl.transcribe(audio, "interim")
        except Exception as e:
            log.error(f"Interim ASR error: {e}", exc_info=True)
            return False

        if asr_ms == 0:
            return False

        if result is None:
            return False

        full_text = result.text.strip()
        if not full_text or not any(c.isalnum() for c in full_text):
            return False

        # Strip echo from previous commit's overlap
        full_text = strip_committed_overlap(full_text, self._interim_committed_tail)
        if not full_text:
            return False

        split_start = time.perf_counter()
        sentences = split_sentences(full_text, result.language)
        split_ms = (time.perf_counter() - split_start) * 1000
        if len(sentences) <= 1:
            return False
        log.debug(
            f"Interim split [{result.language}] ({split_ms:.1f}ms): {len(sentences)} parts -> {sentences}"
        )

        # All but last are complete; last is still being spoken
        complete = sentences[:-1]

        committed_text = ""
        for sent in complete:
            committed_text += sent

        if not committed_text.strip():
            return False

        # Determine trim point: proportional trim with safety margin to
        # reduce echo (word-timestamp alignment was never enabled — it is
        # expensive for repeated interim passes).
        total_samples = len(audio)
        ratio = len(committed_text) / max(len(full_text), 1)
        margin = int(0.3 * 16000)  # 0.3s extra trim to avoid re-recognition
        trim_samples = int(ratio * total_samples) + margin
        # Don't over-trim: keep at least 0.5s for the remaining sentence
        max_trim = total_samples - int(0.5 * 16000)
        trim_samples = min(trim_samples, max(max_trim, 0))
        # Minimum trim to prevent re-recognition loops
        min_trim = int(0.3 * 16000)
        if trim_samples < min_trim and trim_samples > 0:
            trim_samples = min(min_trim, total_samples // 2)

        # Output committed sentences
        actually_committed = False
        for sent in complete:
            text = sent.strip()
            if not text:
                continue
            if is_short_utterance(text):
                self._interim_pending += text
                log.debug(
                    f"Interim short utterance buffered: '{text}', pending='{self._interim_pending}'"
                )
                continue

            if self._interim_pending:
                text = self._interim_pending + text
                self._interim_pending = ""

            self._process_segment_text(text, result.language, asr_ms)
            actually_committed = True

        if not actually_committed:
            return False

        if trim_samples > 0:
            self._vad.trim_front(trim_samples)

        # Track committed text tail for echo dedup
        self._interim_committed_tail = (
            committed_text[-50:] if len(committed_text) > 50 else committed_text
        )

        self._interim_active = True
        log.info(
            f"Interim ASR: committed {len(complete)} sentence(s), trimmed {trim_samples / 16000:.2f}s"
        )
        return True

    def _process_segment_text(self, text: str, source_lang: str, asr_ms: float = 0):
        """Output a text result (from interim or final) — similar to _process_segment but skips ASR."""
        original_text = text.strip()
        if not original_text or not any(c.isalnum() for c in original_text):
            return

        asr_lang_setting = (
            self._panel.get_settings().get("asr_language", "auto") if self._panel else "auto"
        )
        if asr_lang_setting != "auto" and source_lang != asr_lang_setting:
            log.info(
                f"Language filter: expected '{asr_lang_setting}' but got '{source_lang}', discarding: {original_text[:60]}"
            )
            return

        self._asr_count += 1
        self._msg_id += 1
        msg_id = self._msg_id
        timestamp = datetime.now().strftime("%H:%M:%S")
        log.info(f"ASR [{source_lang}] ({asr_ms:.0f}ms, interim): {original_text}")

        if self._overlay:
            self._overlay.add_message(msg_id, timestamp, original_text, source_lang, asr_ms)
        self._transcript.write_original(msg_id, timestamp, original_text)

        self._last_original = original_text
        self._last_msg_id = msg_id

        target_lang = self._target_language
        extra_langs = set()
        if self._subwin and self._subwin.isVisible():
            subwin_langs = self._subwin.get_target_languages()
            extra_langs = subwin_langs - {target_lang, source_lang}

        if source_lang == target_lang:
            log.info(f"Same language ({source_lang}), no translation")
            self._transcript.finalize_no_translation(msg_id)
            if self._overlay:
                self._overlay.update_translation(msg_id, "", 0)
                self._overlay.update_stats(
                    self._asr_count,
                    self._translate_count,
                    self._total_prompt_tokens,
                    self._total_completion_tokens,
                    self._compute_cost(),
                )
            if self._subwin and self._subwin.isVisible():
                if extra_langs:
                    with contextlib.suppress(RuntimeError):
                        self._tl_executor.submit(
                            self._translate_subwin_only, original_text, source_lang, extra_langs
                        )
                else:
                    self._subwin.update_text(original_text, {target_lang: original_text})
        else:
            try:
                self._tl_executor.submit(
                    self._translate_async, msg_id, original_text, source_lang, extra_langs or None
                )
            except RuntimeError:
                log.warning("Translation executor shut down, skipping")

    def _process_interim_final(self, speech_segment):
        """Handle VAD flush after interim outputs were already made."""
        seg_len = len(speech_segment) / 16000
        log.info(f"Interim final segment: {seg_len:.1f}s")

        try:
            result, asr_ms = self._asr_ctl.transcribe(speech_segment, "interim_final")
        except Exception as e:
            log.error(f"Interim final ASR error: {e}", exc_info=True)
            return
        if asr_ms == 0:
            return

        if result is None:
            # Flush any remaining pending
            if self._interim_pending:
                text = self._interim_pending
                self._interim_pending = ""
                lang = (
                    self._panel.get_settings().get("asr_language", "auto")
                    if self._panel
                    else "auto"
                )
                if lang == "auto":
                    lang = "unknown"
                self._process_segment_text(text, lang)
            return

        original_text = result.text.strip()

        # Strip echo from previous commit's overlap
        original_text = strip_committed_overlap(original_text, self._interim_committed_tail)

        # Prepend any remaining pending short utterances
        if self._interim_pending:
            original_text = self._interim_pending + original_text
            self._interim_pending = ""

        if not original_text or not any(c.isalnum() for c in original_text):
            return

        # Apply noise filter like _process_segment
        alnum_chars = sum(1 for c in original_text if c.isalnum())
        if seg_len >= 2.0 and alnum_chars <= 3:
            log.debug(
                f"Noise filter: {seg_len:.1f}s segment produced only '{original_text}', skipping"
            )
            return

        self._process_segment_text(original_text, result.language, asr_ms)

    # --- Worker threads ---

    def _capture_loop(self):
        silence_chunk = np.zeros(
            int(self._config["audio"]["sample_rate"] * self._config["audio"]["chunk_duration"]),
            dtype=np.float32,
        )
        while self._running:
            item = self._audio.get_audio(timeout=1.0)
            if item is None:
                if self._vad.is_speaking() and not self._paused:
                    n = self._vad.effective_silence_limit() + 1
                    for _ in range(n):
                        seg = self._vad.process_chunk(silence_chunk)
                        if seg is not None and self._asr_ctl.ready:
                            self._enqueue_asr("vad_flush", seg)
                            break
                continue

            chunk, mic_rms = item

            if self._paused:
                continue

            rms = float(np.sqrt(np.mean(chunk**2)))

            if self._overlay:
                self._overlay.update_monitor(rms, self._vad.current_confidence(), mic_rms)

            speech_segment = self._vad.process_chunk(chunk)

            if speech_segment is None:
                # Still accumulating — check for interim ASR
                if self._incremental_enabled and self._asr_ctl.ready and self._vad.is_speaking():
                    buf_samples = self._vad.buffered_samples()
                    total_dur = buf_samples / 16000
                    elapsed = (buf_samples - self._last_interim_samples) / 16000
                    now = time.perf_counter()
                    cooldown = now - self._last_interim_check_time
                    if (
                        total_dur >= self._interim_interval
                        and elapsed >= self._interim_interval
                        and cooldown >= 1.0
                    ):
                        self._last_interim_check_time = now
                        self._enqueue_asr("interim", None)
                continue

            if not self._asr_ctl.ready:
                log.debug("ASR not ready, dropping segment")
                continue

            self._enqueue_asr("vad_flush", speech_segment)

    def _enqueue_asr(self, seg_type: str, segment):
        try:
            self._asr_queue.put_nowait((seg_type, segment))
        except queue.Full:
            try:
                dropped = self._asr_queue.get_nowait()
                log.warning(f"ASR queue full, dropped {dropped[0]} segment")
            except queue.Empty:
                pass
            try:
                self._asr_queue.put_nowait((seg_type, segment))
            except queue.Full:
                log.warning("ASR queue still full after drop, skipping segment")

    def _asr_loop(self):
        while self._running:
            try:
                item = self._asr_queue.get(timeout=1.0)
            except queue.Empty:
                # Idle moment: recycle a bloated worker and probe liveness
                # while no audio is waiting.
                try:
                    self._asr_ctl.maybe_recycle_worker()
                    self._asr_ctl.maybe_ping_worker()
                except Exception:
                    log.error("ASR worker idle maintenance failed", exc_info=True)
                continue

            if item is None:
                break

            seg_type, segment = item

            if seg_type == "vad_flush":
                if self._interim_active:
                    self._process_interim_final(segment)
                else:
                    self._process_segment(segment)
                self._interim_active = False
                self._interim_pending = ""
                self._last_interim_samples = 0
                self._last_interim_check_time = 0.0
                self._interim_committed_tail = ""
            elif seg_type == "interim":
                self._drain_interim_duplicates()
                self._do_interim_asr()
                self._last_interim_samples = self._vad.buffered_samples()

    def _drain_interim_duplicates(self):
        while True:
            try:
                item = self._asr_queue.get_nowait()
            except queue.Empty:
                break
            if item is None or item[0] != "interim":
                self._asr_queue.put(item)
                break

    # --- Translation ---

    def _compute_cost(self):
        if self._input_price > 0 or self._output_price > 0:
            return (
                self._total_prompt_tokens * self._input_price
                + self._total_completion_tokens * self._output_price
            ) / 1_000_000
        return 0.0

    def _translate_async(self, msg_id, text, source_lang, extra_langs=None):
        """Translate text and update UI with streaming display."""
        try:
            tl_start = time.perf_counter()
            translated = None
            for partial in self._translator.translate_iter(text, source_lang):
                translated = partial
                if self._overlay:
                    self._overlay.update_streaming(msg_id, partial)
            tl_ms = (time.perf_counter() - tl_start) * 1000
            self._translate_count += 1
            pt, ct = self._translator.last_usage
            self._total_prompt_tokens += pt
            self._total_completion_tokens += ct
            cost = self._compute_cost()
            log.info(f"Translate ({tl_ms:.0f}ms): {translated}")
            if translated:
                self._transcript.write_translation(msg_id, translated)
            else:
                self._transcript.finalize_no_translation(msg_id)
            if self._overlay:
                self._overlay.update_translation(msg_id, translated, tl_ms)
                self._overlay.update_stats(
                    self._asr_count,
                    self._translate_count,
                    self._total_prompt_tokens,
                    self._total_completion_tokens,
                    cost,
                )
            if self._subwin and self._subwin.isVisible() and translated:
                tl_dict = {self._target_language: translated}
                if extra_langs:
                    self._translate_extra_langs(text, source_lang, extra_langs, tl_dict)
                self._subwin.update_text(text, tl_dict)
        except RepetitionError:
            log.warning("Repetition loop detected, model may not support structured output well")
            self._transcript.finalize_no_translation(msg_id)
            if self._overlay:
                self._overlay.update_translation(msg_id, f"[{t('error_repetition')}]", 0)
        except Exception as e:
            import openai

            if isinstance(
                e,
                (
                    openai.APIConnectionError,
                    openai.APITimeoutError,
                    openai.AuthenticationError,
                    openai.APIStatusError,
                    TimeoutError,
                    ConnectionError,
                ),
            ):
                log.warning(f"Translate error: {e}")
            else:
                log.error(f"Translate error: {e}", exc_info=True)
            self._transcript.finalize_no_translation(msg_id)
            if self._overlay:
                self._overlay.update_translation(msg_id, f"[error: {e}]", 0)

    def _translate_extra_langs(self, text, source_lang, extra_langs, tl_dict):
        """Translate into additional languages for subtitle window (parallel)."""
        from concurrent.futures import as_completed

        def _do_translate(lang):
            translator = self._translator.with_target_language(lang)
            return lang, translator.translate(text, source_lang)

        futures = [self._tl_executor.submit(_do_translate, lang) for lang in extra_langs]

        def _record(future):
            try:
                lang, result = future.result()
                tl_dict[lang] = result
                log.info(f"Extra translate [{lang}]: {result}")
            except Exception as e:
                import openai

                if isinstance(
                    e,
                    (
                        openai.APIConnectionError,
                        openai.APITimeoutError,
                        openai.AuthenticationError,
                        openai.APIStatusError,
                        TimeoutError,
                        ConnectionError,
                    ),
                ):
                    log.warning(f"Extra translate error: {e}")
                else:
                    log.error(f"Extra translate error: {e}", exc_info=True)

        for future in as_completed(futures):
            _record(future)

    def _translate_subwin_only(self, text, source_lang, extra_langs):
        """Translate only for subtitle window when primary target == source language."""
        tl_dict = {self._target_language: text}  # same language, use original
        self._translate_extra_langs(text, source_lang, extra_langs, tl_dict)
        if self._subwin and self._subwin.isVisible():
            self._subwin.update_text(text, tl_dict)

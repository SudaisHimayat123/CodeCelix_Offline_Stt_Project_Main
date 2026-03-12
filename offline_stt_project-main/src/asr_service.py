"""
asr_service.py – High-level Whisper ASR wrapper.

Handles model loading, GPU/CPU device selection, audio preprocessing,
chunked transcription of long files, and streaming chunk transcription.
"""

import logging
import os
import time
from typing import Any, Dict, List, Optional

import numpy as np

from src.audio_utils import (
    TARGET_SR,
    bytes_to_float32,
    is_silent,
    load_audio,
    resample_audio,
    _ensure_bundled_ffmpeg,
)
from src.vad import EnergyVAD, segment_with_vad

logger = logging.getLogger(__name__)

# Whisper pads all inputs to exactly 30 seconds internally
WHISPER_CHUNK_S: float = 30.0


class ASRService:
    """High-level wrapper around OpenAI Whisper.

    Provides:
    - Automatic GPU/CPU device selection
    - File transcription (short and long audio via chunking)
    - Streaming chunk transcription
    - Structured result dictionaries with timestamps

    Args:
        config: Dictionary of configuration options. Keys:
            - ``model_name`` (str): e.g. "tiny", "base", "small", "medium", "large"
            - ``language`` (str): BCP-47 language code, e.g. "ur" for Urdu
            - ``device`` (str): "auto" | "cpu" | "cuda"
            - ``fp16`` (bool): Use half-precision (GPU only, default False)
            - ``vad_energy_threshold`` (float): VAD sensitivity (default 0.01)
            - ``chunk_duration_s`` (float): Chunk window in seconds (default 30)
    """

    def __init__(self, config: Dict[str, Any]):
        _ensure_bundled_ffmpeg()

        self.model_name: str = config.get("model_name", "base")
        self.language: str = config.get("language", "ur")
        self.fp16: bool = config.get("fp16", False)
        self.chunk_duration_s: float = float(config.get("chunk_duration_s", WHISPER_CHUNK_S))
        vad_threshold: float = float(config.get("vad_energy_threshold", 0.01))

        self.vad = EnergyVAD(energy_threshold=vad_threshold)
        self.model: Optional[Any] = None
        self._device: str = self._resolve_device(config.get("device", "auto"))

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def load_model(self) -> bool:
        """Load the Whisper model.

        Returns:
            ``True`` on success, ``False`` on failure.
        """
        try:
            import whisper  # noqa: PLC0415 – local import keeps startup fast when not used

            logger.info(
                "Loading Whisper model '%s' on device '%s' …", self.model_name, self._device
            )
            t0 = time.perf_counter()
            self.model = whisper.load_model(self.model_name, device=self._device)
            elapsed = time.perf_counter() - t0
            logger.info("Model loaded in %.2fs", elapsed)
            return True
        except Exception as exc:  # noqa: BLE001
            logger.error("Failed to load Whisper model: %s", exc)
            return False

    def transcribe_file(self, path: str) -> Dict[str, Any]:
        """Transcribe an audio file end-to-end.

        For files longer than ``chunk_duration_s`` the audio is split into
        overlapping chunks, each transcribed separately, then merged.

        Args:
            path: Path to the audio file (WAV, MP3, OGG, FLAC …).

        Returns:
            Dict with keys:
            - ``text`` (str): Full transcript.
            - ``segments`` (list): Per-segment dicts with ``start``, ``end``, ``text``.
            - ``language`` (str): Detected or forced language.
            - ``duration_s`` (float): Total audio duration.
            - ``chunks`` (int): Number of chunks processed.
        """
        self._assert_model_loaded()

        logger.info("Transcribing file: %s", path)
        t0 = time.perf_counter()

        audio = load_audio(path, target_sr=TARGET_SR)
        duration_s = len(audio) / TARGET_SR
        logger.info("Audio duration: %.2fs", duration_s)

        if is_silent(audio, threshold=self.vad.energy_threshold):
            logger.warning("Audio appears to be silence or very quiet. Returning empty transcript.")
            return self._empty_result(duration_s)

        # Short audio — transcribe directly
        if duration_s <= self.chunk_duration_s:
            result = self._transcribe_numpy(audio)
            result["duration_s"] = duration_s
            result["chunks"] = 1
            elapsed = time.perf_counter() - t0
            logger.info("Transcription done in %.2fs | text: %s", elapsed, result["text"][:80])
            return result

        # Long audio — chunk and merge
        chunks = segment_with_vad(audio, sr=TARGET_SR, chunk_duration_s=self.chunk_duration_s, vad=self.vad)
        merged = self._transcribe_chunks(chunks, offset_s=0.0)
        merged["duration_s"] = duration_s
        merged["chunks"] = len(chunks)
        elapsed = time.perf_counter() - t0
        logger.info(
            "Long-form transcription done in %.2fs (%d chunks)", elapsed, len(chunks)
        )
        return merged

    def transcribe_chunk(self, audio_chunk: bytes, dtype: str = "int16") -> Dict[str, Any]:
        """Transcribe a single raw PCM audio chunk (streaming use-case).

        Args:
            audio_chunk: Raw PCM bytes from microphone callback.
            dtype: PCM sample format (default "int16").

        Returns:
            Dict with ``partial`` (str) and ``final`` (str) text keys, plus
            ``text`` (str) containing the same value as ``final``.
        """
        self._assert_model_loaded()

        audio = bytes_to_float32(audio_chunk, dtype=dtype)

        if len(audio) == 0 or is_silent(audio, threshold=self.vad.energy_threshold):
            return {"partial": "", "final": "", "text": ""}

        # Resample if needed (capture could be at different rate)
        # Assume audio is already at TARGET_SR coming from AudioCapture

        result = self._transcribe_numpy(audio)
        text = result.get("text", "").strip()
        return {"partial": "", "final": text, "text": text}

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _transcribe_numpy(self, audio: np.ndarray) -> Dict[str, Any]:
        """Run Whisper on a float32 numpy array."""
        import whisper  # noqa: PLC0415

        # Whisper expects exactly float32 at 16 kHz. Pad/trim handled internally.
        audio_fp32 = audio.astype(np.float32)

        result = self.model.transcribe(
            audio_fp32,
            language=self.language,
            fp16=self.fp16 and self._device != "cpu",
            task="transcribe",
            verbose=False,
        )

        return {
            "text": result.get("text", "").strip(),
            "segments": result.get("segments", []),
            "language": result.get("language", self.language),
        }

    def _transcribe_chunks(
        self, chunks: List[np.ndarray], offset_s: float = 0.0
    ) -> Dict[str, Any]:
        """Transcribe a list of audio chunks and merge results."""
        all_text: List[str] = []
        all_segments: List[Dict[str, Any]] = []

        for i, chunk in enumerate(chunks):
            logger.info("Processing chunk %d/%d …", i + 1, len(chunks))

            chunk_offset = offset_s + i * self.chunk_duration_s

            if is_silent(chunk, self.vad.energy_threshold):
                logger.debug("Chunk %d is silent, skipping.", i + 1)
                continue

            res = self._transcribe_numpy(chunk)
            text = res.get("text", "").strip()
            if text:
                all_text.append(text)

            # Adjust segment timestamps to global offset
            for seg in res.get("segments", []):
                adjusted = dict(seg)
                adjusted["start"] = seg.get("start", 0.0) + chunk_offset
                adjusted["end"] = seg.get("end", 0.0) + chunk_offset
                all_segments.append(adjusted)

        return {
            "text": " ".join(all_text),
            "segments": all_segments,
            "language": self.language,
        }

    def _assert_model_loaded(self) -> None:
        if self.model is None:
            raise RuntimeError(
                "Whisper model is not loaded. Call load_model() first."
            )

    @staticmethod
    def _resolve_device(device: str) -> str:
        """Resolve 'auto' to 'cuda' or 'cpu' based on availability."""
        if device == "auto":
            try:
                import torch  # noqa: PLC0415

                if torch.cuda.is_available():
                    logger.info("CUDA detected – running on GPU.")
                    return "cuda"
            except ImportError:
                pass
            logger.info("No CUDA detected – running on CPU.")
            return "cpu"
        return device

    @staticmethod
    def _empty_result(duration_s: float) -> Dict[str, Any]:
        return {
            "text": "",
            "segments": [],
            "language": "ur",
            "duration_s": duration_s,
            "chunks": 0,
        }

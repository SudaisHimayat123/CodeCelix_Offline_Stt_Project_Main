"""
vad.py – Voice Activity Detection and audio segmentation.

Provides a lightweight energy-based VAD that does not require any external
ML model, keeping the system fully offline.
"""

import logging
from typing import List

import numpy as np

logger = logging.getLogger(__name__)


class EnergyVAD:
    """Energy-based Voice Activity Detector.

    Determines whether an audio chunk contains speech by comparing its
    RMS energy against a configurable threshold.

    Args:
        energy_threshold: RMS amplitude threshold in range [0, 1].
            Chunks below this level are considered silence.
        min_speech_frames: Minimum number of consecutive frames with
            energy above threshold required to flag a chunk as speech.
    """

    def __init__(self, energy_threshold: float = 0.01, min_speech_frames: int = 1):
        self.energy_threshold = energy_threshold
        self.min_speech_frames = min_speech_frames

    def is_speech(self, audio_chunk: bytes, dtype: str = "int16") -> bool:
        """Decide whether raw PCM *audio_chunk* contains speech.

        Args:
            audio_chunk: Raw PCM bytes (int16 by default).
            dtype: NumPy dtype string matching the PCM format.

        Returns:
            ``True`` if the chunk is likely to contain speech.
        """
        if not audio_chunk:
            return False

        np_dtype = np.dtype(dtype)
        audio = np.frombuffer(audio_chunk, dtype=np_dtype).astype(np.float32)
        max_val = float(np.iinfo(np_dtype).max)
        audio /= max_val

        rms = float(np.sqrt(np.mean(audio ** 2)))
        # Add a tiny epsilon to handle floating point noise
        result = rms > (self.energy_threshold + 1e-6)
        logger.debug("VAD chunk rms=%.4f threshold=%.4f → speech=%s", rms, self.energy_threshold, result)
        return result

    def is_speech_float(self, audio: np.ndarray) -> bool:
        """Decide whether float32 *audio* array contains speech.

        Args:
            audio: 1-D float32 array normalised to [-1, 1].

        Returns:
            ``True`` if the chunk is likely to contain speech.
        """
        if len(audio) == 0:
            return False
        rms = float(np.sqrt(np.mean(audio ** 2)))
        # Add a tiny epsilon to handle floating point noise
        return rms > (self.energy_threshold + 1e-6)


def segment_audio(
    audio: np.ndarray,
    sr: int = 16_000,
    chunk_duration_s: float = 30.0,
    overlap_s: float = 0.0,
) -> List[np.ndarray]:
    """Split a long audio array into fixed-length chunks.

    Args:
        audio: 1-D float32 audio array.
        sr: Sample rate in Hz.
        chunk_duration_s: Length of each chunk in seconds (default 30 s,
            matching Whisper's native window).
        overlap_s: Overlap between consecutive chunks in seconds.

    Returns:
        List of float32 numpy arrays. The last chunk may be shorter than
        ``chunk_duration_s`` if the audio does not divide evenly.
    """
    chunk_samples = int(chunk_duration_s * sr)
    step_samples = chunk_samples - int(overlap_s * sr)

    if chunk_samples <= 0 or step_samples <= 0:
        raise ValueError("chunk_duration_s must be positive and > overlap_s")

    if len(audio) == 0:
        return []

    chunks: List[np.ndarray] = []
    start = 0
    while start < len(audio):
        end = min(start + chunk_samples, len(audio))
        chunk = audio[start:end]
        chunks.append(chunk)
        start += step_samples

    logger.info(
        "Segmented %.2fs audio into %d chunk(s) of %.1fs",
        len(audio) / sr,
        len(chunks),
        chunk_duration_s,
    )
    return chunks


def segment_with_vad(
    audio: np.ndarray,
    sr: int = 16_000,
    chunk_duration_s: float = 30.0,
    vad: "EnergyVAD | None" = None,
) -> List[np.ndarray]:
    """Segment audio and filter out silent chunks.

    Splits audio into ``chunk_duration_s`` windows and discards any window
    that the VAD classifies as silence (unless all windows are silent, in
    which case all are returned to avoid returning an empty list).

    Args:
        audio: 1-D float32 audio array.
        sr: Sample rate in Hz.
        chunk_duration_s: Chunk window length in seconds.
        vad: An :class:`EnergyVAD` instance. If ``None``, a default one is
            created with ``energy_threshold=0.01``.

    Returns:
        List of float32 numpy arrays containing only speech chunks (or all
        chunks if VAD classifies everything as silence).
    """
    if vad is None:
        vad = EnergyVAD()

    all_chunks = segment_audio(audio, sr=sr, chunk_duration_s=chunk_duration_s)
    speech_chunks = [c for c in all_chunks if vad.is_speech_float(c)]

    if not speech_chunks:
        logger.warning("VAD: all chunks classified as silence; returning all chunks.")
        return all_chunks

    logger.info(
        "VAD kept %d/%d speech chunk(s)", len(speech_chunks), len(all_chunks)
    )
    return speech_chunks

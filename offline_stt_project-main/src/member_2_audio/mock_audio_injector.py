"""
mock_audio_injector.py – Member 2: WAV file → AudioQueue injection.

Simulates microphone input by reading a WAV file in chunks and feeding
them into the AudioQueue. Validates and resamples the WAV to 16 kHz mono
before injection so downstream components always receive the expected format.
"""

import logging
import os
import wave
from typing import Optional

from src.member_2_audio.config import CHUNK_SIZE, SAMPLING_RATE

logger = logging.getLogger(__name__)


class MockAudioInjector:
    """Feeds a WAV audio file into an AudioQueue to simulate microphone input.

    Args:
        audio_queue: An :class:`~src.member_2_audio.audio_queue.AudioQueue`
            instance that receives raw PCM bytes.
    """

    def __init__(self, audio_queue) -> None:  # noqa: ANN001
        self.audio_queue = audio_queue

    def inject_file(self, file_path: str) -> bool:
        """Read *file_path* and push its audio data into the queue in chunks.

        The WAV file is validated and—if necessary—resampled to 16 kHz mono
        before injection using :mod:`src.audio_utils`.

        Args:
            file_path: Path to a WAV audio file.

        Returns:
            ``True`` on success, ``False`` on failure.
        """
        if not os.path.exists(file_path):
            logger.error("Audio file not found: %s", file_path)
            return False

        logger.info("Injecting mock audio from: %s", file_path)

        # Try to validate and potentially resample the WAV first
        converted_path = self._prepare_wav(file_path)
        if converted_path is None:
            return False

        try:
            with wave.open(converted_path, "rb") as wf:
                sr = wf.getframerate()
                n_channels = wf.getnchannels()
                sampwidth = wf.getsampwidth()
                total_frames = wf.getnframes()

                logger.info(
                    "Injecting WAV: SR=%d Hz, channels=%d, bit_depth=%d, "
                    "frames=%d (%.2fs)",
                    sr,
                    n_channels,
                    sampwidth * 8,
                    total_frames,
                    total_frames / sr,
                )

                injected = 0
                data = wf.readframes(CHUNK_SIZE)
                while data:
                    self.audio_queue.put(data)
                    injected += len(data) // (sampwidth * n_channels)
                    data = wf.readframes(CHUNK_SIZE)

            logger.info("Mock injection complete. Pushed %d frames.", injected)
            return True

        except Exception as exc:  # noqa: BLE001
            logger.error("Injection failed: %s", exc)
            return False

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _prepare_wav(self, file_path: str) -> Optional[str]:
        """Validate the WAV file; resample to 16 kHz mono if needed.

        Returns:
            Path to a ready-to-inject WAV file (may be *file_path* itself
            if no conversion was needed), or ``None`` on error.
        """
        try:
            with wave.open(file_path, "rb") as wf:
                orig_sr = wf.getframerate()
                n_channels = wf.getnchannels()
        except Exception as exc:  # noqa: BLE001
            logger.error("Cannot open WAV file '%s': %s", file_path, exc)
            return None

        if orig_sr == SAMPLING_RATE and n_channels == 1:
            return file_path  # Already in the right format

        # Need conversion – use audio_utils
        logger.info(
            "WAV needs conversion (%d Hz, %d ch) → (%d Hz, 1 ch)",
            orig_sr,
            n_channels,
            SAMPLING_RATE,
        )
        try:
            from src.audio_utils import load_audio, save_wav  # noqa: PLC0415

            audio = load_audio(file_path, target_sr=SAMPLING_RATE)
            converted_path = file_path.replace(".wav", "_converted.wav")
            save_wav(audio, converted_path, sr=SAMPLING_RATE)
            logger.info("Converted WAV saved to: %s", converted_path)
            return converted_path
        except Exception as exc:  # noqa: BLE001
            logger.error("Failed to convert WAV: %s – using original.", exc)
            return file_path  # Proceed with original as fallback
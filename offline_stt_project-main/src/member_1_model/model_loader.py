"""
model_loader.py – Member 1: Faster-Whisper model loader.

Provides a wrapper for Faster-Whisper for real-time chunk transcription.
"""

import logging
from typing import Any, Dict, Optional, Tuple

import numpy as np
from faster_whisper import WhisperModel

logger = logging.getLogger(__name__)

class ModelLoader:
    """Loads a Faster-Whisper model and exposes a 'recognize' method.

    Attributes:
        model: The loaded WhisperModel instance.
        device: Torch device string ("cuda" or "cpu").
        compute_type: Quantization type (e.g., "int8", "float16").
    """

    def __init__(self) -> None:
        self.model: Optional[WhisperModel] = None
        self.device: str = "cpu"
        self.compute_type: str = "int8"

    def load_model(self, model_size: str = "small", device: str = "cpu", compute_type: str = "int8") -> bool:
        """Load the Faster-Whisper model.

        Args:
            model_size: Size of the model (e.g., "base", "small").
            device: Device to run on ("cpu", "cuda", "auto").
            compute_type: Quantization type (e.g., "int8", "float16").

        Returns:
            True on success, False on failure.
        """
        try:
            self.device = device
            self.compute_type = compute_type

            logger.info(
                "Loading Faster-Whisper model '%s' on %s (%s) ...",
                model_size, self.device, self.compute_type
            )
            
            self.model = WhisperModel(
                model_size, 
                device=self.device, 
                compute_type=self.compute_type
            )
            
            logger.info("Faster-Whisper model loaded successfully.")
            return True

        except Exception as exc:
            logger.error("Model loading failed: %s", exc)
            return False

    def recognize(self, audio_np: np.ndarray, language: Optional[str] = None, initial_prompt: Optional[str] = None, beam_size: int = 5) -> Tuple[str, str]:
        """Transcribe an audio chunk and detect language.

        Args:
            audio_np: 1-D float32 array normalized to [-1, 1].
            language: Optional language code to force transcription in.
            initial_prompt: Optional text to provide context for transcription.
            beam_size: Beam size for transcription (default 5, use 1 for faster speed).

        Returns:
            Tuple of (detected_language_code, transcribed_text).
        """
        if self.model is None:
            logger.error("Model not loaded.")
            return "", ""

        try:
            # Use provided language or let Faster-Whisper auto-detect language for each chunk
            segments, info = self.model.transcribe(
                audio_np,
                beam_size=beam_size,
                language=language,  # Use provided language or None for auto-detection
                initial_prompt=initial_prompt, # Context priming
                task="transcribe"
            )

            # Accumulate text from segments
            text = "".join([segment.text for segment in segments]).strip()
            
            return info.language, text

        except Exception as exc:
            logger.error("Recognition error: %s", exc)
            return "", ""
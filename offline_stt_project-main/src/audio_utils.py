"""
audio_utils.py – Shared audio loading, resampling, and conversion utilities.

All functions expect / produce float32 numpy arrays at 16 kHz mono,
which is what OpenAI Whisper requires.
"""

import logging
import os
import wave
from typing import Optional

import numpy as np

logger = logging.getLogger(__name__)

# Whisper's required sample rate
TARGET_SR: int = 16_000


# ---------------------------------------------------------------------------
# Conversion helpers
# ---------------------------------------------------------------------------

def bytes_to_float32(raw_bytes: bytes, dtype: str = "int16") -> np.ndarray:
    """Convert raw PCM bytes to a float32 numpy array normalised to [-1, 1].

    Args:
        raw_bytes: Raw audio bytes from a microphone callback or WAV frame read.
        dtype: The original PCM dtype, typically ``"int16"``.

    Returns:
        1-D float32 array in the range [-1.0, 1.0].
    """
    if not raw_bytes:
        return np.zeros(0, dtype=np.float32)

    np_dtype = np.dtype(dtype)
    audio = np.frombuffer(raw_bytes, dtype=np_dtype)

    # Normalise based on dtype range
    # For int16, we use 32768.0 to ensure [-1, 1] range without overflow
    if np_dtype == np.int16:
        return audio.astype(np.float32) / 32768.0
    
    max_val = float(np.iinfo(np_dtype).max)
    if max_val == 0:
        return audio.astype(np.float32)
    return audio.astype(np.float32) / max_val


def resample_audio(audio: np.ndarray, orig_sr: int, target_sr: int = TARGET_SR) -> np.ndarray:
    """Resample a 1-D float32 audio array from ``orig_sr`` to ``target_sr``.

    Uses scipy.signal.resample for quality resampling. Falls back to a simple
    slice/duplicate approach if scipy is unavailable.

    Args:
        audio: 1-D float32 audio array.
        orig_sr: Original sample rate in Hz.
        target_sr: Target sample rate in Hz (default 16 000).

    Returns:
        Resampled float32 array.
    """
    if orig_sr == target_sr:
        return audio

    try:
        from scipy.signal import resample as scipy_resample  # local import keeps top-level light

        num_samples = int(len(audio) * target_sr / orig_sr)
        resampled = scipy_resample(audio, num_samples).astype(np.float32)
        logger.debug(
            "Resampled audio %d Hz → %d Hz  (%d → %d samples)",
            orig_sr,
            target_sr,
            len(audio),
            num_samples,
        )
        return resampled
    except ImportError:
        logger.warning("scipy not available; falling back to numpy-based resampling.")
        ratio = target_sr / orig_sr
        indices = np.round(np.arange(0, len(audio), 1 / ratio)).astype(int)
        indices = indices[indices < len(audio)]
        return audio[indices].astype(np.float32)


# ---------------------------------------------------------------------------
# File I/O
# ---------------------------------------------------------------------------

def load_audio(path: str, target_sr: int = TARGET_SR) -> np.ndarray:
    """Load an audio file and return a 16 kHz mono float32 array.

    Supports WAV natively (via ``wave`` / ``soundfile``).
    Supports MP3, OGG, FLAC etc. via ``pydub`` (requires ffmpeg on PATH or
    the bundled ffmpeg executables in the project root).

    Args:
        path: Absolute or relative path to the audio file.
        target_sr: Desired output sample rate (default 16 000).

    Returns:
        1-D float32 numpy array.

    Raises:
        FileNotFoundError: If the file does not exist.
        RuntimeError: If the file cannot be decoded.
    """
    if not os.path.exists(path):
        raise FileNotFoundError(f"Audio file not found: {path}")

    ext = os.path.splitext(path)[1].lower()

    # ── WAV – try soundfile first (no ffmpeg needed) ──────────────────────
    if ext in (".wav", ".wave"):
        try:
            import soundfile as sf

            audio, orig_sr = sf.read(path, dtype="float32", always_2d=False)
            if audio.ndim > 1:
                audio = audio.mean(axis=1)  # stereo → mono
            logger.info(
                "Loaded WAV: %s | SR=%d | duration=%.2fs | samples=%d",
                os.path.basename(path),
                orig_sr,
                len(audio) / orig_sr,
                len(audio),
            )
            return resample_audio(audio, orig_sr, target_sr)
        except Exception as exc:  # noqa: BLE001
            logger.warning("soundfile failed (%s); trying wave module.", exc)

        # Fallback: stdlib wave + manual PCM decode
        try:
            with wave.open(path, "rb") as wf:
                orig_sr = wf.getframerate()
                n_channels = wf.getnchannels()
                sampwidth = wf.getsampwidth()
                raw = wf.readframes(wf.getnframes())

            dtype = {1: np.int8, 2: np.int16, 4: np.int32}.get(sampwidth, np.int16)
            audio = np.frombuffer(raw, dtype=dtype).astype(np.float32)
            audio /= float(np.iinfo(dtype).max)
            if n_channels > 1:
                audio = audio.reshape(-1, n_channels).mean(axis=1)
            return resample_audio(audio, orig_sr, target_sr)
        except Exception as exc:
            raise RuntimeError(f"Cannot read WAV file '{path}': {exc}") from exc

    # ── Non-WAV: use pydub (requires ffmpeg) ─────────────────────────────
    try:
        from pydub import AudioSegment

        # Make sure the bundled ffmpeg is found first on Windows
        _ensure_bundled_ffmpeg()

        seg = AudioSegment.from_file(path)
        seg = seg.set_channels(1).set_frame_rate(target_sr).set_sample_width(2)
        raw = seg.raw_data
        audio = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
        logger.info(
            "Loaded %s via pydub: duration=%.2fs", os.path.basename(path), len(audio) / target_sr
        )
        return audio
    except ImportError:
        raise RuntimeError(
            "pydub is not installed. Install it with: pip install pydub. "
            "Also ensure ffmpeg is on your PATH."
        )
    except Exception as exc:
        raise RuntimeError(f"Cannot decode audio file '{path}': {exc}") from exc


def save_wav(audio: np.ndarray, path: str, sr: int = TARGET_SR) -> None:
    """Save a float32 numpy array as a 16-bit PCM WAV file.

    Args:
        audio: 1-D float32 audio array normalised to [-1, 1].
        path: Destination file path.
        sr: Sample rate in Hz.
    """
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    pcm = (np.clip(audio, -1.0, 1.0) * 32767).astype(np.int16)

    try:
        import soundfile as sf

        sf.write(path, pcm, sr, subtype="PCM_16")
    except ImportError:
        with wave.open(path, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            wf.writeframes(pcm.tobytes())

    logger.debug("Saved WAV: %s (%.2fs @ %d Hz)", path, len(audio) / sr, sr)


# ---------------------------------------------------------------------------
# Silence / energy utilities
# ---------------------------------------------------------------------------

def rms_energy(audio: np.ndarray) -> float:
    """Return the root-mean-square energy of an audio chunk."""
    if len(audio) == 0:
        return 0.0
    return float(np.sqrt(np.mean(audio ** 2)))


def is_silent(audio: np.ndarray, threshold: float = 0.01) -> bool:
    """Return True if the chunk's RMS energy is below *threshold*."""
    return rms_energy(audio) < threshold


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------

def _ensure_bundled_ffmpeg() -> None:
    """Add the project-root directory (containing bundled ffmpeg.exe) to PATH."""
    project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    if project_root not in os.environ.get("PATH", ""):
        os.environ["PATH"] = project_root + os.pathsep + os.environ.get("PATH", "")

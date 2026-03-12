"""
generate_samples.py – Generate synthetic WAV sample files for benchmark tests.

Run once before running benchmark tests:
    python unit_testing/member_1_model_tests/benchmark_audio/generate_samples.py

Creates:
    - sample_ur_01.wav  (1s, 440 Hz sine – placeholder)
    - sample_ur_02.wav  (2s, 880 Hz sine – placeholder)

For real Urdu transcription benchmarks, replace these files with actual
Urdu speech recordings.
"""

import os
import sys
import wave

import numpy as np

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
TARGET_SR = 16_000


def _write_wav(path: str, audio: np.ndarray, sr: int = TARGET_SR) -> None:
    pcm = (np.clip(audio, -1.0, 1.0) * 32767).astype(np.int16)
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    print(f"  Written: {path}  ({len(audio) / sr:.1f}s)")


def generate() -> None:
    print("Generating synthetic benchmark WAV files …\n")

    # sample_ur_01.wav – 1 second, 440 Hz tone
    t1 = np.linspace(0, 1.0, TARGET_SR, dtype=np.float32)
    audio1 = np.sin(2 * np.pi * 440 * t1) * 0.4
    _write_wav(os.path.join(SCRIPT_DIR, "sample_ur_01.wav"), audio1)

    # sample_ur_02.wav – 2 seconds, 880 Hz tone
    t2 = np.linspace(0, 2.0, 2 * TARGET_SR, dtype=np.float32)
    audio2 = np.sin(2 * np.pi * 880 * t2) * 0.4
    _write_wav(os.path.join(SCRIPT_DIR, "sample_ur_02.wav"), audio2)

    print("\nDone! Replace these synthetic files with real Urdu speech recordings")
    print("for meaningful benchmark transcription results.")


if __name__ == "__main__":
    generate()

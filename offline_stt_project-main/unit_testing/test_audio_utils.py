"""
test_audio_utils.py – Unit tests for src/audio_utils.py
"""

import os
import sys
import tempfile
import wave

import numpy as np
import pytest

# Ensure project root is importable (also handled by conftest.py)
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.audio_utils import (
    TARGET_SR,
    bytes_to_float32,
    is_silent,
    resample_audio,
    rms_energy,
    save_wav,
)


class TestBytesToFloat32:
    """Tests for bytes_to_float32()."""

    def test_empty_bytes_returns_empty_array(self):
        result = bytes_to_float32(b"")
        assert isinstance(result, np.ndarray)
        assert len(result) == 0

    def test_int16_conversion_range(self):
        """Values should be in [-1, 1]."""
        # Create int16 PCM data (full range)
        raw = np.array([0, 32767, -32768, 16384], dtype=np.int16).tobytes()
        result = bytes_to_float32(raw, dtype="int16")
        assert result.dtype == np.float32
        assert np.all(result >= -1.0)
        assert np.all(result <= 1.0)

    def test_silence_is_zero(self):
        raw = np.zeros(1024, dtype=np.int16).tobytes()
        result = bytes_to_float32(raw)
        assert np.allclose(result, 0.0)

    def test_output_length_matches(self):
        n = 512
        raw = np.ones(n, dtype=np.int16).tobytes()
        result = bytes_to_float32(raw)
        assert len(result) == n


class TestResampleAudio:
    """Tests for resample_audio()."""

    def test_same_rate_returns_unchanged(self):
        audio = np.random.randn(16000).astype(np.float32)
        result = resample_audio(audio, orig_sr=16000, target_sr=16000)
        np.testing.assert_array_equal(result, audio)

    def test_upsample_increases_length(self):
        audio = np.random.randn(8000).astype(np.float32)
        result = resample_audio(audio, orig_sr=8000, target_sr=16000)
        assert len(result) > len(audio)

    def test_downsample_decreases_length(self):
        audio = np.random.randn(32000).astype(np.float32)
        result = resample_audio(audio, orig_sr=32000, target_sr=16000)
        assert len(result) < len(audio)

    def test_output_dtype_is_float32(self):
        audio = np.random.randn(8000).astype(np.float32)
        result = resample_audio(audio, orig_sr=8000, target_sr=TARGET_SR)
        assert result.dtype == np.float32


class TestRmsEnergy:
    """Tests for rms_energy() and is_silent()."""

    def test_silence_has_zero_energy(self):
        audio = np.zeros(1000, dtype=np.float32)
        assert rms_energy(audio) == pytest.approx(0.0)

    def test_full_scale_has_high_energy(self):
        audio = np.ones(1000, dtype=np.float32)
        assert rms_energy(audio) == pytest.approx(1.0)

    def test_empty_array_returns_zero(self):
        assert rms_energy(np.array([], dtype=np.float32)) == 0.0

    def test_is_silent_true_for_quiet_audio(self):
        audio = np.zeros(1000, dtype=np.float32) + 0.001
        assert is_silent(audio, threshold=0.01)

    def test_is_silent_false_for_loud_audio(self):
        audio = np.ones(1000, dtype=np.float32)
        assert not is_silent(audio, threshold=0.01)


class TestSaveWav:
    """Tests for save_wav()."""

    def test_saves_valid_wav_file(self, tmp_path):
        audio = np.sin(np.linspace(0, 2 * np.pi * 440, TARGET_SR)).astype(np.float32)
        out_path = str(tmp_path / "test.wav")
        save_wav(audio, out_path, sr=TARGET_SR)

        assert os.path.exists(out_path)
        assert os.path.getsize(out_path) > 0

    def test_saved_wav_has_correct_sample_rate(self, tmp_path):
        audio = np.zeros(TARGET_SR, dtype=np.float32)
        out_path = str(tmp_path / "test.wav")
        save_wav(audio, out_path, sr=TARGET_SR)

        with wave.open(out_path, "rb") as wf:
            assert wf.getframerate() == TARGET_SR

    def test_saved_wav_is_mono(self, tmp_path):
        audio = np.zeros(TARGET_SR, dtype=np.float32)
        out_path = str(tmp_path / "mono.wav")
        save_wav(audio, out_path, sr=TARGET_SR)

        with wave.open(out_path, "rb") as wf:
            assert wf.getnchannels() == 1

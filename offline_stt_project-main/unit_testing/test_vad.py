"""
test_vad.py – Unit tests for src/vad.py
"""

import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.vad import EnergyVAD, segment_audio, segment_with_vad


class TestEnergyVAD:
    """Tests for EnergyVAD class."""

    @pytest.fixture
    def vad(self):
        return EnergyVAD(energy_threshold=0.01)

    def test_silence_is_not_speech(self, vad):
        silence = np.zeros(1600, dtype=np.int16).tobytes()
        assert vad.is_speech(silence) is False

    def test_loud_signal_is_speech(self, vad):
        loud = (np.ones(1600, dtype=np.float32) * 0.5 * 32767).astype(np.int16).tobytes()
        assert vad.is_speech(loud) is True

    def test_empty_bytes_is_not_speech(self, vad):
        assert vad.is_speech(b"") is False

    def test_is_speech_float_silence(self, vad):
        audio = np.zeros(1600, dtype=np.float32)
        assert vad.is_speech_float(audio) is False

    def test_is_speech_float_loud(self, vad):
        audio = np.ones(1600, dtype=np.float32) * 0.5
        assert vad.is_speech_float(audio) is True

    def test_is_speech_float_empty_array(self, vad):
        assert vad.is_speech_float(np.array([], dtype=np.float32)) is False

    def test_threshold_boundary(self):
        """Value exactly at threshold should not be speech."""
        threshold = 0.05
        vad = EnergyVAD(energy_threshold=threshold)
        audio = np.ones(1000, dtype=np.float32) * threshold  # rms == threshold
        # RMS of constant signal = value itself; threshold is exclusive
        assert vad.is_speech_float(audio) is False


class TestSegmentAudio:
    """Tests for segment_audio()."""

    def test_single_chunk_short_audio(self):
        audio = np.zeros(16000, dtype=np.float32)  # 1 second
        chunks = segment_audio(audio, sr=16000, chunk_duration_s=30.0)
        assert len(chunks) == 1
        assert len(chunks[0]) == 16000

    def test_multiple_chunks_long_audio(self):
        # 90 seconds → 3 chunks of 30s
        audio = np.zeros(90 * 16000, dtype=np.float32)
        chunks = segment_audio(audio, sr=16000, chunk_duration_s=30.0)
        assert len(chunks) == 3

    def test_last_chunk_shorter(self):
        # 45 seconds → 2 chunks (30s + 15s)
        audio = np.zeros(45 * 16000, dtype=np.float32)
        chunks = segment_audio(audio, sr=16000, chunk_duration_s=30.0)
        assert len(chunks) == 2
        assert len(chunks[-1]) < 30 * 16000

    def test_empty_audio_returns_empty(self):
        audio = np.zeros(0, dtype=np.float32)
        chunks = segment_audio(audio, sr=16000, chunk_duration_s=30.0)
        assert chunks == []

    def test_invalid_duration_raises(self):
        audio = np.zeros(16000, dtype=np.float32)
        with pytest.raises(ValueError):
            segment_audio(audio, sr=16000, chunk_duration_s=-1.0)


class TestSegmentWithVAD:
    """Tests for segment_with_vad()."""

    def test_speech_chunks_kept(self):
        vad = EnergyVAD(energy_threshold=0.01)
        # Create 60s of speech audio
        audio = np.random.randn(60 * 16000).astype(np.float32) * 0.5
        chunks = segment_with_vad(audio, sr=16000, chunk_duration_s=30.0, vad=vad)
        assert len(chunks) == 2

    def test_all_silence_returns_all_chunks(self):
        vad = EnergyVAD(energy_threshold=0.5)  # Very high threshold
        audio = np.zeros(60 * 16000, dtype=np.float32)  # Pure silence
        chunks = segment_with_vad(audio, sr=16000, chunk_duration_s=30.0, vad=vad)
        # Should return all chunks as fallback
        assert len(chunks) == 2

    def test_none_vad_uses_default(self):
        audio = np.random.randn(30 * 16000).astype(np.float32) * 0.5
        chunks = segment_with_vad(audio, sr=16000, chunk_duration_s=30.0, vad=None)
        assert len(chunks) >= 1

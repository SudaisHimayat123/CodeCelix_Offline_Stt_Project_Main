"""
test_asr_service.py – Unit tests for src/asr_service.py

All Whisper model calls are mocked so no model download is required.
"""

import os
import sys
import tempfile
import wave

import numpy as np
import pytest
from unittest.mock import MagicMock, Mock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.audio_utils import TARGET_SR, save_wav


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _create_test_wav(path: str, duration_s: float = 1.0, sr: int = TARGET_SR) -> str:
    """Write a synthetic sine-wave WAV file for testing."""
    t = np.linspace(0, duration_s, int(sr * duration_s), dtype=np.float32)
    audio = np.sin(2 * np.pi * 440 * t) * 0.3
    save_wav(audio, path, sr=sr)
    return path


# ---------------------------------------------------------------------------
# Test suite
# ---------------------------------------------------------------------------

class TestASRServiceInit:
    """Tests for ASRService initialisation."""

    def test_default_config(self):
        from src.asr_service import ASRService

        svc = ASRService({"model_name": "base", "language": "ur"})
        assert svc.model_name == "base"
        assert svc.language == "ur"
        assert svc.model is None  # not loaded yet

    def test_device_resolution_cpu(self):
        from src.asr_service import ASRService

        svc = ASRService({"device": "cpu"})
        assert svc._device == "cpu"

    def test_device_resolution_auto_no_cuda(self):
        """When torch has no CUDA, auto should resolve to cpu."""
        from src.asr_service import ASRService

        with patch("torch.cuda.is_available", return_value=False):
            svc = ASRService({"device": "auto"})
            assert svc._device == "cpu"


class TestLoadModel:
    """Tests for ASRService.load_model()."""

    def test_load_model_success(self):
        from src.asr_service import ASRService

        svc = ASRService({"model_name": "base", "language": "ur", "device": "cpu"})
        mock_model = MagicMock()

        with patch("whisper.load_model", return_value=mock_model) as mock_load:
            result = svc.load_model()
            assert result is True
            assert svc.model is mock_model
            mock_load.assert_called_once_with("base", device="cpu")

    def test_load_model_failure(self):
        from src.asr_service import ASRService

        svc = ASRService({"model_name": "base"})

        with patch("whisper.load_model", side_effect=RuntimeError("No space")):
            result = svc.load_model()
            assert result is False
            assert svc.model is None


class TestTranscribeChunk:
    """Tests for ASRService.transcribe_chunk()."""

    @pytest.fixture
    def service_with_mock_model(self):
        from src.asr_service import ASRService

        svc = ASRService({"model_name": "base", "language": "ur", "device": "cpu"})
        mock_model = MagicMock()
        mock_model.transcribe.return_value = {
            "text": "یہ ایک ٹیسٹ ہے",
            "segments": [],
            "language": "ur",
        }
        svc.model = mock_model
        return svc

    def test_transcribe_chunk_returns_dict(self, service_with_mock_model):
        svc = service_with_mock_model
        # Create some non-silent PCM bytes
        audio_np = np.ones(16000, dtype=np.float32) * 0.5
        pcm_bytes = (audio_np * 32767).astype(np.int16).tobytes()

        result = svc.transcribe_chunk(pcm_bytes)
        assert "partial" in result
        assert "final" in result
        assert "text" in result

    def test_transcribe_chunk_empty_bytes_returns_empty(self, service_with_mock_model):
        result = service_with_mock_model.transcribe_chunk(b"")
        assert result["final"] == ""
        assert result["text"] == ""

    def test_transcribe_chunk_silence_returns_empty(self, service_with_mock_model):
        silence = np.zeros(16000, dtype=np.int16).tobytes()
        result = service_with_mock_model.transcribe_chunk(silence)
        assert result["final"] == ""

    def test_transcribe_chunk_raises_if_model_not_loaded(self):
        from src.asr_service import ASRService

        svc = ASRService({"model_name": "base"})
        pcm = np.ones(1000, dtype=np.int16).tobytes()
        with pytest.raises(RuntimeError, match="not loaded"):
            svc.transcribe_chunk(pcm)


class TestTranscribeFile:
    """Tests for ASRService.transcribe_file()."""

    @pytest.fixture
    def service_with_mock_model(self):
        from src.asr_service import ASRService

        svc = ASRService({"model_name": "base", "language": "ur", "device": "cpu",
                          "chunk_duration_s": 30.0})
        mock_model = MagicMock()
        mock_model.transcribe.return_value = {
            "text": "یہ ایک ٹیسٹ ہے",
            "segments": [{"start": 0.0, "end": 1.0, "text": "یہ ایک ٹیسٹ ہے"}],
            "language": "ur",
        }
        svc.model = mock_model
        return svc

    def test_transcribe_short_file(self, service_with_mock_model, tmp_path):
        svc = service_with_mock_model
        wav_path = _create_test_wav(str(tmp_path / "short.wav"), duration_s=1.0)

        result = svc.transcribe_file(wav_path)
        assert "text" in result
        assert "segments" in result
        assert "language" in result
        assert "duration_s" in result
        assert result["chunks"] == 1

    def test_transcribe_nonexistent_file_raises(self, service_with_mock_model):
        with pytest.raises(FileNotFoundError):
            service_with_mock_model.transcribe_file("/nonexistent/path/audio.wav")

    def test_transcribe_silence_returns_empty_text(self, service_with_mock_model, tmp_path):
        """Silence-only audio should return empty transcript."""
        svc = service_with_mock_model
        audio = np.zeros(TARGET_SR, dtype=np.float32)
        wav_path = str(tmp_path / "silence.wav")
        save_wav(audio, wav_path, sr=TARGET_SR)

        result = svc.transcribe_file(wav_path)
        assert result["text"] == ""

    def test_result_has_required_keys(self, service_with_mock_model, tmp_path):
        svc = service_with_mock_model
        wav_path = _create_test_wav(str(tmp_path / "test.wav"))
        result = svc.transcribe_file(wav_path)

        for key in ("text", "segments", "language", "duration_s", "chunks"):
            assert key in result, f"Missing key: {key}"

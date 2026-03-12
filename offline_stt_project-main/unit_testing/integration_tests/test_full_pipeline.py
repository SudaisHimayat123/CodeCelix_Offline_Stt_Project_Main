"""
test_full_pipeline.py – End-to-end integration test.

Generates a synthetic WAV file, runs it through the full ASR pipeline
(with a mocked Whisper model so no download is required), and verifies
the output format.
"""

import os
import sys
import wave

import numpy as np
import pytest
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from src.audio_utils import TARGET_SR, save_wav


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _generate_test_wav(path: str, duration_s: float = 2.0, sr: int = TARGET_SR) -> str:
    """Generate a 440 Hz sine-wave WAV (speech-like energy)."""
    t = np.linspace(0, duration_s, int(sr * duration_s), dtype=np.float32)
    audio = np.sin(2 * np.pi * 440 * t) * 0.4
    save_wav(audio, path, sr=sr)
    return path


# ---------------------------------------------------------------------------
# Integration tests
# ---------------------------------------------------------------------------

class TestFullPipeline:
    """End-to-end pipeline integration tests."""

    @pytest.fixture
    def mock_whisper_result(self):
        return {
            "text": "یہ ایک ٹیسٹ ہے",
            "segments": [{"start": 0.0, "end": 2.0, "text": "یہ ایک ٹیسٹ ہے"}],
            "language": "ur",
        }

    def test_file_transcription_pipeline(self, tmp_path, mock_whisper_result):
        """Full pipeline: WAV file → ASRService → structured result."""
        from src.asr_service import ASRService

        wav_path = _generate_test_wav(str(tmp_path / "test_audio.wav"))

        svc = ASRService({"model_name": "base", "language": "ur", "device": "cpu"})
        mock_model = MagicMock()
        mock_model.transcribe.return_value = mock_whisper_result
        svc.model = mock_model

        result = svc.transcribe_file(wav_path)

        # Verify output format
        assert isinstance(result, dict)
        assert "text" in result
        assert "segments" in result
        assert "language" in result
        assert "duration_s" in result
        assert "chunks" in result

        # Verify content
        assert result["text"] == "یہ ایک ٹیسٹ ہے"
        assert result["language"] == "ur"
        assert result["duration_s"] == pytest.approx(2.0, abs=0.1)

    def test_chunk_transcription_pipeline(self, mock_whisper_result):
        """Streaming chunk pipeline: PCM bytes → transcribe_chunk → dict."""
        from src.asr_service import ASRService

        svc = ASRService({"model_name": "base", "language": "ur", "device": "cpu"})
        mock_model = MagicMock()
        mock_model.transcribe.return_value = mock_whisper_result
        svc.model = mock_model

        # Simulate microphone audio chunk (1 second of 440 Hz tone)
        t = np.linspace(0, 1.0, TARGET_SR, dtype=np.float32)
        audio = np.sin(2 * np.pi * 440 * t) * 0.4
        pcm_bytes = (audio * 32767).astype(np.int16).tobytes()

        result = svc.transcribe_chunk(pcm_bytes)

        assert "partial" in result
        assert "final" in result
        assert "text" in result
        assert isinstance(result["final"], str)
        assert isinstance(result["text"], str)

    def test_streaming_engine_integration(self, tmp_path):
        """StreamingEngine processes audio queue and fires callbacks."""
        from unittest.mock import Mock
        from src.member_3_engine.streaming_engine import StreamingEngine
        from src.member_3_engine.result_handler import ResultHandler
        from src.member_3_engine.logger import Logger
        import time

        # Mock components
        audio_queue = Mock()
        audio_chunks = [b"\x00\x01" * 1000, b"\x00\x01" * 1000, None, None, None]
        audio_queue.get = Mock(side_effect=audio_chunks)

        model_loader = Mock()
        model_loader.recognize = Mock(
            side_effect=[
                {"partial": "یہ", "final": ""},
                {"partial": "", "final": "یہ ایک ٹیسٹ ہے"},
            ]
        )

        result_handler = ResultHandler()
        logger = Logger(log_dir=str(tmp_path / "logs"))

        engine = StreamingEngine(audio_queue, model_loader, result_handler, logger)

        final_results = []
        engine.on_final(lambda text: final_results.append(text))

        engine.start()
        time.sleep(0.5)
        engine.stop()

        assert len(final_results) >= 1

    def test_session_controller_lifecycle(self, tmp_path):
        """SessionController correctly manages start/stop lifecycle."""
        from unittest.mock import Mock
        from src.member_3_engine.streaming_engine import StreamingEngine
        from src.member_3_engine.session_controller import SessionController
        from src.member_3_engine.result_handler import ResultHandler
        from src.member_3_engine.logger import Logger

        audio_queue = Mock()
        audio_queue.get = Mock(return_value=None)

        model_loader = Mock()
        model_loader.recognize = Mock(return_value={"partial": "", "final": ""})

        result_handler = ResultHandler()
        logger = Logger(log_dir=str(tmp_path / "logs"))
        engine = StreamingEngine(audio_queue, model_loader, result_handler, logger)

        audio_capture = Mock()
        audio_capture.start_stream = Mock()
        audio_capture.stop_stream = Mock()

        session = SessionController(engine, audio_capture)
        session.initialize()

        assert session.start_session() is True
        assert session.is_session_active() is True

        import time
        time.sleep(0.1)

        assert session.stop_session() is True
        assert session.is_session_active() is False

        state = session.get_session_state()
        assert "total_time_ms" in state

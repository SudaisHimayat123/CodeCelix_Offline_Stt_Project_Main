"""
test_mobile_package.py – Integration tests for the Flask API server.

Uses Flask's built-in test client so no real HTTP server is started.
"""

import io
import os
import sys
import wave

import numpy as np
import pytest
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from src.audio_utils import TARGET_SR


# ---------------------------------------------------------------------------
# Helper: generate in-memory WAV bytes
# ---------------------------------------------------------------------------

def _make_wav_bytes(duration_s: float = 1.0, sr: int = TARGET_SR) -> bytes:
    t = np.linspace(0, duration_s, int(sr * duration_s), dtype=np.float32)
    audio = np.sin(2 * np.pi * 440 * t) * 0.3
    pcm = (audio * 32767).astype(np.int16)

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    buf.seek(0)
    return buf.read()


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestFlaskHealthEndpoint:
    """Tests for GET /health."""

    @pytest.fixture
    def client(self):
        import server  # noqa: PLC0415

        server.app.config["TESTING"] = True
        with server.app.test_client() as c:
            yield c

    def test_health_returns_200(self, client):
        resp = client.get("/health")
        assert resp.status_code == 200

    def test_health_response_json(self, client):
        resp = client.get("/health")
        data = resp.get_json()
        assert data is not None
        assert data["status"] == "ok"
        assert "model" in data
        assert "language" in data


class TestFlaskStatusEndpoint:
    """Tests for GET /status."""

    @pytest.fixture
    def client(self):
        import server  # noqa: PLC0415

        server.app.config["TESTING"] = True
        with server.app.test_client() as c:
            yield c

    def test_status_returns_200(self, client):
        resp = client.get("/status")
        assert resp.status_code == 200

    def test_status_has_model_loaded_key(self, client):
        resp = client.get("/status")
        data = resp.get_json()
        assert "model_loaded" in data


class TestFlaskTranscribeEndpoint:
    """Tests for POST /transcribe."""

    @pytest.fixture
    def client_with_mock_service(self):
        import server  # noqa: PLC0415

        mock_service = MagicMock()
        mock_service.model = MagicMock()  # model is loaded
        mock_service.transcribe_file.return_value = {
            "text": "یہ ایک ٹیسٹ ہے",
            "segments": [{"start": 0.0, "end": 1.0, "text": "یہ ایک ٹیسٹ ہے"}],
            "language": "ur",
            "duration_s": 1.0,
            "chunks": 1,
        }
        server._service = mock_service
        server._config = {"model_name": "base", "language": "ur"}

        server.app.config["TESTING"] = True
        with server.app.test_client() as c:
            yield c

        # Clean up
        server._service = None

    def test_transcribe_with_valid_wav(self, client_with_mock_service):
        wav_bytes = _make_wav_bytes()
        data = {"file": (io.BytesIO(wav_bytes), "test.wav", "audio/wav")}
        resp = client_with_mock_service.post(
            "/transcribe",
            data=data,
            content_type="multipart/form-data",
        )
        assert resp.status_code == 200
        result = resp.get_json()
        assert result["success"] is True
        assert "text" in result
        assert result["text"] == "یہ ایک ٹیسٹ ہے"

    def test_transcribe_without_file_returns_400(self, client_with_mock_service):
        resp = client_with_mock_service.post("/transcribe")
        assert resp.status_code == 400
        data = resp.get_json()
        assert data["success"] is False

    def test_transcribe_unsupported_extension_returns_400(self, client_with_mock_service):
        data = {"file": (io.BytesIO(b"fake"), "audio.xyz", "application/octet-stream")}
        resp = client_with_mock_service.post(
            "/transcribe",
            data=data,
            content_type="multipart/form-data",
        )
        assert resp.status_code == 400

    def test_transcribe_response_has_all_keys(self, client_with_mock_service):
        wav_bytes = _make_wav_bytes()
        data = {"file": (io.BytesIO(wav_bytes), "audio.wav", "audio/wav")}
        resp = client_with_mock_service.post(
            "/transcribe",
            data=data,
            content_type="multipart/form-data",
        )
        result = resp.get_json()
        for key in ("success", "text", "segments", "language", "duration_s", "processing_time_s"):
            assert key in result, f"Missing key in response: {key}"

    def test_transcribe_unknown_route_returns_404(self, client_with_mock_service):
        resp = client_with_mock_service.get("/unknown_endpoint")
        assert resp.status_code == 404

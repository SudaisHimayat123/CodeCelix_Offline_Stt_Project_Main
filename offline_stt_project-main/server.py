"""
server.py – Flask REST API for mobile integration.

Exposes the Offline STT pipeline over HTTP so that mobile apps (Flutter,
React Native, etc.) can send audio files and receive transcripts.

Endpoints:
    GET  /health      – health check
    GET  /status      – model and service status
    POST /transcribe  – upload audio file, receive transcript JSON

Usage:
    python server.py                # default port 5000
    FLASK_PORT=8080 python server.py
"""

import json
import logging
import os
import sys
import tempfile
import time
from typing import Any, Dict

# ── Project root on sys.path ─────────────────────────────────────────────────
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

# ── Load .env ────────────────────────────────────────────────────────────────
try:
    from dotenv import load_dotenv

    load_dotenv(os.path.join(PROJECT_ROOT, ".env"))
except ImportError:
    pass

# ── Logging ──────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)

# ── Flask ─────────────────────────────────────────────────────────────────────
from flask import Flask, jsonify, request
from flask_cors import CORS

from src.asr_service import ASRService

app = Flask(__name__)
CORS(app)  # Allow cross-origin requests from mobile apps

# ── Allowed audio extensions ──────────────────────────────────────────────────
ALLOWED_EXTENSIONS = {".wav", ".mp3", ".ogg", ".flac", ".m4a", ".webm", ".aac"}
MAX_CONTENT_LENGTH_MB = 50
app.config["MAX_CONTENT_LENGTH"] = MAX_CONTENT_LENGTH_MB * 1024 * 1024


# ---------------------------------------------------------------------------
# Lazy-loaded service (avoids loading model at import time during tests)
# ---------------------------------------------------------------------------

_service: "ASRService | None" = None
_config: Dict[str, Any] = {}


def _load_config() -> Dict[str, Any]:
    config_path = os.path.join(PROJECT_ROOT, "config", "config.json")
    cfg: Dict[str, Any] = {}
    if os.path.exists(config_path):
        with open(config_path, encoding="utf-8") as f:
            cfg = json.load(f)

    # .env overrides
    for env_key, cfg_key in [
        ("MODEL_NAME", "model_name"),
        ("LANGUAGE", "language"),
        ("DEVICE", "device"),
        ("CHUNK_DURATION_S", "chunk_duration_s"),
        ("VAD_ENERGY_THRESHOLD", "vad_energy_threshold"),
    ]:
        if os.getenv(env_key):
            cfg[cfg_key] = os.getenv(env_key)

    return cfg


def get_service() -> ASRService:
    """Return the singleton ASRService, loading the model on first call."""
    global _service, _config

    if _service is None:
        _config = _load_config()
        _service = ASRService(_config)
        if not _service.load_model():
            raise RuntimeError("Failed to load Whisper model")

    return _service


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _allowed_file(filename: str) -> bool:
    ext = os.path.splitext(filename)[1].lower()
    return ext in ALLOWED_EXTENSIONS


def _error_response(message: str, status: int = 400) -> Any:
    return jsonify({"success": False, "error": message}), status


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.route("/health", methods=["GET"])
def health() -> Any:
    """Health check endpoint."""
    return jsonify({
        "status": "ok",
        "model": _config.get("model_name", "base"),
        "language": _config.get("language", "ur"),
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
    })


@app.route("/status", methods=["GET"])
def status() -> Any:
    """Service status – reports whether the model is loaded."""
    model_loaded = _service is not None and _service.model is not None
    return jsonify({
        "model_loaded": model_loaded,
        "model_name": _config.get("model_name", "base"),
        "language": _config.get("language", "ur"),
        "device": _service._device if _service else "not loaded",
    })


@app.route("/transcribe", methods=["POST"])
def transcribe() -> Any:
    """Transcribe an uploaded audio file.

    Request (multipart/form-data):
        file  – audio file (WAV, MP3, OGG, FLAC …)

    Optional form fields:
        language  – override language code
        task      – "transcribe" (default) or "translate"

    Response (JSON):
        {
          "success": true,
          "text": "transcribed text …",
          "segments": [{"start": 0.0, "end": 2.5, "text": "…"}, …],
          "language": "ur",
          "duration_s": 12.4,
          "processing_time_s": 3.1
        }
    """
    # Validate file presence
    if "file" not in request.files:
        return _error_response("No file part in the request. Send audio as 'file'.")

    f = request.files["file"]
    if f.filename == "" or f.filename is None:
        return _error_response("No file selected.")

    if not _allowed_file(f.filename):
        return _error_response(
            f"Unsupported file type. Allowed: {', '.join(ALLOWED_EXTENSIONS)}"
        )

    # Save to temp file
    ext = os.path.splitext(f.filename)[1].lower()
    tmp_file = None
    try:
        with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tmp:
            f.save(tmp.name)
            tmp_file = tmp.name

        logger.info("Received file: %s (%d bytes)", f.filename, os.path.getsize(tmp_file))

        service = get_service()

        t0 = time.perf_counter()
        result = service.transcribe_file(tmp_file)
        processing_time = time.perf_counter() - t0

        logger.info(
            "Transcription done in %.2fs | text: %s",
            processing_time,
            result["text"][:80],
        )

        return jsonify({
            "success": True,
            "text": result.get("text", ""),
            "segments": result.get("segments", []),
            "language": result.get("language", _config.get("language", "ur")),
            "duration_s": result.get("duration_s", 0.0),
            "chunks": result.get("chunks", 1),
            "processing_time_s": round(processing_time, 3),
        })

    except RuntimeError as exc:
        logger.error("Transcription runtime error: %s", exc)
        return _error_response(str(exc), status=500)
    except Exception as exc:  # noqa: BLE001
        logger.error("Unexpected error during transcription: %s", exc)
        return _error_response("Internal server error", status=500)
    finally:
        if tmp_file and os.path.exists(tmp_file):
            os.unlink(tmp_file)


@app.errorhandler(413)
def request_too_large(e: Any) -> Any:
    return _error_response(
        f"File too large. Maximum size is {MAX_CONTENT_LENGTH_MB} MB.", status=413
    )


@app.errorhandler(404)
def not_found(e: Any) -> Any:
    return _error_response("Endpoint not found.", status=404)


# ---------------------------------------------------------------------------
# Startup
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    port = int(os.getenv("FLASK_PORT", "5000"))
    debug = os.getenv("FLASK_DEBUG", "false").lower() == "true"

    # Pre-load model at startup so first request is fast
    logger.info("Pre-loading Whisper model …")
    try:
        get_service()
    except Exception as exc:
        logger.error("Model pre-load failed: %s. Server will try again on first request.", exc)

    print(f"\n{'='*60}")
    print("  Offline STT – Flask API Server")
    print(f"  URL: http://localhost:{port}")
    print(f"  Endpoints: GET /health | GET /status | POST /transcribe")
    print(f"  Model: {_config.get('model_name', 'base')} | Language: {_config.get('language', 'ur')}")
    print(f"{'='*60}\n")

    app.run(host="0.0.0.0", port=port, debug=debug)

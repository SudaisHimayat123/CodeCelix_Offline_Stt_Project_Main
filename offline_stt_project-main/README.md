# Offline Speech-to-Text (STT) System

> **100% offline** · **Urdu language support** · **Real-time streaming** · **Mobile API ready**

Built with [Faster-Whisper](https://github.com/SYSTRAN/faster-whisper), this system provides live microphone transcription, audio file transcription, and a REST API for mobile integration — all running entirely offline on CPU or GPU with optimized performance.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                     Offline STT Pipeline                    │
│                                                             │
│  Microphone / File                                          │
│       │                                                     │
│       ▼                                                     │
│  AudioCapture / MockAudioInjector                           │
│       │  (16 kHz, mono, int16 PCM)                         │
│       ▼                                                     │
│  AudioQueue  ←────────────────────────────────────────────  │
│       │                                                     │
│       ▼                                                     │
│  EnergyVAD  (silence filtering)                             │
│       │                                                     │
│       ▼                                                     │
│  ASRService / ModelLoader  (Faster-Whisper)              │
│       │                                                     │
│       ▼                                                     │
│  StreamingEngine  →  ResultHandler  →  partial / final      │
│       │                                                     │
│       ▼                                                     │
│  Logger  (JSON session logs in ./logs/)                     │
│       │                                                     │
│       ▼                                                     │
│  SessionController  (start / stop lifecycle)                │
│                                                             │
│  ─────── optional ───────                                   │
│  Flask REST API  →  POST /transcribe  (mobile integration)  │
└─────────────────────────────────────────────────────────────┘
```

### Module Map

| Module | Description |
|--------|-------------|
| `src/audio_utils.py` | Audio loading, resampling, PCM conversion, WAV I/O |
| `src/vad.py` | Energy-based Voice Activity Detection + chunking |
| `src/asr_service.py` | High-level Whisper wrapper (short + long audio) |
| `src/member_1_model/model_loader.py` | Per-chunk Whisper recogniser (streaming) |
| `src/member_2_audio/audio_capture.py` | Microphone stream → AudioQueue |
| `src/member_2_audio/audio_queue.py` | Thread-safe audio buffer |
| `src/member_2_audio/mock_audio_injector.py` | WAV file → AudioQueue (testing) |
| `src/member_3_engine/streaming_engine.py` | Core recognition loop |
| `src/member_3_engine/session_controller.py` | Session lifecycle |
| `src/member_3_engine/result_handler.py` | Partial / final result detection |
| `src/member_3_engine/logger.py` | JSON session logging |
| `main.py` | CLI entry point (mic mode + file mode) |
| `server.py` | Flask REST API for mobile integration |

---

## Requirements

- **Python 3.9 – 3.11**
- **ffmpeg** — bundled (`ffmpeg.exe`, `ffprobe.exe`, `ffplay.exe` in the project root).  
  If running on Linux/macOS, install separately: `sudo apt install ffmpeg` or `brew install ffmpeg`.
- **Microphone** (only required for `--mode mic`)
- **GPU** (optional — Whisper falls back to CPU automatically)

---

## Installation

### 1. Clone / extract the project

```bash
cd "path\to\offline_stt_project-main"
```

### 2. Create a virtual environment

```bash
python -m venv venv

# Windows:
venv\Scripts\activate
# macOS / Linux:
source venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

> **Note:** `faster-whisper` will automatically download the selected model (~150 MB for `small`) on first use.

### 4. (Optional) Edit configuration

Copy `.env` and adjust values:

```bash
# .env
MODEL_NAME=base          # tiny | base | small | medium | large
LANGUAGE=ur              # Urdu (use 'en' for English, etc.)
DEVICE=auto              # auto | cpu | cuda
CHUNK_DURATION_S=30
VAD_ENERGY_THRESHOLD=0.01
FLASK_PORT=5000
```

---

## Running the System

### Live Microphone Transcription

```bash
python main.py
# or explicitly:
python main.py --mode mic
```

**Options:**

| Flag | Description |
|------|-------------|
| `--model SIZE` | Whisper model: `tiny`, `base`, `small`, `medium`, `large` |
| `--language CODE` | Language code, e.g. `ur` (Urdu), `en` (English) |
| `--device auto\|cpu\|cuda` | Compute device |

Press **Ctrl+C** to stop. A session log JSON is saved in `./logs/`.

---

### Transcribe an Audio File

```bash
python main.py --mode file --input path\to\audio.wav
```

Supports: WAV, MP3, OGG, FLAC, M4A (via bundled ffmpeg).

Example output:
```
Transcript:
یہ ایک ٹیسٹ ہے

Duration   : 3.20s
Chunks     : 1
Language   : ur
Wall time  : 4.15s

Timestamps:
  [  0.00s –   3.20s]  یہ ایک ٹیسٹ ہے
```

---

### Flask REST API (Mobile Integration)

```bash
python server.py
```

The server starts on `http://localhost:5000`.

#### Endpoints

| Method | URL | Description |
|--------|-----|-------------|
| `GET` | `/health` | Health check |
| `GET` | `/status` | Model load status |
| `POST` | `/transcribe` | Upload audio, receive transcript |

#### Example: cURL

```bash
# Health check
curl http://localhost:5000/health

# Transcribe a file
curl -X POST http://localhost:5000/transcribe \
     -F "file=@audio.wav"
```

#### Example: Flutter / Dart (mobile)

```dart
var request = http.MultipartRequest(
  'POST', Uri.parse('http://<server-ip>:5000/transcribe'));
request.files.add(await http.MultipartFile.fromPath('file', audioPath));
var response = await request.send();
var body = jsonDecode(await response.stream.bytesToString());
print(body['text']); // Urdu transcript
```

#### Response JSON

```json
{
  "success": true,
  "text": "یہ ایک ٹیسٹ ہے",
  "segments": [{"start": 0.0, "end": 3.2, "text": "یہ ایک ٹیسٹ ہے"}],
  "language": "ur",
  "duration_s": 3.2,
  "chunks": 1,
  "processing_time_s": 4.1
}
```

---

## Testing

### One-command test run (all unit + integration tests)

```bash
python -m pytest unit_testing/ -v
```

### Fast tests only (skip mic and live model benchmarks)

```bash
python -m pytest unit_testing/ -v -k "not mic and not benchmark and not model_loading"
```

### Generate benchmark sample audio first

```bash
python unit_testing/member_1_model_tests/benchmark_audio/generate_samples.py
```

### Run specific test suites

```bash
# Audio utilities
python -m pytest unit_testing/test_audio_utils.py -v

# VAD
python -m pytest unit_testing/test_vad.py -v

# ASR service (mocked Whisper)
python -m pytest unit_testing/test_asr_service.py -v

# Streaming engine (Member 3)
python -m pytest unit_testing/member_3_engine_tests/ -v

# Full end-to-end integration
python -m pytest unit_testing/integration_tests/ -v

# Flask mobile API
python -m pytest unit_testing/integration_tests/test_mobile_package.py -v
```

---

## Configuration Reference

| Key (`.env`) | Key (`config.json`) | Default | Description |
|---|---|---|---|
| `MODEL_NAME` | `model_name` | `base` | Whisper model size |
| `LANGUAGE` | `language` | `ur` | BCP-47 language code |
| `DEVICE` | `device` | `auto` | `auto` / `cpu` / `cuda` |
| `SAMPLE_RATE` | `sample_rate` | `16000` | Audio sample rate (do not change) |
| `CHUNK_DURATION_S` | `chunk_duration_s` | `30` | Chunk window for long audio |
| `VAD_ENERGY_THRESHOLD` | `vad_energy_threshold` | `0.01` | RMS silence threshold |
| `LOG_DIR` | `log_dir` | `./logs` | JSON session log directory |
| `FLASK_PORT` | `flask_port` | `5000` | REST API port |

---

## Troubleshooting

### `ffmpeg not found` / audio file fails to load

The project bundles `ffmpeg.exe`, `ffprobe.exe`, and `ffplay.exe` in the project root.  
If they aren't picked up automatically:
```bash
# Add the project root to PATH manually (Windows):
set PATH=%CD%;%PATH%
python main.py --mode file --input audio.mp3
```

### `sounddevice` / microphone not available

```bash
pip install sounddevice
# If that fails on Windows, try:
pip install sounddevice --pre
```
Use file mode as an alternative: `python main.py --mode file --input audio.wav`

### `No CUDA detected – running on CPU`

This is normal if you don't have an NVIDIA GPU. Whisper runs on CPU by default.  
Expected speeds on CPU: `tiny` ~2× realtime, `base` ~1× realtime, `small` ~0.5× realtime.

### `Out of memory` during transcription

Switch to a smaller model:
```bash
python main.py --model tiny --mode file --input audio.wav
```

### Tests fail with `ModuleNotFoundError: No module named 'src'`

Make sure you are running pytest from the **project root**:
```bash
cd "path\to\offline_stt_project-main"
python -m pytest unit_testing/ -v
```

### Urdu text appears garbled / wrong encoding

Ensure your terminal supports UTF-8:
```bash
# Windows PowerShell:
chcp 65001
python main.py --mode file --input audio.wav
```

---

## Functional Requirements Checklist

| Requirement | Status |
|-------------|--------|
| Real-time speech recognition | ✅ `StreamingEngine` + `AudioCapture` |
| Live transcription (partial + final) | ✅ `ResultHandler` emits both events |
| 100% offline operation | ✅ All processing local; no internet calls |
| Mobile app integration | ✅ Flask REST API (`POST /transcribe`) |
| Urdu language recognition | ✅ Whisper `language=ur` |
| Partial and final recognition outputs | ✅ `on_partial` / `on_final` callbacks |
| Continuous streaming input | ✅ `AudioQueue` + recognition loop |
| Long audio chunking | ✅ VAD-based segmentation in `ASRService` |
| GPU / CPU fallback | ✅ Auto-detected in `ModelLoader` / `ASRService` |
| Structured logging | ✅ JSON logs saved to `./logs/` |

---

## Project Structure

```
offline_stt_project/
├── main.py                    # CLI entry point
├── server.py                  # Flask REST API
├── requirements.txt           # Python dependencies
├── .env                       # Environment config
├── config/
│   └── config.json            # Default configuration
├── src/
│   ├── audio_utils.py         # Audio I/O utilities
│   ├── vad.py                 # Voice Activity Detection
│   ├── asr_service.py         # Whisper ASR wrapper
│   ├── member_1_model/
│   │   └── model_loader.py    # Per-chunk recogniser
│   ├── member_2_audio/
│   │   ├── audio_capture.py   # Microphone capture
│   │   ├── audio_queue.py     # Thread-safe queue
│   │   └── mock_audio_injector.py  # File → Queue
│   └── member_3_engine/
│       ├── streaming_engine.py
│       ├── session_controller.py
│       ├── result_handler.py
│       ├── logger.py
│       └── mock_event_emitter.py
├── unit_testing/
│   ├── conftest.py
│   ├── test_audio_utils.py
│   ├── test_vad.py
│   ├── test_asr_service.py
│   ├── member_1_model_tests/  # Benchmark tests
│   ├── member_2_audio_tests/
│   ├── member_3_engine_tests/ # 6 test files, 44 tests
│   └── integration_tests/     # End-to-end + Flask API
├── logs/                      # Session logs (auto-created)
├── docs/                      # Design documents
└── ffmpeg.exe / ffprobe.exe / ffplay.exe  # Bundled ffmpeg
```

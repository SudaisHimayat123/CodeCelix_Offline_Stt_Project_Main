# Step-by-Step Guide: Running the STT Project

This guide will walk you through setting up and running the Offline Speech-to-Text project on your local machine.

## Prerequisites

- **Python**: Version 3.13 is recommended (project tested with 3.13.3).
- **FFmpeg**: Bundled with the project specifically for Windows (`ffmpeg.exe`, `ffprobe.exe` in the root).
- **Microphone**: A functional microphone is required for live mode.

---

## Step 1: Clone or Extract the Project
Ensure you are in the project root directory:
```powershell
cd "C:\Users\hashi\Desktop\New folder\offline_stt_project-main\offline_stt_project-main"
```

## Step 2: Environment Setup & Fix
To avoid installation errors related to `setuptools` and `pkg_resources`, follow these exact steps:

1. **Upgrade Pip & Downgrade Setuptools**:
   ```powershell
   python -m pip install --upgrade pip setuptools<72 wheel
   ```

2. **Install Dependencies**:
   ```powershell
   pip install -r requirements.txt
   ```

3. **Install Whisper from Source** (already handled if you followed the above, but for reference):
   ```powershell
   pip install git+https://github.com/openai/whisper.git
   ```

## Step 3: Running in Microphone Mode
This is the main mode for real-time transcription. It now supports **Faster-Whisper** and **Mixed-Language (English/Urdu)**.

```powershell
python main.py --mode mic
```

### Features to Note:
- **Auto-Language Detection**: The system will automatically detect if you are speaking English or Urdu.
- **Output Format**:
  - `[en] Hello world`
  - `[ur] آپ کیسے ہیں؟`
- **Voice Activity Detection (VAD)**: The system uses `webrtcvad` to filter out silence, so you won't see "hallucinated" text when it's quiet.

## Step 4: Running in File Mode
To transcribe a specific recording:
```powershell
python main.py --mode file --input path/to/your/audio.wav
```

## Troubleshooting

### No Transcription (0% Progress)
If the transcription is stuck, ensure you are speaking clearly. The system now uses a **2-second buffer**, so it will wait for at least 1.5-2 seconds of speech before processing.

### Audio Device Error
If you see an error about `sounddevice`, ensure your microphone is plugged in and recognized by Windows as the default input device.

### Performance
The project uses `faster-whisper` with `int8` quantization on CPU, making it significantly faster than the standard version. If it's still slow, try using a smaller model by editing `.env` or using the `--model tiny` flag.

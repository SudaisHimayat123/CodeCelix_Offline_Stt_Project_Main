"""
main.py – Session Controller for Offline STT Project.
Orchestrates audio capture, streaming recognition, and logging.
"""

import sys
import argparse
import signal
import logging
import time
from src.member_1_model.model_loader import ModelLoader
from src.member_2_audio.audio_capture import AudioCapture
from src.member_2_audio.audio_queue import AudioQueue
from src.member_5_streaming.streaming_recognition import StreamingRecognition
from src.member_8_logging.logging_module import SessionLogger

# Standard logging configuration
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger(__name__)

def main():
    # 1. CLI Arguments
    parser = argparse.ArgumentParser(description="Offline Real-Time Speech-to-Text System")
    parser.add_argument("--mode", type=str, choices=["mic", "file"], default="mic", help="Input mode (only 'mic' currently supported for streaming)")
    parser.add_argument("--model", type=str, default="small", help="Faster-Whisper model size (base, small, medium)")
    parser.add_argument("--device-index", "--device", type=int, default=None, help="Audio input device index")
    parser.add_argument("--lang", type=str, default=None, help="Language code (e.g., 'ur', 'en') for forcing language. Leave empty for auto-detect")
    args = parser.parse_args()

    # 2. Initialization
    # Loading Model
    loader = ModelLoader()
    success = loader.load_model(model_size=args.model, device="auto", compute_type="int8")
    if not success:
        logger.error("Failed to load Faster-Whisper model. Exiting.")
        sys.exit(1)

    print("\n" + "="*60)
    print(f"  Offline STT – Microphone Mode (Faster-Whisper)")
    print(f"  Model: {args.model} | Device: Auto (int8)")
    print(f"  Auto-Language Detection: English/Urdu Support Enabled")
    print(f"  Press Ctrl+C to gracefully stop the session.")
    print("="*60 + "\n")

    # Components setup
    audio_queue = AudioQueue() # Uses the internal queue.Queue()
    session_logger = SessionLogger()
    
    # Recognition Engine
    engine = StreamingRecognition(
        audio_queue=audio_queue,
        model_loader=loader,
        session_logger=session_logger
    )

    # Audio Capture
    capture = AudioCapture(
        audio_queue=audio_queue,
        device_index=args.device_index
    )

    # 3. Startup
    def signal_handler(sig, frame):
        print("\n\n[System] Graceful shutdown initiated...")
        capture.stop()
        engine.stop()
        print(f"[System] Session ended. Results logged to: {session_logger.get_session_path()}")
        sys.exit(0)

    signal.signal(signal.SIGINT, signal_handler)
    
    # Catching Ctrl+C in a try block for maximum reliability
    try:
        # Show devices if no index provided
        if args.device_index is None:
            capture.list_devices()

        engine.start()
        capture.start()

        print("\n[SessionController] STT Active. Listening...")
        while True:
            time.sleep(0.1) # Keep main thread alive

    except KeyboardInterrupt:
        signal_handler(None, None)

if __name__ == "__main__":
    main()

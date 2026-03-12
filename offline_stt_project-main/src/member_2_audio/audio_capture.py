"""
audio_capture.py – Member 2: Robust Microphone Input Capture.
Uses sounddevice to stream raw Int16 audio data into a thread-safe queue.
"""

import logging
import numpy as np
import sounddevice as sd

logger = logging.getLogger(__name__)

class AudioCapture:
    """
    Captures raw audio from the microphone and pushes it to a queue.
    Strictly follows 16kHz, Mono, Int16 requirements.
    """

    def __init__(self, audio_queue, device_index=None, sample_rate=16000, chunk_size=1024):
        self.audio_queue = audio_queue
        self.device_index = device_index
        self.sample_rate = sample_rate
        self.chunk_size = chunk_size
        self.stream = None
        self.is_running = False

    def list_devices(self):
        """Prints available audio devices to console."""
        print("\n--- Available Audio Devices ---")
        devices = sd.query_devices()
        for i, dev in enumerate(devices):
            prefix = ">" if i == sd.default.device[0] else " "
            print(f"{prefix} {i} {dev['name']}, {sd.query_hostapis(dev['hostapi'])['name']} ({dev['max_input_channels']} in, {dev['max_output_channels']} out)")
        print(f"Using Device Index: {self.device_index if self.device_index is not None else 'Default'}")
        print("-" * 31 + "\n")

    def start(self):
        """Starts the audio input stream."""
        if self.is_running:
            return

        try:
            self.stream = sd.InputStream(
                device=self.device_index,
                channels=1,
                samplerate=self.sample_rate,
                blocksize=self.chunk_size,
                dtype='int16',
                callback=self._callback
            )
            self.stream.start()
            self.is_running = True
            logger.info(f"Microphone capture started at {self.sample_rate} Hz (int16).")
        except Exception as e:
            logger.error(f"Failed to start audio stream: {e}")
            raise

    def stop(self):
        """Stops the audio input stream."""
        self.is_running = False
        if self.stream:
            self.stream.stop()
            self.stream.close()
            logger.info("Microphone stream stopped.")

    def _callback(self, indata, frames, time_info, status):
        """Sounddevice callback – processes raw audio blocks."""
        if status:
            logger.warning(f"Audio status warning: {status}")
        
        if not self.is_running:
            return

        # Push raw bytes to the queue (Consumer will convert to float32)
        # indata is (frames, 1) numpy array with dtype int16
        self.audio_queue.put(indata.copy())
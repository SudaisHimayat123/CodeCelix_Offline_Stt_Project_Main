"""
streaming_recognition.py – Member 5: Advanced streaming with 3s intervals.
Bypasses VAD to ensure robustness. Implements float32 normalization.
Optimized for mixed Urdu/English with context priming.
"""

import logging
import time
import threading
import queue
import numpy as np
import arabic_reshaper
from bidi.algorithm import get_display

logger = logging.getLogger(__name__)

def fix_rtl_text(text):
    """Reshapes and reverses RTL text for correct terminal display."""
    try:
        reshaped_text = arabic_reshaper.reshape(text)
        bidi_text = get_display(reshaped_text)
        return bidi_text
    except Exception:
        return text

class StreamingRecognition:
    """
    Advanced recognition engine using fixed-interval time-based chunking.
    Performs critical int16 to float32 normalization.
    """

    def __init__(self, audio_queue, model_loader, session_logger, sample_rate=16000):
        self.audio_queue = audio_queue
        self.model_loader = model_loader
        self.session_logger = session_logger
        self.sample_rate = sample_rate
        
        self.is_running = False
        self.engine_thread = None
        
        # Buffer for accumulating audio data (int16 numpy arrays)
        self.audio_buffer = [] 
        
        # Threshold for 3.0 seconds of audio at 16kHz sample rate
        self.threshold_samples = 16000 * 3  # 48,000 samples
        
        # Bilingual Context Priming: Explicitly enforces Urdu script and English support
        self.initial_prompt = "English and Urdu conversation. میرا نام سدیس حمایت ہے۔"

    def start(self):
        """Starts the recognition consumer thread."""
        if self.is_running:
            return
            
        self.is_running = True
        self.engine_thread = threading.Thread(target=self._run)
        self.engine_thread.daemon = True
        self.engine_thread.start()
        logger.info("Streaming recognition engine started (3s intervals).")

    def stop(self):
        """Stops the recognition consumer thread."""
        self.is_running = False
        if self.engine_thread:
            self.engine_thread.join(timeout=2.0)
        logger.info("Streaming recognition engine stopped.")

    def _run(self):
        """Main recognition loop: pulls from queue, buffers, and transcribes."""
        samples_in_buffer = 0
        
        while self.is_running:
            try:
                # Non-blocking fetch with 1s timeout
                chunk = self.audio_queue.get(timeout=1.0)
                if chunk is None:
                    continue
                
                self.audio_buffer.append(chunk)
                samples_in_buffer += len(chunk)
                
            except queue.Empty:
                continue
            except Exception as e:
                logger.error(f"Queue error: {e}")
                continue
            
            # If we hit the 3-second threshold, process the buffer
            if samples_in_buffer >= self.threshold_samples:
                full_raw = np.concatenate(self.audio_buffer)
                
                # --- AUDIO NORMALIZATION ---
                audio_float = full_raw[:self.threshold_samples].astype(np.float32) / 32768.0
                audio_float = audio_float.flatten()
                
                # --- STRICT VAD: Silence Gating (Threshold: 0.05) ---
                max_amp = np.max(np.abs(audio_float))
                
                if max_amp < 0.05:
                    # Ignore silence/static to prevent hallucinations (fan noise, etc.)
                    remaining_int16 = full_raw[self.threshold_samples:]
                    self.audio_buffer = [remaining_int16] if len(remaining_int16) > 0 else []
                    samples_in_buffer = len(remaining_int16)
                    continue
                
                # --- BALANCED SOFTWARE GAIN ---
                if max_amp < 0.1:
                    audio_float = np.clip(audio_float * 15.0, -1.0, 1.0)
                elif max_amp < 0.4:
                    audio_float = np.clip(audio_float * 5.0, -1.0, 1.0)

                # Keep remainder for next loop
                remaining_int16 = full_raw[self.threshold_samples:]
                self.audio_buffer = [remaining_int16] if len(remaining_int16) > 0 else []
                samples_in_buffer = len(remaining_int16)
                
                # Transcribe
                start_time = time.time()
                self._process_chunk(audio_float, start_time)

    def _process_chunk(self, audio_float, start_time):
        """Sends normalized float32 audio to model and logs results."""
        try:
            # Call Faster-Whisper with CPU Stability & Speed Optimizations
            # beam_size=1, best_of=1, temp=0.0 = Real-time speed
            # condition_on_previous_text=False = PREVENTS INFINITE LOOPS
            segments, info = self.model_loader.model.transcribe(
                audio_float,
                beam_size=1,
                best_of=1,
                temperature=0.0,
                condition_on_previous_text=False,
                compression_ratio_threshold=1.8,
                no_speech_threshold=0.6,  # Increased for better silence gating
                language=None,
                initial_prompt=self.initial_prompt,
                task="transcribe"
            )
            
            lang = info.language
            prob = info.language_probability
            
            # --- FALLBACK: If Hindi is detected, re-transcribe as Urdu ---
            if lang == 'hi':
                # Force Urdu to get Nastaliq script
                segments, info = self.model_loader.model.transcribe(
                    audio_float,
                    beam_size=1,
                    language='ur',
                    initial_prompt=self.initial_prompt,
                    task="transcribe"
                )
                lang = 'ur'
                # Use a slightly boosted probability for the forced match
                prob = max(prob, 0.5)

            # Combine all transcribed segments
            text = "".join([s.text for s in segments]).strip()
            
            # --- FILTERING: Hallucination & Silence ---
            # 1. Reject if empty
            # 2. Reject if exact prompt match
            # 3. Reject Norwegian (nn) halls if probability is low
            if lang == 'nn' and prob < 0.5:
                return
            
            if text and text != self.initial_prompt and prob >= 0.2:
                latency_ms = int((time.time() - start_time) * 1000)
                
                # --- CONDITIONALLY FIX DISPLAY ---
                if lang == 'ur':
                    display_text = fix_rtl_text(text)
                else:
                    display_text = text
                
                # --- LOW CONFIDENCE LABELING ---
                conf_label = f"[Low Conf: {int(prob*100)}%] " if prob < 0.5 else ""
                
                # Consolidate clean output
                output = f"[{lang}] {conf_label}{display_text}"
                print(output)
                
                # Log to session file
                if self.session_logger:
                    self.session_logger.add_result({
                        "language": lang,
                        "text": text,
                        "latency_ms": latency_ms,
                        "probability": float(prob)
                    })

        except Exception as e:
            logger.error(f"Transcription failure: {e}")

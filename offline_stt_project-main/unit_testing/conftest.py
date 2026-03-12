"""
conftest.py – Root pytest configuration.

Ensures that the project root is on sys.path so that all test files can
use ``from src.xxx import ...`` regardless of the working directory.
"""

import os
import sys

# Insert project root at the front of sys.path
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

# ── Mock heavy/hardware dependencies for testing ────────────────────────────
from unittest.mock import MagicMock

# Mock whisper
mock_whisper = MagicMock()
sys.modules["whisper"] = mock_whisper

# Mock torch (required by asr_service and whisper)
mock_torch = MagicMock()
mock_torch.cuda.is_available.return_value = False
sys.modules["torch"] = mock_torch

# Mock sounddevice (required by audio_capture)
mock_sd = MagicMock()
sys.modules["sounddevice"] = mock_sd

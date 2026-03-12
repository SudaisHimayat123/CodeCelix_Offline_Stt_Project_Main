"""
logging_module.py – Member 8: Session Persistence and Analytics.
Saves transcription results to local JSON files for offline history.
"""

import os
import json
import logging
from datetime import datetime

logger = logging.getLogger(__name__)

class SessionLogger:
    """
    Handles logging of STT results to JSON files.
    Each session creates a new file in the 'logs' directory.
    """

    def __init__(self, log_dir="logs"):
        self.log_dir = log_dir
        if not os.path.exists(self.log_dir):
            os.makedirs(self.log_dir)
        
        # Create a unique filename for this session
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.filename = os.path.join(self.log_dir, f"session_{timestamp}.json")
        
        # Initialize the session file with an empty list
        self._write_to_file([])
        logger.info(f"Session log initialized: {self.filename}")

    def _write_to_file(self, data):
        """Write current data list to JSON file."""
        try:
            with open(self.filename, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=4)
        except Exception as e:
            logger.error(f"Failed to write log: {e}")

    def add_result(self, result_dict):
        """
        Add a single transcription result to the session log.
        Expected fields: language, text, latency_ms (optional)
        """
        try:
            # Load existing data
            with open(self.filename, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            # Enrich with timestamp
            entry = {
                "timestamp": datetime.now().isoformat(),
                "language": result_dict.get("language", "unknown"),
                "text": result_dict.get("text", ""),
                "latency_ms": result_dict.get("latency_ms", 0)
            }
            
            data.append(entry)
            self._write_to_file(data)
            
        except Exception as e:
            logger.error(f"Failed to add result to log: {e}")

    def get_session_path(self):
        return self.filename

# Offline Real-Time Speech-to-Text (STT) System 🎙️

**Developed by:** Sudais Himayat (Team Lead 9.0 - CodeCelix)  
**Status:** Completed ✅

## 📌 Project Overview
This represents the final deliverable for the Offline STT Internship Project. It is a robust, privacy-first speech recognition system capable of handling continuous streams in real-time without internet access.

### 🌟 Key Features
- **100% Offline:** Runs locally using `faster-whisper` (No Cloud APIs).
- **Bilingual Support:** Seamlessly detects and transcribes **English** and **Urdu** (Nastaliq script).
- **Real-Time Streaming:** Low-latency processing (under 3 seconds) on CPU.
- **Mobile Integration:** Includes a Flask API server to accept audio from mobile apps.

---

## ⚙️ Installation

1. **Clone the Repository**
   ```bash
   git clone https://github.com/SudaisHimayat123/CodeCelix_Offline_Stt_Project_Main.git
   cd CodeCelix_Offline_Stt_Project_Main
Install Dependencies

Bash

pip install -r requirements.txt
Install RTL Support (For Urdu Display)

Bash

pip install arabic-reshaper python-bidi
🚀 How to Run
Mode 1: Microphone (Live Demo)
To start capturing from your default microphone:

Bash

python main.py --mode mic --device-index 1
Mode 2: Mobile API Server
To start the backend server for mobile integration:

Bash

python main.py --mode api
📊 Evaluation Criteria Met
Requirement	Status
Real-time Transcription	✅ Done
Offline Operation	✅ Done
Urdu Support	✅ Done
Mobile Compatibility	✅ Done
Logging Mechanism	✅ Done

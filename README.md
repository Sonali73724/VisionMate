# VisionMate – AI-Powered Smart Assistant for Visually Impaired People

> **"Technology should make independence accessible to everyone."**

VisionMate is a modular, mobile-compatible Python & KivyMD Android assistive companion designed for blind and visually impaired users. It integrates real-time YOLO object detection, smart obstacle warnings, OCR document reading, currency recognition, consent-based person awareness, voice-controlled commands, object search, supplementary navigation guidance, and explicitly authorized Emergency SOS.

---

## 1. System Architecture

VisionMate follows a clean **5-Layer Modular Architecture**:

1. **Presentation Layer (`visionmate/ui/`)**
   - KivyMD 2.0 high-contrast Material 3 screens (11 dedicated accessible screens)
   - Persistent bottom voice command bar, haptic button feedback, and auto-spoken screen introductions
   - Non-blocking texture rendering from OpenCV frames via `Clock.schedule_once`
2. **Orchestration Layer (`visionmate/services/assistant_coordinator.py`)**
   - Central `AssistantCoordinator` connecting camera frames, AI inference, voice intents, TTS speech queue, haptics, and UI routing
3. **AI Perception Layer (`visionmate/ai/`)**
   - `ObjectDetector`: Supports lightweight mobile ONNX via `cv2.dnn`, `onnxruntime`, and `ultralytics` YOLO
   - `ObstacleDetector`: Hazard prioritization + monocular distance estimation + OpenCV wall/step blockage heuristics
   - `OCREngine`: OpenCV CLAHE/bilateral/adaptive-threshold preprocessing + Tesseract / EasyOCR
   - `CurrencyRecognizer`: ORB template matching + OCR denomination extraction + HSV color profile verification with confidence gating
   - `FaceAwarenessEngine`: Person count + non-sensitive descriptions + explicit-consent-only contact matching
   - `ObjectSearchEngine`: Natural-language synonym resolution + directional voice guidance
4. **Voice & Audio Layer (`visionmate/voice/`)**
   - `TTSEngine`: Priority speech queue (`CRITICAL` interrupts normal speech) with sentence-chunk Pause, Resume, and Repeat
   - `SpeechRecognizerService`: Android `RecognizerIntent` (`pyjnius`) + desktop `SpeechRecognition` with offline Sphinx fallback
   - `IntentParser`: Natural-language command router
5. **Core Hardware & Persistence Layer (`visionmate/core/`, `visionmate/config/`, `visionmate/services/`)**
   - Threaded `CameraManager` (single-slot latest-frame buffer + FPS throttling + battery saver mode)
   - `HapticFeedback` (Android `Vibrator` waveforms & Plyer)
   - `AudioCuePlayer` (offline synthesized WAV chimes)
   - `SettingsManager`, `AuthService`, `EmergencyService` (explicit confirmation gate), `NavigationService`

---

## 2. Folder Structure & File Guide

- `main.py` — Application entry point launching `VisionMateApp`
- `buildozer.spec` — Android APK configuration, runtime permissions, and ABI targets
- `requirements.txt` / `requirements-android.txt` — Desktop & mobile dependencies
- `scripts/export_mobile_models.py` — Exports Ultralytics YOLO `.pt` checkpoints into lightweight `assets/models/yolov8n.onnx` (`imgsz=320`)
- `scripts/generate_audio_cues.py` — Generates offline WAV cues in `assets/sounds/`
- `visionmate/config/` — `constants.py` (COCO labels, hazard priors, object synonyms, safety disclaimer) & `settings_manager.py`
- `visionmate/core/` — `platform_utils.py`, `camera_manager.py`, `haptics.py`, `audio_cues.py`
- `visionmate/ai/` — `types.py`, `object_detector.py`, `obstacle_detector.py`, `ocr_engine.py`, `currency_recognizer.py`, `face_awareness.py`, `object_search.py`
- `visionmate/voice/` — `tts_engine.py`, `speech_recognizer.py`, `intent_parser.py`
- `visionmate/services/` — `auth_service.py`, `emergency_service.py`, `navigation_service.py`, `assistant_coordinator.py`
- `visionmate/ui/` — `theme.py`, `widgets.py`, `app.py`, and 11 screens inside `visionmate/ui/screens/`

---

## 3. Installation & Desktop Testing

```bash
pip install -r requirements.txt
python scripts/generate_audio_cues.py
# Optional: export mobile-ready YOLOv8n ONNX weights (requires ultralytics + yolov8n.pt)
python scripts/export_mobile_models.py --model yolov8n.pt --imgsz 320
```

Run the desktop mobile-preview app:
```bash
python main.py
```

Run the automated module & UI test suite:
```bash
pytest -v
```

---

## 4. Android Permissions & Building the APK

`buildozer.spec` declares:
`CAMERA`, `RECORD_AUDIO`, `VIBRATE`, `ACCESS_FINE_LOCATION`, `ACCESS_COARSE_LOCATION`, `SEND_SMS`, `INTERNET`, `WAKE_LOCK`.
Runtime permissions are requested automatically at launch via `visionmate.core.platform_utils.request_android_permissions()`.

### Build & Install APK (Linux / WSL2)

```bash
pip install buildozer cython
# Ensure Android SDK/NDK prerequisites (openjdk-17, unzip, zip, git, build-essential) are installed
buildozer android debug
adb install -r bin/visionmate-1.0.0-arm64-v8a_armeabi-v7a-debug.apk
```

---

## 5. Important Safety Notice

Camera-based obstacle detection and navigation guidance in VisionMate are **supplementary assistive tools** and **do not replace a white cane, guide dog, or certified orientation and mobility equipment**.

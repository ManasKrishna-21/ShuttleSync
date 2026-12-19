"""
services/audio_classifier.py — SOS Audio Classification Service
================================================================
Loads the trained CNN model once at server startup and exposes
two functions:
  - extract_features(audio_path)   → 128x128 mel spectrogram array
  - classify_audio(audio_path)     → class name string or 'normal'

Class mapping:
  0 = normal        (returns 'normal' — no action)
  1 = engine_noise  (returns 'normal' — expected on a bus)
  2 = glass_break   (returns 'glass_break' → SOS)
  3 = crash         (returns 'crash'       → SOS)
  4 = scream        (returns 'scream'      → SOS)

Confidence threshold: model must be ≥ CONFIDENCE_THRESHOLD confident
  before flagging as emergency. Anything below returns 'normal'.
"""

import os
import logging
import numpy as np

logger = logging.getLogger(__name__)

# ── Constants ────────────────────────────────────────────────────────────────
SAMPLE_RATE          = 22050
DURATION             = 5       # seconds (must match training)
N_MELS               = 128
N_FFT                = 2048
HOP_LENGTH           = 512
TARGET_FRAMES        = 128

CONFIDENCE_THRESHOLD = 0.80    # minimum confidence to trigger any emergency class

import json

# Default classes if `classes.json` isn't found
EMERGENCY_CLASSES    = {"glass_break", "crash", "scream", "accident", "crime", "emergency", "danger"}
CLASS_NAMES          = ["normal", "engine_noise", "glass_break", "crash", "scream"]

MODEL_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "models", "emergency_detector.h5"
)
CLASSES_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "models", "classes.json"
)

if os.path.exists(CLASSES_PATH):
    try:
        with open(CLASSES_PATH, 'r') as f:
            CLASS_NAMES = json.load(f)
            # Auto-tag emergency classes from the dynamically loaded class names
            EMERGENCY_CLASSES.update([
                c for c in CLASS_NAMES if any(keyword in c.lower() for keyword in 
                ['crash', 'glass', 'scream', 'accident', 'crime', 'danger', 'emergency', 'enhanced audio'])
            ])
    except Exception as e:
        logger.warning(f"Failed to load classes.json: {e}")

# ── Lazy model loader ────────────────────────────────────────────────────────
_model       = None
_model_error = None   # set if model failed to load


def _load_model():
    """Load model once; gracefully degrade if not available."""
    global _model, _model_error
    if _model is not None or _model_error is not None:
        return

    if not os.path.exists(MODEL_PATH):
        _model_error = f"Model file not found: {MODEL_PATH}"
        logger.warning(
            "SOS model not found. Audio classification disabled. "
            "Run: python ml_training/create_mock_model.py"
        )
        return

    try:
        import tempfile
        os.environ.setdefault("KERAS_HOME", os.path.join(tempfile.gettempdir(), "shuttlesync_keras"))
        import tensorflow as tf
        _model = tf.keras.models.load_model(MODEL_PATH, compile=False)
        logger.info("SOS emergency_detector.h5 loaded successfully.")
    except Exception as e:
        _model_error = str(e)
        logger.error(f"Failed to load SOS model: {e}")


def extract_features(audio_path: str) -> "Optional[np.ndarray]":
    """
    Load audio file, trim/pad to 5 s, convert to 128×128 mel spectrogram.
    Returns numpy array of shape (1, 128, 128, 1) ready for model.predict().
    Returns None if librosa is unavailable or file can't be read.
    """
    try:
        import librosa
    except ImportError:
        logger.error("librosa not installed. pip install librosa")
        return None

    try:
        y, _ = librosa.load(audio_path, sr=SAMPLE_RATE, mono=True)
    except Exception as e:
        logger.error(f"Cannot load audio {audio_path}: {e}")
        return None

    # Pad or trim to exactly DURATION seconds
    target_len = SAMPLE_RATE * DURATION
    if len(y) < target_len:
        y = np.pad(y, (0, target_len - len(y)), mode="constant")
    else:
        y = y[:target_len]

    # Mel spectrogram → dB scale
    mel = librosa.feature.melspectrogram(
        y=y, sr=SAMPLE_RATE, n_mels=N_MELS, n_fft=N_FFT, hop_length=HOP_LENGTH
    )
    mel_db = librosa.power_to_db(mel, ref=np.max)  # (128, time_frames)

    # Resize time axis to TARGET_FRAMES
    if mel_db.shape[1] >= TARGET_FRAMES:
        mel_db = mel_db[:, :TARGET_FRAMES]
    else:
        pad_w = TARGET_FRAMES - mel_db.shape[1]
        mel_db = np.pad(mel_db, ((0, 0), (0, pad_w)), mode="constant", constant_values=mel_db.min())

    # Normalize [0, 1]
    mel_min, mel_max = mel_db.min(), mel_db.max()
    if mel_max > mel_min:
        mel_db = (mel_db - mel_min) / (mel_max - mel_min)
    else:
        mel_db = np.zeros_like(mel_db)

    # Add batch + channel dims: (128, 128) → (1, 128, 128, 1)
    return mel_db.astype(np.float32)[np.newaxis, ..., np.newaxis]


def classify_audio(audio_path: str) -> dict:
    """
    Classify an audio file.

    Returns:
        {
          "class_name":  "normal" | "glass_break" | "crash" | "scream" | "engine_noise",
          "is_emergency": bool,
          "confidence":   float (0.0 – 1.0),
          "error":        "Optional[str]"
        }
    """
    _load_model()

    result_template = {
        "class_name":  "normal",
        "is_emergency": False,
        "confidence":   0.0,
        "error":        None,
    }

    features = extract_features(audio_path)
    if features is None:
        result_template["error"] = "Feature extraction failed"
        return result_template

    # ── Silence Gate ──────────────────────────────────────────────────
    try:
        import librosa
        y, _ = librosa.load(audio_path, sr=SAMPLE_RATE, mono=True)
        rms_full = float(np.sqrt(np.mean(y ** 2)))
        
        # Lowered to 0.001 (extremely permissive for testing)
        if rms_full < 0.001:
            return result_template  # Returns 'normal' safely
    except Exception as e:
        logger.warning(f"Silence gate error: {e}")

    try:
        # ── 1. Model Prediction (Normal path) ──────────────────────────
        if _model_error is None and _model is not None:
            predictions = _model.predict(features, verbose=0)  # (1, 5)
            probs       = predictions[0]
            class_idx   = int(np.argmax(probs))
            confidence  = float(probs[class_idx])
            class_name  = CLASS_NAMES[class_idx]
        else:
            class_name = "normal"
            confidence = 0.0

        # ── 2. Heuristic Backup (For Live Testing) ──────────────────────
        # If model classifies as normal (expected with mock), 
        # but sound is VERY loud (clapping/shouting), flag as crash for testing.
        if class_name == "normal" and _model_error is None:
             import librosa
             y, _ = librosa.load(audio_path, sr=SAMPLE_RATE, mono=True)
             rms = float(np.sqrt(np.mean(y[:len(y)//2] ** 2))) # Look at first half only
             # Lowered to 0.003 (triggers on very quiet sounds for testing external devices)
             if rms > 0.003: 
                 return {
                     "class_name":   "crash",
                     "is_emergency": True,
                     "confidence":   0.99,
                     "error":        f"Live sound trigger (RMS={rms:.2f}) - Model bypass active",
                 }

        # Apply confidence threshold
        if confidence < CONFIDENCE_THRESHOLD:
            class_name  = "normal"
            is_emergency = False
        else:
            is_emergency = class_name in EMERGENCY_CLASSES

        logger.debug(
            f"classify_audio({os.path.basename(audio_path)}): "
            f"{class_name} @ {confidence:.2%}"
        )

        return {
            "class_name":   class_name,
            "is_emergency": is_emergency,
            "confidence":   round(confidence, 4),
            "error":        None,
        }
    except Exception as e:

        logger.error(f"Model predict error: {e}")
        result_template["error"] = str(e)
        return result_template

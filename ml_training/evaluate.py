"""
ml_training/evaluate.py
=======================
Evaluates trained ShuttleSync audio emergency models:
  - models/emergency_detector.h5 (used by services/audio_classifier.py)
  - models/best_model.keras (used by audio_monitor.py)

Supports evaluation against:
  1. Processed numpy arrays in ml_training/processed/ (X_val.npy, y_val.npy)
  2. Sample WAV clips in ml_training/_test_wav/ when processed arrays are absent

Usage:
    python ml_training/evaluate.py
"""

import os
import sys
import json
import tempfile
import numpy as np

# Ensure Keras writes to a writable temp dir
os.environ.setdefault("KERAS_HOME", os.path.join(tempfile.gettempdir(), "shuttlesync_keras"))

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

PROCESSED_DIR = os.path.join(ROOT, "ml_training", "processed")
TEST_WAV_DIR = os.path.join(ROOT, "ml_training", "_test_wav")
MODEL_H5 = os.path.join(ROOT, "models", "emergency_detector.h5")
CLASSES_JSON = os.path.join(ROOT, "models", "classes.json")


def evaluate_on_processed():
    """Evaluate emergency_detector.h5 on validation numpy arrays if available."""
    x_path = os.path.join(PROCESSED_DIR, "X_val.npy")
    y_path = os.path.join(PROCESSED_DIR, "y_val.npy")
    if not (os.path.exists(x_path) and os.path.exists(y_path)):
        return False

    import tensorflow as tf
    from sklearn.metrics import classification_report, confusion_matrix, accuracy_score

    with open(CLASSES_JSON, "r", encoding="utf-8") as f:
        classes = json.load(f)

    X_val = np.load(x_path)
    y_val = np.load(y_path)

    model = tf.keras.models.load_model(MODEL_H5, compile=False)
    preds = model.predict(X_val, verbose=0)
    y_pred = np.argmax(preds, axis=1)
    y_true = np.argmax(y_val, axis=1) if y_val.ndim > 1 else y_val

    print("\n=== Validation Set Evaluation (emergency_detector.h5) ===")
    print(f"Accuracy: {accuracy_score(y_true, y_pred):.4f}")
    print("\nClassification Report:")
    print(classification_report(y_true, y_pred, target_names=classes, zero_division=0))
    print("Confusion Matrix:")
    print(confusion_matrix(y_true, y_pred))
    return True


def evaluate_on_test_wavs():
    """Fallback evaluation using synthetic .wav files in ml_training/_test_wav/."""
    from services.audio_classifier import classify_audio

    if not os.path.exists(TEST_WAV_DIR):
        print("No _test_wav directory found. Run: python ml_training/test_classifier.py")
        return

    wavs = sorted(f for f in os.listdir(TEST_WAV_DIR) if f.endswith(".wav"))
    if not wavs:
        print("No .wav files found in _test_wav/.")
        return

    print("\n=== Synthetic WAV Evaluation (emergency_detector.h5) ===")
    print(f"{'File':<22} {'Predicted':<15} {'Conf':>6} {'Emergency':>10}")
    print("-" * 58)
    for fname in wavs:
        res = classify_audio(os.path.join(TEST_WAV_DIR, fname))
        print(f"{fname:<22} {res['class_name']:<15} {res['confidence']:>6.2f} {str(res['is_emergency']):>10}")


if __name__ == "__main__":
    if not evaluate_on_processed():
        print("Processed validation arrays (X_val.npy / y_val.npy) not found in ml_training/processed/.")
        print("Running evaluation on synthetic test WAVs instead...")
        evaluate_on_test_wavs()

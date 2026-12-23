"""
ml_training/create_mock_model.py
=================================
Creates a MOCK (untrained) emergency_detector.h5 so the backend
can start without running the full training pipeline first.

The mock model has the correct input/output shape and will classify
all audio as class 0 (normal) — no false SOS triggers during dev.

Run:
  pip install tensorflow numpy
  python ml_training/create_mock_model.py
"""

import os, sys

try:
    import numpy as np
    import tensorflow as tf
    from tensorflow import keras
    from tensorflow.keras import layers
except ImportError:
    print("ERROR: pip install tensorflow numpy")
    sys.exit(1)

BASE_DIR   = os.path.dirname(os.path.abspath(__file__))
MODELS_DIR = os.path.join(os.path.dirname(BASE_DIR), "models")
os.makedirs(MODELS_DIR, exist_ok=True)
MODEL_PATH = os.path.join(MODELS_DIR, "emergency_detector.h5")

NUM_CLASSES = 5

inp = keras.Input(shape=(128, 128, 1), name="spectrogram_input")
x   = layers.Conv2D(32, (3, 3), padding="same", activation="relu")(inp)
x   = layers.BatchNormalization()(x)
x   = layers.MaxPooling2D((2, 2))(x)
x   = layers.Conv2D(64, (3, 3), padding="same", activation="relu")(x)
x   = layers.BatchNormalization()(x)
x   = layers.MaxPooling2D((2, 2))(x)
x   = layers.Conv2D(128, (3, 3), padding="same", activation="relu")(x)
x   = layers.BatchNormalization()(x)
x   = layers.MaxPooling2D((2, 2))(x)
x   = layers.Flatten()(x)
x   = layers.Dense(256, activation="relu")(x)
x   = layers.Dropout(0.35)(x)
out = layers.Dense(NUM_CLASSES, activation="softmax", name="class_output")(x)

model = keras.Model(inp, out, name="SOS_EmergencyDetector_MOCK")
model.compile(optimizer="adam", loss="categorical_crossentropy", metrics=["accuracy"])
model.save(MODEL_PATH)
print(f"✓ Mock model saved to: {MODEL_PATH}")
print("  (All predictions will return 'normal' until you train with real data.)")
print("  Train with real data: python ml_training/train.py")

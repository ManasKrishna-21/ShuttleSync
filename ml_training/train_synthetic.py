"""
ml_training/train_synthetic.py
================================
Generates synthetic audio samples for each class, extracts mel-spectrogram
features, and trains a CNN emergency detector — no external datasets required.

Classes trained:
  0  normal         (engine hum + road noise)
  1  engine_noise   (varying RPM)
  2  glass_break    (high-freq burst + decay)
  3  crash          (broad-band impact)
  4  scream         (formant-like sinusoids with vibrato)

Usage:
  python ml_training/train_synthetic.py

The trained model is saved to:
  models/emergency_detector.h5

Runtime: ~3-5 minutes on CPU.
"""

import os
import sys
import logging
import numpy as np

logging.basicConfig(level=logging.INFO, format="%(levelname)s  %(message)s")
log = logging.getLogger(__name__)

# ── Paths ────────────────────────────────────────────────────────────────────
BASE_DIR   = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR   = os.path.dirname(BASE_DIR)
MODEL_DIR  = os.path.join(ROOT_DIR, "models")
os.makedirs(MODEL_DIR, exist_ok=True)
MODEL_PATH = os.path.join(MODEL_DIR, "emergency_detector.h5")

# ── Audio constants (must match audio_classifier.py) ─────────────────────────
SR           = 22050
DURATION     = 5
N_MELS       = 128
N_FFT        = 2048
HOP_LENGTH   = 512
TARGET_FRAMES= 128
NUM_CLASSES  = 5

# ── Training hyper-parameters ─────────────────────────────────────────────────
SAMPLES_PER_CLASS = 300   # increase for better accuracy (takes longer)
EPOCHS            = 35
BATCH_SIZE        = 32
VALIDATION_SPLIT  = 0.2

rng = np.random.default_rng(42)

# ─────────────────────────────────────────────────────────────────────────────
# SYNTHETIC AUDIO GENERATORS
# Each returns a float32 array of length SR*DURATION
# ─────────────────────────────────────────────────────────────────────────────

def _t(duration=DURATION, sr=SR):
    return np.linspace(0, duration, sr * duration, endpoint=False, dtype=np.float32)


def gen_normal(_):
    """Engine hum (80-120 Hz) + pink noise floor."""
    t    = _t()
    f0   = rng.uniform(80, 120)
    hum  = 0.08 * np.sin(2 * np.pi * f0 * t)
    hum += 0.03 * np.sin(2 * np.pi * f0 * 2 * t)  # 2nd harmonic
    noise = rng.standard_normal(len(t)).astype(np.float32) * 0.005
    # Add pink-noise approximation (lowpass random noise)
    noise = np.convolve(noise, np.ones(50) / 50, mode="same")
    sig   = hum + noise
    # Amplitude variation (bumpy road)
    sig  *= 1.0 + 0.05 * np.sin(2 * np.pi * 0.5 * t)
    return sig.astype(np.float32)


def gen_engine(_):
    """Varying RPM engine + road vibration."""
    t   = _t()
    f0  = rng.uniform(60, 200)
    sig = sum(
        rng.uniform(0.04, 0.12) * np.sin(2 * np.pi * f0 * k * t + rng.uniform(0, np.pi))
        for k in range(1, 6)
    )
    sig += rng.standard_normal(len(t)).astype(np.float32) * 0.008
    sig  = sig.astype(np.float32)
    # Random slow vibrato
    vib  = 1.0 + 0.1 * np.sin(2 * np.pi * rng.uniform(1, 4) * t)
    return (sig * vib).astype(np.float32)


def gen_glass_break(_):
    """High-frequency burst (3-8 kHz) with exponential decay + ring."""
    t = _t()
    # Sharp onset burst
    burst_len = int(0.05 * SR)
    burst = rng.standard_normal(burst_len).astype(np.float32)
    # Filter to high frequencies: difference filter (simulates highpass)
    burst = np.diff(burst, prepend=burst[:1])
    # Envelope: sharp attack, fast decay
    env = np.zeros(len(t), dtype=np.float32)
    onset = rng.integers(0, int(0.1 * SR))
    end   = min(onset + burst_len, len(t))
    env[onset:end] = burst[:end - onset]

    # Add ringing (high-freq sinusoids)
    ring = sum(
        rng.uniform(0.04, 0.10) * np.exp(-rng.uniform(5, 20) * np.clip(t - t[onset], 0, None))
        * np.sin(2 * np.pi * rng.uniform(3000, 8000) * t)
        for _ in range(4)
    )
    sig = env * 0.5 + ring.astype(np.float32)
    sig += rng.standard_normal(len(t)).astype(np.float32) * 0.003
    return sig.astype(np.float32)


def gen_crash(_):
    """Broad-band impact: white-noise burst with lowpass decay."""
    t     = _t()
    onset = int(rng.uniform(0.0, 0.3) * SR)
    # Main impact
    dur_samples = int(rng.uniform(0.3, 1.2) * SR)
    envelope = np.zeros(len(t), dtype=np.float32)
    end      = min(onset + dur_samples, len(t))
    impact_env = np.exp(-np.linspace(0, rng.uniform(4, 10), end - onset))
    envelope[onset:end] = impact_env.astype(np.float32)

    noise = rng.standard_normal(len(t)).astype(np.float32)
    # Lowpass via cumsum approximation
    noise = np.cumsum(noise) * 0.005
    noise = noise.astype(np.float32)

    # High bump at onset
    bump = rng.standard_normal(len(t)).astype(np.float32) * 0.15 * envelope
    sig  = noise * envelope * 0.3 + bump
    sig += rng.standard_normal(len(t)).astype(np.float32) * 0.004
    return sig.astype(np.float32)


def gen_scream(_):
    """Human scream: formant-based synthesis with vibrato."""
    t  = _t()
    f0 = rng.uniform(200, 600)   # fundamental pitch
    vibrato_rate = rng.uniform(4, 8)
    vibrato_depth = rng.uniform(0.01, 0.03)
    f0_mod = f0 * (1 + vibrato_depth * np.sin(2 * np.pi * vibrato_rate * t))

    sig = np.zeros(len(t), dtype=np.float32)
    # Base harmonics
    for k in range(1, 12):
        amp = (1.0 / k) * rng.uniform(0.5, 1.0)
        phase = np.cumsum(2 * np.pi * f0_mod / SR)
        phase_k = (phase * k).astype(np.float32)
        sig += amp * np.sin(phase_k)

    # Amplitude envelope: slow fade-in and sustain
    onset = int(rng.uniform(0.0, 0.5) * SR)
    attack = int(rng.uniform(0.05, 0.2) * SR)
    env = np.zeros(len(t), dtype=np.float32)
    ramp = np.clip(np.linspace(0, 1, attack), 0, 1).astype(np.float32)
    sustain_len = len(t) - onset - attack
    env[onset: onset + attack] = ramp
    if sustain_len > 0:
        env[onset + attack:] = rng.uniform(0.7, 1.0)

    sig = sig * env * 0.25
    sig += rng.standard_normal(len(t)).astype(np.float32) * 0.003
    return sig.astype(np.float32)


GENERATORS = [gen_normal, gen_engine, gen_glass_break, gen_crash, gen_scream]
CLASS_LABELS = ["normal", "engine_noise", "glass_break", "crash", "scream"]


# ─────────────────────────────────────────────────────────────────────────────
# FEATURE EXTRACTION
# ─────────────────────────────────────────────────────────────────────────────

def extract_spectrogram(y: np.ndarray) -> np.ndarray:
    """Convert a raw waveform to a normalized (N_MELS, TARGET_FRAMES) array."""
    import librosa
    # Pad / trim
    target_len = SR * DURATION
    if len(y) < target_len:
        y = np.pad(y, (0, target_len - len(y)))
    else:
        y = y[:target_len]

    mel    = librosa.feature.melspectrogram(
        y=y.astype(np.float32), sr=SR, n_mels=N_MELS, n_fft=N_FFT, hop_length=HOP_LENGTH
    )
    mel_db = librosa.power_to_db(mel, ref=np.max)

    # Resize time axis
    if mel_db.shape[1] >= TARGET_FRAMES:
        mel_db = mel_db[:, :TARGET_FRAMES]
    else:
        mel_db = np.pad(mel_db, ((0, 0), (0, TARGET_FRAMES - mel_db.shape[1])),
                        constant_values=mel_db.min())

    # Normalize [0, 1]
    lo, hi = mel_db.min(), mel_db.max()
    if hi > lo:
        mel_db = (mel_db - lo) / (hi - lo)
    else:
        mel_db = np.zeros_like(mel_db)

    return mel_db.astype(np.float32)


# ─────────────────────────────────────────────────────────────────────────────
# DATASET BUILDER
# ─────────────────────────────────────────────────────────────────────────────

def build_dataset():
    log.info("Generating %d synthetic samples per class (%d total)...",
             SAMPLES_PER_CLASS, SAMPLES_PER_CLASS * NUM_CLASSES)

    try:
        import librosa
    except ImportError:
        log.error("librosa required: pip install librosa")
        sys.exit(1)

    X, y_labels = [], []
    for class_idx, (gen_fn, name) in enumerate(zip(GENERATORS, CLASS_LABELS)):
        log.info("  Generating class %d (%s)...", class_idx, name)
        for i in range(SAMPLES_PER_CLASS):
            try:
                wav  = gen_fn(i)
                spec = extract_spectrogram(wav)
                X.append(spec)
                y_labels.append(class_idx)
            except Exception as e:
                log.warning("    Sample %d failed: %s", i, e)

    X = np.array(X)[..., np.newaxis]   # (N, 128, 128, 1)
    y = np.array(y_labels)
    log.info("Dataset shape: X=%s  y=%s", X.shape, y.shape)
    return X, y


# ─────────────────────────────────────────────────────────────────────────────
# MODEL ARCHITECTURE
# ─────────────────────────────────────────────────────────────────────────────

def build_model():
    try:
        import tensorflow as tf
        from tensorflow import keras
        from tensorflow.keras import layers
    except ImportError:
        log.error("tensorflow required: pip install tensorflow")
        sys.exit(1)

    inp = keras.Input(shape=(N_MELS, TARGET_FRAMES, 1), name="spectrogram")

    # Block 1
    x = layers.Conv2D(32, (3, 3), padding="same", activation="relu")(inp)
    x = layers.BatchNormalization()(x)
    x = layers.Conv2D(32, (3, 3), padding="same", activation="relu")(x)
    x = layers.BatchNormalization()(x)
    x = layers.MaxPooling2D((2, 2))(x)
    x = layers.Dropout(0.2)(x)

    # Block 2
    x = layers.Conv2D(64, (3, 3), padding="same", activation="relu")(x)
    x = layers.BatchNormalization()(x)
    x = layers.Conv2D(64, (3, 3), padding="same", activation="relu")(x)
    x = layers.BatchNormalization()(x)
    x = layers.MaxPooling2D((2, 2))(x)
    x = layers.Dropout(0.25)(x)

    # Block 3
    x = layers.Conv2D(128, (3, 3), padding="same", activation="relu")(x)
    x = layers.BatchNormalization()(x)
    x = layers.Conv2D(128, (3, 3), padding="same", activation="relu")(x)
    x = layers.BatchNormalization()(x)
    x = layers.GlobalAveragePooling2D()(x)
    x = layers.Dropout(0.3)(x)

    # Classifier head
    x   = layers.Dense(256, activation="relu")(x)
    x   = layers.Dropout(0.35)(x)
    out = layers.Dense(NUM_CLASSES, activation="softmax", name="class_output")(x)

    model = keras.Model(inp, out, name="SOS_EmergencyDetector_v2")
    model.compile(
        optimizer=keras.optimizers.Adam(learning_rate=1e-3),
        loss="sparse_categorical_crossentropy",
        metrics=["accuracy"],
    )
    return model


# ─────────────────────────────────────────────────────────────────────────────
# TRAIN
# ─────────────────────────────────────────────────────────────────────────────

def train():
    log.info("=" * 60)
    log.info(" ShuttleSync SOS Emergency Detector — Synthetic Training")
    log.info("=" * 60)

    X, y = build_dataset()

    # Shuffle
    idx = rng.permutation(len(X))
    X, y = X[idx], y[idx]

    model = build_model()
    model.summary()

    try:
        import tensorflow as tf
        from tensorflow.keras import callbacks
    except ImportError:
        sys.exit(1)

    cbs = [
        callbacks.EarlyStopping(monitor="val_accuracy", patience=6,
                                restore_best_weights=True, verbose=1),
        callbacks.ReduceLROnPlateau(monitor="val_loss", factor=0.5,
                                    patience=3, verbose=1),
    ]

    log.info("Training for up to %d epochs...", EPOCHS)
    history = model.fit(
        X, y,
        epochs           = EPOCHS,
        batch_size       = BATCH_SIZE,
        validation_split = VALIDATION_SPLIT,
        callbacks        = cbs,
        verbose          = 1,
    )

    val_acc = max(history.history.get("val_accuracy", [0]))
    log.info("Best val accuracy: %.1f%%", val_acc * 100)

    model.save(MODEL_PATH)
    log.info("✓ Model saved → %s", MODEL_PATH)
    log.info("  Restart the Flask server to load the new model.")

    # Quick sanity test
    test_input = np.zeros((1, N_MELS, TARGET_FRAMES, 1), dtype=np.float32)
    pred = model.predict(test_input, verbose=0)[0]
    log.info("  Sanity (silence): %s → %s",
             [f"{p:.2f}" for p in pred],
             ["normal", "engine", "glass", "crash", "scream"][int(np.argmax(pred))])

    return val_acc


if __name__ == "__main__":
    acc = train()
    if acc < 0.70:
        log.warning("Val accuracy %.0f%% is low. Consider increasing SAMPLES_PER_CLASS.", acc * 100)
        log.warning("Try: SAMPLES_PER_CLASS = 600 and re-run.")
    sys.exit(0)

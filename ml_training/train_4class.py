"""
ml_training/train_4class.py  (v2 — retrain-ready)
====================================================
Trains the 4-class emergency detection CNN:
  0 = crash
  1 = glass_breaking
  2 = scream
  3 = silence

Key improvements over v1:
  - More diverse synthetic generators for crash/glass/scream at realistic RMS levels
  - Silence generator explicitly kept <0.001 RMS (silence gate)
  - Lighter architecture to avoid under-fitting on purely synthetic data
  - More samples (800/class) + aggressive augmentation
  - Forced silence gate: silence samples kept near-zero, emergency samples all > HEURISTIC_TRIGGER_RMS

Run from the project root:
  python ml_training/train_4class.py [--retrain]

Pass --retrain to rebuild dataset even if cached arrays exist.
"""

import os
import sys
import json
import logging
import numpy as np

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s  %(levelname)s  %(message)s",
                    datefmt="%H:%M:%S")
log = logging.getLogger(__name__)

# ── Paths ─────────────────────────────────────────────────────────────────────
BASE_DIR  = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR  = os.path.dirname(BASE_DIR)
MODEL_DIR = os.path.join(ROOT_DIR, "models")
DATA_DIR  = os.path.join(BASE_DIR, "processed")
os.makedirs(MODEL_DIR, exist_ok=True)
os.makedirs(DATA_DIR,  exist_ok=True)

sys.path.insert(0, ROOT_DIR)

# ── Global threshold constants ────────────────────────────────────────────────
SILENCE_GATE_RMS        = 0.001
HEURISTIC_TRIGGER_RMS   = 0.003
POST_IMPACT_SILENCE_RMS = 0.005
SOS_COOLDOWN_SECONDS    = 30
AUDIO_WINDOW_SECONDS    = 5
ML_CONFIDENCE_THRESHOLD = 0.75
SAMPLE_RATE             = 22050
N_MFCC                  = 40
N_MELS                  = 128
HOP_LENGTH              = 512

# ── Training params ───────────────────────────────────────────────────────────
BASE_SAMPLES  = 800    # base samples before augmentation
EPOCHS        = 100
BATCH_SIZE    = 32
NUM_CLASSES   = 4

LABEL_MAP   = {"0": "crash", "1": "glass_breaking", "2": "scream", "3": "silence"}
CLASS_NAMES = ["crash", "glass_breaking", "scream", "silence"]

SR = SAMPLE_RATE
DUR = AUDIO_WINDOW_SECONDS
rng = np.random.default_rng(42)


# ─────────────────────────────────────────────────────────────────────────────
# SYNTHETIC AUDIO GENERATORS
# ─────────────────────────────────────────────────────────────────────────────

def _t():
    return np.linspace(0, DUR, SR * DUR, endpoint=False, dtype=np.float32)


def _normalize_to_rms(sig: np.ndarray, target_rms: float) -> np.ndarray:
    """Scale signal to have exactly target_rms energy."""
    current = float(np.sqrt(np.mean(sig ** 2))) + 1e-12
    return (sig * (target_rms / current)).astype(np.float32)


def gen_crash(_):
    """Broad-band metallic impact + thud + post-impact decay. RMS > 0.03."""
    t = _t()
    onset = int(rng.uniform(0.0, 0.5) * SR)
    dur   = int(rng.uniform(0.3, 1.5) * SR)
    end   = min(onset + dur, len(t))

    # Shockwave
    env = np.zeros(len(t), dtype=np.float32)
    env[onset:end] = np.exp(-np.linspace(0, rng.uniform(4, 12), end - onset))

    noise  = rng.standard_normal(len(t)).astype(np.float32)
    lp     = np.convolve(noise, np.ones(64)/64, mode='same').astype(np.float32)
    bump   = rng.standard_normal(len(t)).astype(np.float32) * 0.35 * env
    sig    = lp * env * 0.5 + bump

    # Metallic ring (200–2500 Hz)
    for _ in range(3):
        f   = rng.uniform(200, 2500)
        amp = rng.uniform(0.04, 0.15)
        dec = rng.uniform(3, 15)
        sig += (amp * np.exp(-dec * np.clip(t - t[onset], 0, None)) * np.sin(2*np.pi*f*t)).astype(np.float32)

    # Low thud (30–100 Hz)
    f_thud = rng.uniform(30, 100)
    sig   += (0.2 * np.exp(-8 * np.clip(t - t[onset], 0, None)) * np.sin(2*np.pi*f_thud*t)).astype(np.float32)

    # Background noise
    sig += rng.standard_normal(len(t)).astype(np.float32) * 0.005

    # Ensure realistically loud
    target = rng.uniform(0.05, 0.25)
    sig = _normalize_to_rms(sig, target)
    return np.clip(sig, -1.0, 1.0).astype(np.float32)


def gen_glass_breaking(_):
    """Sharp high-freq transient + multi-frequency ring. RMS > 0.03."""
    t = _t()
    onset     = int(rng.uniform(0.0, 0.3) * SR)
    burst_len = int(rng.uniform(0.03, 0.10) * SR)
    end       = min(onset + burst_len, len(t))

    # Transient burst (highpass noise)
    burst = rng.standard_normal(burst_len).astype(np.float32)
    burst = np.diff(burst, prepend=burst[:1])   # approx highpass
    sig   = np.zeros(len(t), dtype=np.float32)
    sig[onset:end] = burst[:end - onset] * 0.5

    # Ringing partials (3–10 kHz)
    for _ in range(6):
        f   = rng.uniform(3000, 10000)
        amp = rng.uniform(0.05, 0.18)
        dec = rng.uniform(6, 30)
        sig += (amp * np.exp(-dec * np.clip(t - t[onset], 0, None)) * np.sin(2*np.pi*f*t)).astype(np.float32)

    # Secondary shard events
    for _ in range(4):
        s2 = onset + int(rng.uniform(0.04, 0.6) * SR)
        if s2 < len(t):
            f2 = rng.uniform(2000, 8000)
            sig += (rng.uniform(0.02, 0.10) * np.exp(-rng.uniform(8, 25) * np.clip(t - t[s2], 0, None)) * np.sin(2*np.pi*f2*t)).astype(np.float32)

    sig += rng.standard_normal(len(t)).astype(np.float32) * 0.004

    target = rng.uniform(0.04, 0.20)
    sig = _normalize_to_rms(sig, target)
    return np.clip(sig, -1.0, 1.0).astype(np.float32)


def gen_scream(_):
    """Pitched harmonic voice signal (200–800 Hz) with vibrato + loud sustain. RMS > 0.04."""
    t = _t()
    f0           = rng.uniform(150, 800)
    vibrato_rate = rng.uniform(3, 10)
    vibrato_d    = rng.uniform(0.005, 0.05)
    f0_mod       = f0 * (1 + vibrato_d * np.sin(2*np.pi*vibrato_rate*t))

    sig       = np.zeros(len(t), dtype=np.float32)
    phase_acc = np.cumsum(2*np.pi*f0_mod / SR).astype(np.float32)
    for k in range(1, 16):
        amp = (1.0 / k) * rng.uniform(0.3, 1.0)
        sig += (amp * np.sin(phase_acc * k)).astype(np.float32)

    # Long sustain envelope
    onset  = int(rng.uniform(0.0, 0.4) * SR)
    attack = int(rng.uniform(0.02, 0.12) * SR)
    env    = np.zeros(len(t), dtype=np.float32)
    env[onset: onset + attack] = np.linspace(0, 1, attack, dtype=np.float32)
    sustain_end = len(t) - int(0.05 * SR)
    if onset + attack < sustain_end:
        env[onset + attack: sustain_end] = rng.uniform(0.8, 1.0)

    sig  = sig * env
    sig += rng.standard_normal(len(t)).astype(np.float32) * 0.003

    target = rng.uniform(0.05, 0.22)
    sig = _normalize_to_rms(sig, target)
    return np.clip(sig, -1.0, 1.0).astype(np.float32)


def gen_silence(_):
    """Extremely quiet — RMS must stay < SILENCE_GATE_RMS (0.001)."""
    t   = _t()
    # Random scale 0.00005 – 0.00045 (well below gate of 0.001)
    scale = rng.uniform(0.00005, 0.00045)
    sig   = rng.standard_normal(len(t)).astype(np.float32) * scale
    # Soft inaudible hum
    sig  += float(scale * 0.5) * np.sin(2*np.pi*rng.uniform(50, 150)*t)
    return sig.astype(np.float32)


GENERATORS = [gen_crash, gen_glass_breaking, gen_scream, gen_silence]


# ─────────────────────────────────────────────────────────────────────────────
# AUGMENTATION
# ─────────────────────────────────────────────────────────────────────────────

def _pad_trim(y: np.ndarray) -> np.ndarray:
    target = SR * DUR
    if len(y) < target:
        y = np.pad(y, (0, target - len(y)), mode="constant")
    else:
        y = y[:target]
    return y.astype(np.float32)


def augment(y: np.ndarray, class_idx: int) -> list:
    """Return augmented variants. Silence gets only tiny scale jitter."""
    import librosa

    if class_idx == 3:  # silence — only scale jitter to keep RMS <0.001
        jitter = rng.uniform(0.5, 1.4)
        aug = y * float(jitter)
        rms_aug = float(np.sqrt(np.mean(aug**2)))
        if rms_aug >= SILENCE_GATE_RMS:
            aug = y * float(SILENCE_GATE_RMS * 0.5 / (rms_aug + 1e-12))
        return [aug.astype(np.float32)]

    results = []
    rates = [0.85, 0.92, 1.08, 1.15]
    for rate in rates:
        try:
            aug = librosa.effects.time_stretch(_pad_trim(y), rate=rate)
            results.append(_pad_trim(aug))
        except Exception:
            pass

    for steps in [-3, -2, -1, 1, 2, 3]:
        try:
            aug = librosa.effects.pitch_shift(y, sr=SR, n_steps=steps)
            results.append(_pad_trim(aug))
        except Exception:
            pass

    # Gaussian noise
    for sigma in [0.003, 0.008, 0.015]:
        noisy = y + rng.standard_normal(len(y)).astype(np.float32) * sigma
        results.append(np.clip(_pad_trim(noisy), -1.0, 1.0))

    # Time shift
    for shift_frac in [0.25, 0.5, 0.75]:
        shifted = np.roll(y, int(SR * shift_frac))
        results.append(shifted.astype(np.float32))

    # Amplitude scale
    for scale in [0.6, 0.75, 1.25, 1.5]:
        results.append(np.clip((y * scale), -1.0, 1.0).astype(np.float32))

    return results


def compute_rms(y: np.ndarray) -> float:
    return float(np.sqrt(np.mean(np.asarray(y, dtype=np.float32) ** 2)))


# ─────────────────────────────────────────────────────────────────────────────
# DATASET BUILDER
# ─────────────────────────────────────────────────────────────────────────────

def build_dataset(min_per_class: int = 1000):
    try:
        import librosa
        from feature_extractor import extract_features
    except ImportError as e:
        log.error("Missing dependency: %s", e)
        sys.exit(1)

    log.info("=" * 60)
    log.info(" Building 4-class synthetic dataset (min %d/class)", min_per_class)
    log.info("=" * 60)

    X_feat, y_labels = [], []

    for class_idx, (gen_fn, name) in enumerate(zip(GENERATORS, CLASS_NAMES)):
        log.info("Generating class %d (%s)...", class_idx, name)
        base_wavs = []

        for i in range(BASE_SAMPLES):
            try:
                wav = gen_fn(i)
                rms = compute_rms(wav)
                # Validate: silence must be below gate, others must be above heuristic
                if name == "silence":
                    if rms >= SILENCE_GATE_RMS:
                        log.warning("  Silence sample %d RMS=%.5f >= gate — skipping", i, rms)
                        continue
                else:
                    if rms < SILENCE_GATE_RMS:
                        log.warning("  %s sample %d RMS=%.6f < gate — skipping", name, i, rms)
                        continue
                base_wavs.append(wav)
            except Exception as e:
                log.warning("  gen %d failed: %s", i, e)

        log.info("  %d base wavs for %s", len(base_wavs), name)

        # Augment until min_per_class reached
        all_wavs = list(base_wavs)
        if len(all_wavs) < min_per_class:
            for wav in base_wavs * ((min_per_class // max(len(base_wavs), 1)) + 1):
                for aug_wav in augment(wav, class_idx):
                    all_wavs.append(aug_wav)
                    if len(all_wavs) >= min_per_class:
                        break
                if len(all_wavs) >= min_per_class:
                    break

        all_wavs = all_wavs[:min_per_class]
        log.info("  Total wavs for %s: %d", name, len(all_wavs))

        # Feature extraction
        for i, wav in enumerate(all_wavs):
            try:
                feat = extract_features(wav, SR)
                X_feat.append(feat)
                y_labels.append(class_idx)
            except Exception as e:
                log.warning("  feat extraction %d failed: %s", i, e)
            if (i + 1) % 200 == 0:
                log.info("  Extracted features: %d / %d for %s", i+1, len(all_wavs), name)

    X_feat   = np.array(X_feat,   dtype=np.float32)
    y_labels = np.array(y_labels, dtype=np.int32)
    log.info("Full dataset: X=%s  y=%s", X_feat.shape, y_labels.shape)

    # Stratified 70/15/15 split
    from sklearn.model_selection import train_test_split
    X_tr, X_tmp, y_tr, y_tmp = train_test_split(
        X_feat, y_labels, test_size=0.30, stratify=y_labels, random_state=42
    )
    X_val, X_test, y_val, y_test = train_test_split(
        X_tmp, y_tmp, test_size=0.50, stratify=y_tmp, random_state=42
    )
    log.info("Split → train=%d  val=%d  test=%d", len(X_tr), len(X_val), len(X_test))

    os.makedirs(DATA_DIR, exist_ok=True)
    for arr, name in [
        (X_tr,    "X_train_feat.npy"),
        (X_val,   "X_val_feat.npy"),
        (X_test,  "X_test_feat.npy"),
        (y_tr,    "y_train.npy"),
        (y_val,   "y_val.npy"),
        (y_test,  "y_test.npy"),
    ]:
        np.save(os.path.join(DATA_DIR, name), arr)
    log.info("Saved processed arrays → %s", DATA_DIR)

    return X_tr, X_val, X_test, y_tr, y_val, y_test


# ─────────────────────────────────────────────────────────────────────────────
# MODEL (lighter architecture for synthetic data)
# ─────────────────────────────────────────────────────────────────────────────

def build_model(input_shape=(128, 216, 3), num_classes=4):
    import tensorflow as tf
    from tensorflow.keras import layers, models, regularizers

    inputs = tf.keras.Input(shape=input_shape)

    # Block 1  — 32 filters
    x = layers.Conv2D(32, (3,3), padding='same', activation='relu',
                      kernel_regularizer=regularizers.l2(1e-5))(inputs)
    x = layers.BatchNormalization()(x)
    x = layers.MaxPooling2D((2,2))(x)
    x = layers.Dropout(0.15)(x)

    # Block 2  — 64 filters
    x = layers.Conv2D(64, (3,3), padding='same', activation='relu',
                      kernel_regularizer=regularizers.l2(1e-5))(x)
    x = layers.BatchNormalization()(x)
    x = layers.MaxPooling2D((2,2))(x)
    x = layers.Dropout(0.20)(x)

    # Block 3  — 128 filters
    x = layers.Conv2D(128, (3,3), padding='same', activation='relu',
                      kernel_regularizer=regularizers.l2(1e-5))(x)
    x = layers.BatchNormalization()(x)
    x = layers.MaxPooling2D((2,2))(x)
    x = layers.Dropout(0.25)(x)

    # Block 4  — 256 filters (no pooling, straight to GAP)
    x = layers.Conv2D(256, (3,3), padding='same', activation='relu')(x)
    x = layers.BatchNormalization()(x)
    x = layers.GlobalAveragePooling2D()(x)

    # Dense head
    x = layers.Dense(256, activation='relu',
                     kernel_regularizer=regularizers.l2(1e-5))(x)
    x = layers.Dropout(0.30)(x)
    x = layers.Dense(128, activation='relu')(x)
    x = layers.Dropout(0.20)(x)
    outputs = layers.Dense(num_classes, activation='softmax')(x)

    return models.Model(inputs, outputs, name="ShuttleSync_Emergency_v3")


# ─────────────────────────────────────────────────────────────────────────────
# THRESHOLD CALIBRATION
# ─────────────────────────────────────────────────────────────────────────────

def calibrate_thresholds(model, X_val: np.ndarray, y_val: np.ndarray) -> float:
    log.info("Calibrating ML_CONFIDENCE_THRESHOLD...")
    probs = model.predict(X_val, verbose=0, batch_size=BATCH_SIZE)

    emergency_idx = {0, 1, 2}
    best_T, best_score = 0.75, float("inf")

    for T in np.arange(0.35, 0.96, 0.01):
        preds = np.argmax(probs, axis=1)
        confs = probs[np.arange(len(probs)), preds]
        adjusted = np.where(confs >= T, preds, 3)

        real_emg     = np.isin(y_val, list(emergency_idx))
        pred_silence = adjusted == 3
        fn_rate      = np.sum(real_emg & pred_silence) / (np.sum(real_emg) + 1e-9)

        real_sil  = y_val == 3
        pred_emg  = np.isin(adjusted, list(emergency_idx))
        fp_rate   = np.sum(real_sil & pred_emg) / (np.sum(real_sil) + 1e-9)

        score = 2 * fn_rate + fp_rate
        if fn_rate < 0.10 and fp_rate < 0.05 and score < best_score:
            best_T, best_score = round(float(T), 2), score

    log.info("Calibrated T=%.2f  score=%.3f", best_T, best_score)
    return best_T


# ─────────────────────────────────────────────────────────────────────────────
# TRAIN ENTRY POINT
# ─────────────────────────────────────────────────────────────────────────────

def train(force_rebuild: bool = False):
    try:
        import tensorflow as tf
        from sklearn.utils.class_weight import compute_class_weight
    except ImportError as e:
        log.error("Missing dependency: %s", e)
        sys.exit(1)

    log.info("TensorFlow %s", tf.__version__)

    feat_files = ["X_train_feat.npy", "X_val_feat.npy", "X_test_feat.npy",
                  "y_train.npy", "y_val.npy", "y_test.npy"]
    paths = [os.path.join(DATA_DIR, f) for f in feat_files]

    if not force_rebuild and all(os.path.exists(p) for p in paths):
        log.info("Loading cached feature arrays...")
        X_train, X_val, X_test = (np.load(paths[i]) for i in range(3))
        y_train, y_val, y_test = (np.load(paths[i]) for i in range(3, 6))
    else:
        X_train, X_val, X_test, y_train, y_val, y_test = build_dataset()

    log.info("Train=%d  Val=%d  Test=%d", len(X_train), len(X_val), len(X_test))

    # Class weights
    classes = np.unique(y_train)
    w       = compute_class_weight("balanced", classes=classes, y=y_train)
    cw      = dict(zip(classes.tolist(), w.tolist()))
    log.info("Class weights: %s", cw)

    model = build_model()
    model.compile(
        optimizer=tf.keras.optimizers.Adam(learning_rate=1e-3),
        loss="sparse_categorical_crossentropy",
        metrics=["accuracy"],
    )
    model.summary(print_fn=log.info)

    model_path = os.path.join(MODEL_DIR, "best_model.keras")
    callbacks = [
        tf.keras.callbacks.EarlyStopping(
            monitor="val_loss", patience=12, restore_best_weights=True, verbose=1
        ),
        tf.keras.callbacks.ReduceLROnPlateau(
            monitor="val_loss", factor=0.5, patience=5, min_lr=1e-6, verbose=1
        ),
        tf.keras.callbacks.ModelCheckpoint(
            model_path, monitor="val_accuracy", save_best_only=True, verbose=1
        ),
    ]

    log.info("Training → up to %d epochs, batch=%d", EPOCHS, BATCH_SIZE)
    history = model.fit(
        X_train, y_train,
        validation_data=(X_val, y_val),
        epochs=EPOCHS,
        batch_size=BATCH_SIZE,
        class_weight=cw,
        callbacks=callbacks,
        verbose=1,
    )

    best_val_acc = max(history.history.get("val_accuracy", [0.0]))
    log.info("Best val_accuracy: %.1f%%", best_val_acc * 100)

    # Test evaluation
    test_loss, test_acc = model.evaluate(X_test, y_test, verbose=0)
    log.info("Test accuracy: %.1f%%  loss=%.4f", test_acc * 100, test_loss)

    try:
        from sklearn.metrics import classification_report, confusion_matrix
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        y_pred = np.argmax(model.predict(X_test, verbose=0), axis=1)
        rpt    = classification_report(y_test, y_pred, target_names=CLASS_NAMES)
        log.info("\nClassification Report:\n%s", rpt)

        cm = confusion_matrix(y_test, y_pred)
        fig2, ax2 = plt.subplots(figsize=(6, 5))
        im = ax2.imshow(cm, interpolation='nearest', cmap=plt.cm.Blues)
        fig2.colorbar(im)
        ax2.set_xticks(range(NUM_CLASSES)); ax2.set_xticklabels(CLASS_NAMES, rotation=30)
        ax2.set_yticks(range(NUM_CLASSES)); ax2.set_yticklabels(CLASS_NAMES)
        ax2.set_xlabel("Predicted"); ax2.set_ylabel("True")
        ax2.set_title("Confusion Matrix")
        for i in range(NUM_CLASSES):
            for j in range(NUM_CLASSES):
                ax2.text(j, i, str(cm[i, j]), ha='center', va='center',
                         color='white' if cm[i, j] > cm.max()/2 else 'black')
        fig2.tight_layout()
        cm_path = os.path.join(MODEL_DIR, "confusion_matrix.png")
        fig2.savefig(cm_path, dpi=120); plt.close(fig2)
        log.info("Saved confusion_matrix.png → %s", cm_path)

        # Training history plot
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5))
        e = range(1, len(history.history.get("accuracy", [])) + 1)
        ax1.plot(e, history.history.get("accuracy", []), "b-o", ms=3, label="Train")
        ax1.plot(e, history.history.get("val_accuracy", []), "r-o", ms=3, label="Val")
        ax1.set_title("Accuracy"); ax1.legend(); ax1.grid(alpha=0.3)
        ax2.plot(e, history.history.get("loss", []), "b-o", ms=3, label="Train")
        ax2.plot(e, history.history.get("val_loss", []), "r-o", ms=3, label="Val")
        ax2.set_title("Loss"); ax2.legend(); ax2.grid(alpha=0.3)
        fig.suptitle(f"Best val_acc = {best_val_acc:.1%}", fontsize=13)
        fig.tight_layout()
        hist_path = os.path.join(MODEL_DIR, "training_history.png")
        fig.savefig(hist_path, dpi=120); plt.close(fig)
        log.info("Saved training_history.png → %s", hist_path)
    except Exception as e:
        log.warning("Could not produce evaluation plots: %s", e)

    # Calibrate
    calibrated_T = calibrate_thresholds(model, X_val, y_val)

    # Save label_map
    label_map_path = os.path.join(MODEL_DIR, "label_map.json")
    with open(label_map_path, "w") as f:
        json.dump(LABEL_MAP, f, indent=2)

    # Save constants
    constants = {
        "SILENCE_GATE_RMS":        SILENCE_GATE_RMS,
        "HEURISTIC_TRIGGER_RMS":   HEURISTIC_TRIGGER_RMS,
        "POST_IMPACT_SILENCE_RMS": POST_IMPACT_SILENCE_RMS,
        "SOS_COOLDOWN_SECONDS":    SOS_COOLDOWN_SECONDS,
        "AUDIO_WINDOW_SECONDS":    AUDIO_WINDOW_SECONDS,
        "ML_CONFIDENCE_THRESHOLD": calibrated_T,
        "SAMPLE_RATE":             SAMPLE_RATE,
        "N_MFCC":                  N_MFCC,
        "N_MELS":                  N_MELS,
        "HOP_LENGTH":              HOP_LENGTH,
        "val_accuracy":            round(float(best_val_acc), 4),
        "test_accuracy":           round(float(test_acc), 4),
    }
    constants_path = os.path.join(MODEL_DIR, "constants.json")
    with open(constants_path, "w") as f:
        json.dump(constants, f, indent=2)

    log.info("=" * 60)
    log.info(" ✓ Training complete!")
    log.info("   best_model.keras  → %s", model_path)
    log.info("   label_map.json    → %s", label_map_path)
    log.info("   constants.json    → %s", constants_path)
    log.info("   val_accuracy      = %.1f%%", best_val_acc * 100)
    log.info("   ML_CONF_THRESHOLD = %.2f", calibrated_T)
    log.info("=" * 60)

    return best_val_acc, calibrated_T


if __name__ == "__main__":
    force = "--retrain" in sys.argv
    val_acc, threshold = train(force_rebuild=force)
    if val_acc < 0.90:
        log.warning(
            "val_accuracy=%.1f%% < 90%% target. "
            "Run with --retrain to rebuild dataset, or increase BASE_SAMPLES.",
            val_acc * 100
        )
    sys.exit(0)

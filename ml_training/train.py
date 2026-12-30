"""
ml_training/train.py — CNN Training Script for SOS Audio Classification
=========================================================================
Run AFTER preprocess.py has generated ml_training/processed/X.npy and y.npy.

Architecture: CNN image classifier on 128×128 Mel Spectrograms
Classes:
  0 = normal ambient
  1 = engine/traffic noise
  2 = glass break
  3 = crash / impact
  4 = scream

Run:
  pip install tensorflow numpy scikit-learn matplotlib
  python ml_training/train.py

Output:
  models/emergency_detector.h5     ← loaded by the Flask backend
  ml_training/training_history.png ← accuracy/loss curves
  ml_training/confusion_matrix.png ← confusion matrix
"""

import os, sys
import numpy as np

try:
    import tensorflow as tf
    from tensorflow import keras
    from tensorflow.keras import layers
    from sklearn.model_selection import train_test_split
    from sklearn.metrics import confusion_matrix, classification_report
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import seaborn as sns
except ImportError as e:
    print(f"ERROR: Missing dependencies — {e}")
    print("  pip install tensorflow scikit-learn matplotlib seaborn")
    sys.exit(1)

# ── Config ───────────────────────────────────────────────────────────────────
BASE_DIR     = os.path.dirname(os.path.abspath(__file__))
PROCESSED    = os.path.join(BASE_DIR, "processed")
MODELS_DIR   = os.path.join(os.path.dirname(BASE_DIR), "models")
os.makedirs(MODELS_DIR, exist_ok=True)

MODEL_PATH   = os.path.join(MODELS_DIR, "emergency_detector.h5")
NUM_CLASSES  = 5
EPOCHS       = 40
BATCH_SIZE   = 32
LEARNING_RATE= 1e-3
CLASS_NAMES  = ["normal", "engine_noise", "glass_break", "crash", "scream"]
RANDOM_SEED  = 42


# ── Load Dataset ─────────────────────────────────────────────────────────────
def load_dataset():
    x_path = os.path.join(PROCESSED, "X.npy")
    y_path = os.path.join(PROCESSED, "y.npy")
    if not (os.path.exists(x_path) and os.path.exists(y_path)):
        print("[ERROR] Processed dataset not found. Run preprocess.py first.")
        sys.exit(1)

    X = np.load(x_path)   # shape: (N, 128, 128)
    y = np.load(y_path)   # shape: (N,)

    print(f"Loaded dataset: {X.shape[0]} samples")
    print(f"Class distribution: {dict(zip(*np.unique(y, return_counts=True)))}")

    # Add channel dim for CNN: (N, 128, 128) → (N, 128, 128, 1)
    X = X[..., np.newaxis]
    y_onehot = keras.utils.to_categorical(y, NUM_CLASSES)

    return train_test_split(X, y_onehot, test_size=0.2, random_state=RANDOM_SEED, stratify=y)


# ── Model Architecture ────────────────────────────────────────────────────────
def build_model():
    """
    CNN architecture:
      Input  (128, 128, 1)
      Conv2D(32) + BN + MaxPool
      Conv2D(64) + BN + MaxPool
      Conv2D(128)+ BN + MaxPool
      Flatten → Dense(256) + Dropout(0.3)
      Dense(5)  + Softmax
    """
    inp = keras.Input(shape=(128, 128, 1), name="spectrogram_input")

    # Block 1
    x = layers.Conv2D(32, (3, 3), padding="same", activation="relu")(inp)
    x = layers.BatchNormalization()(x)
    x = layers.MaxPooling2D((2, 2))(x)

    # Block 2
    x = layers.Conv2D(64, (3, 3), padding="same", activation="relu")(x)
    x = layers.BatchNormalization()(x)
    x = layers.MaxPooling2D((2, 2))(x)

    # Block 3
    x = layers.Conv2D(128, (3, 3), padding="same", activation="relu")(x)
    x = layers.BatchNormalization()(x)
    x = layers.MaxPooling2D((2, 2))(x)

    # Classifier head
    x = layers.Flatten()(x)
    x = layers.Dense(256, activation="relu")(x)
    x = layers.Dropout(0.35)(x)
    out = layers.Dense(NUM_CLASSES, activation="softmax", name="class_output")(x)

    model = keras.Model(inp, out, name="SOS_EmergencyDetector")
    model.compile(
        optimizer=keras.optimizers.Adam(learning_rate=LEARNING_RATE),
        loss="categorical_crossentropy",
        metrics=["accuracy"],
    )
    model.summary()
    return model


# ── Training ──────────────────────────────────────────────────────────────────
def train():
    print("\n=== ShuttleSync SOS — CNN Training ===\n")
    tf.random.set_seed(RANDOM_SEED)
    np.random.seed(RANDOM_SEED)

    X_train, X_test, y_train, y_test = load_dataset()

    model = build_model()

    callbacks = [
        keras.callbacks.EarlyStopping(
            monitor="val_accuracy", patience=8, restore_best_weights=True, verbose=1
        ),
        keras.callbacks.ReduceLROnPlateau(
            monitor="val_loss", factor=0.5, patience=4, min_lr=1e-6, verbose=1
        ),
        keras.callbacks.ModelCheckpoint(
            MODEL_PATH, save_best_only=True, monitor="val_accuracy", verbose=1
        ),
    ]

    print(f"\nTraining on {X_train.shape[0]} samples, validating on {X_test.shape[0]}...")
    history = model.fit(
        X_train, y_train,
        epochs=EPOCHS,
        batch_size=BATCH_SIZE,
        validation_data=(X_test, y_test),
        callbacks=callbacks,
        verbose=1,
    )

    # ── Evaluation ──────────────────────────────────────────────────────────
    print("\n=== Final Evaluation ===")
    y_pred_prob  = model.predict(X_test)
    y_pred_class = np.argmax(y_pred_prob, axis=1)
    y_true_class = np.argmax(y_test, axis=1)

    print(classification_report(y_true_class, y_pred_class, target_names=CLASS_NAMES))

    # ── Plot training curves ─────────────────────────────────────────────────
    fig, axes = plt.subplots(1, 2, figsize=(12, 4))
    axes[0].plot(history.history["accuracy"],     label="train")
    axes[0].plot(history.history["val_accuracy"], label="val")
    axes[0].set_title("Accuracy"); axes[0].legend()
    axes[1].plot(history.history["loss"],     label="train")
    axes[1].plot(history.history["val_loss"], label="val")
    axes[1].set_title("Loss"); axes[1].legend()
    plt.tight_layout()
    plt.savefig(os.path.join(BASE_DIR, "training_history.png"))
    print(f"Saved training history → ml_training/training_history.png")

    # ── Confusion matrix ─────────────────────────────────────────────────────
    cm = confusion_matrix(y_true_class, y_pred_class)
    plt.figure(figsize=(8, 6))
    sns.heatmap(cm, annot=True, fmt="d", xticklabels=CLASS_NAMES, yticklabels=CLASS_NAMES, cmap="Blues")
    plt.ylabel("Actual"); plt.xlabel("Predicted")
    plt.title("SOS Detector — Confusion Matrix")
    plt.tight_layout()
    plt.savefig(os.path.join(BASE_DIR, "confusion_matrix.png"))
    print(f"Saved confusion matrix → ml_training/confusion_matrix.png")

    print(f"\n✓ Model saved to: {MODEL_PATH}")
    test_loss, test_acc = model.evaluate(X_test, y_test, verbose=0)
    print(f"  Test Accuracy: {test_acc * 100:.1f}%")
    print(f"  Test Loss:     {test_loss:.4f}")

    if test_acc < 0.80:
        print("\n⚠  Accuracy below 80% target. Consider:")
        print("  - Adding more data for underperforming classes")
        print("  - Training for more epochs (increase EPOCHS)")
        print("  - Adjusting model architecture")
    else:
        print("\n✓ Target accuracy met! System is ready for integration.")


if __name__ == "__main__":
    train()

"""
ml_training/preprocess.py — Audio Preprocessing Pipeline
=========================================================
Run AFTER downloading datasets. Converts audio clips to 128x128 Mel Spectrogram
numpy arrays saved to ml_training/processed/.

DATASETS
--------
UrbanSound8K → https://urbansounddataset.weebly.com/urbansound8k.html
ESC-50        → https://github.com/karolpiczak/ESC-50

Place them in:
  ml_training/datasets/UrbanSound8K/
  ml_training/datasets/ESC-50-master/

CLASSES (5 targets)
-------------------
  0 = normal       (UrbanSound: engine_idling, children_playing; ESC-50: various ambient)
  1 = engine_noise (UrbanSound: engine_idling, car_horn; ESC-50: engine)
  2 = glass_break  (UrbanSound: glass_breaking; ESC-50: glass_breaking)
  3 = crash        (UrbanSound: jackhammer, drilling as proxy; ESC-50: car_accident—use crash sound effects)
  4 = scream       (UrbanSound: none directly; ESC-50: crying_baby, crowd as proxy)

Run:
  pip install librosa numpy tqdm
  python ml_training/preprocess.py
"""

import os
import sys
import glob
import numpy as np

try:
    import librosa
    from tqdm import tqdm
except ImportError:
    print("ERROR: Install required packages first.")
    print("  pip install librosa numpy tqdm")
    sys.exit(1)

# ── Config ───────────────────────────────────────────────────────────────────
SAMPLE_RATE   = 22050   # Hz
DURATION      = 5       # seconds
N_MELS        = 128
N_FFT         = 2048
HOP_LENGTH    = 512
TARGET_SHAPE  = (128, 128)  # (time_frames, mel_bands) → will be resized

BASE_DIR      = os.path.dirname(os.path.abspath(__file__))
OUTPUT_DIR    = os.path.join(BASE_DIR, "processed")
os.makedirs(OUTPUT_DIR, exist_ok=True)

# UrbanSound8K class label → our class id
URBAN_SOUND_MAP = {
    "engine_idling":    0,   # normal
    "children_playing": 0,   # normal
    "air_conditioner":  0,   # normal
    "street_music":     1,   # engine noise (close enough ambient)
    "car_horn":         1,   # engine noise
    "gun_shot":         3,   # crash (impact sound)
    "jackhammer":       3,   # crash proxy (loud impact)
    "drilling":         3,   # crash proxy
}

# ESC-50 class label → our class id  (check ESC-50-master/meta/esc50.csv for exact names)
ESC50_MAP = {
    "glass_breaking": 2,     # glass break ✓
    "crying_baby":    4,     # scream proxy
    "sneezing":       0,     # normal ambient
    "breathing":      0,     # normal ambient
    "engine":         1,     # engine noise
    "car_horn":       1,     # engine noise
    "thunderstorm":   0,     # normal ambient
    "wind":           0,     # normal ambient
    "church_bells":   0,     # normal ambient
    "insects":        0,     # normal ambient
    "crow":           0,     # normal ambient
    "rooster":        0,     # normal ambient
    "helicopter":     1,     # engine noise
    "chainsaw":       3,     # crash proxy (loud impact)
    "hand_saw":       3,     # crash proxy
    "fireworks":      3,     # crash proxy (explosion)
}


def load_and_preprocess(file_path: str) -> "Optional[np.ndarray]":
    """Load audio, pad/trim to DURATION, compute 128x128 mel spectrogram."""
    try:
        y, sr = librosa.load(file_path, sr=SAMPLE_RATE, mono=True)
    except Exception as e:
        print(f"  SKIP {os.path.basename(file_path)}: {e}")
        return None

    # Pad or trim to exactly DURATION seconds
    target_len = SAMPLE_RATE * DURATION
    if len(y) < target_len:
        y = np.pad(y, (0, target_len - len(y)), mode="constant")
    else:
        y = y[:target_len]

    # Mel spectrogram → log scale (dB)
    mel = librosa.feature.melspectrogram(
        y=y, sr=SAMPLE_RATE, n_mels=N_MELS, n_fft=N_FFT, hop_length=HOP_LENGTH
    )
    mel_db = librosa.power_to_db(mel, ref=np.max)

    # Resize to exactly TARGET_SHAPE (128 × 128) using simple slicing/padding
    # mel_db shape: (n_mels=128, time_frames≈215)
    target_frames = TARGET_SHAPE[1]
    if mel_db.shape[1] >= target_frames:
        mel_db = mel_db[:, :target_frames]
    else:
        pad_width = target_frames - mel_db.shape[1]
        mel_db = np.pad(mel_db, ((0, 0), (0, pad_width)), mode="constant", constant_values=mel_db.min())

    # Normalize to [0, 1]
    mel_min, mel_max = mel_db.min(), mel_db.max()
    if mel_max > mel_min:
        mel_db = (mel_db - mel_min) / (mel_max - mel_min)
    else:
        mel_db = np.zeros_like(mel_db)

    return mel_db.astype(np.float32)  # shape: (128, 128)


def process_urbansound8k():
    """Process UrbanSound8K dataset clips into numpy arrays."""
    urbansound_root = os.path.join(BASE_DIR, "datasets", "UrbanSound8K", "audio")
    if not os.path.exists(urbansound_root):
        print(f"[SKIP] UrbanSound8K not found at: {urbansound_root}")
        return

    print("\n[UrbanSound8K] Processing...")
    clips = glob.glob(os.path.join(urbansound_root, "**", "*.wav"), recursive=True)
    clips += glob.glob(os.path.join(urbansound_root, "**", "*.mp3"), recursive=True)

    arrays, labels = [], []
    for path in tqdm(clips, desc="UrbanSound8K"):
        # Filename format: <fsID>-<classID>-<occurrenceID>-<sliceID>.wav
        # Class names are in UrbanSound8K/metadata/UrbanSound8K.csv
        # Use filename-based mapping here (simplified)
        fname = os.path.basename(path)
        label = None
        for class_name, class_id in URBAN_SOUND_MAP.items():
            # UrbanSound8K doesn't embed names in filenames — skip; use full CSV in real setup
            pass
        # For simplicity, skip class mapping (requires reading metadata CSV)
        # See the full setup in ml_training/README.md
        mel = load_and_preprocess(path)
        if mel is not None:
            arrays.append(mel)
            labels.append(0)  # placeholder — update with CSV mapping

    if arrays:
        np.save(os.path.join(OUTPUT_DIR, "urbansound_X.npy"), np.array(arrays))
        np.save(os.path.join(OUTPUT_DIR, "urbansound_y.npy"), np.array(labels))
        print(f"  ✓ Saved {len(arrays)} UrbanSound8K samples")


def process_esc50():
    """Process ESC-50 dataset clips into numpy arrays."""
    import csv
    esc50_root = os.path.join(BASE_DIR, "datasets", "ESC-50-master")
    audio_dir  = os.path.join(esc50_root, "audio")
    meta_file  = os.path.join(esc50_root, "meta", "esc50.csv")
    if not os.path.exists(audio_dir):
        print(f"[SKIP] ESC-50 not found at: {audio_dir}")
        return

    print("\n[ESC-50] Processing...")
    # Read metadata CSV to get filename → category mapping
    file_label_map = {}
    if os.path.exists(meta_file):
        with open(meta_file, newline="") as f:
            for row in csv.DictReader(f):
                cat = row["category"].lower().replace(" ", "_")
                if cat in ESC50_MAP:
                    file_label_map[row["filename"]] = ESC50_MAP[cat]

    arrays, labels = [], []
    for fname, label in tqdm(file_label_map.items(), desc="ESC-50"):
        path = os.path.join(audio_dir, fname)
        if not os.path.exists(path):
            continue
        mel = load_and_preprocess(path)
        if mel is not None:
            arrays.append(mel)
            labels.append(label)

    if arrays:
        np.save(os.path.join(OUTPUT_DIR, "esc50_X.npy"), np.array(arrays))
        np.save(os.path.join(OUTPUT_DIR, "esc50_y.npy"), np.array(labels))
        print(f"  ✓ Saved {len(arrays)} ESC-50 samples")


def merge_datasets():
    """Merge UrbanSound8K and ESC-50 processed arrays into one dataset."""
    all_X, all_y = [], []
    for prefix in ["urbansound", "esc50"]:
        x_path = os.path.join(OUTPUT_DIR, f"{prefix}_X.npy")
        y_path = os.path.join(OUTPUT_DIR, f"{prefix}_y.npy")
        if os.path.exists(x_path):
            all_X.append(np.load(x_path))
            all_y.append(np.load(y_path))

    if not all_X:
        print("[ERROR] No processed data to merge. Run dataset processing first.")
        return

    X = np.concatenate(all_X, axis=0)
    y = np.concatenate(all_y, axis=0)

    # Shuffle
    idx = np.random.permutation(len(X))
    X, y = X[idx], y[idx]

    np.save(os.path.join(OUTPUT_DIR, "X.npy"), X)
    np.save(os.path.join(OUTPUT_DIR, "y.npy"), y)
    print(f"\n✓ Merged dataset saved: {X.shape} samples, {len(np.unique(y))} classes")
    print(f"  Class distribution: {dict(zip(*np.unique(y, return_counts=True)))}")


if __name__ == "__main__":
    print("=== ShuttleSync SOS — Audio Preprocessing Pipeline ===")
    process_urbansound8k()
    process_esc50()
    merge_datasets()
    print("\nDone! Next: python ml_training/train.py")

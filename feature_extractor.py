"""
feature_extractor.py — Shared audio feature extraction pipeline.
================================================================
Produces a 3-channel image-like tensor (128, 216, 3) from a raw waveform:
  Channel 0: Mel spectrogram (128 mel bins × 216 time frames)
  Channel 1: MFCC delta     (40 coefficients resized to 128×216)
  Channel 2: RMS energy map (tiled across 128×216)

This module is imported by BOTH the training pipeline and the live
AudioMonitor inference loop — keeping feature computation identical.

Usage:
    from feature_extractor import extract_features
    feat = extract_features(y, sr)   # y: np.ndarray, sr: int
    # feat.shape == (128, 216, 3)
"""

import numpy as np

# ── Threshold constants (loaded at runtime from constants.json if available) ──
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

# Expected output spatial dims:
#   time frames = ceil(SAMPLE_RATE * AUDIO_WINDOW_SECONDS / HOP_LENGTH)
#               = ceil(22050 * 5 / 512) = ceil(215.33) = 216
TARGET_TIME_FRAMES = 216
TARGET_MEL_BINS    = 128      # == N_MELS


def _resize_2d(arr: np.ndarray, target_rows: int, target_cols: int) -> np.ndarray:
    """Resize a 2-D array to (target_rows, target_cols) using scipy zoom."""
    from scipy.ndimage import zoom
    row_factor = target_rows / arr.shape[0]
    col_factor = target_cols / arr.shape[1]
    return zoom(arr, (row_factor, col_factor), order=1).astype(np.float32)


def _normalize(arr: np.ndarray) -> np.ndarray:
    """Normalize array to [0, 1]."""
    lo = arr.min()
    hi = arr.max()
    return ((arr - lo) / (hi - lo + 1e-9)).astype(np.float32)


def extract_features(y: np.ndarray, sr: int) -> np.ndarray:
    """
    Convert a raw audio waveform to a stacked 3-channel feature tensor.

    Parameters
    ----------
    y  : np.ndarray  — mono float32 waveform, length == SAMPLE_RATE * AUDIO_WINDOW_SECONDS
    sr : int         — sample rate (must equal SAMPLE_RATE = 22050)

    Returns
    -------
    np.ndarray of shape (128, 216, 3), dtype float32
        [:, :, 0]  Mel spectrogram (normalized)
        [:, :, 1]  MFCC delta      (normalized, resized)
        [:, :, 2]  RMS energy map  (normalized, tiled)
    """
    import librosa

    # Ensure correct length
    target_len = sr * AUDIO_WINDOW_SECONDS
    if len(y) < target_len:
        y = np.pad(y, (0, target_len - len(y)), mode="constant")
    else:
        y = y[:target_len]

    y = y.astype(np.float32)

    # ── Channel 0: Mel spectrogram ──────────────────────────────────────────
    mel = librosa.feature.melspectrogram(
        y=y, sr=sr, n_mels=N_MELS, hop_length=HOP_LENGTH
    )
    mel_db = librosa.power_to_db(mel, ref=np.max)   # shape: (128, ~216)

    # Pad/trim time axis to exactly TARGET_TIME_FRAMES
    t = mel_db.shape[1]
    if t < TARGET_TIME_FRAMES:
        mel_db = np.pad(mel_db, ((0, 0), (0, TARGET_TIME_FRAMES - t)),
                        mode="constant", constant_values=mel_db.min())
    else:
        mel_db = mel_db[:, :TARGET_TIME_FRAMES]

    mel_norm = _normalize(mel_db)  # (128, 216)

    # ── Channel 1: MFCC delta ───────────────────────────────────────────────
    mfcc = librosa.feature.mfcc(
        y=y, sr=sr, n_mfcc=N_MFCC, hop_length=HOP_LENGTH
    )                                               # shape: (40, ~216)
    mfcc_delta = librosa.feature.delta(mfcc)        # shape: (40, ~216)

    # Resize to (128, 216)
    mfcc_delta_resized = _resize_2d(mfcc_delta, TARGET_MEL_BINS, TARGET_TIME_FRAMES)
    mfcc_norm = _normalize(mfcc_delta_resized)       # (128, 216)

    # ── Channel 2: RMS energy map ────────────────────────────────────────────
    rms = librosa.feature.rms(y=y, hop_length=HOP_LENGTH)  # shape: (1, ~216)
    rms = rms[0]  # (num_frames,)

    # Pad/trim rms to TARGET_TIME_FRAMES
    r = len(rms)
    if r < TARGET_TIME_FRAMES:
        rms = np.pad(rms, (0, TARGET_TIME_FRAMES - r), mode="constant",
                     constant_values=rms.min() if len(rms) > 0 else 0.0)
    else:
        rms = rms[:TARGET_TIME_FRAMES]

    # Tile to (128, 216)
    rms_tiled = np.tile(rms[np.newaxis, :], (TARGET_MEL_BINS, 1))  # (128, 216)
    rms_norm = _normalize(rms_tiled)

    # ── Stack channels ───────────────────────────────────────────────────────
    features = np.stack([mel_norm, mfcc_norm, rms_norm], axis=-1)  # (128, 216, 3)
    return features.astype(np.float32)

"""
ml_training/test_classifier.py
================================
Quick end-to-end test of the audio classification pipeline.
Generates synthetic emergency and normal audio, saves them as .wav,
then runs them through classify_audio() and prints results.

Usage:
    python ml_training/test_classifier.py

No microphone needed — purely code-generated audio.
"""

import os
import sys
import wave
import struct
import logging
import numpy as np

logging.basicConfig(level=logging.INFO, format="%(levelname)s  %(message)s")
log = logging.getLogger(__name__)

# Allow importing from parent directory
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

SR       = 22050
DURATION = 5
rng      = np.random.default_rng(99)


def write_wav(path: str, y: np.ndarray, sr: int = SR):
    """Write float32 audio array to a 16-bit PCM .wav file."""
    y_int16 = np.clip(y, -1.0, 1.0)
    y_int16 = (y_int16 * 32767).astype(np.int16)
    with wave.open(path, "w") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(y_int16.tobytes())


def make_normal():
    t   = np.linspace(0, DURATION, SR * DURATION, dtype=np.float32)
    sig = 0.06 * np.sin(2 * np.pi * 90 * t)           # engine hum
    sig += rng.standard_normal(len(t)).astype(np.float32) * 0.004
    return sig


def make_scream(level: float = 1.0):
    t  = np.linspace(0, DURATION, SR * DURATION, dtype=np.float32)
    f0 = 400.0
    sig = np.zeros(len(t), dtype=np.float32)
    for k in range(1, 8):
        sig += (1.0 / k) * np.sin(2 * np.pi * f0 * k * t)
    onset = int(0.3 * SR)
    env   = np.zeros(len(t), dtype=np.float32)
    ramp  = np.linspace(0, 1, int(0.15 * SR), dtype=np.float32)
    env[onset: onset + len(ramp)] = ramp
    env[onset + len(ramp):]       = 1.0
    sig = sig * env * 0.25 * level
    return sig


def make_crash(level: float = 1.0):
    t     = np.linspace(0, DURATION, SR * DURATION, dtype=np.float32)
    onset = int(0.2 * SR)
    noise = rng.standard_normal(len(t)).astype(np.float32)
    env   = np.zeros(len(t), dtype=np.float32)
    decay = np.exp(-np.linspace(0, 8, len(t) - onset, dtype=np.float32))
    env[onset:] = decay
    sig   = noise * env * 0.30 * level
    sig  += rng.standard_normal(len(t)).astype(np.float32) * 0.003
    return sig


def make_clap():
    t     = np.linspace(0, DURATION, SR * DURATION, dtype=np.float32)
    onset = int(0.5 * SR)
    noise = rng.standard_normal(len(t)).astype(np.float32)
    env   = np.zeros(len(t), dtype=np.float32)
    dur   = int(0.04 * SR)   # 40 ms impact
    env[onset: onset + dur] = np.exp(-np.linspace(0, 6, dur, dtype=np.float32))
    sig = noise * env * 0.5
    return sig


TESTS = [
    ("normal_quiet",   make_normal,                   False),
    ("scream_medium",  lambda: make_scream(0.8),       True),
    ("scream_loud",    lambda: make_scream(1.2),       True),
    ("crash_medium",   lambda: make_crash(0.9),        True),
    ("crash_loud",     lambda: make_crash(1.4),        True),
    ("clap",           make_clap,                      True),
]


def run_tests():
    from services.audio_classifier import classify_audio

    tmp_dir = os.path.join(ROOT, "ml_training", "_test_wav")
    os.makedirs(tmp_dir, exist_ok=True)

    log.info("\n%s", "=" * 70)
    log.info("  ShuttleSync Acoustic SOS — Classifier Self-Test")
    log.info("%s\n", "=" * 70)

    results = []
    for name, gen_fn, expect_emergency in TESTS:
        wav_path = os.path.join(tmp_dir, f"{name}.wav")
        y = gen_fn()
        write_wav(wav_path, y)

        r = classify_audio(wav_path)
        status = "✓" if r["is_emergency"] == expect_emergency else "✗"
        results.append((status, name, r["class_name"], r["confidence"], r["is_emergency"], expect_emergency))

        log.info("%s  %-20s  → %-12s  conf=%.2f  emergency=%s  (expected=%s)",
                 status, name, r["class_name"], r["confidence"],
                 r["is_emergency"], expect_emergency)
        if r.get("error"):
            log.warning("      error: %s", r["error"])

    passed = sum(1 for r in results if r[0] == "✓")
    total  = len(results)
    log.info("\n%d / %d tests passed.", passed, total)

    if passed < total:
        log.warning("Some tests failed.")
        log.warning("If all emergency tests fail, check heuristic thresholds in audio_classifier.py")
        log.warning("or retrain the model: python ml_training/train_synthetic.py")
    else:
        log.info("All tests passed! The acoustic SOS pipeline is working.")

    return passed, total


if __name__ == "__main__":
    p, t = run_tests()
    sys.exit(0 if p == t else 1)

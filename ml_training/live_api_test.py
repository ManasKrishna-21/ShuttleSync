"""
ml_training/live_api_test.py
=============================
Tests the /api/driver/audio_check endpoint end-to-end by generating
synthetic audio and posting it as a multipart request to the live server.

Usage:
    python ml_training/live_api_test.py

Requires the Flask server to be running on http://localhost:5000.
"""
import sys
import io
import wave
import struct
import logging
import urllib.request
import urllib.parse
import json
import numpy as np

logging.basicConfig(level=logging.INFO, format="%(levelname)s  %(message)s")
log = logging.getLogger(__name__)

SERVER   = "http://localhost:5000"
BUS_ID   = 1         # Change to a valid bus ID in your database
SR       = 22050
DURATION = 5
rng      = np.random.default_rng(123)


def make_wav_bytes(y: np.ndarray) -> bytes:
    """Encode float32 array as WAV bytes (in-memory)."""
    buf = io.BytesIO()
    y16 = np.clip(y, -1.0, 1.0)
    y16 = (y16 * 32767).astype(np.int16)
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(y16.tobytes())
    return buf.getvalue()


def post_audio(wav_bytes: bytes, bus_id: int) -> dict:
    """POST audio to /api/driver/audio_check using multipart form data."""
    boundary = b"----BoundaryTest1234"
    body = (
        b"--" + boundary + b"\r\n"
        b'Content-Disposition: form-data; name="bus_id"\r\n\r\n' +
        str(bus_id).encode() + b"\r\n"
        b"--" + boundary + b"\r\n"
        b'Content-Disposition: form-data; name="audio"; filename="test.wav"\r\n'
        b"Content-Type: audio/wav\r\n\r\n" +
        wav_bytes + b"\r\n"
        b"--" + boundary + b"--\r\n"
    )
    req = urllib.request.Request(
        f"{SERVER}/api/driver/audio_check",
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary.decode()}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read())
    except Exception as e:
        return {"error": str(e)}


def gen_normal():
    t = np.linspace(0, DURATION, SR * DURATION, dtype=np.float32)
    return 0.06 * np.sin(2 * np.pi * 90 * t) + rng.standard_normal(len(t)).astype(np.float32) * 0.004


def gen_scream():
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
    return (sig * env * 0.30).astype(np.float32)


def gen_crash():
    t   = np.linspace(0, DURATION, SR * DURATION, dtype=np.float32)
    noise = rng.standard_normal(len(t)).astype(np.float32)
    env   = np.zeros(len(t), dtype=np.float32)
    onset = int(0.2 * SR)
    env[onset:] = np.exp(-np.linspace(0, 8, len(t) - onset, dtype=np.float32))
    return (noise * env * 0.35).astype(np.float32)


def gen_clap():
    t   = np.linspace(0, DURATION, SR * DURATION, dtype=np.float32)
    env = np.zeros(len(t), dtype=np.float32)
    o   = int(0.5 * SR)
    d   = int(0.04 * SR)
    env[o: o + d] = np.exp(-np.linspace(0, 6, d, dtype=np.float32))
    return (rng.standard_normal(len(t)).astype(np.float32) * env * 0.6).astype(np.float32)


TESTS = [
    ("normal",  gen_normal, False),
    ("scream",  gen_scream, True),
    ("crash",   gen_crash,  True),
    ("clap",    gen_clap,   True),
]


if __name__ == "__main__":
    log.info("Live API test against %s (bus_id=%d)\n", SERVER, BUS_ID)
    passed = 0
    for name, gen_fn, expect_emergency in TESTS:
        y       = gen_fn()
        wav     = make_wav_bytes(y)
        result  = post_audio(wav, BUS_ID)
        actual  = result.get("is_emergency", False)
        ok      = "✓" if actual == expect_emergency else "✗"
        if actual == expect_emergency:
            passed += 1
        log.info("%s  %-8s → emergency=%s | alert_type=%-12s | message=%s",
                 ok, name, actual,
                 result.get("alert_type", "?"),
                 result.get("message", result.get("error", "?")))

    log.info("\n%d / %d tests passed.", passed, len(TESTS))
    sys.exit(0 if passed == len(TESTS) else 1)

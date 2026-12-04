"""
audio_monitor.py — Real-time microphone emergency detection daemon.
===================================================================
Runs as a background daemon thread started by app.py.
Captures audio from the system microphone in 5-second windows,
classifies each window using the trained CNN, and triggers SOS
via the existing sos_service.trigger_sos() when a crash, glass_breaking,
or scream is detected above confidence threshold.

Hard constraints honoured:
  - NEVER modifies any existing Flask route, model, or template.
  - Runs as a daemon thread (dies automatically when Flask exits).
  - All thresholds loaded from models/constants.json at runtime.
  - If sounddevice cannot access the microphone, logs error and exits thread gracefully.
  - Post-impact silence check is advisory — SOS is sent regardless if it times out.
  - Logs every alert to sos_audio_log.csv (append-only).
"""

import os
import sys
import csv
import json
import time
import logging
import threading
import numpy as np
from datetime import datetime, timezone

logger = logging.getLogger(__name__)

# ── Resolve paths relative to this file ────────────────────────────────────────
_HERE     = os.path.dirname(os.path.abspath(__file__))
MODEL_DIR = os.path.join(_HERE, "models")

# ── Default threshold constants (overridden from constants.json at runtime) ────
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

# Path to the CSV alert log
SOS_LOG_PATH = os.path.join(_HERE, "sos_audio_log.csv")

# Default bus_id used when Flask context does not provide a specific bus
# (the monitor captures from the server machine's mic — acts as bus 1 by default)
DEFAULT_BUS_ID = 1


def _load_constants() -> dict:
    """Load calibrated constants from models/constants.json if it exists."""
    path = os.path.join(MODEL_DIR, "constants.json")
    if not os.path.exists(path):
        logger.warning("constants.json not found — using built-in defaults")
        return {}
    try:
        with open(path, "r") as f:
            data = json.load(f)
        logger.info("Loaded constants.json: %s", path)
        return data
    except Exception as e:
        logger.error("Failed to load constants.json: %s", e)
        return {}


def _load_label_map() -> dict:
    """Load {str(idx): class_name} from models/label_map.json."""
    path = os.path.join(MODEL_DIR, "label_map.json")
    if os.path.exists(path):
        try:
            with open(path, "r") as f:
                return json.load(f)
        except Exception:
            pass
    # Fallback label map for the 4-class model
    return {"0": "crash", "1": "glass_breaking", "2": "scream", "3": "silence"}


def _ensure_log_file():
    """Create sos_audio_log.csv with header if it doesn't exist."""
    if not os.path.exists(SOS_LOG_PATH):
        with open(SOS_LOG_PATH, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["timestamp", "bus_id", "label",
                             "confidence", "rms", "trigger_type"])


class AudioMonitor:
    """
    Background audio monitor that captures microphone audio, classifies it,
    and triggers the existing SOS pipeline on emergency detection.
    """

    def __init__(self, flask_app):
        self._app           = flask_app
        self._model         = None
        self._label_map     = {}
        self._last_alert    = {}   # bus_id → epoch float of last SOS

        # ── Load constants ────────────────────────────────────────────────────
        consts = _load_constants()

        self.SILENCE_GATE_RMS        = consts.get("SILENCE_GATE_RMS",        SILENCE_GATE_RMS)
        self.HEURISTIC_TRIGGER_RMS   = consts.get("HEURISTIC_TRIGGER_RMS",   HEURISTIC_TRIGGER_RMS)
        self.POST_IMPACT_SILENCE_RMS = consts.get("POST_IMPACT_SILENCE_RMS", POST_IMPACT_SILENCE_RMS)
        self.SOS_COOLDOWN_SECONDS    = consts.get("SOS_COOLDOWN_SECONDS",    SOS_COOLDOWN_SECONDS)
        self.AUDIO_WINDOW_SECONDS    = consts.get("AUDIO_WINDOW_SECONDS",    AUDIO_WINDOW_SECONDS)
        self.ML_CONFIDENCE_THRESHOLD = consts.get("ML_CONFIDENCE_THRESHOLD", ML_CONFIDENCE_THRESHOLD)
        self.SAMPLE_RATE             = int(consts.get("SAMPLE_RATE",         SAMPLE_RATE))

        # ── Load label map ────────────────────────────────────────────────────
        self._label_map = _load_label_map()

        # ── Ensure log file ───────────────────────────────────────────────────
        _ensure_log_file()

        # ── Load ML model ─────────────────────────────────────────────────────
        self._load_model()

    # ──────────────────────────────────────────────────────────────────────────
    # Model loading
    # ──────────────────────────────────────────────────────────────────────────

    def _load_model(self):
        """Load best_model.keras if available. Degrade gracefully if not."""
        # Primary: new 4-class model
        primary = os.path.join(MODEL_DIR, "best_model.keras")
        # Fallback: existing 5-class .h5
        fallback = os.path.join(MODEL_DIR, "emergency_detector.h5")

        for model_path in [primary, fallback]:
            if os.path.exists(model_path):
                try:
                    import tensorflow as tf
                    self._model = tf.keras.models.load_model(model_path, compile=False)
                    logger.info("AudioMonitor: model loaded from %s", model_path)
                    # If using fallback model, adjust label_map
                    if model_path == fallback and "0" not in self._label_map:
                        self._label_map = {
                            "0": "normal", "1": "engine_noise",
                            "2": "glass_breaking", "3": "crash", "4": "scream"
                        }
                    return
                except Exception as e:
                    logger.error("Failed to load model %s: %s", model_path, e)

        logger.warning(
            "AudioMonitor: No ML model found. "
            "Running in heuristic-only mode. "
            "Train a model: python ml_training/train_4class.py"
        )

    # ──────────────────────────────────────────────────────────────────────────
    # Audio capture
    # ──────────────────────────────────────────────────────────────────────────

    def _capture_chunk(self) -> np.ndarray:
        """
        Capture AUDIO_WINDOW_SECONDS of mono audio at SAMPLE_RATE
        from the default system microphone via sounddevice.

        Returns:
            np.ndarray of shape (SAMPLE_RATE * AUDIO_WINDOW_SECONDS,), dtype float32
        Raises:
            RuntimeError if sounddevice is unavailable or mic access fails.
        """
        import sounddevice as sd
        n_samples = int(self.SAMPLE_RATE * self.AUDIO_WINDOW_SECONDS)
        audio = sd.rec(
            n_samples,
            samplerate=self.SAMPLE_RATE,
            channels=1,
            dtype="float32",
            blocking=True,
        )
        return audio.flatten()

    # ──────────────────────────────────────────────────────────────────────────
    # RMS
    # ──────────────────────────────────────────────────────────────────────────

    @staticmethod
    def _compute_rms(audio: np.ndarray) -> float:
        """Return float RMS of an audio array."""
        return float(np.sqrt(np.mean(audio.astype(np.float32) ** 2)))

    # ──────────────────────────────────────────────────────────────────────────
    # Prediction
    # ──────────────────────────────────────────────────────────────────────────

    def _predict(self, audio: np.ndarray):
        """
        Classify a captured audio chunk.

        Returns:
            (label: str | None, score: float)
            label is None when audio should be ignored (silence gate or no trigger).
        """
        rms = self._compute_rms(audio)

        # 1. Silence gate — discard entirely
        if rms < self.SILENCE_GATE_RMS:
            logger.debug("Silence gate: RMS=%.5f < %.5f", rms, self.SILENCE_GATE_RMS)
            return None, 0.0

        # 2. ML inference
        if self._model is not None:
            try:
                sys.path.insert(0, _HERE)
                from feature_extractor import extract_features
                features = extract_features(audio, self.SAMPLE_RATE)
                features = features[np.newaxis, ...]   # (1, 128, 216, 3)
                probs    = self._model.predict(features, verbose=0)[0]
                class_idx  = int(np.argmax(probs))
                confidence = float(probs[class_idx])
                label      = self._label_map.get(str(class_idx), "silence")

                logger.debug("ML: %s @ %.2f  RMS=%.4f", label, confidence, rms)

                # 9. Below confidence threshold → heuristic fallback
                if confidence < self.ML_CONFIDENCE_THRESHOLD:
                    if rms >= self.HEURISTIC_TRIGGER_RMS:
                        logger.info("Heuristic fallback: RMS=%.4f >= %.4f → crash",
                                    rms, self.HEURISTIC_TRIGGER_RMS)
                        return "crash", float(rms)
                    else:
                        return None, 0.0

                return label, confidence

            except ImportError:
                logger.warning("feature_extractor not importable — using heuristic only")
            except Exception as e:
                logger.error("ML prediction error: %s", e)

        # 3. No model available — pure heuristic
        if rms >= self.HEURISTIC_TRIGGER_RMS:
            logger.info("Heuristic (no model): RMS=%.4f → crash", rms)
            return "crash", float(rms)

        return None, 0.0

    # ──────────────────────────────────────────────────────────────────────────
    # Cooldown guard
    # ──────────────────────────────────────────────────────────────────────────

    def _should_trigger_sos(self, bus_id: int, label: str, confidence: float) -> bool:
        """
        Return True only if:
          a. label is an emergency class (crash / glass_breaking / scream)
          b. Time since last SOS for this bus_id > SOS_COOLDOWN_SECONDS
        """
        if label not in ("crash", "glass_breaking", "scream",
                         "glass_break"):   # handle old 5-class label
            logger.debug("Non-emergency label=%s — skip SOS", label)
            return False

        now       = time.time()
        last_sent = self._last_alert.get(bus_id, 0.0)
        elapsed   = now - last_sent

        if elapsed < self.SOS_COOLDOWN_SECONDS:
            remaining = int(self.SOS_COOLDOWN_SECONDS - elapsed)
            logger.info("SOS cooldown active for bus %d — %ds remaining", bus_id, remaining)
            return False

        return True

    # ──────────────────────────────────────────────────────────────────────────
    # Post-impact silence check (advisory)
    # ──────────────────────────────────────────────────────────────────────────

    def _post_impact_silence_check(self) -> bool:
        """
        Capture one more 5-second chunk immediately after detection.
        Returns True if environment went quiet (RMS < POST_IMPACT_SILENCE_RMS).
        Advisory only — errors return True (send SOS anyway; better safe than sorry).
        """
        try:
            follow_up = self._capture_chunk()
            rms       = self._compute_rms(follow_up)
            quiet     = rms < self.POST_IMPACT_SILENCE_RMS
            logger.info("Post-impact silence check: RMS=%.4f  quiet=%s", rms, quiet)
            return quiet
        except Exception as e:
            logger.warning("Post-impact check failed: %s — treating as confirmed", e)
            return True   # fail-safe: still send SOS

    # ──────────────────────────────────────────────────────────────────────────
    # SOS dispatch
    # ──────────────────────────────────────────────────────────────────────────

    def _send_sos(self, bus_id: int, label: str, confidence: float, rms: float):
        """
        Call the existing trigger_sos() function inside the Flask app context
        and append a row to sos_audio_log.csv.
        """
        ts = datetime.now(timezone.utc).isoformat()
        logger.warning(
            "🚨 AUTO-SOS | bus=%d  label=%s  conf=%.3f  rms=%.4f  ts=%s",
            bus_id, label, confidence, rms, ts
        )

        # ── Call existing SOS pipeline ────────────────────────────────────────
        try:
            from services.sos_service import trigger_sos
            with self._app.app_context():
                result = trigger_sos(
                    bus_id     = bus_id,
                    alert_type = label,
                    confidence = round(confidence, 4),
                    audio_path = None,   # no file — captured in memory
                )
            logger.info("SOS triggered: alert_id=%s", result.get("alert_id"))
        except Exception as e:
            logger.error("trigger_sos() failed: %s", e)

        # ── Update cooldown tracker ───────────────────────────────────────────
        self._last_alert[bus_id] = time.time()

        # ── Append to CSV log ─────────────────────────────────────────────────
        try:
            with open(SOS_LOG_PATH, "a", newline="") as f:
                writer = csv.writer(f)
                writer.writerow([ts, bus_id, label, round(confidence, 4),
                                 round(rms, 5), "AUTO"])
        except Exception as e:
            logger.error("Failed to write sos_audio_log.csv: %s", e)

    # ──────────────────────────────────────────────────────────────────────────
    # Main loop
    # ──────────────────────────────────────────────────────────────────────────

    def run(self):
        """
        Infinite capture-classify-alert loop.
        Runs until the daemon thread is killed (Flask exits).
        """
        logger.info("AudioMonitor thread started (SR=%d  window=%ds)",
                    self.SAMPLE_RATE, self.AUDIO_WINDOW_SECONDS)

        # Verify sounddevice is available before entering loop
        try:
            import sounddevice as sd
            devices = sd.query_devices()
            logger.info("sounddevice OK — default input: %s",
                        sd.query_devices(kind="input").get("name", "unknown"))
        except Exception as e:
            logger.error(
                "AudioMonitor DISABLED: sounddevice unavailable (%s). "
                "Install sounddevice and ensure microphone access.", e
            )
            return   # Exit thread gracefully — Flask app continues normally

        # Determine bus_id: use DEFAULT_BUS_ID (can be extended to be dynamic)
        bus_id = DEFAULT_BUS_ID

        while True:
            try:
                # ── Capture ───────────────────────────────────────────────────
                audio = self._capture_chunk()
                rms   = self._compute_rms(audio)

                # ── Predict ───────────────────────────────────────────────────
                label, score = self._predict(audio)

                if label is None:
                    # Nothing detected — continue
                    continue

                logger.info("Detection: label=%s  score=%.3f  rms=%.4f  bus=%d",
                            label, score, rms, bus_id)

                # ── Cooldown check ────────────────────────────────────────────
                if not self._should_trigger_sos(bus_id, label, score):
                    continue

                # ── Post-impact silence check (advisory, async-friendly) ───────
                # Run in a sub-thread so we don't block the main capture loop
                confirmed_holder = [True]

                def _check():
                    confirmed_holder[0] = self._post_impact_silence_check()

                check_thread = threading.Thread(target=_check, daemon=True)
                check_thread.start()
                check_thread.join(timeout=self.AUDIO_WINDOW_SECONDS + 2)

                confirmed = confirmed_holder[0]

                if confirmed:
                    self._send_sos(bus_id, label, score, rms)
                else:
                    logger.info("Post-impact check: environment still noisy — "
                                "SOS not confirmed for bus %d", bus_id)

            except KeyboardInterrupt:
                logger.info("AudioMonitor: KeyboardInterrupt received — stopping")
                break
            except Exception as e:
                logger.error("AudioMonitor loop error: %s", e, exc_info=True)
                # Brief pause to avoid tight error loops
                time.sleep(2)

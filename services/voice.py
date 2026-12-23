import logging
import queue
import threading
from typing import Optional, Tuple

try:
    import numpy as np
except ImportError:
    np = None

try:
    import sounddevice as sd
except Exception:
    # sounddevice may raise OSError when PortAudio is missing on headless systems
    sd = None

try:
    import speech_recognition as sr
except ImportError:
    sr = None

try:
    import pyttsx3
except ImportError:
    pyttsx3 = None


class _TTSWorker:
    """Serializes pyttsx3 calls on a single background thread so HTTP requests don't block."""

    def __init__(self) -> None:
        self._queue: "queue.Queue[Tuple[str, int]]" = queue.Queue()
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()

    def enqueue(self, text: str, rate: int = 145) -> bool:
        if pyttsx3 is None or not text:
            return False
        self._ensure_started()
        self._queue.put((text, rate))
        return True

    def _ensure_started(self) -> None:
        with self._lock:
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(
                    target=self._run,
                    name="tts-worker",
                    daemon=True,
                )
                self._thread.start()

    def _run(self) -> None:
        while True:
            text, rate = self._queue.get()
            try:
                _speak_sync(text, rate=rate)
            except Exception as exc:
                logging.error("TTS background error: %s", exc)
            finally:
                self._queue.task_done()


_tts_worker = _TTSWorker()


def _speak_sync(text: str, rate: int = 145) -> None:
    if pyttsx3 is None:
        return
    engine = pyttsx3.init()
    try:
        engine.setProperty("rate", rate)
        voices = engine.getProperty("voices") or []
        if len(voices) > 1:
            engine.setProperty("voice", voices[1].id)
        elif voices:
            engine.setProperty("voice", voices[0].id)
        engine.say(text)
        engine.runAndWait()
    finally:
        try:
            engine.stop()
        except Exception:
            pass


def speak_async(text: str, rate: int = 145, enabled: bool = True) -> bool:
    """Queue text for non-blocking speech synthesis."""
    if not enabled or not text:
        return False
    return _tts_worker.enqueue(text, rate=rate)


def is_stt_available() -> bool:
    return sd is not None and np is not None and sr is not None


def record_audio(duration: int = 5, sample_rate: int = 44100):
    """Record mono audio from the default microphone."""
    if sd is None:
        logging.warning("Microphone recording unavailable: sounddevice/PortAudio not installed.")
        return None
    logging.info("Recording audio for %ss...", duration)
    try:
        recording = sd.rec(int(duration * sample_rate), samplerate=sample_rate, channels=1)
        sd.wait()
        return recording
    except Exception as exc:
        logging.error("Microphone error: %s", exc)
        return None


def listen_and_transcribe(
    duration: int = 5,
    sample_rate: int = 44100,
) -> Tuple[str, str, Optional[str]]:
    """
    Record audio and transcribe it.
    Tries Google Speech Recognition first, then falls back offline to PocketSphinx.
    Returns (text, engine_used, error_message).
    """
    if not is_stt_available():
        return (
            "",
            "none",
            "Server-side voice dependencies (sounddevice, numpy, SpeechRecognition) are not installed.",
        )

    recording = record_audio(duration=duration, sample_rate=sample_rate)
    if recording is None:
        return "", "none", "Unable to access microphone on the server."

    try:
        audio_bytes = np.int16(np.clip(recording, -1.0, 1.0) * 32767).flatten().tobytes()
        recognizer = sr.Recognizer()
        audio = sr.AudioData(audio_bytes, sample_rate, 2)
    except Exception as exc:
        logging.error("Audio processing failed: %s", exc)
        return "", "none", "Failed to process recorded audio."

    try:
        text = recognizer.recognize_google(audio)
        logging.info("Google STT recognized: %s", text)
        return text, "google", None
    except sr.UnknownValueError:
        logging.info("Google STT could not understand audio.")
        return "", "google", None
    except sr.RequestError:
        logging.warning("Google STT unavailable; falling back to offline PocketSphinx.")

    try:
        text = recognizer.recognize_sphinx(audio)
        logging.info("PocketSphinx STT recognized: %s", text)
        return text, "sphinx", None
    except sr.UnknownValueError:
        logging.info("PocketSphinx could not understand audio.")
        return "", "sphinx", None
    except Exception as exc:
        logging.error("Offline STT failed: %s", exc)
        return "", "none", "Speech recognition unavailable (online and offline)."

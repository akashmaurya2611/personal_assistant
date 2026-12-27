import logging
import queue
import threading

# Optional voice packages so the web app still runs on headless machines.
try:
    import numpy as np
except ImportError:
    np = None

try:
    import sounddevice as sd
except Exception:
    sd = None

try:
    import speech_recognition as sr
except ImportError:
    sr = None

try:
    import pyttsx3
except ImportError:
    pyttsx3 = None

_tts_queue: "queue.Queue[tuple[str, int]]" = queue.Queue()
_tts_thread: threading.Thread | None = None
_tts_lock = threading.Lock()


def _speak_now(text: str, rate: int) -> None:
    engine = pyttsx3.init()
    try:
        engine.setProperty("rate", rate)
        voices = engine.getProperty("voices") or []
        if voices:
            engine.setProperty("voice", voices[1 if len(voices) > 1 else 0].id)
        engine.say(text)
        engine.runAndWait()
    finally:
        try:
            engine.stop()
        except Exception:
            pass


def _tts_loop() -> None:
    while True:
        text, rate = _tts_queue.get()
        try:
            _speak_now(text, rate)
        except Exception as exc:
            logging.error("TTS error: %s", exc)
        finally:
            _tts_queue.task_done()


def speak_async(text: str, rate: int = 145, enabled: bool = True) -> bool:
    """Queue text to be spoken in a background thread."""
    global _tts_thread
    if not enabled or not text or pyttsx3 is None:
        return False
    with _tts_lock:
        if _tts_thread is None or not _tts_thread.is_alive():
            _tts_thread = threading.Thread(target=_tts_loop, name="tts-worker", daemon=True)
            _tts_thread.start()
    _tts_queue.put((text, rate))
    return True


def listen_and_transcribe(duration: int = 5, sample_rate: int = 44100) -> tuple[str, str, str | None]:
    """Record audio and transcribe via Google STT, falling back to offline PocketSphinx."""
    if sd is None or np is None or sr is None:
        return "", "none", "Voice dependencies are not installed."

    try:
        recording = sd.rec(int(duration * sample_rate), samplerate=sample_rate, channels=1)
        sd.wait()
        audio_bytes = np.int16(np.clip(recording, -1.0, 1.0) * 32767).flatten().tobytes()
        recognizer = sr.Recognizer()
        audio = sr.AudioData(audio_bytes, sample_rate, 2)
    except Exception as exc:
        logging.error("Audio capture error: %s", exc)
        return "", "none", "Unable to record audio on the server."

    # Try online Google recognition first.
    try:
        return recognizer.recognize_google(audio), "google", None
    except sr.UnknownValueError:
        return "", "google", None
    except sr.RequestError:
        logging.warning("Google STT unavailable; trying offline PocketSphinx.")

    # Offline fallback.
    try:
        return recognizer.recognize_sphinx(audio), "sphinx", None
    except sr.UnknownValueError:
        return "", "sphinx", None
    except Exception as exc:
        logging.error("Offline STT error: %s", exc)
        return "", "none", "Speech recognition unavailable."

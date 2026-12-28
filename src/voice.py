"""Voice I/O utilities providing Text-to-Speech (TTS) and Speech-to-Text (STT).

- TTS uses offline `pyttsx3` (Windows SAPI5 voices) when enabled.
- STT uses `SpeechRecognition` for microphone or WAV audio transcription.
- Gracefully falls back to text simulation when voice hardware/audio is unavailable.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from src.config import ENABLE_STT, ENABLE_TTS, TTS_RATE


class VoiceIO:
    """Wrapper around local TTS and STT engines with safe text fallbacks."""

    def __init__(self, enable_tts: bool = ENABLE_TTS, enable_stt: bool = ENABLE_STT, rate: int = TTS_RATE) -> None:
        self.enable_tts = enable_tts
        self.enable_stt = enable_stt
        self.rate = rate
        self._tts_engine = None
        if self.enable_tts:
            self._init_tts()

    def _init_tts(self) -> None:
        try:
            import pyttsx3

            engine = pyttsx3.init()
            engine.setProperty("rate", self.rate)
            self._tts_engine = engine
        except Exception as exc:
            print(f"[VoiceIO] TTS unavailable, continuing in text mode: {exc}")
            self._tts_engine = None

    def speak(self, text: str) -> bool:
        """Speak text aloud if TTS is enabled; returns True if audio was spoken."""
        if not self.enable_tts or self._tts_engine is None:
            return False
        try:
            self._tts_engine.say(text)
            self._tts_engine.runAndWait()
            return True
        except Exception as exc:
            print(f"[VoiceIO] TTS speak error: {exc}")
            return False

    def save_tts_wav(self, text: str, output_path: Path) -> bool:
        """Synthesize text directly to a WAV file (useful for demos or testing STT)."""
        try:
            import pyttsx3

            engine = pyttsx3.init()
            engine.setProperty("rate", self.rate)
            engine.save_to_file(text, str(output_path))
            engine.runAndWait()
            return output_path.exists()
        except Exception as exc:
            print(f"[VoiceIO] Could not save TTS WAV: {exc}")
            return False

    def listen_microphone(self, language: str = "en-IN", timeout: int = 6, phrase_time_limit: int = 12) -> Optional[str]:
        """Record from default microphone and transcribe using SpeechRecognition."""
        if not self.enable_stt:
            return None
        try:
            import speech_recognition as sr

            recognizer = sr.Recognizer()
            with sr.Microphone() as source:
                print(f"[VoiceIO] Listening ({language})... speak now.")
                recognizer.adjust_for_ambient_noise(source, duration=0.5)
                audio = recognizer.listen(source, timeout=timeout, phrase_time_limit=phrase_time_limit)
            return recognizer.recognize_google(audio, language=language)
        except Exception as exc:
            print(f"[VoiceIO] Mic STT unavailable ({exc}); please type your response.")
            return None

    def transcribe_file(self, audio_path: Path, language: str = "en-IN") -> Optional[str]:
        """Transcribe a WAV/AIFF/FLAC audio file to text."""
        try:
            import speech_recognition as sr

            recognizer = sr.Recognizer()
            with sr.AudioFile(str(audio_path)) as source:
                audio = recognizer.record(source)
            return recognizer.recognize_google(audio, language=language)
        except Exception as exc:
            print(f"[VoiceIO] File STT failed ({exc}).")
            return None

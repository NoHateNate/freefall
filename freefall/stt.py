"""Local speech-to-text. faster-whisper on CPU; no cloud calls."""

from __future__ import annotations

import tempfile
import wave
from pathlib import Path


class SpeechError(RuntimeError):
    pass


class LocalWhisper:
    def __init__(self, model_size: str = "base", device: str = "cpu") -> None:
        self.model_size = model_size
        self.device = device
        self._model = None

    def available(self) -> tuple[bool, str]:
        try:
            import faster_whisper  # noqa: F401
            import sounddevice  # noqa: F401
        except ImportError as exc:
            return False, f"Speech extras missing ({exc}). Typed commands still work."
        return True, f"local Whisper ({self.model_size}) ready"

    def _load(self):
        if self._model is None:
            try:
                from faster_whisper import WhisperModel
            except ImportError as exc:
                raise SpeechError("faster-whisper is not installed") from exc
            self._model = WhisperModel(self.model_size, device=self.device, compute_type="int8")
        return self._model

    def transcribe_wav(self, path: str | Path) -> str:
        model = self._load()
        segments, _info = model.transcribe(str(path), language="en", beam_size=1)
        text = " ".join(seg.text.strip() for seg in segments).strip()
        return text

    def record_seconds(self, seconds: float = 6.0, samplerate: int = 16000) -> Path:
        try:
            import numpy as np
            import sounddevice as sd
        except ImportError as exc:
            raise SpeechError("sounddevice/numpy not installed") from exc
        frames = int(seconds * samplerate)
        audio = sd.rec(frames, samplerate=samplerate, channels=1, dtype="int16")
        sd.wait()
        tmp = Path(tempfile.mkstemp(prefix="freefall-", suffix=".wav")[1])
        with wave.open(str(tmp), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(samplerate)
            wf.writeframes(np.asarray(audio).tobytes())
        return tmp

    def listen(self, seconds: float = 6.0) -> str:
        wav = self.record_seconds(seconds)
        try:
            return self.transcribe_wav(wav)
        finally:
            try:
                wav.unlink()
            except OSError:
                pass


class PushToTalkRecorder:
    """Hold-to-record helper used by the desktop UI."""

    def __init__(self, samplerate: int = 16000) -> None:
        self.samplerate = samplerate
        self._chunks: list = []
        self._stream = None

    def start(self) -> None:
        import sounddevice as sd

        self._chunks = []

        def callback(indata, frames, time_info, status):  # noqa: ARG001
            self._chunks.append(indata.copy())

        self._stream = sd.InputStream(
            samplerate=self.samplerate, channels=1, dtype="int16", callback=callback
        )
        self._stream.start()

    def stop_and_save(self) -> Path:
        import numpy as np

        if self._stream is not None:
            self._stream.stop()
            self._stream.close()
            self._stream = None
        tmp = Path(tempfile.mkstemp(prefix="freefall-ptt-", suffix=".wav")[1])
        if self._chunks:
            audio = np.concatenate(self._chunks, axis=0)
        else:
            import numpy as np

            audio = np.zeros((1, 1), dtype="int16")
        with wave.open(str(tmp), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(self.samplerate)
            wf.writeframes(audio.tobytes())
        return tmp

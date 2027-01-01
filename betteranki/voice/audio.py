"""Short utterances, with local silence detection before transcription."""

from array import array
from collections import deque
import io
import math
import re
import wave

from PyQt6.QtCore import Qt, QTimer

try:
    from PyQt6.QtCore import QMicrophonePermission
    from PyQt6.QtMultimedia import QAudioFormat, QAudioSource, QMediaDevices
except ImportError:
    QAudioSource = None
from aqt import mw
from aqt.sound import av_player

from .voice_input import VoiceInput

SAMPLES_PER_MS = 16
BYTES_PER_MS = 2 * SAMPLES_PER_MS
FRAME_BYTES = 20 * BYTES_PER_MS
PRE_ROLL = 200 * BYTES_PER_MS
MIN_SPEECH = 60 * SAMPLES_PER_MS
NORMAL_PAUSE = 1100 * SAMPLES_PER_MS


def encode(pcm):
    stream = io.BytesIO()
    with wave.open(stream, "wb") as file:
        file.setparams((1, 2, 16000, 0, "NONE", ""))
        file.writeframes(pcm)
    return stream.getvalue()


def normalized(text):
    return " ".join(re.findall(r"\w+", text.casefold()))


class Audio:
    def __init__(self, owner):
        self.owner = owner
        self.source = self.device = self.input = None
        self.watchdog = QTimer()
        self.watchdog.setSingleShot(True)
        self.watchdog.setInterval(3000)
        self.watchdog.timeout.connect(self.disconnected)
        self.pending = False
        self.paused = False
        self.levels = deque(maxlen=20)
        self.noise = None
        self.filter_state = (0.0, 0.0)
        self.reset()

    def reset(self):
        self.playback = False
        self.pcm = bytearray()
        self.remainder = b""
        self.silence = self.loud = 0
        self.peak = 0
        self.low = 32768
        self.detected = False
        self.ringing_only = True
        self.snapshot = None
        self.partial_at = 24000

    def start(self):
        if self.pending or self.source or self.input:
            return
        if QAudioSource is None:
            return self.owner.error("This Anki build lacks microphone support.")
        perm = QMicrophonePermission()
        state = mw.app.checkPermission(perm)
        if state == Qt.PermissionStatus.Undetermined:
            self.pending = True

            def ready(*_):
                self.pending = False
                if self.owner.listening():
                    self.start()

            mw.app.requestPermission(perm, ready)
            return
        if state == Qt.PermissionStatus.Denied:
            self.owner.error("Allow Anki to use the microphone in system settings.")
            return
        mic = QMediaDevices.defaultAudioInput()
        if mic.isNull():
            self.owner.error("No microphone found.")
            return
        # Use the same default device for wake detection and conversation.
        fmt = QAudioFormat()
        fmt.setChannelCount(1)
        fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
        fmt.setSampleRate(16000)
        if not mic.isFormatSupported(fmt):
            fmt = mic.preferredFormat()
        self.fmt = fmt
        self.source = QAudioSource(mic, fmt)
        self.device = self.source.start()
        if self.device is None:
            return self.disconnected()
        self.device.readyRead.connect(self.read)
        self.watchdog.start()

    def disconnected(self):
        # Try the other backend once. Never loop reopening a stalled engine.
        try_native = self.source is not None
        self.stop()
        if not self.owner.listening():
            return
        if try_native:
            self.input = VoiceInput.open(self.capture, self.disconnected)
            if self.input:
                self.watchdog.start()
                return
        self.owner.error("No audio from the microphone. Check the input device and reopen voice control.")

    def stop(self):
        self.watchdog.stop()
        self.levels.clear()
        self.noise = None
        self.filter_state = (0.0, 0.0)
        if self.input:
            self.input.stop()
            self.input = None
        if self.source:
            self.device = None
            self.source.stop()
            self.source.deleteLater()
            self.source = None
        self.reset()

    def read(self):
        if not self.device:
            return
        raw = bytes(self.device.readAll())
        fmt = self.fmt
        kind = fmt.sampleFormat()
        f = QAudioFormat.SampleFormat
        code = {f.Int16: "h", f.Float: "f", f.Int32: "i", f.UInt8: "B"}[kind]
        samples = array(code, raw)[:: fmt.channelCount()]
        if not samples:
            return
        if code != "h":
            scale = {"f": 32767, "i": 1 / 65536, "B": 256}[code]
            offset = 128 if code == "B" else 0
            samples = array("h", (max(-32768, min(32767, int((s - offset) * scale))) for s in samples))
        if fmt.sampleRate() != 16000:
            ratio = fmt.sampleRate() / 16000
            samples = array("h", (samples[int(n * ratio)] for n in range(int(len(samples) / ratio))))
        self.capture(samples.tobytes())

    def capture(self, raw):
        if not self.owner.check_visibility(capture=True):
            return
        # Quiet rooms still produce frames. Only a missing stream is a failure.
        if raw and (self.source or self.input):
            self.watchdog.start()
        # A device callback can split a 20 ms window anywhere in a short word.
        raw = self.remainder + raw
        end = len(raw) - len(raw) % FRAME_BYTES
        for offset in range(0, end, FRAME_BYTES):
            self.frame(raw[offset:offset + FRAME_BYTES])
        self.remainder = raw[end:]

    def filter_frame(self, raw):
        # Second-order Butterworth high-pass, 110 Hz at 16 kHz. Keep the
        # filter continuous across device callbacks and utterance boundaries.
        a, b = self.filter_state
        out = array("h")
        for sample in memoryview(raw).cast("h"):
            x = 0.9699168562 * sample
            y = x + a
            a = b - 2 * x + 1.9389285120 * y
            b = x - 0.9407389128 * y
            out.append(max(-32768, min(32767, int(y))))
        self.filter_state = a, b
        return out

    def frame(self, raw):
        samples = memoryview(raw).cast("h")
        level = sum(map(abs, samples)) / len(samples)
        # A sustained motor can start abruptly. Learn its level from a steady
        # 400 ms window, without training the gate on syllables or pauses.
        filtered = self.filter_frame(raw)
        residual = sum(map(abs, filtered)) / len(filtered)
        self.levels.append((level, residual))
        if len(self.levels) == self.levels.maxlen:
            original, cleaned = zip(*self.levels)
            if max(original) < 100:
                self.noise = None
            elif max(original) <= min(original) * 1.4 and max(cleaned) <= max(80, min(cleaned)) * 1.4:
                self.noise = sum(cleaned) / len(cleaned)
                if self.loud and not self.detected and not self.silence:
                    self.reset()
        if self.noise is not None:
            level = residual
            floor = max(80, self.noise)
            voiced = level > floor * 1.35
            raw = filtered.tobytes()
        else:
            voiced = level > 310
        # Card recordings must never be able to grade a card.
        if self.card_audio():
            if not self.owner.active or not self.owner.allowed("pause_audio"):
                self.reset()
                return
            if self.loud or voiced:
                self.playback = True
        elif voiced and self.owner.active and not self.playback:
            meter_samples = filtered if self.noise is not None else samples
            rms = math.sqrt(sum(x * x for x in meter_samples) / len(meter_samples))
            self.owner.panel.wave.feed(rms)

        if not self.loud:
            if not voiced:
                self.pcm.extend(raw)
                del self.pcm[:-PRE_ROLL]
                return
            self.pcm[:0] = bytes(PRE_ROLL - len(self.pcm))
            if self.owner.active:
                self.snapshot = self.owner.snapshot()
        self.pcm.extend(raw)
        if voiced:
            self.loud += len(samples)
            self.silence = 0
            self.peak = max(self.peak, level)
            self.low = min(self.low, level)
            # A clink can ring across several loud frames. Only suppress a
            # burst if every loud 20 ms frame crosses zero at a rate typical
            # of high ringing (1.8–6 kHz). Keep consonants with their vowel.
            if self.ringing_only:
                crossings = sum((a < 0) != (b < 0) for a, b in zip(samples, samples[1:]))
                self.ringing_only = 72 <= crossings <= 240
            if not self.ringing_only and not self.detected and self.loud >= MIN_SPEECH and self.peak > self.low * 1.4:
                self.detected = True
                if self.owner.active and not self.playback:
                    if self.owner.processing or (self.owner.pending and self.owner.pending["tool"] == "stats"):
                        self.owner.interrupt(keep_audio=True)
                    elif not self.owner.pending:
                        self.owner.panel.update_text("Listening")
        else:
            self.silence += len(samples)
        # End single words sooner in review. Keep room for pauses in longer requests.
        duration = len(self.pcm) - PRE_ROLL - 2 * self.silence
        short = duration <= 500 * BYTES_PER_MS
        if self.playback or not self.owner.active:
            pause = 450 * SAMPLES_PER_MS
        elif short and mw.state == "review":
            pause = 500 * SAMPLES_PER_MS
        else:
            pause = NORMAL_PAUSE
        if self.silence >= pause or len(self.pcm) > 960000:
            if not self.ringing_only and self.loud >= MIN_SPEECH:
                # Give recognizers context on both sides without waiting for more input.
                pcm = self.pcm
                if short:
                    tail = max(0, NORMAL_PAUSE - self.silence)
                    pcm = bytes(200 * BYTES_PER_MS) + pcm + bytes(2 * tail)
                self.owner.utterance(encode(pcm), self.snapshot, playback=self.playback)
            self.reset()
        elif (not self.ringing_only and not self.playback and self.owner.active
              and len(self.pcm) >= self.partial_at and not self.silence):
            self.partial_at = len(self.pcm) + 24000
            self.owner.preview(self.pcm)

    def has_player(self):
        return av_player.current_player is not None

    def toggle_pause(self, *_):
        self.paused = self.has_player() and not self.paused

    def playback_changed(self, *_):
        self.paused = False

    def card_audio(self):
        return not self.paused and (
            av_player.current_player
            or not av_player.queue_is_empty()
            or (mw.state == "review" and mw.web.page().recentlyAudible())
        )

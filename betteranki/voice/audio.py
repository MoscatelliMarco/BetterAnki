"""Short utterances, with local silence detection before transcription."""

from array import array
import io
import re
import time
import wave
from difflib import SequenceMatcher

from PyQt6.QtCore import QLocale, Qt, QTimer

try:
    from PyQt6.QtCore import QMicrophonePermission
    from PyQt6.QtMultimedia import QAudioFormat, QAudioSource, QMediaDevices
except ImportError:
    QAudioSource = None
try:
    from PyQt6.QtTextToSpeech import QTextToSpeech
except ImportError:
    QTextToSpeech = None
from aqt import mw
from aqt.sound import av_player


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
        self.source = self.device = self.tts = None
        self.pending = False
        self.paused = False
        self.queue = []
        self.spoken = ""
        self.last_sound = 0
        self.reset()

    def reset(self):
        self.playback = False
        self.pcm = bytearray()
        self.silence = self.loud = 0
        self.echo = ""
        self.snapshot = None
        self.partial_at = 24000

    def start(self):
        if self.pending or self.source:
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
            self.stop()
            self.owner.error("Could not start the microphone.")
            return
        self.device.readyRead.connect(self.read)

    def stop(self):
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
        # Keep wake detection off during playback. In an open session, limit
        # overlapping speech to audio controls so a recording cannot grade a card.
        if self.card_audio():
            if not self.owner.active or not self.owner.allowed("pause_audio"):
                self.reset()
                return
            self.playback = True
        if self.speaking():
            self.last_sound = time.monotonic()
        if time.monotonic() - self.last_sound < 0.55:
            self.echo = self.spoken
        self.pcm.extend(samples.tobytes())
        if sum(abs(n) for n in samples) > 310 * len(samples):
            if not self.loud and self.owner.active:
                self.snapshot = self.owner.snapshot()
            if (self.loud < 1200 <= self.loud + len(samples) and self.owner.active
                    and not (self.owner.processing or self.owner.pending or self.playback or self.echo)):
                self.owner.panel.update_text("Transcribing…")
            # New speech supersedes an unfinished request. Preserve its first syllables.
            if (self.loud < 3200 <= self.loud + len(samples) and self.owner.active
                    and self.owner.processing and not (self.playback or self.echo or self.owner.pending)):
                self.owner.interrupt(keep_audio=True)
            self.loud += len(samples)
            self.silence = 0
        else:
            self.silence += len(samples)
        if not self.loud:
            del self.pcm[:-6400]
        pause = 7200 if self.playback or not self.owner.active else 17600
        if self.silence >= pause or len(self.pcm) > 960000:
            if self.loud >= 1200:
                self.owner.utterance(encode(self.pcm), self.echo, self.snapshot, playback=self.playback)
            self.reset()
        elif not self.playback and self.owner.active and len(self.pcm) >= self.partial_at and not self.silence:
            self.partial_at = len(self.pcm) + 24000
            self.owner.preview(self.pcm, self.echo)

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

    def speaking(self):
        return self.tts is not None and self.tts.state() == QTextToSpeech.State.Speaking

    def engine(self):
        if self.tts is None:
            engines = [e for e in QTextToSpeech.availableEngines() if e != "mock"] if QTextToSpeech else []
            if not engines:
                raise ValueError("Install a system text-to-speech engine to read aloud.")
            self.tts = QTextToSpeech(engines[0])
            self.default_voice = self.tts.voice()
            self.tts.stateChanged.connect(self.speech_state)
        return self.tts

    def speech_state(self, state):
        if not self.owner.active or self.owner.dead:
            return
        panel = self.owner.panel
        if state == QTextToSpeech.State.Speaking and panel.status == "Listening":
            panel.update_text("Reading…")
        elif state != QTextToSpeech.State.Speaking and panel.status == "Reading…":
            panel.update_text("Listening")

    def _find_voice(self, tts, name):
        """Find a curated human voice across English locales on macOS."""
        locales = ("en_US", "en_AU", "en_IE", "en_GB", "en_IN", "en_ZA")
        if not name:
            tts.setLocale(QLocale("en_US"))
            for voice in tts.availableVoices():
                if voice.name() == "Samantha":
                    return voice
            return self.default_voice
        for tag in locales:
            tts.setLocale(QLocale(tag))
            for voice in tts.availableVoices():
                if voice.name() == name:
                    return voice
        tts.setLocale(QLocale("en_US"))
        for voice in tts.availableVoices():
            if voice.name() == name:
                return voice
        return self.default_voice

    def voices(self):
        """Return up to four curated voices (two female, two male); System default is Samantha."""
        preferred_female = ("Karen", "Moira", "Tessa", "Serena", "Kate", "Allison", "Ava", "Zoe")
        preferred_male = ("Daniel", "Rishi", "Oliver", "Tom", "Alex")
        locales = ("en_US", "en_AU", "en_IE", "en_GB", "en_IN", "en_ZA")
        try:
            tts = self.engine()
            original = tts.locale()
            found = {}
            for tag in locales:
                tts.setLocale(QLocale(tag))
                for voice in tts.availableVoices():
                    found.setdefault(voice.name(), voice)
            tts.setLocale(original)
        except ValueError:
            return []
        female = [n for n in preferred_female if n in found][:2]
        male = [n for n in preferred_male if n in found][:2]
        curated = female + male
        if curated:
            return curated
        # Non-macOS fallback: pick up to two female and two male non-novelty voices.
        novelty = {
            "albert", "bad news", "bahh", "bells", "boing", "bubbles", "cellos",
            "deranged", "fred", "good news", "hysterical", "jester", "junior", "kathy",
            "organ", "pipe organ", "princess", "ralph", "trinoids", "whisper",
            "wobble", "zarvox", "superstar", "eddy", "flo", "grandma", "grandpa",
            "reed", "rocko", "sandy", "shelley",
        }
        fb = []
        for name, voice in sorted(found.items()):
            base = name.split(" (", 1)[0].strip().lower()
            if name == "Samantha" or base in novelty or name.lower() in novelty:
                continue
            fb.append(name)
            if len(fb) == 4:
                break
        return fb

    def preview_voice(self, name):
        try:
            tts = self.engine()
            tts.stop()
            tts.setVoice(self._find_voice(tts, name))
            tts.say("The quick brown fox jumps over the lazy dog.")
        except ValueError as exc:
            raise ValueError(str(exc)) from None

    def interrupt(self):
        self.queue.clear()
        if self.tts:
            if self.speaking():
                self.last_sound = time.monotonic()
            self.tts.stop()

    def say(self, text):
        if not self.owner.active or not text:
            return
        self.queue.append(text)
        if len(self.queue) == 1:
            QTimer.singleShot(200, self.play)

    def play(self):
        if not self.queue or not self.owner.active:
            return
        if self.card_audio() or self.speaking():
            QTimer.singleShot(120, self.play)
            return
        try:
            tts = self.engine()
            name = self.owner.config.get("speaker")
            tts.setVoice(self._find_voice(tts, name))
            self.spoken = self.queue.pop(0)
            tts.say(self.spoken)
        except ValueError as exc:
            self.queue.clear()
            self.owner.error(str(exc))
        if self.queue:
            QTimer.singleShot(180, self.play)


def remove_echo(text, spoken):
    if not spoken:
        return text
    ref = normalized(spoken).split()
    tokens = list(re.finditer(r"\w+", text))
    heard = [word.group().casefold() for word in tokens]
    if not heard or set(heard) <= set(ref):
        return ""
    # A microphone can capture the end of a reply and the learner's
    # interruption in one utterance. Keep the new words after that overlap.
    overlap = SequenceMatcher(None, heard, ref, autojunk=False).find_longest_match()
    end = overlap.a + overlap.size
    if overlap.a == 0 and overlap.size >= 2:
        return text[tokens[end].start() :] if end < len(tokens) else ""
    if overlap.size >= 2 and overlap.size / len(heard) > 0.72:
        return ""
    if SequenceMatcher(None, normalized(text), normalized(spoken)).ratio() > 0.8:
        return ""
    return text

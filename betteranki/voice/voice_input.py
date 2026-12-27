"""Fallback microphone capture for packaged macOS builds."""

import ctypes
from pathlib import Path
import sys

from PyQt6.QtCore import QTimer


class VoiceInput:
    @classmethod
    def open(cls, receive, disconnected):
        path = Path(__file__).with_name("VoiceInput.dylib")
        if sys.platform != "darwin" or not path.is_file():
            return None
        try:
            library = ctypes.CDLL(str(path))
            library.ba_input_open.argtypes = []
            library.ba_input_open.restype = ctypes.c_void_p
            library.ba_input_read.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ssize_t]
            library.ba_input_read.restype = ctypes.c_ssize_t
            library.ba_input_close.argtypes = [ctypes.c_void_p]
            library.ba_input_close.restype = None
        except (OSError, AttributeError):
            return None
        handle = library.ba_input_open()
        return cls(library, handle, receive, disconnected) if handle else None

    def __init__(self, library, handle, receive, disconnected):
        self.library, self.handle = library, handle
        self.buffer = ctypes.create_string_buffer(32000)
        self.receive, self.disconnected = receive, disconnected
        self.timer = QTimer()
        self.timer.timeout.connect(self.poll)
        self.timer.start(30)

    def poll(self):
        if not self.handle:
            return
        count = self.library.ba_input_read(self.handle, self.buffer, len(self.buffer))
        if count < 0:
            self.disconnected()
        elif count:
            self.receive(self.buffer.raw[:count])

    def stop(self):
        self.timer.stop()
        if self.handle:
            self.library.ba_input_close(self.handle)
            self.handle = None

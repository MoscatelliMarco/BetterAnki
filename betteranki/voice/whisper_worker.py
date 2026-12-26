"""Private, reusable recognizer. Read one length-prefixed WAV at a time."""

import io
import json
import sys
import wave
import numpy as np
from pywhispercpp.model import Model

model, language, *rest = sys.argv[1:]
prompt = rest[0] if rest else ""
recognizer = Model(
    model,
    print_progress=False,
    print_realtime=False,
    print_timestamps=False,
    language=language or "auto",
    no_context=True,
    initial_prompt=prompt or None,
    carry_initial_prompt=bool(prompt),
)
print("ready", flush=True)
stream = sys.stdin.buffer
while size := stream.read(4):
    with wave.open(io.BytesIO(stream.read(int.from_bytes(size, "little"))), "rb") as wav:
        samples = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2").astype(np.float32) / 32768
    print(json.dumps(" ".join(s.text.strip() for s in recognizer.transcribe(samples))), flush=True)

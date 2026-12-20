"""Generate a study beat for the four climbing cuts. No audio samples required."""
import sys
import wave
from pathlib import Path

import numpy as np

RATE = 48000
FRAME = 1001  # samples per frame at 48000/1001 fps
BEAT = 26 * FRAME
LENGTH = 8 * BEAT


def score(index):
    rng = np.random.default_rng(850 + index)
    mix = np.zeros((LENGTH, 2))

    def sound(pos, seconds, decay, amp, hz=None, slide=0, pan=0, rise=False):
        start = round(BEAT * pos)
        count = min(round(RATE * seconds), LENGTH - start)
        t = np.arange(count) / RATE
        if hz is None:
            white = rng.normal(size=count)
            carrier = (white - np.roll(white, 1)) * 0.3
        else:
            carrier = np.sin(2 * np.pi * (t * hz + slide * .035 * (1 - np.exp(-t / .035))))
        env = np.exp(-decay * t) * np.minimum(1, t * 800) * np.minimum(1, (seconds - t) * 200)
        mono = amp * carrier * env
        mix[start:start+count] += (mono[::-1] if rise else mono)[:, None] * [1-pan, 1+pan]

    key = [110, 130.8128, 98, 146.8324][index]
    for beat in range(8):
        if beat in (0, 2, 3, 5, 6):
            sound(beat, .44, 9, .45 if beat != 3 else .66, 49, 115)
            sound(beat, .04, 110, .23)
        if beat in (1, 4, 7):
            sound(beat, .26, 19, .31, 170, 44)
            sound(beat+.009, .3, 18, .33)
        for i in (0, .5, .75) if beat in (2, 4, 6) else (0, .5):
            sound(beat+i, .09, 70, .15 if i else .08, pan=.26 if i else -.26)
    for pos, ratio in [(0, 1), (1.5, 1.5), (2, 2), (3, 1), (4.5, 3), (5, 2), (6, 1.5), (7, 1)]:
        for n, amp in enumerate([.19, .085, .041, .021], 1):
            sound(pos, .83, 4+n, amp, key * n * ratio, 3*n, (-1)**n * .23)
    # The seam in every excerpt is exactly three beats from its first frame.
    sound(2, BEAT / RATE, 6, .22, rise=True)
    sound(3, 1.05, 3.8, .18, key/2, 68)
    sound(3, .63, 8, .28, pan=-.17)
    mix[-3200:] *= np.linspace(1, 0, 3200)[:, None]
    return .88 * np.tanh(mix * 1.25)


def write(path, samples):
    with path.open("xb") as out, wave.open(out, "wb") as track:
        track.setparams((2, 2, RATE, 0, "NONE", ""))
        track.writeframes(np.rint(samples * 32767).astype("<i2").tobytes())


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    folder.mkdir(parents=True, exist_ok=True)
    parts = [score(i) for i in range(4)]
    for i, part in enumerate(parts, 1):
        write(folder / f"{i:02}.wav", part)
    write(folder / "climbing.wav", np.concatenate(parts))

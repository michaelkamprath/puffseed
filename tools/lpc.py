#!/usr/bin/env python3
"""Converts recordings to TMS5220 speech data, and back for listening.

Usage: lpc.py encode in.wav out.lpc    (out.lpc is raw binary)
       lpc.py decode in.lpc out.wav    (what the chip will sound like)
       lpc.py preview speech.min64x4 folder    (decode every phrase)

Only encode needs numpy. Its input is 16 bit mono at any sample rate. The
coefficient tables were read from decapped chips by the MAME project.

The tables and the class Voice are based on MAME, BSD-3-Clause, copyright
Frank Palazzolo, Aaron Giles, Jonathan Gevaryahu, Raphael Nabet, Couriersud,
Michael Zapf. The license is in LICENSES/MAME-BSD-3-Clause.txt.
"""

import array
import math
import os
import re
import sys
import wave

try:
    import numpy as np
except ImportError:
    np = None  # enough for decode and preview

RATE = 8000
FRAME = 200  # samples, 25 ms
ENERGY = (0, 1, 2, 3, 4, 6, 8, 11, 16, 23, 33, 47, 63, 85, 114)
STOP = 15
PITCH = (
    (0,)
    + tuple(range(15, 43))
    + (44, 46, 48, 50, 52, 53, 56, 58, 60, 62, 65, 68, 70, 72, 76, 78, 80)
    + (84, 86, 91, 94, 98, 101, 105, 109, 114, 118, 122, 127, 132, 137, 142)
    + (148, 153, 159)
)
K_BITS = (5, 5, 4, 4, 4, 4, 4, 3, 3, 3)
K_TABLES = [
    [int(value) for value in row.split()]
    for row in (
        "-501 -498 -497 -495 -493 -491 -488 -482 -478 -474 -469 -464 -459 "
        "-452 -445 -437 -412 -380 -339 -288 -227 -158 -81 -1 80 157 226 287 "
        "337 379 411 436",
        "-328 -303 -274 -244 -211 -175 -138 -99 -59 -18 24 64 105 143 180 "
        "215 248 278 306 331 354 374 392 408 422 435 445 455 463 470 476 506",
        "-441 -387 -333 -279 -225 -171 -117 -63 -9 45 98 152 206 260 314 368",
        "-328 -273 -217 -161 -106 -50 5 61 116 172 228 283 339 394 450 506",
        "-328 -282 -235 -189 -142 -96 -50 -3 43 90 136 182 229 275 322 368",
        "-256 -212 -168 -123 -79 -35 10 54 98 143 187 232 276 320 365 409",
        "-308 -260 -212 -164 -117 -69 -21 27 75 122 170 218 266 314 361 409",
        "-256 -161 -66 29 124 219 314 409",
        "-256 -176 -96 -15 65 146 226 307",
        "-205 -132 -59 14 87 160 234 307",
    )
]
CHIRP = (
    [0x00, 0x03, 0x0F, 0x28, 0x4C, 0x6C, 0x71, 0x50, 0x25, 0x26, 0x4C]
    + [0x44, 0x1A, 0x32, 0x3B, 0x13, 0x37, 0x1A, 0x25, 0x1F, 0x1D]
    + [0] * 31
)
INTERPOLATION = (0, 3, 3, 3, 2, 2, 1, 1)
PEAK = 2047  # the analog output clips above this

# encoder tuning
PRE_EMPHASIS = 0.5
VOICED = 0.45  # normalized autocorrelation needed for a voiced frame
BREATHY = 0.2  # the same next to a voiced frame, for the ends of vowels
HISS = 0.6  # part of the energy above 2 kHz that makes a frame a hiss (s, sh)
HISS_BOOST = 1.6  # louder, because the chip cannot make the highest part
QUIET = 0.012  # frames below this part of the loudest one are silence


class Voice:
    """The chip's synthesizer: excitation and lattice filter."""

    def __init__(self):
        self.energy = self.pitch = 0
        self.k = [0] * 10
        self.x = [0] * 10
        self.count = 0
        self.noise = 0x1FFF
        self.silent = True
        self.voiced = False

    def excitation(self):
        if self.voiced:
            return CHIRP[min(self.count, 51)]
        for _ in range(20):
            n = self.noise
            bit = (n >> 12 ^ n >> 3 ^ n >> 2 ^ n) & 1
            self.noise = (n << 1 | bit) & 0x1FFF
        return -0x40 if self.noise & 1 else 0x40

    def filter(self, value):
        x, k = self.x, self.k
        u = value
        steps = []
        for i in range(9, -1, -1):
            u -= k[i] * x[i] >> 9
            steps.append(u)
        steps.reverse()
        for i in range(9, 0, -1):
            x[i] = x[i - 1] + (k[i - 1] * steps[i - 1] >> 9)
        x[0] = u
        return u

    def frame(self, energy, pitch, k):
        """Speak one frame of table values, moving there in eight steps."""
        silent, voiced = energy == 0, pitch > 0
        jump = (
            self.silent != silent
            and self.silent
            or voiced != self.voiced
            and not silent
        )
        if silent:
            pitch, k = self.pitch, self.k
        out = []
        for shift in INTERPOLATION[1:] + INTERPOLATION[:1]:
            if shift == 0 or not jump:
                self.energy += energy - self.energy >> shift
                self.pitch += pitch - self.pitch >> shift
                self.k = [a + (b - a >> shift) for a, b in zip(self.k, k)]
            if shift == 0:
                self.silent = silent
                self.voiced = voiced if not silent else self.voiced
            for _ in range(FRAME // 8):
                value = self.energy * (self.excitation() << 6) >> 9
                out.append(self.filter(value))
                self.count += 1
                if self.count >= self.pitch:
                    self.count = 0
        return out


def decode(data):
    """Return the samples the chip produces for speech data."""
    bits = [byte >> i & 1 for byte in data for i in range(8)]
    position = 0

    def read(size):
        nonlocal position
        value = 0
        for bit in bits[position: position + size]:
            value = value << 1 | bit
        position += size
        return value

    voice, out = Voice(), []
    pitch, k = 0, [0] * 10
    while position + 4 <= len(bits):
        energy = read(4)
        if energy == STOP:
            break
        if energy:
            repeat = read(1)
            pitch = PITCH[read(6)]
            if not repeat:
                size = 10 if pitch else 4
                k = [int(K_TABLES[i][read(K_BITS[i])]) for i in range(size)]
                k += [0] * (10 - size)
            elif not pitch:
                k = k[:4] + [0] * 6
        out += voice.frame(ENERGY[energy], pitch, k)
    out += voice.frame(0, 0, k)
    return [max(-PEAK - 1, min(PEAK, value)) for value in out]


def reflection(samples):
    """Return the ten reflection coefficients of a windowed frame."""
    n = len(samples)
    r = [float(samples[: n - i] @ samples[i:]) for i in range(11)]
    error = r[0] * 1.0005 + 1e-9
    a, k = [1.0], []
    for i in range(1, 11):
        value = -sum(a[j] * r[i - j] for j in range(i)) / error
        k.append(value)
        a = a + [0.0]
        a = [a[j] + value * a[i - j] for j in range(i + 1)]
        error *= 1 - value * value
    return k


def find_pitches(samples, frames):
    """Return a pitch period and how periodic it is (0-1) per frame.

    Viterbi search: strong periodicity is good, jumps in pitch are bad.
    """
    spectrum = np.fft.rfft(samples)
    spectrum[np.fft.rfftfreq(len(samples), 1 / RATE) > 900] = 0
    low = np.pad(np.fft.irfft(spectrum, len(samples)), 400)
    lags = np.arange(25, 160)
    scores = np.zeros((frames, len(lags)))
    for i in range(frames):
        start = 400 + i * FRAME + FRAME // 2 - 160
        a = low[start: start + 320]
        for j, lag in enumerate(lags):
            half = lag // 2
            a = low[start - half: start - half + 320]
            b = low[start - half + lag: start - half + lag + 320]
            norm = np.sqrt((a @ a) * (b @ b)) + 1e-6
            scores[i, j] = a @ b / norm - lag * 0.0006
    logs = np.log2(lags)
    jump = 1.5 * np.abs(logs[:, None] - logs[None, :])
    best = scores[0].copy()
    back = []
    for i in range(1, frames):
        total = best[:, None] - jump
        back.append(total.argmax(axis=0))
        best = total.max(axis=0) + scores[i]
    path = [int(best.argmax())]
    for previous in reversed(back):
        path.append(int(previous[path[-1]]))
    path.reverse()
    return [(int(lags[j]), float(scores[i, j])) for i, j in enumerate(path)]


def find_voiced(samples, scores, levels):
    """Return for each frame whether it is voiced, or a long hiss.

    A hiss never is, however periodic it seems: spoken with a voice it
    becomes a loud buzz. A vowel stays voiced while it fades.
    """
    count = len(scores)
    hiss = []
    for i in range(count):
        frame = samples[i * FRAME:(i + 1) * FRAME] * np.hanning(FRAME)
        power = np.abs(np.fft.rfft(frame)) ** 2
        hiss.append(power[FRAME // 4:].sum() > HISS * (power.sum() + 1e-12))
    voiced = [s > VOICED and not h for s, h in zip(scores, hiss)]
    loud = 0.1 * max(levels)
    for order in (range(1, count), range(count - 2, -1, -1)):
        for i in order:
            fades = scores[i] > BREATHY and levels[i] > loud
            if voiced[i - order.step] and fades and not hiss[i]:
                voiced[i] = True
    # a single frame that differs from both neighbours is a mistake
    for i in range(1, count - 1):
        if voiced[i - 1] == voiced[i + 1] != voiced[i] and not hiss[i]:
            voiced[i] = voiced[i - 1]
    # a short one is the burst of a t: louder, it would sound like ch
    long = [
        hiss[i] and sum(hiss[max(0, i - 2):i + 3]) >= 3 for i in range(count)
    ]
    return voiced, long


def nearest(table, value):
    return int(np.abs(np.asarray(table) - value).argmin())


def gain(k, pitch):
    """Return the output level of the filter for an energy of one."""
    voice = Voice()
    voice.k, voice.energy, voice.pitch = k, 64, pitch or 50
    voice.voiced = pitch > 0
    out = []
    for _ in range(400):
        out.append(voice.filter(voice.energy * (voice.excitation() << 6) >> 9))
        voice.count = (voice.count + 1) % voice.pitch
    out = np.clip(np.array(out[100:], dtype=float), -30000, 30000)
    return max(np.sqrt(np.mean(out**2)), 1) / 64


def encode(samples, power=None):
    """Return the speech data for samples at 8 kHz.

    The power is that of the recording before the conversion to 8 kHz,
    which removes most of an s. It gives those sounds their loudness.
    """
    samples = np.asarray(samples, dtype=float)
    peak = np.abs(samples).max() + 1e-9
    samples = samples / peak
    frames = len(samples) // FRAME
    padded = np.pad(samples, 400)
    emphasized = np.append(0, padded[1:] - PRE_EMPHASIS * padded[:-1])
    pitches = find_pitches(samples, frames)
    window = np.hamming(320)
    levels = []
    for i in range(frames):
        start = 400 + i * FRAME
        levels.append(np.sqrt(np.mean(padded[start: start + FRAME] ** 2)))
    loudest = max(levels)
    scores = [score for _, score in pitches]
    voiced, hiss = find_voiced(samples, scores, levels)

    result = []
    for i in range(frames):
        level = levels[i]
        if power is not None and not voiced[i]:
            frame = power[i * FRAME:(i + 1) * FRAME]
            level = max(level, np.sqrt(np.mean(frame)) / peak)
            level *= HISS_BOOST if hiss[i] else 1
        if level < QUIET * loudest:
            result.append(None)
            continue
        start = 400 + i * FRAME + FRAME // 2 - 160
        k = reflection(emphasized[start: start + 320] * window)
        pitch = pitches[i][0] if voiced[i] else 0
        size = 10 if pitch else 4
        index = [nearest(K_TABLES[j], k[j] * 512) for j in range(size)]
        values = [int(K_TABLES[j][index[j]]) for j in range(size)]
        values += [0] * (10 - size)
        pitch_index = 0
        if pitch:
            pitch_index = 1 + nearest(PITCH[1:], pitch)
        level /= gain(values, PITCH[pitch_index])
        result.append((level, pitch_index, index))

    # the loudest frame sets the scale, then lower it until nothing clips
    scale = ENERGY[14] / max(f[0] for f in result if f)
    for _ in range(12):
        data = pack(result, scale)
        sound = np.abs(decode(data))
        if np.mean(sound >= PEAK) < 0.002:
            break
        scale *= 0.85
    return data


def pack(frames, scale):
    """Return frames of (level, pitch index, k indexes) as speech data."""
    bits = []

    def write(value, size):
        bits.extend(value >> i & 1 for i in range(size - 1, -1, -1))

    previous = None
    for frame in frames:
        energy = nearest(ENERGY, frame[0] * scale) if frame else 0
        write(energy, 4)
        if not energy:
            continue
        _, pitch, k = frame
        repeat = k == previous
        write(repeat, 1)
        write(pitch, 6)
        if not repeat:
            for value, size in zip(k, K_BITS):
                write(value, size)
        previous = k
    write(0, 4)
    write(STOP, 4)
    bits += [0] * (-len(bits) % 8)
    return bytes(
        sum(bit << i for i, bit in enumerate(bits[n: n + 8]))
        for n in range(0, len(bits), 8)
    )


def resonances(peaks):
    """Return the k indexes of a filter with peaks in its spectrum.

    The peaks are up to five (frequency, bandwidth) pairs in Hz.
    """
    a = [1.0]
    for frequency, width in peaks:
        radius = math.exp(-math.pi * width / RATE)
        turn = 2 * math.cos(2 * math.pi * frequency / RATE)
        pole = [1.0, -turn * radius, radius * radius]
        product = [0.0] * (len(a) + 2)
        for i, x in enumerate(a):
            for j, y in enumerate(pole):
                product[i + j] += x * y
        a = product
    k = []
    while len(a) > 1:  # from filter to reflection coefficients
        last = a[-1]
        k.insert(0, last)
        a = [
            (x - last * y) / (1 - last * last)
            for x, y in zip(a[:-1], reversed(a[1:]))
        ]
    k += [0.0] * (10 - len(k))
    return [nearest(table, value * 512) for table, value in zip(K_TABLES, k)]


def hiss(energies, peaks):
    """Return the data of a noise, without a recording.

    The energies are indexes of ENERGY, one per 25 ms. Two peaks at most.
    """
    index = resonances(peaks)[:4]
    return pack([(ENERGY[energy], 0, index) for energy in energies], 1)


def tune(notes, peaks):
    """Return the data of a melody, without a recording.

    The notes are (energy index, frequency) pairs, one per 25 ms. The chip
    reaches 533 Hz, and the higher the note, the fewer pitches it has.
    """
    index = resonances(peaks)
    frames = [
        (ENERGY[energy], 1 + nearest(PITCH[1:], RATE / frequency), index)
        for energy, frequency in notes
    ]
    return pack(frames, 1)


def clatter(steps, noise_peaks, tone_peaks):
    """Return the data of noises and tones in turn, without a recording.

    The steps are (energy index, frequency) pairs, one per 25 ms. A frequency
    of 0 is noise.
    """
    noise = resonances(noise_peaks)[:4]
    tone = resonances(tone_peaks)
    frames = []
    for energy, frequency in steps:
        if frequency:
            pitch = 1 + nearest(PITCH[1:], RATE / frequency)
            frames.append((ENERGY[energy], pitch, tone))
        else:
            frames.append((ENERGY[energy], 0, noise))
    return pack(frames, 1)


def read_wav(path):
    """Return the samples of a recording at 8 kHz, and its power.

    Silent ends are removed from both.
    """
    with wave.open(path) as file:
        assert file.getsampwidth() == 2, "16 bit samples only"
        data = np.frombuffer(file.readframes(file.getnframes()), "<i2")
        data = data[:: file.getnchannels()].astype(float)
        rate = file.getframerate()
    size = len(data) * RATE // rate
    total = np.append(0, np.cumsum(data**2))
    edges = np.arange(size + 1) * rate // RATE
    power = np.diff(total[edges]) / np.maximum(np.diff(edges), 1)
    spectrum = np.fft.rfft(data)[: size // 2 + 1]
    spectrum = np.pad(spectrum, (0, size // 2 + 1 - len(spectrum)))
    frequencies = np.arange(len(spectrum)) * RATE / size
    spectrum[frequencies < 60] = 0
    data = np.fft.irfft(spectrum, size)
    loud = np.flatnonzero(np.abs(data) > 0.02 * np.abs(data).max())
    keep = slice(max(0, loud[0] - 160), loud[-1] + 400)
    return data[keep], power[keep]


def write_wav(path, samples):
    with wave.open(path, "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(RATE)
        data = array.array("h", [int(value) * 15 for value in samples])
        if sys.byteorder == "big":
            data.byteswap()
        file.writeframes(data.tobytes())


def read_phrases(source):
    """Return the phrases in the game's speech data, by name."""
    with open(source) as file:
        text = file.read()
    phrases = {}
    for name, body in re.findall(
        r"^say_(\w+):(.*?)^say_\1_end:", text, re.M | re.S
    ):
        rows = re.findall(r"^\s*\.byte (.*)$", body, re.M)
        values = ",".join(rows).split(",")
        phrases[name] = bytes(int(value[1:], 16) for value in values)
    return phrases


def preview(source, folder):
    """Write a WAV file for each phrase in the game's speech data."""
    os.makedirs(folder, exist_ok=True)
    for name, data in read_phrases(source).items():
        path = os.path.join(folder, name + ".wav")
        write_wav(path, decode(data))
        print(path)


def main():
    if len(sys.argv) != 4 or sys.argv[1] not in (
        "encode",
        "decode",
        "preview",
    ):
        sys.exit(__doc__)
    _, command, source, target = sys.argv
    if command == "encode":
        with open(target, "wb") as file:
            file.write(encode(*read_wav(source)))
    elif command == "preview":
        preview(source, target)
    else:
        with open(source, "rb") as file:
            write_wav(target, decode(file.read()))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Studio's sound synthesizer as an MCP tool server (2026-12-07, the user's request after a game's 95-sound brief came out
wrong from MOSS-SoundEffect): game sounds made from a recipe, the way sfxr and ZzFX make them, rather than guessed by a
model trained on recordings of the world. A recipe is layers in time: tones that sweep, filtered noise, struck notes with a
mallet, bell, glass or wood timbre, plucked strings. The file comes out at the exact length asked, mono 16-bit WAV, with its
peak where asked, and the answer has a picture of its waveform and spectrum to check it by. With a scale, notes outside it
are named. Standard library only (ffmpeg only for the picture).

Tools: synth_spec (the recipe language, with examples) and synth_sound {path, seconds, layers, ...}. Files are written only
inside SYNTH_ROOTS (default ~/Projects); a file replaced goes to the project's trash.
"""
import array
import base64
import json
import math
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
import wave

PROTOCOL = "2025-06-18"
ROOTS = [os.path.realpath(os.path.expanduser(p)) for p in os.environ.get("SYNTH_ROOTS", "~/Projects").split(":") if p.strip()]
MAX_SECONDS = 30
MAX_LAYERS = 48
# samples the layers may make in all, partials and filters counted (2026-12-08, the user's review: a layer's length, start
# and note lengths were not limited, so one call could ask for hours of samples); 48 layers of a whole 30 s file at 44.1 kHz
# would be about 64 million, which pure Python takes minutes for
MAX_WORK = 24_000_000
RATES = (22050, 32000, 44100, 48000)


class Failure(Exception):
    pass


# ---------------------------------------------------------------- notes and scales

NAMES = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
SCALES = {"major": [0, 2, 4, 5, 7, 9, 11], "minor": [0, 2, 3, 5, 7, 8, 10], "major pentatonic": [0, 2, 4, 7, 9],
          "minor pentatonic": [0, 3, 5, 7, 10], "dorian": [0, 2, 3, 5, 7, 9, 10], "mixolydian": [0, 2, 4, 5, 7, 9, 10],
          "lydian": [0, 2, 4, 6, 7, 9, 11], "blues": [0, 3, 5, 6, 7, 10], "chromatic": list(range(12))}


def note_number(name):
    """MIDI number of a note name such as G4, C#5, Bb3."""
    s = str(name).strip()
    if not s or s[0].upper() not in NAMES:
        raise Failure(f"{name!r} is not a note (write it like G4, C#5 or Bb3)")
    n, i = NAMES[s[0].upper()], 1
    while i < len(s) and s[i] in "#b♯♭":
        n += 1 if s[i] in "#♯" else -1
        i += 1
    try:
        octave = int(s[i:])
    except ValueError:
        raise Failure(f"{name!r} needs an octave number (G4, not G)")
    return 12 * (octave + 1) + n


def frequency(value):
    """A frequency from a number (Hz) or a note name."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if not 10 <= value <= 20000:
            raise Failure(f"{value} Hz is outside 10 to 20000")
        return float(value)
    f = 440.0 * 2 ** ((note_number(value) - 69) / 12)
    if not 10 <= f <= 20000:
        raise Failure(f"{value!r} ({f:.1f} Hz) is outside 10 to 20000 Hz")
    return f


def number(value, what, lo, hi):
    """A finite number from lo to hi, or a Failure naming it."""
    try:
        x = float(value)
    except (TypeError, ValueError):
        raise Failure(f"{what} must be a number, not {value!r}")
    if not math.isfinite(x) or not lo <= x <= hi:
        raise Failure(f"{what} must be {lo:g} to {hi:g}, not {value!r}")
    return x


def scale_of(spec):
    """{"key": "G", "type": "major pentatonic"} or "G major pentatonic" -> (root pitch class, set of pitch classes, name)."""
    if not spec:
        return None
    if isinstance(spec, str):
        key, _, kind = spec.strip().partition(" ")
        spec = {"key": key, "type": kind or "major"}
    key, kind = str(spec.get("key", "")), str(spec.get("type", "major")).lower().strip()
    if kind not in SCALES:
        raise Failure(f"scale type {kind!r} is not known: {', '.join(SCALES)}")
    root = note_number(key + "4") % 12
    return root, {(root + x) % 12 for x in SCALES[kind]}, f"{key} {kind}"


# ---------------------------------------------------------------- building blocks

TIMBRES = {    # partial ratios, their loudness, and how long each rings against the note's length (modal synthesis)
    "marimba": ([1.0, 3.99, 10.65], [1.0, 0.25, 0.07], [1.0, 0.35, 0.12]),
    "xylophone": ([1.0, 3.0, 6.18], [1.0, 0.5, 0.2], [0.8, 0.35, 0.2]),
    "bell": ([1.0, 2.0, 2.76, 5.4, 8.93], [1.0, 0.6, 0.45, 0.25, 0.1], [1.0, 0.8, 0.6, 0.35, 0.2]),
    "glass": ([1.0, 2.32, 4.25, 6.63], [1.0, 0.45, 0.25, 0.12], [1.0, 0.7, 0.45, 0.3]),
    "wood": ([1.0, 2.57, 4.97, 7.4], [1.0, 0.5, 0.3, 0.15], [0.45, 0.25, 0.15, 0.1]),
    "kalimba": ([1.0, 5.93, 12.2], [1.0, 0.22, 0.05], [1.0, 0.3, 0.1]),
    "music box": ([1.0, 2.0, 3.0, 4.2], [1.0, 0.35, 0.15, 0.08], [1.0, 0.5, 0.3, 0.2]),
    "soft": ([1.0, 2.0], [1.0, 0.12], [1.0, 0.6]),
}
WAVES = ("sine", "triangle", "square", "saw", "pulse")


def osc(wave_name, phase, duty=0.5):
    p = phase % 1.0
    if wave_name == "sine":
        return math.sin(2 * math.pi * p)
    if wave_name == "triangle":
        return 4 * abs(p - 0.5) - 1
    if wave_name == "square":
        return 1.0 if p < 0.5 else -1.0
    if wave_name == "pulse":
        return 1.0 if p < duty else -1.0
    return 2 * p - 1                            # saw


def envelope(n, rate, env, length):
    """ADSR as a list of n gains; env may be {"attack", "decay", "sustain", "release"} in seconds (sustain a level 0-1).
    The default is percussive: a 2 ms attack, then a fall to silence over the layer's length."""
    env = env or {}
    a = max(0.0005, float(env.get("attack", 0.002)))
    d = float(env.get("decay", max(0.001, length - a)))
    s = max(0.0, min(1.0, float(env.get("sustain", 0.0))))
    r = float(env.get("release", 0.0 if "sustain" not in env else min(0.05, length * 0.2)))
    curve = str(env.get("curve", "exp"))
    out = []
    held_end = max(a + d, length - r)
    for i in range(n):
        t = i / rate
        if t < a:
            g = t / a
        elif t < a + d:
            x = (t - a) / max(d, 1e-6)
            g = s + (1 - s) * ((math.exp(-4.6 * x) - 0.01) / 0.99 if curve == "exp" else 1 - x)
        elif t < held_end:
            g = s
        else:
            x = (t - held_end) / max(r, 1e-6)
            g = s * max(0.0, 1 - x) if r else 0.0
        out.append(max(0.0, g))
    return out


def sweep_value(value, x):
    """A number, or [from, to] that moves over the layer (x from 0 to 1), exponentially."""
    if isinstance(value, (list, tuple)) and len(value) == 2:
        a, b = float(value[0]), float(value[1])
        return a * (b / a) ** x if a > 0 and b > 0 else a + (b - a) * x
    return float(value)


def biquad(samples, rate, kind, cutoff, q=0.707):
    """RBJ low/high/band-pass; cutoff may sweep ([from, to]), recomputed every 32 samples."""
    out = []
    x1 = x2 = y1 = y2 = 0.0
    n = len(samples)
    coeff = None
    for i, x in enumerate(samples):
        if i % 32 == 0:
            f = max(20.0, min(rate * 0.45, sweep_value(cutoff, i / max(1, n - 1))))
            w = 2 * math.pi * f / rate
            cw, alpha = math.cos(w), math.sin(w) / (2 * q)
            if kind == "lowpass":
                b0, b1, b2 = (1 - cw) / 2, 1 - cw, (1 - cw) / 2
            elif kind == "highpass":
                b0, b1, b2 = (1 + cw) / 2, -(1 + cw), (1 + cw) / 2
            else:                               # bandpass, constant peak
                b0, b1, b2 = alpha, 0.0, -alpha
            a0, a1, a2 = 1 + alpha, -2 * cw, 1 - alpha
            coeff = (b0 / a0, b1 / a0, b2 / a0, a1 / a0, a2 / a0)
        b0, b1, b2, a1, a2 = coeff
        y = b0 * x + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2
        x2, x1, y2, y1 = x1, x, y1, y
        out.append(y)
    return out


def filtered(samples, rate, layer):
    for kind in ("highpass", "lowpass", "bandpass"):
        if layer.get(kind) is not None:
            samples = biquad(samples, rate, kind, layer[kind], float(layer.get("q", 0.707)))
    return samples


def tone(layer, rate, limit=None):
    """One oscillator: a frequency or note, sweeping to `to`, with vibrato; at most `limit` samples of it (the file's end)."""
    length = float(layer["length"])
    n = max(1, int(length * rate))
    made = min(n, limit) if limit is not None else n
    f0 = frequency(layer.get("note", layer.get("freq", 440)))
    f1 = frequency(layer["to"]) if layer.get("to") is not None else f0
    wave_name = layer.get("wave", "sine")
    if wave_name not in WAVES:
        raise Failure(f"wave {wave_name!r} is not one of {', '.join(WAVES)}")
    vib = layer.get("vibrato") or {}
    vr, vd = float(vib.get("rate", 0)), abs(float(vib.get("depth", 0)))
    # depth in semitones (2026-12-07: Swift 1.5 wrote 8 and 10 when it was read as a share of the frequency, which swung the
    # pitch through zero); a number above 12 is taken as cents, as a model may write those
    vd = vd / 100 if vd > 12 else vd
    linear = layer.get("curve") == "linear"
    duty = float(layer.get("duty", 0.5))
    phase, out = 0.0, []
    for i in range(made):
        x = i / max(1, n - 1)
        f = (f0 + (f1 - f0) * x) if linear else f0 * (f1 / f0) ** x
        if vr and vd:
            f *= 2 ** (vd * math.sin(2 * math.pi * vr * i / rate) / 12)
        phase += f / rate
        out.append(osc(wave_name, phase, duty))
    return out


def noise(layer, rate, limit=None):
    length = float(layer["length"])
    n = max(1, int(length * rate))
    n = min(n, limit) if limit is not None else n
    rng = random.Random(layer.get("seed", 7))
    colour = layer.get("color", layer.get("colour", "white"))
    out, b = [], [0.0] * 3
    for _ in range(n):
        w = rng.uniform(-1, 1)
        if colour == "pink":             # Paul Kellet's economy filter
            b[0] = 0.99765 * b[0] + w * 0.0990460
            b[1] = 0.96300 * b[1] + w * 0.2965164
            b[2] = 0.57000 * b[2] + w * 1.0526913
            w = (b[0] + b[1] + b[2] + w * 0.1848) * 0.25
        elif colour == "brown":
            b[0] = max(-1.0, min(1.0, b[0] + w * 0.04))
            w = b[0] * 3
        out.append(w)
    return out


def struck(freq, length, rate, timbre, hardness=0.3, seed=1, limit=None):
    """A note struck with a mallet: its timbre's partials, each fading at its own pace, plus a short click (hardness)."""
    if timbre not in TIMBRES:
        raise Failure(f"timbre {timbre!r} is not one of {', '.join(TIMBRES)}")
    ratios, amps, decays = TIMBRES[timbre]
    n = max(1, int(length * rate))
    n = min(n, limit) if limit is not None else n
    out = [0.0] * n
    attack = int(0.0015 * rate) or 1
    for r, a, d in zip(ratios, amps, decays):
        f = freq * r
        if f >= rate * 0.45:
            continue
        tau = max(0.004, length * d * 0.32)
        w = 2 * math.pi * f / rate
        for i in range(n):
            out[i] += a * math.exp(-(i / rate) / tau) * math.sin(w * i) * min(1.0, i / attack)
    if hardness > 0:
        rng = random.Random(seed)
        click = int(0.004 * rate)
        for i in range(min(click, n)):
            out[i] += hardness * 0.6 * rng.uniform(-1, 1) * (1 - i / click) ** 2
    return out


def pluck(freq, length, rate, brightness=0.5, seed=3, limit=None):
    """Karplus-Strong: a plucked string; brightness 0 (soft, dull) to 1 (bright, long)."""
    n = max(1, int(length * rate))
    n = min(n, limit) if limit is not None else n
    period = max(2, int(round(rate / freq)))
    rng = random.Random(seed)
    buf = [rng.uniform(-1, 1) for _ in range(period)]
    b = max(0.0, min(1.0, brightness))
    keep = 0.990 + 0.009 * b                    # how much of each pass survives: longer rings when brighter
    out = []
    for i in range(n):
        j = i % period
        a, c = buf[j], buf[(j + 1) % period]
        out.append(a)
        buf[j] = keep * 0.5 * (a + c)            # the averaging that makes a string ring and darken
    return out


# ---------------------------------------------------------------- the recipe

def check_settings(layer, k, rate):
    """Every other number a layer may carry, checked before any sample is made, so a wrong value is a Failure that names it
    rather than a crash, a NaN or a filter that blows up (2026-12-08, the user's review). Returns the layer with them as
    numbers."""
    out, at = dict(layer), f"layer {k}"
    nyquist = rate / 2 - 1
    for name in ("highpass", "lowpass", "bandpass"):
        v = layer.get(name)
        if v is None:
            continue
        if isinstance(v, (list, tuple)):
            if len(v) != 2:
                raise Failure(f"{at}: {name} must be a frequency in Hz or [from, to]")
            out[name] = [number(x, f"{at}: {name}", 20, nyquist) for x in v]
        else:
            out[name] = number(v, f"{at}: {name}", 20, nyquist)
    if "q" in layer:
        out["q"] = number(layer["q"], f"{at}: q", 0.1, 30)
    if layer.get("vibrato") is not None:
        vib = layer["vibrato"]
        if not isinstance(vib, dict):
            raise Failure(f"{at}: vibrato must be {{rate, depth}}")
        out["vibrato"] = {"rate": number(vib.get("rate", 0), f"{at}: vibrato.rate", 0, 50),
                          "depth": number(vib.get("depth", 0), f"{at}: vibrato.depth", -1200, 1200)}
    if layer.get("envelope") is not None:
        env = layer["envelope"]
        if not isinstance(env, dict):
            raise Failure(f"{at}: envelope must be {{attack, decay, sustain, release}}")
        clean = {}
        for key in ("attack", "decay", "release"):
            if key in env:
                clean[key] = number(env[key], f"{at}: envelope.{key}", 0, MAX_SECONDS)
        if "sustain" in env:
            clean["sustain"] = number(env["sustain"], f"{at}: envelope.sustain", 0, 1)
        if "curve" in env:
            if env["curve"] not in ("exp", "linear"):
                raise Failure(f"{at}: envelope.curve must be exp or linear")
            clean["curve"] = env["curve"]
        out["envelope"] = clean
    for key, lo, hi in (("duty", 0.01, 0.99), ("brightness", 0, 1), ("hardness", 0, 2)):
        if key in layer:
            out[key] = number(layer[key], f"{at}: {key}", lo, hi)
    if "seed" in layer and (isinstance(layer["seed"], bool) or not isinstance(layer["seed"], int)):
        raise Failure(f"{at}: seed must be a whole number")
    if layer.get("wave") is not None and layer["wave"] not in WAVES:
        raise Failure(f"{at}: wave {layer['wave']!r} is not one of {', '.join(WAVES)}")
    colour = layer.get("color", layer.get("colour"))
    if colour is not None and colour not in ("white", "pink", "brown"):
        raise Failure(f"{at}: color {colour!r} is not white, pink or brown")
    timbre = layer.get("timbre")
    if timbre is not None and timbre != "pluck" and timbre not in TIMBRES:
        raise Failure(f"{at}: timbre {timbre!r} is not one of {', '.join(TIMBRES)} or pluck")
    for key in ("note", "freq", "to"):
        if layer.get(key) is not None:
            frequency(layer[key])                       # a Failure naming the value when it is not a pitch
    return out


def checked_layers(layers, seconds, rate, total):
    """The layers with start, length, volume and each note's start, length and volume checked as numbers before any sample is
    made, a missing length set to the rest of the file, and the work they ask for counted against MAX_WORK: samples past the
    file's end are never made, but a length may still be longer than the file (it sets how a note fades)."""
    out, work = [], 0
    for k, layer in enumerate(layers, 1):
        kind = layer.get("kind", "tone")
        if kind not in ("tone", "noise", "pluck", "notes", "note"):
            raise Failure(f"layer {k}: kind {kind!r} is not tone, noise, notes or pluck")
        layer = check_settings(layer, k, rate)
        start = number(layer.get("start", 0), f"layer {k}: start", 0, seconds)
        if start * rate >= total:
            raise Failure(f"layer {k}: start {start:g} is at or past the end of the {seconds:g} s file")
        layer = {**layer, "start": start, "volume": number(layer.get("volume", 1.0), f"layer {k}: volume", 0, 4)}
        filters = 1 + sum(layer.get(f) is not None for f in ("highpass", "lowpass", "bandpass"))
        if kind in ("notes", "note"):
            seq = layer.get("notes") or [layer.get("note")]
            if not isinstance(seq, list) or not seq or len(seq) > 64:
                raise Failure(f"layer {k}: notes must be a list of 1 to 64 note names")
            step = number(layer.get("step", 0.12), f"layer {k}: step", 0, seconds)
            times = layer.get("times")
            if times is None:
                times = [start + j * step for j in range(len(seq))]
            if not isinstance(times, list) or len(times) != len(seq):
                raise Failure(f"layer {k}: times must have one start per note")
            times = [number(t, f"layer {k}: times[{j}]", 0, seconds) for j, t in enumerate(times)]
            length = number(layer.get("length", 0.5), f"layer {k}: length", 0.001, MAX_SECONDS)
            vols = layer.get("volumes") or []
            if not isinstance(vols, list):
                raise Failure(f"layer {k}: volumes must be a list of numbers")
            vols = [number(vols[j], f"layer {k}: volumes[{j}]", 0, 4) if j < len(vols) else 1.0 for j in range(len(seq))]
            timbre = layer.get("timbre", "marimba")
            cost = 1 if timbre == "pluck" or layer.get("wave") else len(TIMBRES.get(timbre, ((),))[0])
            for name, t0 in zip(seq, times):
                if name not in (None, "", "rest"):
                    work += min(int(length * rate), max(0, total - int(t0 * rate))) * (cost + filters)
            layer = {**layer, "times": times, "length": length, "volumes": vols}
        else:
            length = number(layer.get("length", max(0.001, seconds - start)), f"layer {k}: length", 0.001, MAX_SECONDS)
            layer = {**layer, "length": length}
            work += min(int(length * rate), total - int(start * rate)) * (2 + filters)    # the sample and its envelope
        if work > MAX_WORK:
            raise Failure(f"the layers ask for too much work (over {MAX_WORK:,} samples by layer {k}): use fewer or shorter layers "
                          "or notes, or a lower sample_rate")
        out.append(layer)
    return out


def render(recipe):
    """The samples (floats) and notes about them."""
    rate = recipe.get("sample_rate", 44100)
    if isinstance(rate, bool) or rate not in RATES:
        raise Failure(f"sample_rate must be one of {RATES}")
    rate = int(rate)
    seconds = number(recipe.get("seconds", 0), "seconds", 0.01, MAX_SECONDS)
    layers = recipe.get("layers")
    if not isinstance(layers, list) or not 1 <= len(layers) <= MAX_LAYERS or not all(isinstance(x, dict) for x in layers):
        raise Failure(f"layers must be a list of 1 to {MAX_LAYERS} objects")
    total = int(round(seconds * rate))
    layers = checked_layers(layers, seconds, rate, total)
    mix = [0.0] * total
    scale = scale_of(recipe.get("scale"))
    off_scale, notes_played = [], []
    for k, layer in enumerate(layers, 1):
        kind = layer.get("kind", "tone")
        start, volume = layer["start"], layer["volume"]
        if kind in ("notes", "note"):
            seq = layer.get("notes") or [layer.get("note")]
            if not isinstance(seq, list) or not seq or len(seq) > 64:
                raise Failure(f"layer {k}: notes must be a list of 1 to 64 note names")
            times, note_len, vols = layer["times"], layer["length"], layer["volumes"]
            for j, (name, t0) in enumerate(zip(seq, times)):
                if name in (None, "", "rest"):
                    continue
                if scale and not isinstance(name, (int, float)) and note_number(name) % 12 not in scale[1]:
                    off_scale.append(str(name))
                notes_played.append(str(name))
                f = frequency(name)
                at = int(t0 * rate)
                room = total - at
                if layer.get("timbre") == "pluck":
                    part = pluck(f, note_len, rate, float(layer.get("brightness", 0.5)), seed=j + 3, limit=room)
                elif layer.get("wave"):
                    part = tone({**layer, "note": name, "length": note_len, "to": None}, rate, limit=room)
                    env = envelope(len(part), rate, layer.get("envelope"), note_len)
                    part = [a * b for a, b in zip(part, env)]
                else:
                    part = struck(f, note_len, rate, layer.get("timbre", "marimba"), float(layer.get("hardness", 0.3)), seed=j + 1,
                                  limit=room)
                part = filtered(part, rate, layer)
                g = volume * vols[j]
                for i, v in enumerate(part):
                    if 0 <= at + i < total:
                        mix[at + i] += g * v
            continue
        room = total - int(start * rate)
        if kind == "tone":
            part = tone(layer, rate, limit=room)
        elif kind == "noise":
            part = noise(layer, rate, limit=room)
        else:
            part = pluck(frequency(layer.get("note", layer.get("freq", 220))), float(layer["length"]), rate, float(layer.get("brightness", 0.5)),
                         limit=room)
        part = filtered(part, rate, layer)
        if kind != "pluck":
            env = envelope(len(part), rate, layer.get("envelope"), float(layer["length"]))
            part = [a * b for a, b in zip(part, env)]
        at = int(start * rate)
        for i, v in enumerate(part):
            if 0 <= at + i < total:
                mix[at + i] += volume * v
    # a few milliseconds of fade at both ends, so the cut never clicks
    fade = min(int(number(recipe.get("fade_ms", 3), "fade_ms", 0, 1000) / 1000 * rate), total // 4)
    for i in range(fade):
        g = i / fade
        mix[i] *= g
        mix[total - 1 - i] *= g
    peak = max((abs(v) for v in mix), default=0.0)
    if peak < 1e-6:
        raise Failure("the recipe makes silence (check the layers' start, length and volume)")
    target = 10 ** (number(recipe.get("peak_db", -1.0), "peak_db", -60, 0) / 20)
    mix = [v * target / peak for v in mix]
    rms = math.sqrt(sum(v * v for v in mix) / total)
    notes = {"rate": rate, "seconds": total / rate, "peak_db": round(20 * math.log10(target), 1),
             "rms_db": round(20 * math.log10(max(rms, 1e-9)), 1), "notes": notes_played,
             # silence before the first sound, 40 dB under the peak (2026-12-07: a model started its first layer at 0.15 s in
             # 23 of 285 files of a brief asking for a clean start, and said the starts were clean)
             "lead_ms": round(1000 * next((i for i, v in enumerate(mix) if abs(v) > target * 0.01), total) / rate, 1)}
    if scale:
        notes["scale"] = scale[2]
        notes["off_scale"] = off_scale
    return mix, rate, notes


# ---------------------------------------------------------------- files

def allowed(path):
    if not isinstance(path, str) or not path.lower().endswith(".wav"):
        raise Failure("path must be a full path ending in .wav")
    real = os.path.realpath(os.path.expanduser(path))
    if not any(real == r or real.startswith(r + os.sep) for r in ROOTS):
        raise Failure(f"{path} is outside the folders this tool may use: {', '.join(ROOTS)}")
    return real


def project_trash(path):
    """The trash of the project the file is in (an .eidoloom-data folder above it), or None."""
    d = os.path.dirname(path)
    while d and d != os.path.dirname(d):
        if any(os.path.isdir(os.path.join(d, name)) for name in (".eidoloom-data", ".strata-studio")):   # the second: its name until 2026-12-20
            return os.path.join(d, ".eidoloom-data", "trash", time.strftime("%Y%m%d-%H%M%S"))
        if any(d == r for r in ROOTS):
            break
        d = os.path.dirname(d)
    return None


def write(path, samples, rate):
    real = allowed(path)
    os.makedirs(os.path.dirname(real), exist_ok=True)
    if os.path.exists(real):
        trash = project_trash(real)
        if trash:
            os.makedirs(trash, exist_ok=True)
            shutil.move(real, os.path.join(trash, os.path.basename(real)))
    data = array.array("h", (max(-32767, min(32767, int(round(v * 32767)))) for v in samples))
    if sys.byteorder == "big":
        data.byteswap()
    tmp = real + ".part"
    with wave.open(tmp, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(data.tobytes())
    os.replace(tmp, real)
    return real


def picture(path):
    """Waveform over spectrum, as MCP image content, or None without ffmpeg."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return None
    graph = ("[0:a]asplit=2[a][b];[a]showwavespic=s=900x160:colors=0x4fc1c9:scale=lin[w];"
             "[b]showspectrumpic=s=900x240:legend=0:color=intensity:scale=log:fscale=log[s];[w][s]vstack[out]")
    with tempfile.TemporaryDirectory() as work:
        png = os.path.join(work, "sound.png")
        r = subprocess.run([ffmpeg, "-v", "error", "-nostdin", "-i", path, "-filter_complex", graph, "-map", "[out]", "-frames:v", "1", "-y", png],
                           capture_output=True, timeout=60)
        if r.returncode or not os.path.exists(png):
            return None
        return {"type": "image", "data": base64.b64encode(open(png, "rb").read()).decode(), "mimeType": "image/png"}


SPEC = """Synth recipes (synth_sound): {path, seconds, layers, scale?, peak_db?, sample_rate?, fade_ms?}

- seconds: the exact length of the file (0.01 to 30). Everything is cut or padded to it.
- peak_db: the loudest sample, default -1. Quiet, very frequent sounds: -10 to -6.
- scale: e.g. "G major pentatonic" (types: major, minor, major pentatonic, minor pentatonic, dorian, mixolydian, lydian,
  blues, chromatic). Notes outside it are named in the answer.
- Each layer has start (s), length (s, default: to the end), volume (0-1, default 1) and one kind:

  tone   {wave: sine|triangle|square|saw|pulse, note: "G5" or freq: 880, to: note or Hz (an exponential sweep, or
          curve: "linear"), vibrato: {rate: Hz (4-8 is a singer's), depth: semitones (0.1 subtle to 1 wide)}, duty (pulse)}
  noise  {color: white|pink|brown, seed}
  notes  {notes: ["G5", "B5", "D6"], step: 0.08 (or times: [...]), length: each note's ring (s), timbre: marimba|
          xylophone|bell|glass|wood|kalimba|music box|soft|pluck, hardness: 0-1 (the mallet's click), volumes: [...],
          or wave: ... with an envelope for synth notes}
  pluck  {note, brightness: 0-1}  (a plucked string)

- Any layer may have envelope {attack, decay, sustain (level 0-1), release, curve: exp|linear} (default: percussive, a
  2 ms attack then a fall over its length) and lowpass / highpass / bandpass in Hz, or [from, to] to sweep, with q.

Examples:
- A soft "pok" (0.08 s): {"seconds": 0.08, "peak_db": -8, "layers": [
    {"kind": "tone", "wave": "sine", "note": "D5", "to": "G4", "envelope": {"attack": 0.001, "decay": 0.07}},
    {"kind": "noise", "color": "pink", "length": 0.01, "volume": 0.3, "lowpass": 2500}]}
- A dry wooden tick: {"seconds": 0.08, "layers": [{"kind": "notes", "notes": ["B6"], "timbre": "wood", "length": 0.06, "hardness": 0.6}]}
- A reward chime in G major pentatonic: {"seconds": 1.2, "scale": "G major pentatonic", "layers": [
    {"kind": "notes", "notes": ["G5", "B5", "D6", "G6"], "step": 0.09, "length": 0.9, "timbre": "bell", "hardness": 0.2}]}
- A whoosh rising: {"seconds": 0.6, "layers": [{"kind": "noise", "color": "pink", "bandpass": [400, 3000], "q": 1.5,
    "envelope": {"attack": 0.3, "decay": 0.3}}]}

Check each result's picture: the waveform (top) shows the shape in time, the spectrum (bottom, low notes at the bottom)
shows the pitches. Layer several kinds for richer sounds (a struck note plus a short noise click; a tone sweep plus a
filtered whoosh).
"""

TOOLS = [
    {"name": "synth_spec", "description": "The recipe language of synth_sound, with examples. Read it once before the first recipe.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "synth_sound",
     "description": "Make a game or interface sound from a recipe and save it as a mono 16-bit WAV, exactly `seconds` long: "
                    "layers of tones that sweep, filtered noise, struck notes (marimba, xylophone, bell, glass, wood, "
                    "kalimba, music box) and plucked strings. The right tool for short, precise, musical or cartoon sounds: "
                    "clicks, pops, boops, chimes, jingles and fanfares in a given scale, sounds of an exact length. For "
                    "recorded-world textures (rain, slime, an explosion, a crowd) use make_sound instead. Returns the "
                    "levels, the notes played, notes outside the scale, and a picture of the waveform and spectrum.",
     "inputSchema": {"type": "object", "properties": {
         "path": {"type": "string", "description": "Full path of the .wav to write, inside the project"},
         "seconds": {"type": "number", "description": "The exact length, 0.01 to 30"},
         "layers": {"type": "array", "items": {"type": "object"}, "description": "The layers; see synth_spec"},
         "scale": {"type": "string", "description": "e.g. \"G major pentatonic\": notes outside it are named"},
         "peak_db": {"type": "number", "description": "The loudest sample in dB, default -1"},
         "sample_rate": {"type": "integer", "description": "44100 (default), 48000, 32000 or 22050"}},
         "required": ["path", "seconds", "layers"]}},
]


def synth_sound(args):
    samples, rate, notes = render(args)
    real = write(args.get("path"), samples, rate)
    lines = [f"Made {real}: {notes['seconds']:.3f} s, mono 16-bit {rate} Hz, peak {notes['peak_db']} dB, RMS {notes['rms_db']} dB."]
    if notes["notes"]:
        lines.append("Notes: " + " ".join(notes["notes"][:40]) + ("…" if len(notes["notes"]) > 40 else ""))
    if notes["lead_ms"] > 10:
        lines.append(f"Silence before the sound: {notes['lead_ms']} ms (a layer starts late); for a clean start, start the first layer at 0.")
    if notes.get("scale"):
        lines.append(f"Notes outside {notes['scale']}: " + (", ".join(sorted(set(notes["off_scale"]))) if notes["off_scale"] else "none"))
    content = [{"type": "text", "text": "\n".join(lines)}]
    pic = picture(real)
    if pic:
        content.append(pic)
    return content


def answer(msg_id, result=None, error=None):
    msg = {"jsonrpc": "2.0", "id": msg_id}
    msg.update({"error": error} if error else {"result": result})
    sys.stdout.write(json.dumps(msg) + "\n")
    sys.stdout.flush()


def main():
    for line in sys.stdin:
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        method, msg_id = msg.get("method"), msg.get("id")
        if msg_id is None:
            continue
        if method == "initialize":
            answer(msg_id, {"protocolVersion": PROTOCOL, "capabilities": {"tools": {}}, "serverInfo": {"name": "studio-synth", "version": "1.0"}})
        elif method == "ping":
            answer(msg_id, {})
        elif method == "tools/list":
            answer(msg_id, {"tools": TOOLS})
        elif method == "tools/call":
            params = msg.get("params") or {}
            name, args = params.get("name"), params.get("arguments") or {}
            try:
                if name == "synth_spec":
                    content = [{"type": "text", "text": SPEC}]
                elif name == "synth_sound":
                    content = synth_sound(args)
                else:
                    answer(msg_id, error={"code": -32602, "message": "unknown tool"})
                    continue
                answer(msg_id, {"content": content, "isError": False})
            except (Failure, ValueError, TypeError, KeyError) as exc:
                answer(msg_id, {"content": [{"type": "text", "text": f"Error: {exc}"}], "isError": True})
        else:
            answer(msg_id, error={"code": -32601, "message": "method not found"})


if __name__ == "__main__":
    main()

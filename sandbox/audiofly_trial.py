#!/usr/bin/env python3
"""AudioFly (iFlytek, Apache-2.0, ~/.local/opt/audiofly) on the same brief, without an agent: each sound's prompt is the
brief's style line and its "Create" text, the result is cut to the brief's length from its first sound, faded and written
as mono 44.1 kHz 16-bit WAV. Every checkpoint is loaded with weights_only=True (pickled files: never run their code).
Run with AudioFly's own Python (its venv borrows ComfyUI's ROCm PyTorch; xformers is a stand-in on PyTorch's attention):

    ~/.local/opt/audiofly/.venv/bin/python -I sandbox/audiofly_trial.py TRIAL_DIR [--steps 100] [--oneshot]
"""
import argparse
import functools
import json
import math
import os
import re
import sys
import time

AF = os.path.expanduser("~/.local/opt/audiofly/src")
ROW_RE = re.compile(r"^\|\s*([\w-]+)\s*\|\s*([\d.]+)\s*s\s*\|\s*(.+?)\s*\|\s*$")


def brief(path):
    text = open(path, encoding="utf-8").read()
    style = re.search(r"^> (.+)$", text, re.M)
    rows = [m.groups() for m in (ROW_RE.match(l.strip()) for l in text.splitlines()) if m and m.group(1) != "File"]
    return (style.group(1) if style else ""), [(n, float(t), re.sub(r"\*\*[^*]+\*\*\s*", "", c)) for n, t, c in rows]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("trial")
    p.add_argument("--steps", type=int, default=100)
    p.add_argument("--cfg", type=float, default=3.5)
    p.add_argument("--oneshot", action="store_true",
                   help="prompt each sound as one sound followed by silence, without the style line, and cut around its loudest "
                        "event (AudioFly always makes 10 s; with the style line it made a scene that filled them)")
    a = p.parse_args()
    trial = os.path.abspath(a.trial)
    out = os.path.join(trial, "work", "sfx", "out")
    os.makedirs(out, exist_ok=True)
    style, rows = brief(os.path.join(trial, "brief.md"))

    import numpy as np
    import soundfile
    import torch
    import yaml
    torch.load = functools.partial(torch.load, weights_only=True)      # the model's own loads too: data only, no code
    sys.path.insert(0, AF)
    os.chdir(AF)
    from ldm.utils.util import instantiate_from_config
    t0 = time.time()
    cfg = yaml.load(open("config/config.yaml"), Loader=yaml.FullLoader)
    model = instantiate_from_config(cfg["model"])
    state = torch.load("models/ldm/model.ckpt", map_location="cpu")
    missing, unexpected = model.load_state_dict(state.get("state_dict", state), strict=False)
    model = model.eval().cuda()
    load_s = time.time() - t0
    print(f"loaded in {load_s:.0f} s (missing {len(missing)}, unexpected {len(unexpected)} keys)", flush=True)
    rate = 44100
    made = []
    for name, target, create in rows:
        prompt = f"{create} Only this one sound, then silence." if a.oneshot else f"{create} {style}".strip()
        torch.manual_seed(7)
        t = time.time()
        tmp = os.path.join(trial, "work", "af_raw")
        with torch.no_grad():
            model.generate_sample(textlist=[prompt], name=name, cfg=a.cfg, ddim_steps=a.steps, outputdir=tmp,
                                  wav_sec=max(1, math.ceil(target + 0.3)))
        wav, sr = soundfile.read(os.path.join(tmp, name + ".wav"), always_2d=True)
        wav = wav.mean(axis=1)
        if sr != rate:
            idx = np.arange(0, len(wav) * rate / sr) * sr / rate
            wav = np.interp(idx, np.arange(len(wav)), wav)
        if a.oneshot:      # the loudest event: back from its peak to where it rises out of the quiet before it
            hop = int(0.01 * rate)
            env = np.array([np.sqrt(np.mean(wav[i:i + hop] ** 2)) for i in range(0, len(wav) - hop, hop)])
            top = int(np.argmax(env))
            floor = env[top] * 10 ** (-30 / 20)
            onset = top
            while onset > 0 and env[onset - 1] > floor:
                onset -= 1
            seg = wav[onset * hop:(top + 1) * hop]
            start = onset * hop + int(np.argmax(np.abs(seg) > 10 ** (-40 / 20) * max(np.abs(wav).max(), 1e-9)))
        else:
            start = int(np.argmax(np.abs(wav) > 10 ** (-40 / 20) * max(np.abs(wav).max(), 1e-9)))   # from its first sound
        n = int(round(target * rate))
        cut = wav[start:start + n]
        cut = np.pad(cut, (0, max(0, n - len(cut))))
        fade = min(int(0.005 * rate), n // 4)
        if fade:
            cut[:fade] *= np.linspace(0, 1, fade)
            cut[-fade:] *= np.linspace(1, 0, fade)
        peak = np.abs(cut).max()
        if peak > 0:
            cut = cut * (10 ** (-1 / 20) / peak)
        soundfile.write(os.path.join(out, name + ".wav"), cut, rate, subtype="PCM_16")
        made.append({"name": name, "seconds": round(time.time() - t, 1)})
        print(f"{name}: {made[-1]['seconds']} s", flush=True)
    json.dump({"model": "AudioFly (direct, no agent" + (", one sound then silence" if a.oneshot else "") + ")", "reason": "made", "minutes": round((time.time() - t0) / 60, 1),
               "load_s": round(load_s), "steps": a.steps, "per_sound": made, "tools": {"audiofly": len(made)}},
              open(os.path.join(trial, "result.json"), "w"), indent=1)


if __name__ == "__main__":
    main()

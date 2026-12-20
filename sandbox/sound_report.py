#!/usr/bin/env python3
"""Measures the sounds a sound trial made (sandbox/sound_trial.py) against their brief: length against the target, format,
a clean start, clipping, notes outside the scale (from the synthesizer's answers), copies, and which tool made each file.
Writes measure.json beside the trial, with each sound's spectrum picture and the audio as base64 for a report page, and
the same measures for older files given with --compare DIR (named <sound>_v1.wav or <sound>.wav).

    python3 sandbox/sound_report.py TRIAL_DIR [--compare OLD_WAV_DIR]
"""
import argparse
import base64
import hashlib
import json
import math
import os
import re
import shutil
import struct
import subprocess
import tempfile
import wave

ROW_RE = re.compile(r"^\|\s*([\w-]+)\s*\|\s*([\d.]+)\s*s\s*\|\s*(.+?)\s*\|\s*$")


def brief_rows(path):
    rows = []
    for line in open(path, encoding="utf-8"):
        m = ROW_RE.match(line.strip())
        if m and m.group(1) != "File":
            rows.append({"name": m.group(1), "target": float(m.group(2)), "create": m.group(3)})
    return rows


def measure(path):
    try:
        with wave.open(path) as w:
            ch, rate, width, n = w.getnchannels(), w.getframerate(), w.getsampwidth(), w.getnframes()
            raw = w.readframes(n)
    except (wave.Error, EOFError, OSError) as exc:
        return {"error": f"not a readable WAV ({exc})"}
    out = {"channels": ch, "rate": rate, "bits": 8 * width, "seconds": round(n / rate, 3) if rate else 0,
           "md5": hashlib.md5(raw).hexdigest()}
    if width != 2:
        return out
    vals = struct.unpack(f"<{len(raw) // 2}h", raw)[::ch]
    if not vals:
        return out
    peak = max(abs(v) for v in vals)
    rms = math.sqrt(sum(v * v for v in vals) / len(vals))
    out["peak_db"] = round(20 * math.log10(max(peak, 1) / 32767), 1)
    out["rms_db"] = round(20 * math.log10(max(rms, 1) / 32767), 1)
    out["clipped"] = sum(1 for v in vals if abs(v) >= 32700)
    gate = 32767 * 10 ** (-40 / 20)
    first = next((i for i, v in enumerate(vals) if abs(v) > gate), len(vals))
    out["lead_ms"] = round(1000 * first / rate, 1)
    return out


def picture(path):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return None
    graph = ("[0:a]asplit=2[a][b];[a]showwavespic=s=640x90:colors=0x4fc1c9:scale=lin[w];"
             "[b]showspectrumpic=s=640x150:legend=0:color=intensity:scale=log:fscale=log[s];[w][s]vstack[out]")
    with tempfile.TemporaryDirectory() as work:
        png = os.path.join(work, "p.png")
        jpg = os.path.join(work, "p.jpg")
        r = subprocess.run([ffmpeg, "-v", "error", "-nostdin", "-i", path, "-filter_complex", graph, "-map", "[out]", "-frames:v", "1", "-y", png],
                           capture_output=True, timeout=60)
        if r.returncode or not os.path.exists(png):
            return None
        subprocess.run([ffmpeg, "-v", "error", "-y", "-i", png, "-q:v", "4", jpg], capture_output=True, timeout=60)
        src = jpg if os.path.exists(jpg) else png
        return ("data:image/jpeg;base64," if src == jpg else "data:image/png;base64,") + base64.b64encode(open(src, "rb").read()).decode()


def audio_data(path):
    return "data:audio/wav;base64," + base64.b64encode(open(path, "rb").read()).decode()


def tool_of(events, path):
    """Which tool last wrote this file in the run, and the synthesizer's notes about it."""
    calls = {e.get("id"): e for e in events if e.get("type") == "tool_call"}
    made, notes = None, ""
    base = os.path.basename(path)
    for e in events:
        if e.get("type") != "tool_result":
            continue
        c = calls.get(e.get("id")) or {}
        args = c.get("args") if isinstance(c.get("args"), dict) else {}
        name = str(c.get("name", ""))
        paths = [args.get("path"), args.get("output")] + [s.get("path") for s in args.get("sounds") or [] if isinstance(s, dict)]
        cmd = str(args.get("command") or "")
        if any(p and os.path.basename(str(p)) == base for p in paths) or (base in cmd and name == "run"):
            made = name.split("__")[-1]
            if name.endswith("synth_sound"):
                m = re.search(r"Notes outside [^:]+: (.+)", str(e.get("output") or ""))
                notes = m.group(1).strip() if m and m.group(1).strip().lower() != "none" else ""
    return made, notes


def judge(m, target):
    """Reasons a file misses the brief's delivery rules (the brief's own rules: mono 44.1 kHz 16-bit, near the length,
    a clean start)."""
    if m.get("error"):
        return [m["error"]]
    why = []
    if (m["channels"], m["rate"], m["bits"]) != (1, 44100, 16):
        why.append(f"{m['channels']} channel(s), {m['rate']} Hz, {m['bits']}-bit, not mono 44.1 kHz 16-bit")
    if abs(m["seconds"] - target) > max(0.02, 0.1 * target):
        why.append(f"{m['seconds']} s against {target} s")
    if m.get("lead_ms", 0) > 15:
        why.append(f"{m['lead_ms']} ms of silence before the sound")
    if m.get("clipped", 0) > 3:
        why.append(f"{m['clipped']} clipped samples")
    return why


def main():
    p = argparse.ArgumentParser()
    p.add_argument("trial")
    p.add_argument("--compare")
    a = p.parse_args()
    trial = os.path.abspath(a.trial)
    rows = brief_rows(os.path.join(trial, "brief.md"))
    events = json.load(open(os.path.join(trial, "events.json"))) if os.path.exists(os.path.join(trial, "events.json")) else []
    outdir = os.path.join(trial, "work", "sfx", "out")
    found = {}
    for root, _, files in os.walk(os.path.join(trial, "work", "sfx")):
        if "/.strata-studio" in root or "/.eidoloom-data" in root:
            continue
        for f in files:
            if f.endswith(".wav"):
                found.setdefault(f[:-4], []).append(os.path.join(root, f))
    sounds, md5s = [], {}
    for r in rows:
        cands = found.get(r["name"], [])
        path = next((c for c in cands if os.path.dirname(c) == outdir), cands[0] if cands else None)
        item = {**r, "path": os.path.relpath(path, trial) if path else None}
        if path:
            m = measure(path)
            item.update(measure=m, tool=None, off_scale="")
            item["tool"], item["off_scale"] = tool_of(events, path)
            item["problems"] = judge(m, r["target"])
            if item["off_scale"]:
                item["problems"].append("notes outside G major pentatonic: " + item["off_scale"])
            item["picture"], item["audio"] = picture(path), audio_data(path)
            md5s.setdefault(m.get("md5"), []).append(r["name"])
        else:
            item["problems"] = ["no file made"]
        if a.compare:
            old = next((os.path.join(a.compare, n) for n in (f"{r['name']}_v1.wav", f"{r['name']}.wav") if os.path.exists(os.path.join(a.compare, n))), None)
            if old:
                om = measure(old)
                item["old"] = {"measure": om, "problems": judge(om, r["target"]), "picture": picture(old), "audio": audio_data(old),
                               "path": os.path.basename(old)}
        sounds.append(item)
    for names in md5s.values():
        if len(names) > 1:
            for s in sounds:
                if s["name"] in names:
                    s["problems"].append("identical to " + ", ".join(n for n in names if n != s["name"]))
    result = json.load(open(os.path.join(trial, "result.json"))) if os.path.exists(os.path.join(trial, "result.json")) else {}
    json.dump({"result": result, "sounds": sounds}, open(os.path.join(trial, "measure.json"), "w"), ensure_ascii=False)
    for s in sounds:
        m = s.get("measure") or {}
        print(f"{s['name']:15} {s['target']:5} → {m.get('seconds', '-'):6} {str(s.get('tool')):12} {'; '.join(s['problems']) or 'ok'}"
              + (f"   | old: {'; '.join(s['old']['problems']) or 'ok'}" if s.get("old") else ""))


if __name__ == "__main__":
    main()

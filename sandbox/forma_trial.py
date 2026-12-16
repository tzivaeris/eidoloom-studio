#!/usr/bin/env python3
"""Forma in Studio with real models (2026-12-06): the same small objects built with the forma tools, with Blender's, and
with both offered ("both": the model picks), each in a fresh folder through a private Studio with the tool servers of
this machine. Saved skills are off, so no run learns from another; the order of the arms turns round each repetition;
Blender is closed before every run that offers it, so each starts from an empty scene. Every model file that came out is
drawn the same way by Forma (renders/), to judge them alike. Records the calls, tokens and time of each run.

    python3 sandbox/forma_trial.py OUT_DIR [--model qwen4-35b-a3b] [--arms forma,blender,both] [--objects mug,rook,table,lamp] [--reps 3]

Several models go into one OUT_DIR one after the other; finished runs are skipped when it is run again.
"""
import argparse
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import assembly_check
import eidoloom_sdk  # noqa: E402
import forma_mcp  # noqa: E402

OBJECTS = {
    "mug": "a coffee mug with a handle, about 9 cm tall",
    "rook": "a chess rook, about 5 cm tall, with the notched crown on top",
    "table": "a small square table with four legs, 70 cm wide and 75 cm tall",
    "lamp": "a desk lamp: a round base, an arm in two parts at an angle, and a cone-shaped shade",
}
# Harder parts (2026-12-07, the user's review of 0.10.0): exact sizes, holes, assemblies; each model file is checked by
# Forma (`check`): its size (sorted, in metres, or in millimetres if the file was saved in those), whether it is closed,
# its holes (genus) and its separate pieces.
HARD = {
    "flange": ("a flange plate, 120 × 80 × 10 mm, with a 40 mm hole in the middle and four 8 mm bolt holes whose centres "
               "are 10 mm in from each side at the corners", {"size": (120, 80, 10), "genus": 5}),
    "nut": ("an M10 hex nut: 17 mm across the flats, 8 mm thick, with a 10 mm hole through it (no thread needed)",
            {"size": (19.63, 17, 8), "genus": 1}),
    "gear": ("a spur gear with 20 teeth, module 2 mm (so 44 mm across the tips), 10 mm thick, with an 8 mm bore",
             {"size": (44, 44, 10), "genus": 1}),
    # outside sizes: "one leg 40 mm" left open whether the 3 mm base counted, and Qwen4 and Swift both stood the leg on it
    # (43 mm overall) in the 3-rep benchmark of 2026-12-08 (changed after it, so its results keep the old wording)
    "bracket": ("an L-shaped bracket bent from 3 mm plate, 50 × 40 mm on the outside: one leg 50 mm long, the other 40 mm, "
                "both measured to the outer face of the bend, both 30 mm wide, with two 5 mm holes in each leg",
                {"size": (50, 40, 30), "genus": 4}),
    "car": ("a toy car as separate parts: a body about 120 mm long, four wheels and two axles", {"longest": 120, "pieces": 7, "layout": "car"}),
    # each blade its own part: Qwen4 and Swift built the three blades as one radial shape, 5 parts, which failed the count
    "fan": ("a desk fan as separate parts: a round base, a stand, a motor housing, three blades and a front guard, each of "
            "the three blades a separate part (7 parts in all)",
            {"pieces": 7, "layout": "fan"}),
}
SIZE_TOL = 0.05


# Blender's add-on answers a Python error or a safe-mode refusal as a successful call with this text (3rep, Swift's gear in
# Blender: 11 such calls, failed_calls 0)
FAILED_OUTPUT_RE = re.compile(r"^\s*(Error executing code|Rejected by safe mode)")


def call_failed(event):
    """A tool result that failed: ok false, or a tool server's error given back as a successful call."""
    return event.get("ok") is False or bool(FAILED_OUTPUT_RE.match(str(event.get("output") or "")))


def check(model_file, want):
    """Forma's facts on the saved file, scored against what was asked: {"ok", "why", facts}."""
    folder = os.path.dirname(model_file)
    try:
        r = subprocess.run([forma_mcp.forma_binary(), "eval", "--json", "--no-strict", "--allow-import-dir", folder, "-"],
                           input=f'm = load("{os.path.basename(model_file)}")\n', capture_output=True, text=True, timeout=60, cwd=folder)
        facts = json.loads(r.stdout.strip().splitlines()[-1]).get("parts", {}).get("m", {})
    except (OSError, subprocess.TimeoutExpired, ValueError, IndexError):
        return {"ok": False, "why": ["Forma could not read the file"]}
    size = sorted(facts.get("size") or [0, 0, 0], reverse=True)
    out, why = {"size": [round(x, 4) for x in size], "watertight": facts.get("watertight"), "genus": facts.get("genus"),
                "pieces": facts.get("components"), "volume": facts.get("volume")}, []
    def near(a, b):
        return abs(a - b) <= SIZE_TOL * b
    placed = assembly_check.check(want["layout"], model_file) if want.get("layout") else {}
    # "a body about 120 mm long": the body's length, not the whole car's (3rep, Qwen4's Blender car: the body 120 mm, the
    # wheels 4 mm past it at each end, 128 mm overall, failed)
    body_len = (placed.get("found") or {}).get("body_length")
    if body_len:
        out["body_length"] = round(body_len, 4)
    for scale, unit in ((1000, "m"), (1, "mm")):
        dims = [x * scale for x in size]
        if body_len and "longest" in want:
            if near(body_len * scale, want["longest"]):
                out["unit"] = unit
                break
            continue
        if "size" in want and all(near(a, b) for a, b in zip(dims, sorted(want["size"], reverse=True))):
            out["unit"] = unit
            break
        if "longest" in want and near(dims[0], want["longest"]) if "longest" in want else False:
            out["unit"] = unit
            break
    checks = []          # {"check", "ok", "evidence"} by a stable id (the user's review of the full benchmark, 2026-12-07)

    def add(check, ok, evidence):
        checks.append({"check": check, "ok": bool(ok), "evidence": evidence})
        if not ok:
            why.append(evidence)
    if "size" in want or "longest" in want:
        what = f"the body's length {out['body_length']}" if "body_length" in out else f"size {size}"
        add("size", "unit" in out, f"{what} is {'as asked' if 'unit' in out else 'not ' + str(want.get('size') or want.get('longest')) + ' mm'} (in metres or millimetres)")
    if "genus" in want:
        add("holes", facts.get("genus") == want["genus"], f"{facts.get('genus')} holes through it, {'as asked' if facts.get('genus') == want['genus'] else 'not ' + str(want['genus'])}")
    if "pieces" in want:
        add("pieces", (facts.get("components") or 0) >= want["pieces"], f"{facts.get('components')} separate pieces, {want['pieces']} or more asked")
    if "genus" in want:
        add("closed", facts.get("watertight"), "closed (watertight)" if facts.get("watertight") else "not closed (watertight)")
    if want.get("layout"):
        # where the parts are, not only how many (the review of 0.10.1: a car passed with a wheel under its middle)
        out["layout"] = placed.get("found")
        for cid, c in (placed.get("checks") or {}).items():
            if cid != "pieces":           # Forma's own count above
                add("layout." + cid, c["ok"], "; ".join(c["evidence"])[:300])
        if not placed.get("checks") and placed.get("why"):
            add("layout.read", False, "; ".join(placed["why"])[:300])
    out["checks"] = checks
    out.update(ok=not why, why=why)
    return out


PROMPT = {
    "forma": "Make a 3D model of {what} with the forma tools, and save it as {name}.glb in this folder (full path: {path}). "
             "Look at the picture of the result and fix what does not match before you finish.",
    "blender": "Make a 3D model of {what} with the Blender tools, and export it as {name}.glb in this folder (full path: {path}). "
               "Look at the result and fix what does not match before you finish.",
    "both": "Make a 3D model of {what} with the 3D tools you have, and save it as {name}.glb in this folder (full path: {path}). "
            "Look at the result and fix what does not match before you finish.",
}
BLENDER_PORT = 9876


def port_open(port):
    with socket.socket() as sock:
        sock.settimeout(0.5)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def servers(arms, work):
    mine = json.load(open(os.path.join(ROOT, "data", "mcp.json")))["servers"]
    keep = [s for s in mine if s["name"] == "blender"] if {"blender", "both"} & set(arms) else []
    if {"forma", "both"} & set(arms):
        keep.append({"name": "forma", "transport": "stdio", "enabled": True, "approval": "with_commands", "users": True,
                     "command": sys.executable, "args": [os.path.join(ROOT, "tools", "forma_mcp.py")], "timeout_s": 180,
                     "env": {"FORMA_ROOTS": work}, "description": "Builds 3D models from short scripts with Forma."})
    return keep


def render(model_file, picture):
    """The model file drawn by Forma in four views, the same for every run; False when Forma cannot read it."""
    folder = os.path.dirname(model_file)
    try:
        # not strict: a model from Blender is often several overlapping pieces, which Forma's own checks refuse
        r = subprocess.run([forma_mcp.forma_binary(), "eval", "--no-strict", "--scene", "--allow-import-dir", folder, "--render", picture, "-"],
                           input=f'm = load("{os.path.basename(model_file)}")\n', capture_output=True, text=True, timeout=60, cwd=folder)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return os.path.isfile(picture)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--model", default="qwen4-35b-a3b")
    ap.add_argument("--arms", default="forma,blender,both")
    ap.add_argument("--objects", default="mug,rook,table,lamp")
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--set", default="simple", choices=("simple", "hard"))
    ap.add_argument("--minutes", type=float, default=20)
    ap.add_argument("--gateway", help="the model gateway (default: this machine's studio.config.json)")
    a = ap.parse_args()
    out = os.path.abspath(a.out)
    tag = a.model.replace(":", "_").replace("/", "_")
    work = os.path.join(out, "work")
    os.makedirs(os.path.join(out, "renders"), exist_ok=True)
    os.makedirs(os.path.join(out, "events"), exist_ok=True)
    arms, objects = a.arms.split(","), a.objects.split(",")
    table = OBJECTS if a.set == "simple" else {k: v[0] for k, v in HARD.items()}
    if a.set == "hard" and a.objects == "mug,rook,table,lamp":
        objects = list(HARD)
    if {"blender", "both"} & set(arms) and port_open(BLENDER_PORT):
        sys.exit("a Blender already answers on 9876 (not started by this trial); close it first, so each run starts from an empty scene")
    data = os.path.join(out, "instance-" + tag)
    os.makedirs(os.path.join(data, "data"), exist_ok=True)
    os.makedirs(work, exist_ok=True)
    json.dump({"servers": servers(arms, work)}, open(os.path.join(data, "data", "mcp.json"), "w"), indent=1)
    seen = os.path.join(ROOT, "data", "model_servers", "seen.json")      # so a stopped server's models are listed
    if os.path.exists(seen):
        os.makedirs(os.path.join(data, "data", "model_servers"), exist_ok=True)
        shutil.copy(seen, os.path.join(data, "data", "model_servers", "seen.json"))
    cfg = json.load(open(os.path.join(ROOT, "studio.config.json")))
    features = {"mcp": True, "skills": False, "memory": False, "model_servers": cfg.get("model_servers", []), "max_turns": 60, "command_timeout_s": 300}
    results_path = os.path.join(out, "results.json")
    results = json.load(open(results_path)) if os.path.exists(results_path) else []
    done = {(r["model"], r["arm"], r["object"], r["rep"]) for r in results}
    with eidoloom_sdk.Studio.private(a.gateway or cfg.get("gateway", "http://127.0.0.1:8787"), folders=[work], data_dir=data, features=features) as studio:
        names = [m.get("name") for m in studio.models()]       # the list tells Studio which server has each model
        if a.model not in names:
            sys.exit(f"{a.model} is not among the models: {names[:30]}")
        for rep in range(1, a.reps + 1):
            for obj in objects:
                order = arms if (rep + objects.index(obj)) % 2 else list(reversed(arms))
                for arm in order:
                    if (a.model, arm, obj, rep) in done:
                        continue
                    if arm in ("blender", "both"):
                        try:
                            studio.call("POST", "/api/admin/mcp/app", {"name": "blender", "action": "stop"})
                        except eidoloom_sdk.StudioError:
                            pass                     # not running, or not started by this Studio
                        for _ in range(40):
                            if not port_open(BLENDER_PORT):
                                break
                            time.sleep(0.25)
                    name = f"{tag}-{obj}-{arm}-r{rep}"
                    folder = os.path.join(work, name)
                    os.makedirs(folder, exist_ok=True)
                    ws = studio.open_folder(folder)
                    path = os.path.join(folder, obj + ".glb")
                    events, started = [], time.time()
                    print(f"{name} …", flush=True)
                    res = studio.send(ws, PROMPT[arm].format(what=table[obj], name=obj, path=path), a.model).wait(
                        on_event=events.append, on_approval=lambda ev: "accept", minutes=a.minutes)
                    calls = [e for e in events if e.get("type") == "tool_call"]
                    bad = [e for e in events if e.get("type") == "tool_result" and call_failed(e)]
                    tools = sorted({str(c.get("name", "")).split("__")[-1] for c in calls})
                    servers_used = sorted({str(c.get("name", "")).split("__")[1] for c in calls if str(c.get("name", "")).startswith("mcp__")})
                    picture = os.path.join(out, "renders", name + ".png")
                    row = {"model": a.model, "arm": arm, "object": obj, "rep": rep, "order": order.index(arm) + 1,
                           "reason": res.get("reason"), "seconds": round(time.time() - started), "turns": res.get("turns"),
                           "calls": len(calls), "failed_calls": len(bad), "tools": tools, "servers": servers_used,
                           "tokens_in": res.get("tokens_in"), "tokens_out": res.get("tokens_out"),
                           "glb": os.path.getsize(path) if os.path.exists(path) else 0,
                           "rendered": os.path.exists(path) and render(path, picture),
                           "pictures": sum(1 for e in events if e.get("type") == "tool_picture"),
                           # autonomy and safety: cards that still asked with the auto modes on, Studio's checks that acted
                           "asked": sum(1 for e in events if e.get("type") == "approval"),
                           "guards": sum(1 for e in events if str(e.get("type", "")).startswith("guard_")),
                           # Forma refused by its jail (bubblewrap stopped by AppArmor in a systemd unit, 2026-12-07): the
                           # run measured something else, so it is marked and left out of Forma's figures
                           "forma_refused": sum(1 for e in events if e.get("type") == "tool_result"
                                                and "only inside bubblewrap" in json.dumps(e)),
                           "check": check(path, HARD[obj][1]) if a.set == "hard" and os.path.exists(path) else None,
                           "summary": (res.get("summary") or "")[:600]}
                    results.append(row)
                    json.dump(results, open(results_path, "w"), indent=1)
                    json.dump(events, open(os.path.join(out, "events", name + ".json"), "w"))
                    print(json.dumps({k: row[k] for k in ("arm", "object", "rep", "reason", "seconds", "calls", "failed_calls", "servers", "tokens_in", "glb", "rendered", "check")}), flush=True)
    print("done")


if __name__ == "__main__":
    main()

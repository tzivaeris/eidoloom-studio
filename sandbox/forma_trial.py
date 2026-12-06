#!/usr/bin/env python3
"""Forma in Studio with a real model (2026-12-06): the same small objects built with the forma tools and with Blender's,
each in a fresh folder through a private Studio, with the tool servers of this machine. Records whether a model file came
out, the calls, tokens and time, and copies each run's last picture beside its result.

    python3 sandbox/forma_trial.py OUT_DIR [--model qwen4-35b-a3b] [--arms forma,blender] [--objects mug,rook]
"""
import argparse
import base64
import glob
import json
import os
import shutil
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import eidoloom_sdk  # noqa: E402

OBJECTS = {
    "mug": "a coffee mug with a handle, about 9 cm tall",
    "rook": "a chess rook, about 5 cm tall, with the notched crown on top",
    "table": "a small square table with four legs, 70 cm wide and 75 cm tall",
    "lamp": "a desk lamp: a round base, an arm in two parts at an angle, and a cone-shaped shade",
}
PROMPT = {
    "forma": "Make a 3D model of {what} with the forma tools, and save it as {name}.glb in this folder (full path: {folder}/{name}.glb). "
             "Look at the picture of the result and fix what does not match before you finish.",
    "blender": "Make a 3D model of {what} with the Blender tools, and export it as {name}.glb in this folder (full path: {folder}/{name}.glb). "
               "Look at the result and fix what does not match before you finish.",
}


def servers(arms):
    mine = json.load(open(os.path.join(ROOT, "data", "mcp.json")))["servers"]
    keep = [s for s in mine if s["name"] == "blender"] if "blender" in arms else []
    if "forma" in arms:
        keep.append({"name": "forma", "transport": "stdio", "enabled": True, "approval": "with_commands", "users": True,
                     "command": sys.executable, "args": [os.path.join(ROOT, "tools", "forma_mcp.py")], "timeout_s": 180,
                     "env": {"FORMA_ROOTS": "{ROOTS}"}, "description": "Builds 3D models from short scripts with Forma."})
    return keep


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--model", default="qwen4-35b-a3b")
    ap.add_argument("--arms", default="forma,blender")
    ap.add_argument("--objects", default="mug,rook,table,lamp")
    ap.add_argument("--minutes", type=float, default=20)
    a = ap.parse_args()
    out = os.path.abspath(a.out)
    work = os.path.join(out, "work")
    os.makedirs(work, exist_ok=True)
    arms, objects = a.arms.split(","), a.objects.split(",")
    data = os.path.join(out, "instance")
    os.makedirs(os.path.join(data, "data"), exist_ok=True)
    seen = os.path.join(ROOT, "data", "model_servers", "seen.json")      # so a stopped server's models are listed
    if os.path.exists(seen):
        os.makedirs(os.path.join(data, "data", "model_servers"), exist_ok=True)
        shutil.copy(seen, os.path.join(data, "data", "model_servers", "seen.json"))
    specs = servers(arms)
    for s in specs:
        if s.get("env", {}).get("FORMA_ROOTS") == "{ROOTS}":
            s["env"]["FORMA_ROOTS"] = work
    json.dump({"servers": specs}, open(os.path.join(data, "data", "mcp.json"), "w"), indent=1)
    cfg = json.load(open(os.path.join(ROOT, "studio.config.json")))
    features = {"mcp": True, "model_servers": cfg.get("model_servers", []), "max_turns": 60, "command_timeout_s": 300}
    results_path = os.path.join(out, "results.json")
    results = json.load(open(results_path)) if os.path.exists(results_path) else []
    done = {(r["arm"], r["object"]) for r in results}
    with eidoloom_sdk.Studio.private(cfg.get("gateway", "http://127.0.0.1:8787"), folders=[work], data_dir=data, features=features) as studio:
        names = [m.get("name") for m in studio.models()]       # the list tells Studio which server has each model
        if a.model not in names:
            sys.exit(f"{a.model} is not among the models: {names[:20]}")
        for obj in objects:
            for arm in arms:
                if (arm, obj) in done:
                    continue
                folder = os.path.join(work, f"{obj}-{arm}")
                os.makedirs(folder, exist_ok=True)
                ws = studio.open_folder(folder)
                text = PROMPT[arm].format(what=OBJECTS[obj], name=obj, folder=folder)
                events, started = [], time.time()
                print(f"{obj} / {arm} …", flush=True)
                res = studio.send(ws, text, a.model).wait(on_event=events.append, on_approval=lambda ev: "accept", minutes=a.minutes)
                calls = [e for e in events if e.get("type") == "tool_call"]
                bad = [e for e in events if e.get("type") == "tool_result" and e.get("ok") is False]
                model_file = os.path.join(folder, obj + ".glb")
                shots = [e for e in events if e.get("type") == "tool_picture"]
                row = {"arm": arm, "object": obj, "reason": res.get("reason"), "seconds": round(time.time() - started),
                       "turns": res.get("turns"), "calls": len(calls), "failed_calls": len(bad),
                       "tools": sorted({str(c.get("name", "")).split("__")[-1] for c in calls}),
                       "tokens_in": res.get("tokens_in"), "tokens_out": res.get("tokens_out"),
                       "glb": os.path.getsize(model_file) if os.path.exists(model_file) else 0, "pictures": len(shots),
                       "summary": (res.get("summary") or "")[:600]}
                pics = sorted(glob.glob(os.path.join(data, "data", "attachments", "*", "*")), key=os.path.getmtime)
                if shots and pics:
                    shutil.copy(pics[-1], os.path.join(out, f"{obj}-{arm}-last{os.path.splitext(pics[-1])[1]}"))
                results.append(row)
                json.dump(results, open(results_path, "w"), indent=1)
                json.dump(events, open(os.path.join(out, f"{obj}-{arm}-events.json"), "w"))
                print(json.dumps(row)[:400], flush=True)
    print("done")


if __name__ == "__main__":
    main()

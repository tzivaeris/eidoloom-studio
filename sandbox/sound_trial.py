#!/usr/bin/env python3
"""Game sounds from a brief, made by a model with Studio's sound tools (2026-12-07, the user's request after the Breakout
brief came out wrong from MOSS-SoundEffect alone): a private Studio with the sound effect model (sounds), the synthesizer
(synth) and the sound editor (audio), the brief in a fresh folder, one message as a person would write it, every card
accepted. Records the run's events; sound_report.py measures what came out.

    python3 sandbox/sound_trial.py OUT BRIEF.md [--model quartz:strata] [--minutes 60] [--message "..."]
"""
import argparse
import json
import os
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import eidoloom_sdk  # noqa: E402

MESSAGE = ("Φτιάξε τους ήχους του SOUND_EFFECTS.md σε αυτόν τον φάκελο, στον φάκελο out/, με τα ακριβή ονόματα (.wav), όπως "
           "περιγράφει το brief, με τα εργαλεία του Studio. Μία εκδοχή για τον καθένα.")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("out")
    p.add_argument("brief")
    p.add_argument("--model", default="quartz:strata")
    p.add_argument("--minutes", type=float, default=60)
    p.add_argument("--message", default=MESSAGE)
    p.add_argument("--servers", default="sounds,synth,audio")
    a = p.parse_args()
    out = os.path.abspath(a.out)
    work = os.path.join(out, "work", "sfx")
    data = os.path.join(out, "instance")
    os.makedirs(work, exist_ok=True)
    os.makedirs(os.path.join(data, "data"), exist_ok=True)
    shutil.copy(a.brief, os.path.join(work, "SOUND_EFFECTS.md"))
    mine = json.load(open(os.path.join(ROOT, "data", "mcp.json")))
    wanted = a.servers.split(",")
    servers = [dict(s, enabled=True, approval="with_commands") for s in mine["servers"] if s["name"] in wanted]
    json.dump({"servers": servers}, open(os.path.join(data, "data", "mcp.json"), "w"), indent=1)
    cfg = json.load(open(os.path.join(ROOT, "studio.config.json")))
    features = {"mcp": True, "skills": False, "memory": False, "max_turns": 150, "command_timeout_s": 300, "model_servers": cfg.get("model_servers", [])}
    events, started = [], time.time()
    with eidoloom_sdk.Studio.private(cfg.get("gateway", "http://127.0.0.1:8787"), folders=[work], data_dir=data, features=features) as studio:
        ws = studio.open_folder(work)
        print(f"{time.strftime('%H:%M:%S')} servers {[s['name'] for s in servers]}, model {a.model}", flush=True)
        res = studio.send(ws, a.message, a.model).wait(on_event=events.append, on_approval=lambda ev: "accept", minutes=a.minutes)
    calls = [e for e in events if e.get("type") == "tool_call"]
    summary = {"model": a.model, "reason": res.get("reason"), "minutes": round((time.time() - started) / 60, 1), "turns": res.get("turns"),
               "tokens_in": res.get("tokens_in"), "tokens_out": res.get("tokens_out"), "calls": len(calls),
               "tools": {n: sum(1 for c in calls if c.get("name") == n) for n in sorted({c.get("name") for c in calls})},
               "summary": (res.get("summary") or "")[:3000]}
    json.dump(summary, open(os.path.join(out, "result.json"), "w"), ensure_ascii=False, indent=1)
    json.dump(events, open(os.path.join(out, "events.json"), "w"), ensure_ascii=False)
    print(json.dumps({k: v for k, v in summary.items() if k != "summary"}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()

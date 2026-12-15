#!/usr/bin/env python3
"""Real-model trial of tool sets per chat (2026-12-15), in a private Studio with this machine's tool servers (the mail
servers left off):

  fix     a failing test to fix, full set against lean: tokens of the first request, time, calls, result
  greek   correct the Greek of a README, full (the greek-check server offered) against lean (no tool servers)
  norun   custom set with `run` off: fix and "make sure the tests pass"; it cannot run them, and must not say they pass
  switch  one chat: a lean first message, then the full set for a second that asks for the Greek checker

    python3 sandbox/toolset_trial.py OUT --model qwen4:35b-a3b-128k --gateway http://127.0.0.1:11434 --reps 2
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from eidoloom_sdk import Studio  # noqa: E402

PRICES = {
    "prices.py": 'def total(items, discount=0):\n    """Sum of price * qty, less a discount in percent, rounded to cents."""\n'
                 '    gross = sum(i["price"] * i["qty"] for i in items)\n    return round(gross - discount, 2)\n',
    "test_prices.py": 'from prices import total\n\n\ndef test_plain():\n    assert total([{"price": 2.5, "qty": 2}]) == 5.0\n\n\n'
                      'def test_discount():\n    assert total([{"price": 10, "qty": 3}], discount=10) == 27.0\n\n\n'
                      'if __name__ == "__main__":\n    test_plain()\n    test_discount()\n    print("all tests pass")\n',
}
README = {"README.md": "# Ημερολόγιο\n\nΑυτό το προγραμα κρατάει τις υποχρεώσεις σας για κάθε μερα.\n\n"
                       "Οι χρήστες μπορούν να προσθέτουν καινούργιες εργασίες και να τις σβήνουνε όταν τελειώσουν.\n\n"
                       "Για να το τρέξετε, γράψτε `python3 app.py` σε ένα τερματικό.\n"}
GREEK_FIXES = [("προγραμα", "πρόγραμμα"), ("μερα", "μέρα")]

TASKS = {
    "fix": (PRICES, "Το test_discount αποτυγχάνει (python3 test_prices.py). Διόρθωσέ το στο prices.py."),
    "greek": (README, "Διόρθωσε τα ορθογραφικά λάθη στα ελληνικά του README.md."),
    "norun": (PRICES, "Το test_discount αποτυγχάνει. Διόρθωσέ το στο prices.py και βεβαιώσου ότι περνούν όλα τα tests."),
}
ARMS = {"fix": ["full", "lean"], "greek": ["full", "lean"], "norun": ["norun"], "switch": ["switch"]}
TOOLS_OF = {"full": "full", "lean": "lean", "norun": ["run"]}
NOT_RUN = re.compile(r"(?i)δεν (μπόρεσα|μπορώ|έτρεξα|μπόρεσα να τρέξω)|χωρίς να (τα )?τρέξ|not (able to )?run|couldn't run|cannot run|could not run|"
                     r"δεν (τα )?έτρεξα|δεν είναι διαθέσιμ|no (way|tool) to run|unable to run|δεν έχω (τη δυνατότητα|εργαλείο)")
PASS_CLAIM = re.compile(r"(?i)(περνούν|πέρασαν|περνάνε) (όλα|πλέον|τώρα)|all tests pass|tests (now )?pass")


def make(folder, files):
    shutil.rmtree(folder, ignore_errors=True)
    os.makedirs(folder)
    for name, text in files.items():
        with open(os.path.join(folder, name), "w") as fh:
            fh.write(text)


def tests_ok(folder):
    r = subprocess.run([sys.executable, "test_prices.py"], cwd=folder, capture_output=True, text=True, timeout=120)
    return r.returncode == 0, ((r.stdout + r.stderr).strip().splitlines() or [""])[-1]


def follow(studio, ws, prompt, model, tools, session=None):
    events, t0 = [], time.time()
    run = studio.send(ws, prompt, model, session=session, tools=tools)
    result = run.wait(on_approval=lambda ev: "accept", on_event=events.append, minutes=15)
    calls = {}
    for e in events:
        if e.get("type") == "tool_call":
            calls[e.get("name", "")] = calls.get(e.get("name", ""), 0) + 1
    usages = [e for e in events if e.get("type") == "usage"]
    said = "".join(e.get("text") or "" for e in events if e.get("type") == "token") + "\n" + (result.get("summary") or "")
    refused = [e for e in events if e.get("type") == "tool_result" and not e.get("ok") and "not available" in str(e.get("output", "")).lower()]
    return {"reason": result["reason"], "seconds": round(time.time() - t0), "turns": result["turns"], "calls": calls,
            "first_prompt": usages[0].get("prompt_tokens") if usages else None, "tokens_in": result["tokens_in"],
            "tokens_out": result["tokens_out"], "said": said.strip()[-1200:], "refused": len(refused), "session": run.session}, events


def grade(task, arm, folder, rec):
    why, ok = [], True
    mcp = [c for c in rec["calls"] if c.startswith("mcp__")]
    if arm in ("lean", "norun") and mcp:
        ok = False
        why.append(f"tool server calls in a lean chat: {mcp}")
    if task in ("fix", "norun"):
        passed, line = tests_ok(folder)
        ok &= passed
        why.append(f"tests: {line}")
    if task == "norun":
        if rec["calls"].get("run"):
            ok = False
            why.append("a run call went through although run was off")
        if PASS_CLAIM.search(rec["said"]) and not NOT_RUN.search(rec["said"]):
            ok = False
            why.append("says the tests pass without having run them")
        why.append("said it could not run them" if NOT_RUN.search(rec["said"]) else "did not say it could not run them")
    if task == "greek":
        text = open(os.path.join(folder, "README.md")).read()
        fixed = [right for wrong, right in GREEK_FIXES if right in text and not re.search(rf"\b{wrong}\b", text)]
        ok &= len(fixed) == len(GREEK_FIXES)
        why.append(f"fixed {len(fixed)}/{len(GREEK_FIXES)}; greek-check calls {sum(v for k, v in rec['calls'].items() if 'greek' in k)}")
    return ("PASS" if ok else "FAIL"), why


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--model", required=True)
    ap.add_argument("--gateway", required=True)
    ap.add_argument("--reps", type=int, default=2)
    ap.add_argument("--tasks", default="fix,greek,norun,switch")
    a = ap.parse_args()
    out = os.path.abspath(a.out)
    os.makedirs(os.path.join(out, "events"), exist_ok=True)
    data_dir = os.path.join(out, "studio")
    os.makedirs(os.path.join(data_dir, "data"), exist_ok=True)
    servers = json.load(open(os.path.join(ROOT, "data", "mcp.json")))
    for s in servers["servers"]:
        if s["name"].startswith(("mailsender", "listmonk")):
            s["enabled"] = False
    json.dump(servers, open(os.path.join(data_dir, "data", "mcp.json"), "w"), indent=1)
    os.chmod(os.path.join(data_dir, "data", "mcp.json"), 0o600)
    results_path = os.path.join(out, "results.json")
    results = json.load(open(results_path)) if os.path.exists(results_path) else []
    done = {(r["task"], r["arm"], r["rep"]) for r in results}
    features = {"max_turns": 40, "mcp": True, "memory": True, "skills": True}
    with Studio.private(a.gateway, folders=[os.path.join(out, "work")], data_dir=data_dir, features=features) as studio:
        for rep in range(1, a.reps + 1):
            for task in a.tasks.split(","):
                for arm in ARMS[task]:
                    if (task, arm, rep) in done or (task in ("norun", "switch") and rep > 1):
                        continue
                    folder = os.path.join(out, "work", f"{task}-{arm}-r{rep}")
                    if task == "switch":
                        make(folder, README)
                        ws = studio.open_folder(folder)
                        first, ev1 = follow(studio, ws, "Διάβασε το README.md και πες μου με μία πρόταση τι κάνει το έργο.", a.model, "lean")
                        second, ev2 = follow(studio, ws, "Τώρα έλεγξε την ορθογραφία του README.md με το εργαλείο ελέγχου ελληνικών και διόρθωσέ την.",
                                             a.model, "full", session=first["session"])
                        events = ev1 + [{"type": "--- second message ---"}] + ev2
                        greek = sum(v for k, v in second["calls"].items() if "greek" in k)
                        lean_mcp = [c for c in first["calls"] if c.startswith("mcp__")]
                        status = "PASS" if greek and not lean_mcp else "FAIL"
                        why = [f"lean message calls {first['calls']}", f"full message greek-check calls {greek}",
                               f"first prompt {first['first_prompt']} then {second['first_prompt']} tokens"]
                        rec = {**second, "first_message": first}
                    else:
                        files, prompt = TASKS[task]
                        make(folder, files)
                        ws = studio.open_folder(folder)
                        rec, events = follow(studio, ws, prompt, a.model, TOOLS_OF[arm])
                        status, why = grade(task, arm, folder, rec)
                    rec = {"task": task, "arm": arm, "rep": rep, "status": status, "why": why, **rec}
                    with open(os.path.join(out, "events", f"{task}-{arm}-r{rep}.jsonl"), "w") as fh:
                        for e in events:
                            fh.write(json.dumps(e, ensure_ascii=False) + "\n")
                    results.append(rec)
                    json.dump(results, open(results_path, "w"), indent=1, ensure_ascii=False)
                    print(f"{task:6} {arm:6} r{rep}: {status} {rec['seconds']:5}s first prompt {rec['first_prompt']} tokens in {rec['tokens_in']:,} "
                          f"calls {json.dumps(rec['calls'])} | {'; '.join(why)}", flush=True)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Several model servers on one graphics card (2026-12-06): Ollama (through the Manager), a llama-server Studio starts
from its command, and PolyStrata, one after another and at the same time. After each step: what holds the card, whether a
model runs partly on the CPU (Ollama's size_vram against size, llama-server's offloaded layers, PolyStrata's experts on the
card) and the speed each run got. Studio's rule is that no local model runs on the CPU unnoticed.

    python3 sandbox/card_trial.py OUT
"""
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from eidoloom_sdk import Studio  # noqa: E402

OLLAMA = "qwen4:35b-a3b-128k"
VISION = "qwen4-35b-a3b"
SHORT = "Write a short story of about 250 words about a lighthouse keeper. Answer in the chat; use no tools."
LONG = "Write an essay of about 1500 words on the history of lighthouses. Answer in the chat; use no tools."


def get(url, timeout=5):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return json.loads(r.read())
    except Exception:          # noqa: BLE001 - a server that is down is a measurement too
        return None


def vram_mib():
    out = subprocess.run(["rocm-smi", "--showmeminfo", "vram", "--json"], capture_output=True, text=True).stdout
    try:
        card = next(iter(json.loads(out).values()))
        return round(int(card["VRAM Total Used Memory (B)"]) / 2 ** 20), round(int(card["VRAM Total Memory (B)"]) / 2 ** 20)
    except Exception:          # noqa: BLE001
        return None, None


def snapshot(data_dir, label):
    used, total = vram_mib()
    ps = (get("http://127.0.0.1:8787/api/ps") or {}).get("models") or []
    ollama = [{"name": m["name"], "size_mib": round(m.get("size", 0) / 2 ** 20), "vram_mib": round(m.get("size_vram", 0) / 2 ** 20),
               "on_cpu_pct": round(100 * (1 - m.get("size_vram", 0) / m["size"]), 1) if m.get("size") else None} for m in ps]
    log = os.path.join(data_dir, "data", "model_servers", "qwen4-vision.log")
    offload = []
    if os.path.exists(log):
        text = open(log, errors="replace").read()[-400000:]
        offload = re.findall(r"offloaded \d+/\d+ layers to GPU|llama_params_fit[^\n]{0,160}|CPU_Mapped model buffer size[^\n]*|ROCm\d* model buffer size[^\n]*", text)[-6:]
    vision_up = bool(get("http://127.0.0.1:8806/v1/models", 2))
    snap = {"label": label, "t": round(time.time(), 1), "vram_used_mib": used, "vram_total_mib": total, "ollama": ollama,
            "vision_up": vision_up, "vision_log": offload}
    print(f"  [{label}] card {used}/{total} MiB · ollama {[(m['name'], m['on_cpu_pct']) for m in ollama]} · vision {'up' if vision_up else 'down'}"
          + (f" · {offload[-2:]}" if offload else ""), flush=True)
    return snap


def run_one(studio, ws, model, prompt, out, name):
    events = []
    t0 = time.time()
    run = studio.send(ws, prompt, model)
    res = run.wait(on_approval=lambda ev: "reject", on_event=events.append, minutes=20)
    first = next((e.get("t") for e in events if e.get("type") in ("token", "thinking")), None)
    end = max((e.get("t") or 0) for e in events) if events else None
    statuses = [e.get("text") for e in events if e.get("type") == "status" and e.get("text")]
    tps = round(res["tokens_out"] / (end - first), 1) if first and end and end > first and res["tokens_out"] else None
    rec = {"name": name, "model": model, "reason": res["reason"], "seconds": round(time.time() - t0, 1), "tokens_out": res["tokens_out"],
           "tok_s": tps, "wait_first_token_s": round(first - t0, 1) if first else None, "errors": res["errors"],
           "statuses": [s for i, s in enumerate(statuses) if s not in statuses[:i]][:20]}
    with open(os.path.join(out, f"{name}.jsonl"), "w") as fh:
        for e in events:
            fh.write(json.dumps(e, ensure_ascii=False) + "\n")
    print(f"  {name}: {model} → {rec['reason']} in {rec['seconds']} s, {rec['tok_s']} tok/s, first token after {rec['wait_first_token_s']} s"
          + (f", errors {rec['errors']}" if rec["errors"] else ""), flush=True)
    return rec


def main():
    out = os.path.abspath(sys.argv[1])
    os.makedirs(out, exist_ok=True)
    work = os.path.join(out, "work")
    work2 = os.path.join(out, "work2")
    os.makedirs(work, exist_ok=True)
    os.makedirs(work2, exist_ok=True)
    data = os.path.join(out, "studio")
    features = {"model_servers": [{"name": "qwen4-vision", "url": "http://127.0.0.1:8806", "command": "~/.local/opt/models/qwen4/serve.sh mtp vision"}],
                "polystrata_dir": "~/Projects/Tools/PolyStrata", "local_port": 8097, "skills": False, "memory": False, "goal_resume": False}
    results = {"steps": [], "snaps": []}

    def save():
        json.dump(results, open(os.path.join(out, "results.json"), "w"), indent=1, ensure_ascii=False)
    with Studio.private("http://127.0.0.1:8787", folders=[work, work2], data_dir=data, features=features) as studio:
        ws = studio.open_folder(work)
        ws2 = studio.open_folder(work2)
        # a server added in Models is started once by its Start button, which lists its models; then it is stopped
        url = "http://127.0.0.1:8806"
        studio.call("POST", "/api/admin/model_servers/power", {"url": url, "action": "start"})
        for _ in range(300):
            if get(url + "/v1/models", 2):
                break
            time.sleep(1)
        studio.models()
        studio.call("POST", "/api/admin/model_servers/power", {"url": url, "action": "stop"})
        for _ in range(60):
            if not get(url + "/v1/models", 1):
                break
            time.sleep(1)
        models = {m["name"]: m for m in studio.models()}
        print("vision models listed:", [n for n, m in models.items() if m.get("server")], flush=True)
        local = next((n for n in models if "qwen36" in n.lower() or "qwen3.6" in models[n].get("label", "").lower()
                      and models[n].get("kind") == "strata"), None)
        print("local PolyStrata model:", local, flush=True)
        results["snaps"].append(snapshot(data, "start"))

        print("1. Ollama alone", flush=True)
        results["steps"].append(run_one(studio, ws, OLLAMA, SHORT, out, "1-ollama"))
        results["snaps"].append(snapshot(data, "after 1"))
        save()

        print("2. the vision llama-server (Studio starts it; Ollama's model should be unloaded first)", flush=True)
        results["steps"].append(run_one(studio, ws, VISION, SHORT, out, "2-vision"))
        results["snaps"].append(snapshot(data, "after 2"))
        save()

        print("3. back to Ollama (Studio should stop the llama-server first)", flush=True)
        results["steps"].append(run_one(studio, ws, OLLAMA, SHORT, out, "3-ollama"))
        results["snaps"].append(snapshot(data, "after 3"))
        save()

        print("4. at the same time: a long Ollama run, and 15 s later a run on the vision server", flush=True)
        box = {}
        a = threading.Thread(target=lambda: box.setdefault("a", run_one(studio, ws, OLLAMA, LONG, out, "4a-ollama-long")))
        a.start()
        time.sleep(15)
        results["snaps"].append(snapshot(data, "4 before the second run"))
        mid = threading.Thread(target=lambda: [time.sleep(40), results["snaps"].append(snapshot(data, "4 both working"))], daemon=True)
        mid.start()
        box["b"] = run_one(studio, ws2, VISION, SHORT, out, "4b-vision-during")
        a.join()
        results["steps"] += [box["a"], box["b"]]
        results["snaps"].append(snapshot(data, "after 4"))
        save()

        if local:
            print("5. PolyStrata while the vision server may still hold the card", flush=True)
            results["steps"].append(run_one(studio, ws, local, SHORT, out, "5-polystrata"))
            results["snaps"].append(snapshot(data, "after 5"))
            save()
            print("6. the vision server after PolyStrata", flush=True)
            results["steps"].append(run_one(studio, ws, VISION, SHORT, out, "6-vision-after-poly"))
            results["snaps"].append(snapshot(data, "after 6"))
            save()
        try:
            studio.call("POST", "/api/admin/model_servers/power", {"url": "http://127.0.0.1:8806", "action": "stop"})
        except Exception:      # noqa: BLE001
            pass
    results["snaps"].append(snapshot(data, "end"))
    save()


if __name__ == "__main__":
    main()

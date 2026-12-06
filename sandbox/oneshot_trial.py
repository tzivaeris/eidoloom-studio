#!/usr/bin/env python3
"""One prompt, one model, no follow-ups (2026-12-05, the user's request: a Reddit post showed Qwen4-35B-A3B building a
voxel Three.js castle from one sentence in 42 minutes, checking its own screenshots; can Studio do the same?).

A private Studio (the benchmark's guards on, view_page and page checks on, folder on the host) gets the prompt once with
Auto-apply and auto-run, and the runner says yes to every card that still asks. It records the time, turns, tool calls,
the largest prompt, the screenshots the model took, the engine's speed from llama-server's log when the runner started it,
and at the end serves the folder and takes its own screenshot of the result with Chromium (the internet allowed, so a
page loading Three.js from a CDN works there as it would for a person).

    python3 sandbox/oneshot_trial.py --root sandbox/runs/castle-qwen4 --model qwen4-35b-a3b --gateway http://127.0.0.1:8806 \\
        --serve ~/.local/opt/models/qwen4/serve.sh --serve-args "mtp vision ctx=262144" --minutes 90 --prompt "Create ..."
"""
import argparse
import datetime
import glob
import json
import os
import re
import subprocess
import sys
import time
import types

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import overnight  # noqa: E402
from goal_trial import GUARDS, overnight_deadline  # noqa: E402
from reliability_trial import Proc, answers  # noqa: E402

SHOT_JS = r"""
const path = process.argv[2], url = process.argv[3], out = process.argv[4];
const { chromium } = require(path);
(async () => {
  const browser = await chromium.launch({ args: ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"] });
  const page = await browser.newPage({ viewport: { width: 1280, height: 800 } });
  const errors = [];
  page.on("console", m => { if (m.type() === "error") errors.push(m.text()); });
  page.on("pageerror", e => errors.push(String(e)));
  await page.goto(url, { waitUntil: "load", timeout: 60000 });
  await page.waitForTimeout(8000);
  await page.screenshot({ path: out });
  const fps = await page.evaluate(() => new Promise(r => { let n = 0; const t0 = performance.now();
    function f() { n++; if (performance.now() - t0 < 3000) requestAnimationFrame(f); else r(n / 3); } requestAnimationFrame(f); }));
  console.log(JSON.stringify({ errors: errors.slice(0, 10), fps: Math.round(fps), title: await page.title() }));
  await browser.close();
})().catch(e => { console.log(JSON.stringify({ failed: String(e) })); process.exit(0); });
"""


def engine_speed(log):
    """Generation and reading speed from llama-server's timing lines (eval time / prompt eval time)."""
    gen, read = [], []
    try:
        text = open(log, errors="replace").read()
    except OSError:
        return {}
    for m in re.finditer(r"prompt eval time =\s*([\d.]+) ms /\s*(\d+) tokens", text):
        ms, n = float(m.group(1)), int(m.group(2))
        if n >= 512:
            read.append(n / ms * 1000)
    for m in re.finditer(r"\n[^\n]*?\beval time =\s*([\d.]+) ms /\s*(\d+) tokens", text):
        if "prompt eval" in m.group(0):
            continue
        ms, n = float(m.group(1)), int(m.group(2))
        if n >= 32:
            gen.append((n, ms))
    out = {}
    if gen:
        out["decode_tok_s"] = round(sum(n for n, _ in gen) / sum(ms for _, ms in gen) * 1000, 1)
        out["generated_tokens"] = sum(n for n, _ in gen)
    if read:
        out["prefill_tok_s_max"] = round(max(read))
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--root", required=True)
    p.add_argument("--model", required=True)
    p.add_argument("--gateway", required=True)
    p.add_argument("--serve", help="a script that runs the model server (started and stopped by the runner)")
    p.add_argument("--serve-args", default="")
    p.add_argument("--prompt", required=True)
    p.add_argument("--minutes", type=float, default=90)
    p.add_argument("--port", type=int, default=8819)
    p.add_argument("--features", default="{}", help="JSON config for the private Studio on top of the defaults, e.g. {\"visual_check\": false}")
    p.add_argument("--effort", help="the chat's reasoning effort, when the model offers it")
    a = p.parse_args()
    root = os.path.abspath(a.root)
    work = os.path.join(root, "work", "project")
    os.makedirs(work, exist_ok=True)
    log = open(os.path.join(root, "trial.log"), "a", buffering=1)

    def say(text):
        log.write(f"{datetime.datetime.now():%H:%M:%S} {text}\n")
        print(text, flush=True)
    server = None
    if a.serve:
        server = Proc("model server", ["bash", os.path.expanduser(a.serve)] + a.serve_args.split(), os.path.join(root, "model-server.log"),
                      ready=answers(a.gateway.rstrip("/") + "/v1/models"))
        server.start()
    features = {"full_thinking": True, "no_planning_guard": True, **{g: True for g in GUARDS}, "live_view": True, "page_check": True,
                "progress_check": True, "max_turns": 300, "sandbox_default": False, "command_timeout_s": 300, "goal_resume": True,
                **json.loads(a.features)}
    runner = overnight.Runner(types.SimpleNamespace(root=root, gateway=a.gateway, features=json.dumps(features), port=a.port,
                                                    deadline=overnight_deadline("23:59")))
    started = time.time()
    try:
        runner.ensure_studio()
        models = {m["name"]: m for m in runner.call("GET", "/api/models")[1].get("models", [])}
        say(f"{a.model}: vision {models.get(a.model, {}).get('vision')}, prompt: {a.prompt}")
        ws = runner.call("POST", "/api/workspace/open", {"path": work})[1]["workspace"]["id"]
        session = runner.call("POST", "/api/agent/sessions", {"ws": ws})[1]["id"]
        if a.effort:
            runner.call("POST", "/api/agent/session/settings", {"ws": ws, "id": session, "effort": a.effort})
        out = runner.send(ws, session, a.prompt, a.model, a.minutes * 60)
        minutes = (time.time() - started) / 60
        transcript = runner.transcript(session)
        json.dump(transcript, open(os.path.join(root, "transcript.json"), "w"), ensure_ascii=False)
        shots = len(glob.glob(os.path.join(root, "instance", "data", "live_shots", "*", "*")))
        result = {"model": a.model, "prompt": a.prompt, "minutes": round(minutes, 1), "reason": out.get("reason"), "turns": out.get("turns"),
                  "tool_calls": len(out.get("calls") or []), "calls": {c: (out.get("calls") or []).count(c) for c in set(out.get("calls") or [])},
                  "prompt_max": out.get("prompt_max"), "errors": out.get("errors"), "summary": out.get("summary"), "screenshots_taken": shots,
                  "vision": models.get(a.model, {}).get("vision"), **engine_speed(os.path.join(root, "model-server.log"))}
        say(f"done: {result['reason']} after {result['minutes']} min, {result['turns']} turns, {result['tool_calls']} calls, "
            f"prompt max {result['prompt_max']}, {shots} screenshots")
    finally:
        runner.stop_studio()
        if server:
            server.stop()
    # the result as a person would see it
    index = next((p for p in (os.path.join(work, "index.html"), *sorted(glob.glob(os.path.join(work, "**", "index.html"), recursive=True))) if os.path.isfile(p)), None)
    if index:
        http = subprocess.Popen([sys.executable, "-m", "http.server", "8829", "--bind", "127.0.0.1", "--directory", os.path.dirname(index)],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            time.sleep(1.5)
            js = os.path.join(root, "shot.cjs")
            open(js, "w").write(SHOT_JS)
            pw = os.path.join(ROOT, "tests", "browser", "node_modules", "playwright")
            r = subprocess.run(["node", js, pw, "http://127.0.0.1:8829/", os.path.join(root, "final.png")], capture_output=True, text=True, timeout=180)
            result["final_page"] = json.loads((r.stdout.strip().splitlines() or ["{}"])[-1])
        except Exception as exc:  # noqa: BLE001
            result["final_page"] = {"failed": str(exc)}
        finally:
            http.terminate()
    result["files"] = sorted(os.path.relpath(f, work) for f in glob.glob(os.path.join(work, "**", "*"), recursive=True)
                             if os.path.isfile(f) and "node_modules" not in f)[:60]
    json.dump(result, open(os.path.join(root, "result.json"), "w"), ensure_ascii=False, indent=1)
    say(json.dumps({k: v for k, v in result.items() if k not in ("files", "summary")}, ensure_ascii=False))


if __name__ == "__main__":
    main()

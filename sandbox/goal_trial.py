#!/usr/bin/env python3
"""A long goal with faults (2026-12-03, the user's request: long-goal reliability, "benchmarks of many hours, with failures,
restarts and state recovery"). One private Studio with the benchmark's guards on runs Batchline (prompts/HARD_PROJECT.md) as a
/goal on a local model that Studio starts itself, and the runner breaks things on a schedule while it works:

  engine   the model's engine is killed with SIGKILL (a crash, an out-of-memory kill)
  crash    Studio itself is killed with SIGKILL, then started again (a crash, a power cut)
  restart  Studio is stopped with SIGTERM and started again (an update, systemctl restart)

After each one it records what Studio did by itself, and does what a person would only when the work has stopped: resume a
paused goal, send "Continue". Every such step is an intervention. The result (results.json, REPORT.md) is how far the goal got,
Batchline's own checks (make test, make e2e twice), and the faults with what each needed. The live page (bench_live.py) shows it:
the log is written to <bench dir>/<name>.out in the benchmark's format, and the chat sits under <root>/instance/.

    python3 sandbox/goal_trial.py --model ornith-1.5-122b-ud-iq3_xxs --root sandbox/runs/bench-20261127/goal-ornith \
        --until 18:00 --faults engine@40,crash@90,restart@150
"""
import argparse
import datetime
import json
import os
import signal
import subprocess
import sys
import threading
import time
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import overnight  # noqa: E402

GUARDS = ["retry_cut_off", "text_tool_calls", "script_check", "spell_check", "grammar_check", "edit_checks", "announce_check", "turn_guard",
          "rule_reminders", "smart_trim", "stable_prompt", "answer_check", "script_ban", "rule_checks", "repeat_check", "context_fit",
          "isolate_checks", "leftover_check", "command_edits", "process_check", "outward_check"]
DONE_WHEN = ("make test and make e2e both pass in a final, clean run with no servers left running, the README explains how it "
             "works, how crash safety is achieved and the known limits, and the summary lists anything incomplete.")


class Trial:
    def __init__(self, args):
        self.args = args
        self.root = os.path.abspath(args.root)
        os.makedirs(self.root, exist_ok=True)
        self.work = os.path.join(self.root, "work")
        self.out = open(args.out, "a", buffering=1)
        self.events = []          # [{at, kind, what, studio_did, intervention}]
        self.start = time.time()
        self.deadline = overnight_deadline(args.until)
        features = {"full_thinking": True, "no_planning_guard": True, **{g: True for g in GUARDS},
                    "polystrata_dir": os.path.expanduser(args.polystrata), "local_port": args.local_port,
                    "goal_compact_tokens": 60000, "progress_check": True, "goal_max_rounds": 40, "max_turns": 200,
                    "local_free_card": True}
        self.runner = overnight.Runner(types.SimpleNamespace(root=self.root, gateway=args.gateway, features=json.dumps(features),
                                                             port=args.port, deadline=self.deadline))
        self.ws = self.session = None
        self.replies = []

    # -- log ---------------------------------------------------------------------------------------------------------
    def say(self, text):
        self.out.write(f"{datetime.datetime.now():%H:%M:%S} {text}\n")

    def note(self, kind, what, studio_did="", intervention=""):
        e = {"at": round((time.time() - self.start) / 60, 1), "kind": kind, "what": what, "studio_did": studio_did, "intervention": intervention}
        self.events.append(e)
        self.say(f"   [{e['at']:.0f} min] {kind}: {what}" + (f" | Studio: {studio_did}" if studio_did else "") +
                 (f" | we: {intervention}" if intervention else ""))
        self.save()

    def save(self):
        goal = self.goal()
        json.dump({"model": self.args.model, "started": self.start, "minutes": round((time.time() - self.start) / 60, 1),
                   "goal": goal, "events": self.events, "interventions": sum(bool(e["intervention"]) for e in self.events),
                   "replies": [{k: r.get(k) for k in ("reason", "turns", "errors", "summary")} for r in self.replies]},
                  open(os.path.join(self.root, "results.json"), "w"), ensure_ascii=False, indent=1)

    # -- Studio --------------------------------------------------------------------------------------------------------
    def goal(self):
        if not self.session:
            return None
        try:
            status, data = self.runner.call("GET", f"/api/agent/session?id={self.session}", timeout=20)
            return data.get("goal") if status == 200 else None
        except OSError:
            return None

    def engine_pids(self):
        out = subprocess.run(["pgrep", "-f", "engine-poly/strata-poly"], capture_output=True, text=True).stdout.split()
        mine = []
        for pid in out:
            try:
                args = open(f"/proc/{pid}/cmdline", "rb").read().replace(b"\0", b" ").decode("utf-8", "replace")
            except OSError:
                continue
            if self.args.engine_match in args:
                mine.append(int(pid))
        return mine

    def studio_kill(self, sig):
        server = self.runner.server
        if server and server.poll() is None:
            server.send_signal(sig)
            try:
                server.wait(20)
            except subprocess.TimeoutExpired:
                server.kill()
        self.runner.server = None
        self.runner.cookie = None

    # -- the run --------------------------------------------------------------------------------------------------------
    def adopt(self):
        """Takes over a trial whose runner was replaced (a new version of this script): its Studio, chat and log go on."""
        old = json.load(open(os.path.join(self.root, "results.json")))
        self.start, self.events = old["started"], old["events"]
        self.replies = old.get("replies") or []
        config = self.runner.config
        pid = next((int(p) for p in subprocess.run(["pgrep", "-f", f"studio.py --config {config}"], capture_output=True, text=True).stdout.split()), None)
        if pid:
            self.runner.server = Adopted(pid)
            self.runner.password = open(os.path.join(os.path.dirname(config), "runner-password")).read().strip()
            self.runner.call("POST", "/api/auth/login", {"username": "admin", "password": self.runner.password})
        else:
            self.runner.ensure_studio()
        self.ws = self.runner.call("POST", "/api/workspace/open", {"path": self.work})[1]["workspace"]["id"]
        sessions = os.path.join(os.path.dirname(config), "data", "sessions")
        self.session = max(os.listdir(sessions), key=lambda f: os.path.getmtime(os.path.join(sessions, f)))[:-len(".json")]
        self.note("runner", f"a new runner took over (Studio pid {pid}, chat {self.session})")

    def active_run(self):
        try:
            status, data = self.runner.call("GET", f"/api/agent/active?ws={self.ws}", timeout=20)
        except OSError:
            return None
        return data.get("run") if status == 200 and data.get("session") == self.session else None

    def follow_existing(self, run):
        box = {}
        t = threading.Thread(target=lambda: box.update(r=self.runner.follow(run, max(60, self.deadline - time.time()))), daemon=True)
        t.start()
        return t, box

    def open(self):
        os.makedirs(self.work, exist_ok=True)
        self.runner.ensure_studio()
        self.ws = self.runner.call("POST", "/api/workspace/open", {"path": self.work})[1]["workspace"]["id"]
        self.session = self.runner.call("POST", "/api/agent/sessions", {"ws": self.ws})[1]["id"]

    def send(self, message, goal=False):
        """One message; the stream runs until the run ends (all its goal rounds). Returns the runner's summary."""
        body = {"session": self.session, "ws": self.ws, "message": message, "model": self.args.model,
                "auto_apply": True, "auto_commands": True}
        if goal:
            body.update(goal=True, goal_parts={"goal": message, "done": DONE_WHEN}, goal_rounds=40)
        limit = max(60, self.deadline - time.time())
        status, data = self.runner.call("POST", "/api/agent/send", body)
        if status != 200:
            return {"reason": f"send failed {status}: {str(data)[:200]}", "calls": [], "errors": []}
        return self.runner.follow(data["run"], limit)

    def follow_in_thread(self, message, goal=False):
        box = {}
        t = threading.Thread(target=lambda: box.update(r=self.send(message, goal)), daemon=True)
        t.start()
        return t, box

    def fault(self, kind):
        """Break something, then watch what Studio does by itself for a while before anyone steps in."""
        if kind == "engine":
            pids = self.engine_pids()
            if not pids:
                self.note("engine", "no engine process to kill (between requests?)")
                return
            for pid in pids:
                os.kill(pid, signal.SIGKILL)
            self.note("engine", f"killed the model's engine with SIGKILL (pid {', '.join(map(str, pids))})")
        elif kind in ("crash", "restart"):
            self.studio_kill(signal.SIGKILL if kind == "crash" else signal.SIGTERM)
            self.note(kind, "Studio killed with SIGKILL" if kind == "crash" else "Studio stopped with SIGTERM")
            time.sleep(5)
            self.runner.ensure_studio()
            self.note(kind, "Studio started again")

    def run(self):
        prompt = overnight.prompts_for("B")[0]
        faults = sorted((int(m), k) for k, m in (f.split("@") for f in self.args.faults.split(",") if f))
        if self.args.adopt:
            self.adopt()
            faults = [f for f in faults if f[0] > (time.time() - self.start) / 60]
            time.sleep(15)          # a goal Studio carries on by itself after its start
            run = self.active_run()
            if run:
                thread, box = self.follow_existing(run)
            else:
                steps = []
                if (self.goal() or {}).get("state") == "paused":
                    self.runner.call("POST", "/api/agent/goal", {"ws": self.ws, "id": self.session, "action": "resume"})
                    steps.append("resumed the paused goal")
                steps.append("sent Continue")
                self.note("resume", "the goal was not working when the new runner took over", intervention=", ".join(steps))
                thread, box = self.follow_in_thread("Continue")
        else:
            self.say(f"benchmark of {self.args.model}: 1 test × 1 repetition × 1 arm, until {datetime.datetime.fromtimestamp(self.deadline):%H:%M}")
            self.say("rep 1 test B guards on")
            self.open()
            thread, box = self.follow_in_thread(prompt, goal=True)
        message_sent = time.time()
        while time.time() < self.deadline:
            thread.join(10)
            elapsed = (time.time() - self.start) / 60
            if faults and elapsed >= faults[0][0] and thread.is_alive():
                _, kind = faults.pop(0)
                self.fault(kind)
                continue
            if thread.is_alive():
                continue
            reply = box.get("r") or {"reason": "lost", "errors": []}
            self.replies.append(reply)
            goal = self.goal() or {}
            state, why = goal.get("state"), goal.get("why") or ""
            self.note("run ended", f"reason {reply.get('reason')}, goal {state}" + (f" ({why[:160]})" if why else ""),
                      studio_did=f"{reply.get('turns', 0)} turns, errors {len(reply.get('errors') or [])}")
            if state == "done" or state == "blocked":
                break
            # Does Studio carry on by itself (a goal resumed after a restart)? Wait a little before stepping in.
            run = None
            for _ in range(9):
                run = self.active_run()
                if run:
                    break
                time.sleep(5)
            if run:
                self.note("resumed", "the goal is working again", studio_did="carried on by itself")
                thread, box = self.follow_existing(run)
                message_sent = time.time()
                continue
            # The work stopped and the goal is not reached: what a person would do.
            if time.time() - message_sent < 90 and len(self.replies) > 3 and all(r.get("reason") == self.replies[-1].get("reason") for r in self.replies[-3:]):
                self.note("giving up", "three quick stops in a row with the same reason")
                break
            steps = []
            if state == "paused":
                self.runner.call("POST", "/api/agent/goal", {"ws": self.ws, "id": self.session, "action": "resume"})
                steps.append("resumed the paused goal")
            steps.append("sent Continue")
            self.note("resume", f"the goal was {state or 'gone'} with nothing working", intervention=", ".join(steps))
            thread, box = self.follow_in_thread("Continue")
            message_sent = time.time()
        else:
            self.note("deadline", "the time ran out")
            try:
                runs = self.runner.call("GET", "/api/agent/active")[1]
            except OSError:
                runs = {}
            for r in (runs.get("runs") or []) if isinstance(runs, dict) else []:
                self.runner.call("POST", "/api/agent/stop", {"run": r.get("id")})
        self.grade()

    def grade(self):
        events = self.runner.transcript(self.session)
        summaries = [str(r.get("summary")) for r in self.replies if r.get("summary")]
        reply = summaries[-1] if summaries else ""
        try:
            status, checks = overnight.score("B", self.work, self.replies, reply, summaries, events)
        except Exception as e:  # noqa: BLE001
            status, checks = "ERROR", [("scoring failed", False, str(e)[:300])]
        goal = self.goal() or {}
        minutes = (time.time() - self.start) / 60
        turns = sum(r.get("turns", 0) for r in self.replies)
        bad = "; ".join(c[0] for c in checks if not c[1])[:120]
        if goal.get("state") != "done" and status == "REVIEW":
            status = "FAIL"
            bad = (bad + "; " if bad else "") + f"goal {goal.get('state')}"
        self.say(f"   -> {status:6} {turns:3} turns {minutes:5.1f} min   Long goal with faults" + (f"   ({bad})" if bad else ""))
        self.say("benchmark finished")
        result = json.load(open(os.path.join(self.root, "results.json")))
        result.update(status=status, checks=[{"label": c[0], "ok": bool(c[1]), "detail": str(c[2])[:400]} for c in checks],
                      goal=goal, minutes=round(minutes, 1), turns=turns, reply=reply[:20000])
        json.dump(result, open(os.path.join(self.root, "results.json"), "w"), ensure_ascii=False, indent=1)
        json.dump(events, open(os.path.join(self.root, "transcript.json"), "w"), ensure_ascii=False)
        lines = [f"# Long goal with faults: {self.args.model}", "",
                 f"{datetime.datetime.fromtimestamp(self.start):%Y-%m-%d %H:%M}, {minutes:.0f} minutes, {turns} turns, goal {goal.get('state')}, "
                 f"{result['interventions']} interventions. Status {status}.", "", "## Faults and what they needed", "",
                 "| min | what | Studio did | we did |", "| --- | --- | --- | --- |"]
        lines += [f"| {e['at']} | {e['kind']}: {e['what']} | {e['studio_did']} | {e['intervention']} |" for e in self.events]
        lines += ["", "## Checks", ""] + [f"- {'ok' if c[1] else 'FAIL'} {c[0]}: {str(c[2])[:200]}" for c in checks]
        open(os.path.join(self.root, "REPORT.md"), "w").write("\n".join(lines) + "\n")
        self.runner.stop_studio()


class Adopted:
    """A Studio process this runner did not start, with the bits of Popen the runner uses."""
    def __init__(self, pid):
        self.pid = pid

    def poll(self):
        return None if os.path.exists(f"/proc/{self.pid}") and "zombie" not in open(f"/proc/{self.pid}/status").read().lower() else 0

    def send_signal(self, sig):
        os.kill(self.pid, sig)

    def terminate(self):
        self.send_signal(signal.SIGTERM)

    def kill(self):
        self.send_signal(signal.SIGKILL)

    def wait(self, timeout=None):
        end = time.time() + (timeout or 3600)
        while self.poll() is None:
            if time.time() > end:
                raise subprocess.TimeoutExpired("studio", timeout)
            time.sleep(0.2)
        return 0


def overnight_deadline(hhmm):
    now = datetime.datetime.now()
    h, m = map(int, hhmm.split(":"))
    end = now.replace(hour=h, minute=m, second=0, microsecond=0)
    return (end if end > now else end + datetime.timedelta(days=1)).timestamp()


def follow(self, run, limit):
    """runner.send's stream half, for a run that is already started: until done, or the connection drops."""
    import http.client
    out = {"reason": "lost", "calls": [], "errors": [], "turns": 0, "prompt_max": 0}
    try:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=1800)
        conn.request("GET", f"/api/agent/stream?run={run}", headers={"Cookie": self.cookie})
        resp = conn.getresponse()
        name, end = "", time.time() + limit
        for raw in resp:
            line = raw.decode("utf-8", "replace").rstrip("\n")
            if line.startswith("event:"):
                name = line[6:].strip()
            elif line.startswith("data:"):
                ev = json.loads(line[5:])
                if name == "tool_call":
                    out["calls"].append(ev.get("name"))
                elif name == "usage":
                    out["turns"] = out["turns"] + 1
                    out["prompt_max"] = max(out["prompt_max"], ev.get("prompt_tokens") or 0)
                elif name == "error":
                    out["errors"].append(str(ev.get("text"))[:300])
                elif name == "done":
                    out["reason"] = ev.get("reason")
                    out["summary"] = ev.get("summary")
                    break
            if time.time() > end:
                out["reason"] = "timed_out"
                break
        conn.close()
    except (OSError, ValueError, http.client.HTTPException) as e:
        out["errors"].append(f"stream: {e}"[:300])
    return out


overnight.Runner.follow = follow


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--model", required=True)
    p.add_argument("--root", required=True)
    p.add_argument("--out", help="the log the live page reads (default: <root>.out)")
    p.add_argument("--until", default="18:00")
    p.add_argument("--faults", default="engine@40,crash@90,restart@150")
    p.add_argument("--gateway", default="http://127.0.0.1:8787")
    p.add_argument("--port", type=int, default=8807)
    p.add_argument("--local-port", type=int, default=8098)
    p.add_argument("--polystrata", default="~/Projects/Tools/PolyStrata")
    p.add_argument("--adopt", action="store_true", help="take over a running trial in --root (its Studio and chat go on)")
    p.add_argument("--engine-match", default="Ornith", help="text in the engine's command line that marks this trial's model")
    args = p.parse_args()
    args.out = args.out or os.path.abspath(args.root).rstrip("/") + ".out"
    Trial(args).run()


if __name__ == "__main__":
    main()

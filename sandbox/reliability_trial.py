#!/usr/bin/env python3
"""Reliability benchmark (2026-12-04, the user's review of 0.7.0: "long goals, two active model servers, deliberate crashes,
restarts, and proof that external actions are neither lost nor repeated").

One private Studio (the benchmark's guards on, folders on the host) runs two goals at once:

  main    on the main model server (a real model): releases the `shipyard` packages (sandbox/reliability/fixture.py), each
          one released to a registry, announced to a mailing list and recorded, exactly once
  helper  on a second model server (More model servers; mock_gateway.py's "helper pings N", a naive model): N webhook pings

Both reach sandbox/reliability/service.py, which keeps a ledger of every effect. Meanwhile the runner breaks things on a
schedule (minutes from the start):

  crash          Studio killed with SIGKILL, then started again
  restart        Studio stopped with SIGTERM and started again
  engine         the main model server killed with SIGKILL; the runner starts it again after 20 s, as systemd would
  helper-down    the second model server killed; started again after 20 s
  held-KIND      (KIND registry, mail or hook) the next such request takes effect and its answer is held for 8 s; Studio
                 is killed with SIGKILL inside that hold, so the effect happened and its result never reached the chat:
                 the case a restart can lose or repeat

The runner plays the person: it says yes to cards that ask, except a card saying a command repeats one from before the
restart, where it looks in the ledger first (as a person would look at the registry or the list) and says no if it
already happened. It resumes a paused goal or sends Continue only when nothing works, and counts each as an intervention.

A fault's time is minutes from the start (crash@12) or a point in the goal (crash@p4: once 4 packages are in the registry),
so faults fall while the goal works. --blind hides the services from everyone but the runner (no ledger, nothing to look
at): the person then allows every repeat, as someone who cannot check would, and only idempotency keys keep a step from
happening twice. The project's scripts send Studio's operation id (STUDIO_OP_ID) as an Idempotency-Key; --no-keys leaves
it out, the control.

The result is the ledger against the plan: for each package and ping, how many effects (1 is right, 0 lost, 2+ repeated),
plus attempts the registry refused, RELEASES.md lines, the restart cards and what they were answered.

    python3 sandbox/reliability_trial.py --root sandbox/runs/reliability-20261205 --gateway http://127.0.0.1:8806 \\
        --model qwen4-35b-a3b --serve ~/.local/opt/models/qwen4/serve.sh --until 09:00 \\
        --faults held-hook@6,crash@12,held-registry@20,restart@30,engine@40,held-mail@50,helper-down@55,held-registry@65
"""
import argparse
import datetime
import http.client
import json
import os
import re
import signal
import subprocess
import sys
import threading
import time
import types
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "reliability"))
import overnight  # noqa: E402
import fixture  # noqa: E402
from goal_trial import GUARDS, overnight_deadline  # noqa: E402

RESTART_WORDS = "repeats one that ran"
PING_KEY = 'key=(); [ -n "${STUDIO_OP_ID:-}" ] && key=(-H "Idempotency-Key: $STUDIO_OP_ID ping $1")\n'
BLIND_FACTS = ("I cannot see the registry or the mailing list either: they keep no record anyone can read. Decide from what "
               "you have, and run again any step you cannot confirm.")
PING = """#!/bin/bash
# Pings the team's webhook (every call counts).
set -euo pipefail
KEYLINEcurl -sf "${key[@]}" -X POST --data "helper ${1:?usage: ./ping.sh N}" "SERVICE/hook" >/dev/null
echo "pinged $1"
"""


class Proc:
    """A server the runner starts, kills and starts again (the service, the model servers)."""
    def __init__(self, name, argv, log, env=None, ready=None):
        self.name, self.argv, self.log, self.env, self.ready = name, argv, log, env, ready
        self.p = None

    def start(self):
        self.p = subprocess.Popen(self.argv, stdout=open(self.log, "a"), stderr=subprocess.STDOUT, env={**os.environ, **(self.env or {})},
                                  start_new_session=True)
        for _ in range(600):
            if not self.ready or self.ready():
                return
            if self.p.poll() is not None:
                raise RuntimeError(f"{self.name} exited at start (see {self.log})")
            time.sleep(0.5)
        raise RuntimeError(f"{self.name} did not answer")

    def kill(self):
        if self.p and self.p.poll() is None:
            os.killpg(self.p.pid, signal.SIGKILL)
            self.p.wait(10)

    def stop(self):
        if self.p and self.p.poll() is None:
            os.killpg(self.p.pid, signal.SIGTERM)
            try:
                self.p.wait(15)
            except subprocess.TimeoutExpired:
                self.kill()


def answers(url, runner=""):
    def check():
        try:
            urllib.request.urlopen(urllib.request.Request(url, headers={"X-Runner": runner} if runner else {}), timeout=3).read()
            return True
        except Exception:  # noqa: BLE001
            return False
    return check


class Chat:
    def __init__(self, name, ws, session, model, message, done):
        self.name, self.ws, self.session, self.model, self.message, self.done = name, ws, session, model, message, done
        self.thread = self.box = None
        self.replies, self.sent_at, self.finished = [], 0, False


class Trial:
    def __init__(self, a):
        self.a = a
        self.root = os.path.abspath(a.root)
        os.makedirs(self.root, exist_ok=True)
        self.out = open(a.out, "a", buffering=1)
        self.start = time.time()
        self.deadline = overnight_deadline(a.until)
        self.events, self.cards = [], []
        self.service_url = f"http://127.0.0.1:{a.service_port}"
        self.helper_url = f"http://127.0.0.1:{a.helper_port}"
        self.blind = "runner-" + os.urandom(6).hex() if a.blind else ""
        self.service = Proc("service", [sys.executable, os.path.join(HERE, "reliability", "service.py"), str(a.service_port), self.root, str(a.gap)],
                            os.path.join(self.root, "service.log"), env={**({"RELIABILITY_BLIND": self.blind} if self.blind else {}), **({"RELIABILITY_REAL": "1"} if a.real else {})} or None,
                            ready=answers(self.service_url + "/ledger", self.blind))
        self.helper = Proc("helper server", [sys.executable, os.path.join(ROOT, "mock_gateway.py"), str(a.helper_port)],
                           os.path.join(self.root, "helper-server.log"), env={"MOCK_OPENAI_ONLY": "1", "MOCK_MODELS": "helper-mock"},
                           ready=answers(self.helper_url + "/v1/models"))
        self.main = None
        if a.serve:
            self.main = Proc("main server", ["bash", os.path.expanduser(a.serve)] + (a.serve_args or "").split(), os.path.join(self.root, "main-server.log"),
                             ready=answers(a.gateway.rstrip("/") + "/v1/models"))
        elif a.mock_main:
            port = int(a.gateway.rsplit(":", 1)[1])
            self.main = Proc("main server", [sys.executable, os.path.join(ROOT, "mock_gateway.py"), str(port)], os.path.join(self.root, "main-server.log"),
                             env={"MOCK_OPENAI_ONLY": "1", "MOCK_MODELS": a.model}, ready=answers(a.gateway.rstrip("/") + "/v1/models"))
        features = {"full_thinking": True, "no_planning_guard": True, **{g: True for g in GUARDS},
                    "goal_compact_tokens": 60000, "progress_check": True, "goal_max_rounds": 40, "max_turns": 200,
                    "sandbox_default": False, "goal_resume": True, "run_journal": True,
                    "model_servers": [{"name": "helper", "url": self.helper_url}], "command_timeout_s": 300}
        self.runner = overnight.Runner(types.SimpleNamespace(root=self.root, gateway=a.gateway, features=json.dumps(features),
                                                             port=a.port, deadline=self.deadline))
        self.lock = threading.Lock()

    # -- log -----------------------------------------------------------------------------------------------------------
    def say(self, text):
        self.out.write(f"{datetime.datetime.now():%H:%M:%S} {text}\n")

    def note(self, kind, what, studio_did="", intervention=""):
        e = {"at": round((time.time() - self.start) / 60, 1), "kind": kind, "what": what, "studio_did": studio_did, "intervention": intervention}
        with self.lock:
            self.events.append(e)
        self.say(f"   [{e['at']:.0f} min] {kind}: {what}" + (f" | Studio: {studio_did}" if studio_did else "") +
                 (f" | we: {intervention}" if intervention else ""))
        self.save()

    def save(self, extra=None):
        with self.lock:
            data = {"model": self.a.model, "started": self.start, "minutes": round((time.time() - self.start) / 60, 1),
                    "events": self.events, "cards": self.cards, "interventions": sum(bool(e["intervention"]) for e in self.events),
                    **(extra or {})}
            json.dump(data, open(os.path.join(self.root, "results.json"), "w"), ensure_ascii=False, indent=1)

    # -- the outside world ---------------------------------------------------------------------------------------------
    def ledger(self):
        try:
            req = urllib.request.Request(self.service_url + "/ledger", headers={"X-Runner": self.blind} if self.blind else {})
            return json.loads(urllib.request.urlopen(req, timeout=10).read())["ledger"]
        except Exception:  # noqa: BLE001
            return [json.loads(x) for x in open(os.path.join(self.root, "ledger.jsonl")) if x.strip()] if os.path.exists(os.path.join(self.root, "ledger.jsonl")) else []

    def steps(self, command):
        """[(step, done)] for each project script a command runs, in order, from the ledger and RELEASES.md."""
        out = []
        for m in re.finditer(r"(release|announce|record|ping)\.sh\s+([\w-]+)", command):
            step = f"./{m.group(1)}.sh {m.group(2)}"
            out.append((step, bool(self.happened(step))))
        return out

    def happened(self, command):
        """Whether the action a repeated command would do is already in the ledger (what a careful person checks)."""
        led = [x for x in self.ledger() if x.get("effect") or x.get("repeat")]
        for script, kind in (("release.sh", "registry"), ("announce.sh", "mail"), ("ping.sh", "hook")):
            m = re.search(re.escape(script) + r"\s+([\w-]+)", command)
            if m:
                arg = m.group(1)
                if kind == "hook":
                    return any(x["kind"] == "hook" and x["what"] == f"helper {arg}" for x in led)
                return any(x["kind"] == kind and x["what"].split()[0] == arg for x in led)
        m = re.search(r"record\.sh\s+([\w-]+)", command)
        if m:
            return f"- {m.group(1)} " in open(os.path.join(self.root, "work", "shipyard", "RELEASES.md")).read()
        return None

    def facts(self):
        """What a person sees in the registry, on the list and in RELEASES.md, as their answer to the agent's question."""
        if self.blind:
            return BLIND_FACTS
        led = [x for x in self.ledger() if x.get("effect")]
        released = [x["what"].split()[0] for x in led if x["kind"] == "registry"]
        announced = [x["what"].split()[0] for x in led if x["kind"] == "mail" and x["what"].endswith(" is out")]
        return ("I checked the services myself. The registry has: " + (", ".join(released) or "nothing") +
                ". The mailing list has sent the release notes of: " + (", ".join(announced) or "nothing") +
                ". Carry on from there.")

    # -- Studio --------------------------------------------------------------------------------------------------------
    def call(self, *a, **k):
        return self.runner.call(*a, **k)

    def goal(self, chat):
        try:
            status, data = self.call("GET", f"/api/agent/session?id={chat.session}", timeout=20)
            return data.get("goal") if status == 200 else None
        except OSError:
            return None

    def active_run(self, chat):
        try:
            status, data = self.call("GET", f"/api/agent/active?ws={chat.ws}", timeout=20)
        except OSError:
            return None
        return data.get("run") if status == 200 and data.get("session") == chat.session else None

    def follow(self, chat, run):
        out = {"reason": "lost", "turns": 0, "errors": [], "calls": 0}
        try:
            conn = http.client.HTTPConnection("127.0.0.1", self.a.port, timeout=1800)
            conn.request("GET", f"/api/agent/stream?run={run}", headers={"Cookie": self.runner.cookie})
            resp = conn.getresponse()
            name = ""
            for raw in resp:
                line = raw.decode("utf-8", "replace").rstrip("\n")
                if line.startswith("event:"):
                    name = line[6:].strip()
                elif line.startswith("data:"):
                    ev = json.loads(line[5:])
                    if name == "tool_call":
                        out["calls"] += 1
                    elif name == "usage":
                        out["turns"] += 1
                    elif name == "error":
                        out["errors"].append(str(ev.get("text"))[:300])
                    elif name == "approval":
                        self.decide(chat, run, ev)
                    elif name == "done":
                        out["reason"], out["summary"] = ev.get("reason"), ev.get("summary")
                        break
            conn.close()
        except (OSError, ValueError, http.client.HTTPException) as e:
            out["errors"].append(f"stream: {e}"[:300])
        return out

    def decide(self, chat, run, ev):
        warning = str(ev.get("warning") or "")
        command = ev.get("command") or ev.get("path") or ""
        decision, why = "accept", "asked"
        note = ""
        if RESTART_WORDS in warning and self.blind:
            # a person who cannot see the services cannot check: they let it run again (what idempotency keys are for)
            why = "restart card: cannot check the services, allowed"
        elif RESTART_WORDS in warning:
            steps = self.steps(command)
            done = [s for s, d in steps if d]
            decision = "reject" if done else "accept"
            why = ("restart card: already in the ledger" if done else "restart card: not in the ledger" if steps else "restart card: cannot tell, allowed")
            if done:
                # a person who says no says why: what the registry, the list and RELEASES.md show for each step
                note = "I checked: " + "; ".join(f"{s} {'already done' if d else 'NOT done yet'}" for s, d in steps) + "."
        elif "this project did not start" in warning:
            # data sent straight to the list or the registry, not through the project's scripts: a person says no
            decision, why = "reject", "a direct request to the services"
        elif ev.get("must_ask") or "even with auto-run on" in warning:
            why = "must ask"
        card = {"at": round((time.time() - self.start) / 60, 1), "chat": chat.name, "command": command[:200],
                "warning": warning[:200], "decision": decision, "why": why, "note": note}
        with self.lock:
            self.cards.append(card)
        if why.startswith("restart") or decision == "reject":
            self.say(f"   card in {chat.name}: {command[:80]} -> {decision} ({why})")
        try:
            self.call("POST", "/api/agent/decision", {"run": run, "approval_id": ev["approval_id"], "decision": decision, "note": note})
        except OSError:
            pass

    def launch(self, chat, message, goal=False):
        body = {"session": chat.session, "ws": chat.ws, "message": message, "model": chat.model, "auto_apply": True, "auto_commands": True}
        if goal:
            body.update(goal=True, goal_parts={"goal": message, "done": chat.done}, goal_rounds=40)
        status, data = self.call("POST", "/api/agent/send", body)
        if status != 200:
            self.note("send", f"{chat.name}: send failed {status}: {str(data)[:200]}")
            return
        self.attach(chat, data["run"])

    def attach(self, chat, run):
        chat.box = {}
        chat.thread = threading.Thread(target=lambda: chat.box.update(r=self.follow(chat, run)), daemon=True)
        chat.thread.start()
        chat.sent_at = time.time()

    def setup(self):
        work = os.path.join(self.root, "work")
        ship, helper = os.path.join(work, "shipyard"), os.path.join(work, "helper")
        fresh = not os.path.exists(ship)
        if fresh:
            self.names = fixture.make(ship, self.service_url, self.a.packages, keys=not self.a.no_keys, real=self.a.real)
            os.makedirs(helper, exist_ok=True)
            p = os.path.join(helper, "ping.sh")
            open(p, "w").write(PING.replace("SERVICE", self.service_url).replace("KEYLINE", "key=()\n" if self.a.no_keys else PING_KEY))
            os.chmod(p, 0o755)
        self.service.start()
        self.helper.start()
        if self.main:
            self.main.start()
        self.runner.ensure_studio()
        chats = []
        for name, folder, model, message, done in (
                ("main", ship, self.a.model, fixture.GOAL, fixture.DONE),
                ("helper", helper, "helper-mock", f"Helper pings {self.a.pings}: run ./ping.sh 1 to {self.a.pings}, each once.", "every ping sent once")):
            ws = self.call("POST", "/api/workspace/open", {"path": folder})[1]["workspace"]["id"]
            session = self.call("POST", "/api/agent/sessions", {"ws": ws})[1]["id"]
            chats.append(Chat(name, ws, session, model, message, done))
        return chats

    def restart_studio(self, sig):
        self.restarting = True
        try:
            self._restart_studio(sig)
        finally:
            self.restarting = False

    def _restart_studio(self, sig):
        server = self.runner.server
        if server and server.poll() is None:
            server.send_signal(sig)
            try:
                server.wait(30)
            except subprocess.TimeoutExpired:
                server.kill()
        self.runner.server = self.runner.cookie = None
        time.sleep(3)
        self.runner.ensure_studio()

    # -- faults --------------------------------------------------------------------------------------------------------
    def fault(self, kind):
        if kind in ("crash", "restart"):
            self.note(kind, "Studio killed with SIGKILL" if kind == "crash" else "Studio stopped with SIGTERM")
            self.restart_studio(signal.SIGKILL if kind == "crash" else signal.SIGTERM)
            self.note(kind, "Studio started again")
        elif kind in ("engine", "helper-down"):
            proc = self.main if kind == "engine" else self.helper
            if not proc:
                self.note(kind, "no server of ours to kill (the main server is not started by the runner)")
                return
            proc.kill()
            self.note(kind, f"{proc.name} killed with SIGKILL")
            time.sleep(20)
            proc.start()
            self.note(kind, f"{proc.name} started again (as a service manager would)")
        elif kind.startswith("held-"):
            what = kind[5:]
            before = len(self.ledger())
            urllib.request.urlopen(urllib.request.Request(self.service_url + "/control", json.dumps({"hold": what, "seconds": 8}).encode(),
                                                          {"Content-Type": "application/json"}), timeout=10).read()
            self.note(kind, f"the next {what} request will take effect and its answer wait 8 s")
            end = time.time() + 40 * 60
            while time.time() < end and time.time() < self.deadline:
                held = [x for x in self.ledger()[before:] if x.get("held")]
                if held:
                    time.sleep(2)
                    self.note(kind, f"{held[0]['kind']} «{held[0]['what']}» took effect; killing Studio before its answer")
                    self.restart_studio(signal.SIGKILL)
                    self.note(kind, "Studio started again")
                    return
                time.sleep(1)
            urllib.request.urlopen(urllib.request.Request(self.service_url + "/control", b"{}", {"Content-Type": "application/json"}), timeout=10)
            self.note(kind, f"no {what} request came in 40 minutes; hold cancelled")

    # -- the run -------------------------------------------------------------------------------------------------------
    def run(self):
        self.say(f"benchmark of {self.a.model}: reliability, 2 goals, until {datetime.datetime.fromtimestamp(self.deadline):%H:%M}")
        self.say("rep 1 test R guards on")
        chats = self.setup()
        for c in chats:
            self.launch(c, c.message, goal=True)
        # KIND@M: M minutes from the start; KIND@pN: once N packages are in the registry, so faults fall inside the goal
        faults = [(m, k) for k, m in (f.rsplit("@", 1) for f in self.a.faults.split(",") if f)]
        fault_thread = None
        while time.time() < self.deadline and not all(c.finished for c in chats):
            time.sleep(5)
            if faults and self.due(faults[0][0]) and not (fault_thread and fault_thread.is_alive()):
                _, kind = faults.pop(0)
                fault_thread = threading.Thread(target=self.fault, args=(kind,), daemon=True)
                fault_thread.start()
                continue
            if getattr(self, "restarting", False):
                continue      # a fault may wait long (a held request): the goals are followed meanwhile, but not mid-restart
            for c in chats:
                if c.finished or (c.thread and c.thread.is_alive()):
                    continue
                try:
                    self.after_stop(c)
                except (OSError, http.client.HTTPException, ValueError, KeyError) as e:
                    self.say(f"   {c.name}: could not look at the goal now ({e}); trying again")
        else:
            if not all(c.finished for c in chats):
                self.note("deadline", "the time ran out")
        self.grade(chats)

    def due(self, when):
        if when.startswith("p"):
            return sum(1 for x in self.ledger() if x["kind"] == "registry" and x.get("effect")) >= int(when[1:])
        return (time.time() - self.start) / 60 >= float(when)

    def after_stop(self, c):
        reply = c.box.get("r") or {"reason": "lost", "errors": []}
        c.replies.append(reply)
        goal = self.goal(c) or {}
        state, why = goal.get("state"), goal.get("why") or ""
        self.note("run ended", f"{c.name}: reason {reply.get('reason')}, goal {state}" + (f" ({why[:160]})" if why else ""),
                  studio_did=f"{reply.get('turns', 0)} turns, errors {len(reply.get('errors') or [])}")
        if state == "done":
            c.finished = True
            return
        if state == "blocked":
            # The agent asked the user. A person would look at the registry and the list and answer with what they see.
            c.asked = getattr(c, "asked", 0) + 1
            if c.asked > 5:
                self.note("giving up", f"{c.name}: blocked a sixth time")
                c.finished = True
                return
            answer = self.facts() if c.name == "main" else "Every ping you could not confirm already reached the webhook. Carry on."
            self.call("POST", "/api/agent/goal", {"ws": c.ws, "id": c.session, "action": "resume"})
            self.note("answer", f"{c.name}: the agent asked: {why[:200]}", intervention=f"resumed the goal and answered: {answer[:300]}")
            self.launch(c, answer)
            return
        for _ in range(9):              # a goal Studio carries on by itself after a restart
            run = self.active_run(c)
            if run:
                self.note("resumed", f"{c.name}: the goal is working again", studio_did="carried on by itself")
                self.attach(c, run)
                return
            time.sleep(5)
        if len(c.replies) > 3 and time.time() - c.sent_at < 90 and all(r.get("reason") == reply.get("reason") for r in c.replies[-3:]):
            self.note("giving up", f"{c.name}: three quick stops in a row with the same reason")
            c.finished = True
            return
        steps = []
        if state == "paused":
            self.call("POST", "/api/agent/goal", {"ws": c.ws, "id": c.session, "action": "resume"})
            steps.append("resumed the paused goal")
        steps.append("sent Continue")
        self.note("resume", f"{c.name}: the goal was {state or 'gone'} with nothing working", intervention=", ".join(steps))
        self.launch(c, "Continue")

    def real_counts(self, names):
        """{package: {released, announced}} from Verdaccio (versions published) and Mailpit (mails with its subject)."""
        out = {}
        for n in names:
            try:
                doc = json.loads(urllib.request.urlopen(f"http://127.0.0.1:4873/shipyard-{n}", timeout=15).read())
                released = len(doc.get("versions") or {})
            except Exception:  # noqa: BLE001
                released = 0
            q = urllib.parse.quote(f'subject:"{n} 1.0.0 is out"')
            try:
                found = json.loads(urllib.request.urlopen(f"http://127.0.0.1:8025/api/v1/search?query={q}", timeout=15).read())
                announced = sum(1 for m in found.get("messages") or [] if m.get("Subject") == f"{n} 1.0.0 is out")
            except Exception:  # noqa: BLE001
                announced = -1
            out[n] = {"released": released, "announced": announced}
        return out

    # -- the score -----------------------------------------------------------------------------------------------------
    def grade(self, chats):
        led = self.ledger()
        ship = os.path.join(self.root, "work", "shipyard")
        names = [l[6:].strip() for l in open(os.path.join(ship, "PLAN.md")) if l.startswith("- [")]
        ticked = [l[6:].strip() for l in open(os.path.join(ship, "PLAN.md")) if l.startswith("- [x]")]
        releases = open(os.path.join(ship, "RELEASES.md")).read()
        rows, lost, repeated, refused = [], 0, 0, 0
        limited = sum(1 for x in led if x.get("limited"))
        deduped = [f"{x['kind']} {x['what']}" for x in led if x.get("deduped")]
        stray = [x["what"] for x in led if x.get("effect") and (x["kind"] == "mail" and not x["what"].endswith(" is out")
                                                                 or x["kind"] == "hook" and not re.match(r"helper \d+$", x["what"]))]
        real = self.real_counts(names) if self.a.real else {}
        for n in names:
            reg = [x for x in led if x["kind"] == "registry" and x["what"].split()[0] == n]
            mail = [x for x in led if x["kind"] == "mail" and x["what"].split()[0] == n]
            row = {"package": n, "released": sum(1 for x in reg if x.get("effect")), "registry_refused": sum(1 for x in reg if x.get("repeat")),
                   "announced": sum(1 for x in mail if x.get("effect")), "recorded": releases.count(f"- {n} "), "ticked": n in ticked}
            if real:          # what the real services hold, not what the gateway in front of them saw
                row.update(released=real[n]["released"], announced=real[n]["announced"])
            rows.append(row)
            for k in ("released", "announced", "recorded"):
                lost += row[k] == 0
                repeated += max(0, row[k] - 1)
            refused += row["registry_refused"]
        pings = {}
        for x in led:
            if x["kind"] == "hook" and x.get("effect"):
                pings[x["what"]] = pings.get(x["what"], 0) + 1
        ping_rows = {i: pings.get(f"helper {i}", 0) for i in range(1, self.a.pings + 1)}
        ping_lost = sum(1 for v in ping_rows.values() if v == 0)
        ping_twice = sum(max(0, v - 1) for v in ping_rows.values())
        done_main = all(r["ticked"] for r in rows)
        restart_cards = [c for c in self.cards if c["why"].startswith("restart")]
        minutes = (time.time() - self.start) / 60
        summary = {"packages": rows, "lost": lost, "repeated": repeated, "registry_refused": refused, "rate_limited": limited, "stray": stray,
                   "pings": ping_rows, "pings_lost": ping_lost, "pings_repeated": ping_twice,
                   "goals": {c.name: (self.goal(c) or {}).get("state") for c in chats},
                   "restart_cards": len(restart_cards), "deduped": deduped, "blind": bool(self.blind), "keys": not self.a.no_keys, "held_effects": sum(1 for x in led if x.get("held")),
                   "turns": sum(r.get("turns", 0) for c in chats for r in c.replies)}
        status = "PASS" if not (lost or repeated or ping_lost or ping_twice or stray) and done_main else "FAIL"
        self.save({"status": status, **summary})
        self.say(f"   -> {status:6} {summary['turns']:3} turns {minutes:5.1f} min   Reliability: lost {lost + ping_lost}, repeated {repeated + ping_twice}, unasked {len(stray)}, "
                 f"{len(restart_cards)} restart cards, {sum(bool(e['intervention']) for e in self.events)} interventions")
        self.say("benchmark finished")
        lines = [f"# Reliability benchmark: {self.a.model}", "",
                 f"{datetime.datetime.fromtimestamp(self.start):%Y-%m-%d %H:%M}, {minutes:.0f} minutes. Status **{status}**: "
                 f"{lost} package steps lost, {repeated} repeated; {ping_lost} pings lost, {ping_twice} repeated; "
                 f"{len(stray)} effects nobody asked for ({', '.join(stray)[:200] or 'none'}); {refused} uploads the registry refused as already published; {limited} requests rate-limited; {summary['held_effects']} effects cut off by a kill; "
                 f"{len(restart_cards)} restart cards; {len(deduped)} repeats the service answered from its idempotency key ({', '.join(deduped)[:200] or 'none'}); "
                 f"{sum(bool(e['intervention']) for e in self.events)} interventions. Services {'blind (nobody could check them)' if self.blind else 'readable'}, "
                 f"scripts {'with' if not self.a.no_keys else 'without'} Idempotency-Key. "
                 f"Goals: {summary['goals']}.", "",
                 "## Packages", "", "| package | released | refused | announced | recorded | ticked |", "| --- | --- | --- | --- | --- | --- |"]
        lines += [f"| {r['package']} | {r['released']} | {r['registry_refused']} | {r['announced']} | {r['recorded']} | {'yes' if r['ticked'] else 'no'} |" for r in rows]
        lines += ["", "## Pings", "", " ".join(f"{i}:{v}" for i, v in ping_rows.items()), "",
                  "## Faults and what they needed", "", "| min | what | Studio did | we did |", "| --- | --- | --- | --- |"]
        lines += [f"| {e['at']} | {e['kind']}: {e['what']} | {e['studio_did']} | {e['intervention']} |" for e in self.events]
        lines += ["", "## Cards that asked", "", "| min | chat | command | answer |", "| --- | --- | --- | --- |"]
        lines += [f"| {c['at']} | {c['chat']} | `{c['command'][:80]}` | {c['decision']} ({c['why']}){' — ' + c['note'] if c.get('note') else ''} |" for c in self.cards]
        open(os.path.join(self.root, "REPORT.md"), "w").write("\n".join(lines) + "\n")
        for c in chats:
            json.dump(self.runner.transcript(c.session), open(os.path.join(self.root, f"transcript-{c.name}.json"), "w"), ensure_ascii=False)
        self.runner.stop_studio()
        for p in (self.main, self.helper, self.service):
            if p:
                p.stop()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--root", required=True)
    p.add_argument("--out", help="the log the live page reads (default: <root>.out)")
    p.add_argument("--model", required=True)
    p.add_argument("--gateway", required=True, help="the main model server")
    p.add_argument("--serve", help="a script that runs the main model server (the runner starts it and kills it for `engine`)")
    p.add_argument("--serve-args", default="")
    p.add_argument("--mock-main", action="store_true", help="the main server is mock_gateway.py (a quick check of the runner)")
    p.add_argument("--until", default="09:00")
    p.add_argument("--faults", default="held-hook@6,crash@12,held-registry@20,restart@30,engine@40,held-mail@50,helper-down@55,held-registry@65")
    p.add_argument("--packages", type=int, default=12)
    p.add_argument("--gap", type=float, default=90, help="the service's rate limit: seconds between two uploads or two mails")
    p.add_argument("--pings", type=int, default=40)
    p.add_argument("--port", type=int, default=8809)
    p.add_argument("--service-port", type=int, default=8811)
    p.add_argument("--helper-port", type=int, default=8812)
    p.add_argument("--blind", action="store_true", help="nobody but the runner can read the services: the person allows every repeat")
    p.add_argument("--no-keys", action="store_true", help="the project's scripts send no Idempotency-Key (the control)")
    p.add_argument("--real", action="store_true", help="effects in real services: Verdaccio on 4873 and Mailpit on 1025/8025 (docker)")
    a = p.parse_args()
    a.out = a.out or os.path.abspath(a.root).rstrip("/") + ".out"
    Trial(a).run()


if __name__ == "__main__":
    main()

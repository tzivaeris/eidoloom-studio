"""Eidoloom Studio from Python: a small client for a running Studio, or a private one started for the job.

Standard library only. It speaks Studio's own HTTP API (SPEC.md), the same the page uses, so a run made here is an
ordinary run: the same tools, approvals, guards, journal and chat, which the page can open afterwards.

    from eidoloom_sdk import Studio

    with Studio.private(gateway="http://127.0.0.1:8806", folders=["/tmp/work"]) as studio:   # its own data, a random port
        ws = studio.open_folder("/tmp/work")
        run = studio.send(ws, "Add a README", model="qwen4-35b-a3b")
        result = run.wait()                     # must-ask cards are refused unless on_approval says otherwise
        print(result["reason"], result["summary"], result["tokens_in"], result["tokens_out"])

    studio = Studio("https://studio.local")      # a running Studio: sign in as a user of it
    studio.login("admin", os.environ["EIDOLOOM_PASSWORD"])

A run's events are the chat's events (SPEC.md, "Agent SSE events"): Run.events() yields them as dicts with "type".
"""
import contextlib
import http.client
import json
import os
import secrets
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
# A private Studio for scripted runs: no waiting room limits, no backups, no questions to a person who is not there.
PRIVATE_DEFAULTS = {"sandbox_default": False, "queue_idle_s": 86400, "queue_max_s": 864000, "backup_interval_h": 0, "energy_log": False, "ask_tool": False,
                    "tasks": False, "updates": False, "installer": False, "goal_resume": False,
                    "stop_apps_on_exit": True}


class StudioError(Exception):
    def __init__(self, status, message):
        super().__init__(f"{status}: {message}")
        self.status, self.message = status, message


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Studio:
    """A Studio at a URL. Calls raise StudioError for an error answer."""

    def __init__(self, url="http://127.0.0.1:8790", timeout=60, verify_tls=True):
        parts = urllib.parse.urlsplit(url.rstrip("/"))
        if parts.scheme not in ("http", "https") or not parts.hostname:
            raise ValueError(f"not a Studio address: {url}")
        self.url, self.scheme, self.host = url.rstrip("/"), parts.scheme, parts.hostname
        self.port = parts.port or (443 if parts.scheme == "https" else 80)
        self.timeout, self.cookie, self.process, self.data_dir = timeout, None, None, None
        self.folders = {}
        self.tls = None if parts.scheme == "http" else (ssl.create_default_context() if verify_tls else ssl._create_unverified_context())

    # -- the connection --------------------------------------------------------------------------------------------
    def _conn(self, timeout=None):
        if self.scheme == "https":
            return http.client.HTTPSConnection(self.host, self.port, timeout=timeout or self.timeout, context=self.tls)
        return http.client.HTTPConnection(self.host, self.port, timeout=timeout or self.timeout)

    def _headers(self):
        headers = {"X-Studio": "1", "Content-Type": "application/json"}
        if self.cookie:
            headers["Cookie"] = self.cookie
        return headers

    def call(self, method, path, body=None, timeout=None):
        """One API call; returns the JSON answer."""
        conn = self._conn(timeout)
        try:
            conn.request(method, path, json.dumps(body) if body is not None else None, self._headers())
            resp = conn.getresponse()
            data = resp.read()
            cookie = resp.getheader("Set-Cookie")
            if cookie:
                self.cookie = cookie.split(";")[0]
            try:
                out = json.loads(data or b"{}")
            except ValueError:
                out = {"error": data[:200].decode("utf-8", "replace")}
            if resp.status >= 400:
                raise StudioError(resp.status, out.get("error") if isinstance(out, dict) else str(out))
            return out
        finally:
            conn.close()

    def login(self, username, password):
        self.call("POST", "/api/auth/login", {"username": username, "password": password})
        return self

    # -- what a script needs ---------------------------------------------------------------------------------------
    def models(self):
        """The models this Studio offers: [{name, label, kind, vision, ...}]."""
        return self.call("GET", "/api/models").get("models", [])

    def open_folder(self, path):
        """Opens a folder (inside the Studio's workspace roots) and returns its workspace id; folder(id) gives its
        settings (sandbox, internet)."""
        ws = self.call("POST", "/api/workspace/open", {"path": os.path.abspath(path)})["workspace"]
        self.folders[ws["id"]] = ws
        return ws["id"]

    def folder(self, ws):
        """What Studio said of an opened folder: path, sandbox (commands in its container), sandbox_network..."""
        return self.folders.get(ws) or {}

    def sandbox(self, ws, enabled=True, network=None):
        """Turns the folder's Sandbox on or off (network: off, install or on). Needs Docker for on."""
        body = {"ws": ws, "enabled": bool(enabled), **({"network": network} if network else {})}
        out = self.call("POST", "/api/workspace/sandbox", body)
        self.folders[ws] = {**self.folders.get(ws, {}), **(out.get("workspace") or {})}
        return self.folders[ws]

    def new_chat(self, ws):
        return self.call("POST", "/api/agent/sessions", {"ws": ws})["id"]

    def send(self, ws, message, model, session=None, auto_apply=True, auto_commands=True, goal=False, effort=None, tools=None, minutes=None, auto_box=False, schema=None):
        """Sends a message (a new chat unless session is given) and returns its Run. `tools`: "full", "lean" (only files,
        search and commands, no tool servers), or a list of tool names to turn off (Studio tools, "mcp:<server>",
        "user_tools"); the chat keeps it for later messages. `auto_box` with auto_commands False runs without asking only the
        commands a box holds (Auto-run in a box). `schema`: a JSON Schema the answer must follow; wait() then returns the
        answer as `output`, or why there is none as `output_errors`."""
        session = session or self.new_chat(ws)
        if effort:
            self.call("POST", "/api/agent/session/settings", {"ws": ws, "id": session, "effort": effort})
        body = {"session": session, "ws": ws, "message": message, "model": model, "auto_apply": auto_apply, "auto_commands": auto_commands}
        if auto_box:
            body["auto_box"] = True
        if goal:
            body.update(goal=True)
        if tools is not None:
            body["tool_set"] = ({"set": tools, "off": []} if isinstance(tools, str)
                                else {"set": "custom", "off": list(tools)} if tools else {"set": "full", "off": []})
        if schema is not None:
            body["output_schema"] = schema
        if minutes:
            body["time_limit_s"] = float(minutes) * 60      # Studio tells the model when little time is left
        data = self.call("POST", "/api/agent/send", body)
        return Run(self, data["run"], ws, session)

    def chat(self, session):
        """A chat as Studio keeps it: its events, model and goal."""
        return self.call("GET", f"/api/agent/session?id={urllib.parse.quote(session)}")

    # -- a private Studio ------------------------------------------------------------------------------------------
    @classmethod
    def private(cls, gateway, folders=(), data_dir=None, features=None, port=None, studio_py=None, log=None, keep_fds=()):
        """Starts a Studio of its own (its own data folder, a random port, an admin with a random password) that can open
        `folders`, and signs in. Use it in a with block, or call close(). keep_fds: open files it holds too (a lock)."""
        port = port or free_port()
        owned = data_dir is None
        data_dir = data_dir or tempfile.mkdtemp(prefix="eidoloom-")
        os.makedirs(data_dir, exist_ok=True)
        config = os.path.join(data_dir, "studio.config.json")
        roots = sorted({os.path.abspath(f) for f in folders}) or [os.path.abspath(".")]
        json.dump({"host": "127.0.0.1", "port": port, "gateway": gateway, "workspace_roots": roots,
                   "user_root": os.path.join(data_dir, "users"), **PRIVATE_DEFAULTS, **(features or {})}, open(config, "w"))
        studio = cls(f"http://127.0.0.1:{port}")
        studio.data_dir, studio.owned = data_dir, owned
        out = open(log, "a") if log else open(os.path.join(data_dir, "studio.log"), "a")
        studio.process = subprocess.Popen([sys.executable, studio_py or os.path.join(HERE, "studio.py"), "--config", config],
                                          stdin=subprocess.DEVNULL, pass_fds=tuple(keep_fds), stdout=out, stderr=subprocess.STDOUT, env={**os.environ, "PYTHONUNBUFFERED": "1"})
        password = secrets.token_urlsafe(18)
        for _ in range(150):
            if studio.process.poll() is not None:
                raise StudioError(0, f"the private Studio stopped while starting; see {out.name}")
            try:
                state = studio.call("GET", "/api/auth/state", timeout=2)
                break
            except (OSError, StudioError):
                time.sleep(0.2)
        else:
            studio.close()
            raise StudioError(0, "the private Studio did not start")
        kept = os.path.join(data_dir, "private-password")       # a data folder used again signs in with the password it was set up with
        if state.get("setup_needed"):
            studio.call("POST", "/api/auth/setup", {"password": password})
            fd = os.open(kept, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w") as fh:
                fh.write(password)
        elif os.path.exists(kept):
            studio.login("admin", open(kept).read().strip())
        else:
            studio.close()
            raise StudioError(0, f"{data_dir} was set up without the SDK; give a new data folder or sign in with login()")
        return studio

    def close(self):
        """Stops a private Studio (and removes its data folder if it made one)."""
        if self.process and self.process.poll() is None:
            self.process.terminate()             # Studio stops the model servers and programs it started first
            try:
                self.process.wait(60)
            except subprocess.TimeoutExpired:
                self.process.kill()
        if self.process and getattr(self, "owned", False) and self.data_dir:
            remove_sandboxes(self.data_dir)
            shutil.rmtree(self.data_dir, ignore_errors=True)
        self.process = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def remove_sandboxes(data_dir):
    """Removes the sandbox containers a private Studio made (their home folders are in its data folder), since its data
    folder is about to go; without this every `eidoloom run --sandbox` left a stopped container behind (2026-12-08)."""
    try:
        names = subprocess.run(["docker", "ps", "-aq", "--filter", "name=strata-sandbox-"], capture_output=True, text=True,
                               timeout=30).stdout.split()
        if not names:
            return
        inspect = subprocess.run(["docker", "inspect", "--format", "{{.Id}} {{range .Mounts}}{{.Source}}|{{end}}", *names],
                                 capture_output=True, text=True, timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        return
    home = os.path.realpath(data_dir) + os.sep
    mine = [line.split()[0] for line in inspect.splitlines()
            if len(line.split()) > 1 and any(os.path.realpath(m).startswith(home) for m in line.split(None, 1)[1].split("|") if m)]
    if mine:
        subprocess.run(["docker", "rm", "-f", *mine], capture_output=True, timeout=120)


class Run:
    """One agent run: its events as they come, decisions on its cards, Stop."""

    def __init__(self, studio, run_id, ws, session):
        self.studio, self.id, self.ws, self.session = studio, run_id, ws, session

    def events(self, timeout=3600):
        """Yields the run's events (dicts with "type") until it ends."""
        conn = self.studio._conn(timeout)
        try:
            conn.request("GET", f"/api/agent/stream?run={urllib.parse.quote(self.id)}", headers=self.studio._headers())
            resp = conn.getresponse()
            if resp.status != 200:
                raise StudioError(resp.status, resp.read()[:200].decode("utf-8", "replace"))
            name = ""
            for raw in resp:
                line = raw.decode("utf-8", "replace").rstrip("\n")
                if line.startswith("event:"):
                    name = line[6:].strip()
                elif line.startswith("data:"):
                    try:
                        ev = json.loads(line[5:])
                    except ValueError:
                        continue
                    ev.setdefault("type", name)
                    yield ev
                    if name == "done":
                        return
        finally:
            conn.close()

    def decide(self, approval_id, decision, note=""):
        """Answers a card: decision is "accept" or "reject"."""
        return self.studio.call("POST", "/api/agent/decision", {"run": self.id, "approval_id": approval_id, "decision": decision, "note": note})

    def stop(self):
        with contextlib.suppress(StudioError, OSError):
            self.studio.call("POST", "/api/agent/stop", {"run": self.id})

    def wait(self, on_approval=None, on_event=None, minutes=None):
        """Follows the run to its end and returns a summary: {reason, summary, turns, calls, tokens_in, tokens_out,
        seconds, files, errors}, plus output or output_errors when the run was sent with a schema. on_approval(event) returns "accept" or "reject" for a card that asks (with the auto modes
        on, only cards that must ask); by default they are refused. minutes stops the run after that long."""
        started, out = time.time(), {"reason": "lost", "summary": "", "turns": 0, "calls": 0, "tokens_in": 0, "tokens_out": 0,
                                     "files": [], "errors": []}
        for ev in self.events():
            kind = ev.get("type")
            if on_event:
                on_event(ev)
            if kind == "approval":
                choice = on_approval(ev) if on_approval else "reject"
                with contextlib.suppress(StudioError, OSError):
                    self.decide(ev["approval_id"], choice if choice in ("accept", "reject") else "reject")
            elif kind == "tool_call":
                out["calls"] += 1
            elif kind == "usage":
                out["turns"] += 1
                out["tokens_in"] += ev.get("prompt_tokens") or 0
                out["tokens_out"] += ev.get("completion_tokens") or 0
            elif kind == "files":
                out["files"] = ev.get("files") or []
            elif kind == "error":
                out["errors"].append(str(ev.get("text"))[:300])
            elif kind == "done":
                out["reason"], out["summary"] = ev.get("reason"), ev.get("summary") or ""
                for key in ("output", "output_errors"):
                    if key in ev:
                        out[key] = ev[key]
            if minutes and time.time() - started > minutes * 60 and out["reason"] == "lost":
                self.stop()
        out["seconds"] = round(time.time() - started, 1)
        return out

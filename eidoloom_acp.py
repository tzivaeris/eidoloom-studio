"""Eidoloom inside an editor: an agent for the Agent Client Protocol (ACP, agentclientprotocol.com), which Zed, the JetBrains
IDEs and others speak. The editor starts `eidoloom acp` and talks JSON-RPC with it, one message a line, over standard input
and output.

Each project folder gets a private Studio with data of its own, kept between sessions (chats, skills, undo points) under
~/.local/share/eidoloom/acp/, so a chat can be opened again later. The chat's runs are ordinary Studio runs: the same tools,
guards and cards. A card becomes the editor's permission question; cards that must ask are never offered an "always".
With --url the chats are those of a running Studio on this computer instead.

Standard library only. Nothing but protocol messages goes to standard output; everything else goes to standard error.
"""
import contextlib
import fcntl
import hashlib
import http.client
import json
import os
import re
import signal
import sys
import threading
import time
import urllib.parse

from eidoloom_sdk import Run, Studio, StudioError, remove_sandboxes

PROTOCOL = 1
MODES = [("ask", "Ask", "Every file change and command asks first"),
         ("edits", "Auto-apply edits", "Files are changed and deleted without asking (undo points are kept); commands ask"),
         ("box", "Auto in a box", "File changes, and commands that stay inside the project, run without asking; the rest asks"),
         ("auto", "Auto", "File changes and commands run without asking; pushes, publishes, deploys and other risky steps still ask"),
         ("plan", "Plan first", "Look and propose a plan; nothing is changed until you approve it")]
AUTO = {"ask": (False, False), "edits": (True, False), "box": (True, False), "auto": (True, True), "plan": (False, False)}
EFFORTS = ("none", "low", "medium", "high", "xhigh")
COMMANDS = [("plan", "Look and propose a plan, changing nothing", "what to plan"),
            ("goal", "Keep working in rounds until this is reached (also: pause, resume, clear)", "the goal"),
            ("compact", "Summarize the chat for the model, to make room", None),
            ("continue", "Carry on from where the agent stopped", None)]
KINDS = {"read_file": "read", "list_files": "read", "repo_map": "read", "find_symbol": "search", "search": "search", "search_chats": "search",
         "write_file": "edit", "replace_in_file": "edit", "write_document": "edit", "save_picture": "edit", "rename_symbol": "edit",
         "delete_file": "delete", "run": "execute", "view_page": "fetch", "open_preview": "fetch", "delegate": "think"}
EDITING = ("edit", "delete")
QUIET = ("plan", "finish")            # shown as the plan and as the answer, not as tool rows
MAX_ATTACHMENTS, MAX_OUTPUT = 8, 12000
PARSE, INVALID, NO_METHOD, BAD_PARAMS, INTERNAL, NOT_FOUND = -32700, -32600, -32601, -32602, -32603, -32002
HELD_RE = re.compile(r"<(tool_call|function=|\|tool)")
GREEK_RE = re.compile(r"[\u0370-\u03ff\u1f00-\u1fff]")


class RpcError(Exception):
    def __init__(self, code, message, data=None):
        super().__init__(message)
        self.code, self.message, self.data = code, message, data


def log(text):
    print(f"eidoloom acp: {text}", file=sys.stderr, flush=True)


def fenced(text):
    """Text as a code block whose fence is longer than any inside it."""
    ticks = max([2] + [len(m) for m in re.findall(r"`+", text)]) + 1
    return "`" * ticks + "\n" + text.rstrip("\n") + "\n" + "`" * ticks


def text_block(text):
    return {"type": "content", "content": {"type": "text", "text": text}}


def expand_command(text, args):
    """A project command's text as a message, like the page's expandCommand: the words after the name at {{args}} or
    $ARGUMENTS, else after the text; !{command} and @{file} as words, so the agent's command still asks."""
    text = re.sub(r"!\{([^}]+)\}|!`([^`]+)`", lambda m: f"(run `{(m.group(1) or m.group(2)).strip()}` and use its output)", text)
    text = re.sub(r"@\{([^}]+)\}", lambda m: "@" + m.group(1).strip(), text)
    out, placed = re.subn(r"\{\{\s*args\s*\}\}|\$ARGUMENTS\b", lambda m: args, text)
    return (out if placed or not args else f"{out}\n\n{args}").strip()


def rows_diff(path, change):
    """The diff of a file_changed event (numbered rows), one piece per separate change."""
    out, old, new = [], [], []

    def flush():
        if old or new:
            out.append({"type": "diff", "path": path, "oldText": "\n".join(old) + "\n" if old else None, "newText": "\n".join(new) + "\n" if new else ""})
        old.clear(), new.clear()
    for kind, _, _, text in (change or {}).get("rows") or []:
        if kind == "sep":
            flush()
        if kind in ("ctx", "del"):
            old.append(text)
        if kind in ("ctx", "add"):
            new.append(text)
    flush()
    return out


# ---------------------------------------------------------------------------
# The folder's Studio
# ---------------------------------------------------------------------------

def data_root():
    return os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "eidoloom", "acp")


def folder_home(cwd):
    real = os.path.realpath(cwd)
    name = re.sub(r"[^\w.-]+", "_", os.path.basename(real))[:40] or "root"
    return os.path.join(data_root(), f"{name}-{hashlib.sha1(real.encode()).hexdigest()[:10]}")


def read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


class Folder:
    """One project folder and the Studio that serves it. Two editor windows on the same folder get a Studio each (slot 0, 1...),
    since a data folder belongs to one Studio. The Studio holds the lock too, so it lasts until both have ended."""

    def commands(self):
        """{name: command} of the project's own commands and, in a running Studio, the person's."""
        try:
            d = self.studio.call("GET", f"/api/commands?ws={self.ws}")
        except (StudioError, OSError):
            return {}
        return {c["name"].lower(): {"file": "yours", **c} for c in [*d["commands"], *d["project"]]}

    def __init__(self, opts, cwd, slot=None):
        self.cwd, self.lock, self.mcp, self.boxed = os.path.realpath(cwd), None, {}, bool(opts.sandbox or opts.internet)
        if opts.url:
            password = os.environ.get("EIDOLOOM_PASSWORD")
            if not password:
                raise RpcError(INTERNAL, "Set EIDOLOOM_PASSWORD in the agent's env to sign in to " + opts.url)
            self.private, self.studio = False, Studio(opts.url, verify_tls=not opts.insecure).login(opts.user, password)
        else:
            self.private, data = True, self.take_slot(slot)
            features = {"max_turns": opts.max_turns, "ask_tool": True, "parent_pid": os.getpid(), "editor_client": True, **opts.features}
            self.studio = Studio.private(opts.gateway, folders=[self.cwd], data_dir=data, features=features, keep_fds=[self.lock.fileno()])
        try:
            self.ws = self.studio.open_folder(self.cwd)
            if self.private and self.boxed:
                self.studio.sandbox(self.ws, True, opts.internet)
        except BaseException:
            self.close()
            raise

    def take_slot(self, wanted):
        home = folder_home(self.cwd)
        for n in [wanted] if wanted is not None else range(100):
            data = os.path.join(home, str(n))
            os.makedirs(data, mode=0o700, exist_ok=True)
            fh = open(os.path.join(data, "lock"), "a")
            until = time.time() + (6 if wanted is not None else 0)      # the Studio of an editor just closed may still be ending
            while True:
                try:
                    fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except OSError:
                    if time.time() >= until:
                        fh.close()
                        break
                    time.sleep(0.2)
            if fh.closed:
                continue
            self.lock = fh
            with open(os.path.join(home, "folder.json"), "w", encoding="utf-8") as out:
                json.dump({"folder": self.cwd}, out)
            return data
        raise RpcError(INTERNAL, "This chat is open in another editor window; close it there first." if wanted is not None
                       else "Too many editor windows are open on this folder.")

    def add_servers(self, servers):
        """The editor's own tool servers, for this folder's private Studio. A running Studio keeps its own list."""
        if not servers:
            return
        if not self.private:
            log("the editor's tool servers are not passed to a running Eidoloom Studio; add them there")
            return
        for s in servers:
            name = re.sub(r"[^A-Za-z0-9_-]+", "-", str(s.get("name") or "")).strip("-_")[:32]
            pairs = lambda key: {str(p["name"]): str(p["value"]) for p in s.get(key) or [] if isinstance(p, dict) and "name" in p and "value" in p}
            if not name or s.get("type") == "sse" or not (s.get("command") or s.get("url")):
                log(f"tool server {s.get('name')!r} left out: only stdio and http servers work")
                continue
            spec = {"name": name, "approval": "with_commands", "enabled": True}
            spec.update({"transport": "http", "url": s["url"], "headers": pairs("headers")} if s.get("url")
                        else {"transport": "stdio", "command": s["command"], "args": [str(a) for a in s.get("args") or []], "env": pairs("env")})
            self.mcp[name] = spec
        self.studio.call("POST", "/api/admin/mcp", {"servers": list(self.mcp.values())})

    def forget_servers(self):
        """Servers of an earlier editor session, which may hold its keys, do not start again by themselves."""
        if self.private:
            with contextlib.suppress(StudioError, OSError):
                self.studio.call("POST", "/api/admin/mcp", {"servers": []})

    def close(self):
        if getattr(self, "studio", None) and self.private:
            self.forget_servers()
            self.studio.close()
            if self.boxed:
                remove_sandboxes(self.studio.data_dir)      # the container; its home folder stays in the data
        if self.lock:
            self.lock.close()
            self.lock = None


def saved_chats(cwd=None):
    """The chats of every folder's private Studios, read from disk: [(folder, slot, chat)]."""
    root = data_root()
    homes = [folder_home(cwd)] if cwd else [os.path.join(root, n) for n in (sorted(os.listdir(root)) if os.path.isdir(root) else [])]
    for home in homes:
        folder = (read_json(os.path.join(home, "folder.json")) or {}).get("folder")
        if not folder:
            continue
        for slot in sorted(n for n in os.listdir(home) if n.isdigit()):
            sessions = os.path.join(home, slot, "data", "sessions")
            for name in os.listdir(sessions) if os.path.isdir(sessions) else []:
                chat = read_json(os.path.join(sessions, name)) if name.endswith(".json") else None
                if isinstance(chat, dict) and chat.get("id") and chat.get("messages"):
                    yield folder, int(slot), chat


# ---------------------------------------------------------------------------
# Studio's events as the editor's updates
# ---------------------------------------------------------------------------

# The name shown in an editor. Products whose name ends in the same word stay.
OUR_NAME_RE = re.compile(r"\b(Eidoloom )?(?<!Android )(?<!Visual )(?<!LM )(?<!Strata )Studio\b")
# A command's output is its own: only the sentences Studio adds to it are renamed.
OUR_LINE_RE = re.compile(r"^(?:Studio (?:note|checked|put|kept|stopped|asks|asked|did|could|held|made|ran|saved|gave|showed)\b|Not run: |Not shown|The user rejected)")


def named(text):
    return OUR_NAME_RE.sub("Eidoloom", text) if isinstance(text, str) else text


def named_lines(text):
    """The same in a tool's output, for Studio's own lines and what follows them in the same paragraph."""
    out, ours = [], False
    for line in text.split("\n"):
        ours = bool(OUR_LINE_RE.match(line)) or ours and bool(line.strip())
        out.append(named(line) if ours else line)
    return "\n".join(out)


class Updates:
    """Turns a run's events into session/update notifications. `replay`: a saved chat is shown again, nothing asks."""

    def __init__(self, session, replay=False):
        self.session, self.replay, self.send = session, replay, session.update
        self.calls, self.current, self.cards = {}, None, {}
        self.n, self.text, self.sent, self.hold = 0, "", 0, replay
        self.plan, self.step, self.load, self.last_error, self.done = [], 0, None, "", None

    # -- the model's words -----------------------------------------------------------------------------------------
    def say(self, text, kind="agent_message_chunk"):
        if text:
            self.send({"sessionUpdate": kind, "content": {"type": "text", "text": text}, "messageId": f"{self.session.tag}-{self.n}"})

    def beside(self, text):
        """Says in the chat what a card carries besides its diff or command: why it asks, what is sent to GitHub, what a choice
        means. Zed shows that on the card; PyCharm 2026.3 leaves it out of an edit's card and cuts it to one line for a command."""
        if text and not self.replay and not self.session.server.shows_notes:
            self.flush()
            self.n += 1
            self.say(text)

    def token(self, text):
        """Streams a reply. Greek replies wait for their end, because Studio may mend words or send the whole reply back, and a
        chunk cannot be taken back; tool calls written as text wait too, since Studio reads them out of the reply."""
        if not self.text:
            self.n += 1
        self.text += text
        if self.hold or GREEK_RE.search(self.text):
            return
        found = HELD_RE.search(self.text)
        end = found.start() if found else len(self.text) - (len(self.text) - self.text.rfind("<") if "<" in self.text[-12:] else 0)
        if end > self.sent:
            self.say(self.text[self.sent:end])
            self.sent = end

    def flush(self):
        if len(self.text) > self.sent and (self.text[self.sent:].strip() or self.sent):
            self.say(self.text[self.sent:])
        self.text, self.sent = "", 0

    def fixed(self, text):
        """Studio corrected the reply just written."""
        if not self.sent:
            self.text = text
        elif text.startswith(self.text[:self.sent]):
            self.text = text
        else:
            self.text = self.text[:self.sent]         # already shown and only tidied: leave it, without the part held back

    def dropped(self):
        if self.sent:
            self.say("\n\n*(Eidoloom asked the model to write this reply again.)*")
        self.text, self.sent = "", 0

    # -- tool calls ------------------------------------------------------------------------------------------------
    def place(self, rel):
        return os.path.normpath(os.path.join(self.session.folder.cwd, rel)) if isinstance(rel, str) and rel else None

    def title(self, name, args):
        what = args.get("path") or args.get("url") or args.get("name") or ""
        if name == "run":
            return " ".join(str(args.get("command") or "").split())[:300]          # plain: Zed and others show a command's title as it is
        if name == "search":
            return f"Search “{str(args.get('query') or '')[:120]}”"
        if name.startswith("mcp__"):
            return ": ".join(p for p in name.split("__", 2)[1:] if p)
        verb = {"read_file": "Read", "list_files": "List", "write_file": "Write", "replace_in_file": "Edit", "delete_file": "Delete",
                "delegate": "Helper agent", "use_skill": "Use skill"}.get(name, name.replace("_", " ").capitalize())
        return f"{verb} {what}".strip()[:300]

    def call(self, call_id, title, kind, status, args=None, locations=None):
        self.calls[call_id] = {"kind": kind, "title": title, "diffs": [], "notes": [], "asked": set(), "open": True}
        self.send({"sessionUpdate": "tool_call", "toolCallId": call_id, "title": title, "kind": kind, "status": status,
                   **({"rawInput": args} if args else {}), **({"locations": locations} if locations else {})})

    def change(self, call_id, status=None, **more):
        entry = self.calls[call_id]
        content = entry["notes"] + entry["diffs"]
        if status in ("completed", "failed"):
            entry["open"] = False
        self.send({"sessionUpdate": "tool_call_update", "toolCallId": call_id, **({"status": status} if status else {}),
                   **({"content": content} if content else {}), **more})

    def tool_call(self, ev):
        name, args = ev.get("name") or "", ev.get("args") if isinstance(ev.get("args"), dict) else {}
        self.progress(args.get("progress"))
        self.current = None
        if name in QUIET:
            return
        args = {k: v for k, v in args.items() if k != "progress"}
        path = self.place(args.get("path"))
        line = args.get("start_line")
        where = [{"path": path, **({"line": line} if type(line) is int and line > 0 else {})}] if path and "://" not in str(args["path"]) else None
        title = ("Helper: " if ev.get("sub") else "") + self.title(name, args)
        self.call(ev["id"], title, KINDS.get(name, "other"), "in_progress", args, where)
        self.current = ev["id"]

    def tool_result(self, ev):
        entry = self.calls.get(ev.get("id"))
        if not entry:
            return
        ok, out = ev.get("ok"), str(ev.get("output") or "")
        out = named_lines(out) if entry["kind"] not in ("read", "search") else out          # a file is shown as it is
        if out.strip() and not (ok and entry["kind"] in EDITING):
            entry["notes"].append(text_block(fenced(out[-MAX_OUTPUT:]) if entry["kind"] == "execute" else out[:MAX_OUTPUT]))
        self.change(ev["id"], "completed" if ok else "failed")
        if self.current == ev["id"]:
            self.current = None

    def file_changed(self, ev):
        path = self.place(ev.get("path"))
        holder = self.current if self.current in self.calls else None
        if any(path in c["asked"] for c in self.calls.values()):        # its card showed the same change
            for c in self.calls.values():
                c["asked"].discard(path)
            return
        diffs = rows_diff(path, ev.get("change"))
        if holder and diffs:
            self.calls[holder]["diffs"] += diffs
            self.change(holder)

    # -- cards -----------------------------------------------------------------------------------------------------
    def card(self, ev):
        """The tool call a card belongs to, with what it asks about on it. Returns its id."""
        kind = {"edit": "edit", "skill": "other", "command": "execute", "mcp": "other", "mcp_ask": "other", "question": "other"}.get(ev.get("kind"), "other")
        if ev.get("action") == "delete":
            kind = "delete"
        entry = self.calls.get(self.current)
        if not entry or not entry["open"] or entry["kind"] != kind:         # e.g. the edit a command made, or Studio's test run
            call_id = "card-" + ev["approval_id"]
            title = {"execute": " ".join(str(ev.get("command") or "").split())[:300],
                     "edit": f"Edit {ev.get('path')}", "delete": f"Delete {ev.get('path')}"}.get(kind, str(ev.get("kind")).capitalize())
            self.call(call_id, title, kind, "pending", None, [{"path": self.place(ev["path"])}] if ev.get("path") else None)
            entry = self.calls[call_id]
            entry["own"] = True
        else:
            call_id = self.current
        notes = []
        if ev.get("warning"):
            notes.append("⚠️ " + named(str(ev["warning"])))
        command = str(ev.get("command") or "")
        if kind == "execute" and command and command != entry["title"]:        # a short command is the title already
            notes.append(fenced(command))
        if ev.get("server") == "GitHub":                # a pull request, a comment: what is sent, word for word
            notes.append(f"**{ev.get('tool')}**\n\n{fenced(str(ev.get('arguments') or ''))}")
        if ev.get("kind") == "skill":
            notes.append(f"**{ev.get('name') or ''}**: {ev.get('description') or ''}\n\n{ev.get('instructions') or ''}")
        entry["notes"] = [text_block("\n\n".join(notes))] if notes else []
        self.beside("\n\n".join(notes))
        if kind in EDITING and ev.get("path"):
            path = self.place(ev["path"])
            entry["diffs"] = [d for d in entry["diffs"] if d["path"] != path]
            entry["diffs"].append({"type": "diff", "path": path, "oldText": ev.get("old") or None, "newText": ev.get("new") or ""})
            entry["asked"].add(path)
        self.cards[ev["approval_id"]] = call_id
        self.change(call_id, "pending")
        return call_id

    def resolved(self, ev):
        call_id = self.cards.pop(ev.get("approval_id"), None)
        if not call_id:
            return
        yes, entry = ev.get("decision") == "accept", self.calls[call_id]
        if not yes:
            entry["asked"].clear()
        if entry.get("own"):
            self.change(call_id, "completed" if yes else "failed")
        elif yes:
            self.change(call_id, "in_progress")

    # -- the plan and the rest -------------------------------------------------------------------------------------
    def progress(self, text):
        found = re.match(r"\s*(\d+)\s*/\s*(\d+)", str(text or ""))
        if found and self.plan and int(found[1]) > self.step:
            self.step = min(int(found[1]), len(self.plan))
            self.show_plan()

    def show_plan(self, finished=False):
        if self.plan:
            state = lambda i: "completed" if i < self.step or (finished and i == self.step) else "in_progress" if i == self.step and not finished else "pending"
            self.send({"sessionUpdate": "plan", "entries": [{"content": s, "priority": "medium", "status": state(i)} for i, s in enumerate(self.plan, 1)]})

    def loading(self, ev):
        """A model being loaded can take a minute: a row of its own says so."""
        load = ev.get("load")
        if load:
            title = f"Loading the model… {load.get('percent') or 0}%"
            if not self.load:
                self.load = f"load-{self.session.tag}-{ev.get('seq')}"
                self.call(self.load, title, "think", "in_progress")
            else:
                self.change(self.load, title=title)
        elif self.load:
            self.change(self.load, "completed", title="Model loaded")
            self.load = None

    def notice(self, text, severity="info"):
        text = named(text)
        if self.session.server.client.get("session", {}).get("notices") is not None and not self.replay:
            self.send({"sessionUpdate": "notice", "severity": severity, "title": text})
        else:
            self.n += 1
            self.say(f"*{text}*\n\n")

    def handle(self, ev):
        kind = ev.get("type")
        if kind == "token":
            return self.token(ev.get("text") or "")
        if kind in ("usage", "status", "thinking", "text_fixed", "sent_back") or str(kind).startswith("guard_"):
            if kind == "text_fixed":
                self.fixed(ev.get("text") or "")
            elif kind == "sent_back":
                self.dropped()
            elif kind == "thinking":
                self.flush()
                self.say(ev.get("text"), "agent_thought_chunk")
            elif kind == "status" and not self.replay:
                self.loading(ev)
            elif kind == "usage" and ev.get("context_tokens"):
                self.send({"sessionUpdate": "usage_update", "used": (ev.get("prompt_tokens") or 0) + (ev.get("completion_tokens") or 0), "size": ev["context_tokens"]})
            return None
        if self.load and not self.replay:
            self.loading({})
        self.flush()
        if kind == "tool_call":
            self.tool_call(ev)
        elif kind == "tool_result":
            self.tool_result(ev)
        elif kind == "file_changed":
            self.file_changed(ev)
        elif kind == "approval":
            call_id = self.card(ev)
            if not self.replay:
                self.session.ask(ev, call_id)
        elif kind == "approval_resolved":
            self.resolved(ev)
        elif kind == "plan":
            self.plan, self.step = [str(s) for s in ev.get("steps") or []], 1
            self.show_plan()
        elif kind == "user":
            if self.replay:
                self.n += 1
                self.say(ev.get("text"), "user_message_chunk")
                self.plan = []
        elif kind == "error":
            self.last_error = str(ev.get("text") or "")
            self.notice(self.last_error, "error")
        elif kind == "notice":
            self.notice(str(ev.get("text") or ""), "warning")
        elif kind == "restart_calls":
            self.notice("Eidoloom was stopped while the agent worked. The agent has been told what had run and what was cut off.", "warning")
        elif kind == "compacted":
            self.notice("The earlier chat was summarized for the model, to make room.")
        elif kind == "goal" and ev.get("state") in ("paused", "done", "blocked"):
            self.notice(f"Goal {ev['state']}. {ev.get('why') or ''}".strip())
        elif kind == "check" and ev.get("status") == "not_run":
            self.notice(f"The tests did not run (`{ev.get('command') or ''}` found no tests, or its runner is not installed), so this work is not checked.", "warning")
        elif kind == "check" and ev.get("status") in ("passed", "failed"):
            call_id = f"check-{self.session.tag}-{ev.get('seq')}"
            self.call(call_id, f"Tests {ev['status']}: `{ev.get('command') or ''}`", "execute", "in_progress")
            if ev.get("output"):
                self.calls[call_id]["notes"] = [text_block(fenced(str(ev["output"])[-MAX_OUTPUT:]))]
            self.change(call_id, "completed" if ev["status"] == "passed" else "failed")
        elif kind == "words_left":
            self.notice("Words to check in the files: " + "; ".join(f"{f['path']}: {', '.join(f['words'])}" for f in ev.get("files") or []), "warning")
        elif kind == "done":
            self.finish(ev)
        return None

    def finish(self, ev):
        self.done = ev
        if ev.get("reason") == "finished" or (ev.get("reason") == "answered" and self.step == len(self.plan)):
            self.step = len(self.plan) if self.step >= len(self.plan) - 1 else self.step       # as the page does
            self.show_plan(finished=True)
        if ev.get("summary"):
            self.n += 1
            self.say(str(ev["summary"]))
        for call_id, entry in list(self.calls.items()):
            if entry["open"]:
                self.change(call_id, "failed")
        if ev.get("reason") == "stuck":
            self.notice("The agent stopped because it was going round in circles. " + str(ev.get("stuck") or ""), "warning")
        elif ev.get("silent"):
            self.notice("The model gave an empty answer.", "warning")


# ---------------------------------------------------------------------------
# A chat
# ---------------------------------------------------------------------------

class Session:
    def __init__(self, server, folder, sid, model, mode="ask", effort="", tools="full"):
        self.server, self.folder, self.id, self.model = server, folder, sid, model
        self.mode, self.effort, self.tools = mode, effort, tools
        self.lock, self.busy, self.cancelled, self.planning, self.run = threading.Lock(), False, False, False, None
        self.count, self.tag, self.titled, self.updates = 0, "0", False, None

    def update(self, update):
        self.server.notify("session/update", {"sessionId": self.id, "update": update})

    # -- settings --------------------------------------------------------------------------------------------------
    def modes(self):
        return {"currentModeId": self.mode, "availableModes": [{"id": i, "name": n, "description": d} for i, n, d in MODES]}

    def options(self):
        models = self.server.models(self.folder)
        if self.model not in [m["name"] for m in models]:
            models = [{"name": self.model}] + models if self.model else models
        select = lambda oid, name, category, current, values: {"id": oid, "name": name, "category": category, "type": "select", "currentValue": current, "options": values}
        out = [select("mode", "Mode", "mode", self.mode, [{"value": i, "name": n, "description": d} for i, n, d in MODES])]
        if models:
            out.append(select("model", "Model", "model", self.model, [{"value": m["name"], "name": m.get("label") or m["name"]} for m in models]))
        out.append(select("effort", "Thinking", "thought_level", self.effort or "default",
                          [{"value": "default", "name": "Default"}] + [{"value": e, "name": e.capitalize()} for e in EFFORTS]))
        out.append(select("tools", "Tools", "_tools", self.tools, [{"value": "full", "name": "All tools"},
                          {"value": "lean", "name": "Lean", "description": "Files, search and commands only: a shorter prompt, often better with small models"}]))
        return out

    def set_mode(self, mode, tell=False):
        if mode not in AUTO:
            raise RpcError(BAD_PARAMS, f"unknown mode: {mode}")
        self.mode = mode
        run = self.run
        if run:
            with contextlib.suppress(StudioError, OSError):
                edits, commands = AUTO[mode]
                self.folder.studio.call("POST", "/api/agent/settings", {"run": run.id, "auto_apply": edits, "auto_commands": commands, "auto_box": mode == "box"})
        if tell:
            self.update({"sessionUpdate": "current_mode_update", "currentModeId": mode})
            self.update({"sessionUpdate": "config_option_update", "configOptions": self.options()})

    def set_option(self, key, value):
        offered = {o["id"]: [v["value"] for v in o["options"]] for o in self.options()}
        if key not in offered or value not in offered[key]:
            raise RpcError(BAD_PARAMS, f"unknown option or value: {key}={value}")
        if key == "mode":
            self.set_mode(value)
            self.update({"sessionUpdate": "current_mode_update", "currentModeId": value})
        elif key == "model":
            self.model = value
            self.server.remember_model(value)
        elif key == "effort":
            self.effort = "" if value == "default" else value
            self.folder.studio.call("POST", "/api/agent/session/settings", {"ws": self.folder.ws, "id": self.id, "effort": self.effort})
        else:
            self.tools = value

    # -- cards -----------------------------------------------------------------------------------------------------
    def ask(self, ev, call_id):
        """Puts a card to the person without holding up the run's other events; a late answer to a card that is gone is ignored."""
        threading.Thread(target=self._ask, args=(ev, call_id, self.run), daemon=True).start()

    def permission(self, call, options):
        """The id of the option the person chose, or None (cancelled, refused by the editor, or an unknown answer)."""
        if self.cancelled:
            return None
        try:
            answer = self.server.request("session/request_permission", {"sessionId": self.id, "toolCall": call, "options": options})
        except RpcError as exc:
            log(f"the editor could not ask: {exc.message}")
            return None
        outcome = (answer or {}).get("outcome") or {} if not self.cancelled else {}
        chosen = outcome.get("optionId") if outcome.get("outcome") == "selected" else None
        return chosen if chosen in [o["optionId"] for o in options] else None

    def _ask(self, ev, call_id, run):
        option = lambda oid, name, kind: {"optionId": oid, "name": name, "kind": kind}
        body = {"run": run.id, "approval_id": ev["approval_id"], "decision": "reject", "note": ""}
        try:
            if ev.get("kind") == "question":
                answers = self.questions(ev, call_id, option)
                body.update({"decision": "accept", "answers": answers} if answers else
                            {"note": "The user did not pick a choice here. Write the question in your reply and end your turn; the user answers in the chat."})
            else:
                options = [option("yes", "Allow", "allow_once")]
                always = not ev.get("must_ask") and not ev.get("plan") and not self.planning
                if always and ev.get("kind") in ("edit", "skill"):
                    options.append(option("always", "Allow all file changes in this chat, deletions too", "allow_always"))
                elif always and ev.get("kind") in ("command", "mcp"):
                    options.append(option("always", "Allow everything in this chat (Auto mode)", "allow_always"))
                options.append(option("no", "Reject", "reject_once"))
                warning = {"content": [text_block("⚠️ " + named(str(ev["warning"])))]} if ev.get("warning") else {}
                chosen = self.permission({"toolCallId": call_id, "status": "pending", **self.card_call(call_id, warning)}, options)
                if chosen in ("yes", "always"):
                    body["decision"] = "accept"
                if chosen == "always":
                    self.set_mode("edits" if ev.get("kind") in ("edit", "skill") and self.mode == "ask" else "auto" if ev.get("kind") in ("command", "mcp") else self.mode, tell=True)
            self.folder.studio.call("POST", "/api/agent/decision", body)
        except (StudioError, OSError) as exc:
            if getattr(exc, "status", None) != 404:          # 404: answered meanwhile, or the run ended
                log(f"a card's answer did not arrive: {exc}")

    def card_call(self, call_id, fallback):
        """What the question shows: the tool call's own title, kind and content, for editors that show only the question."""
        entry = self.updates.calls.get(call_id)
        if not entry:
            return fallback
        content = entry["notes"] + entry["diffs"]
        return {"kind": entry["kind"], "title": entry["title"], **({"content": content} if content else fallback)}

    def questions(self, ev, call_id, option):
        answers, questions = [], ev.get("questions") or []
        for q in questions:
            options = [option(f"c{i}", o["label"], "allow_once") for i, o in enumerate(q["options"])] + [option("skip", "Answer in the chat instead", "reject_once")]
            about = "\n".join(f"- **{o['label']}**: {o['description']}" for o in q["options"] if o.get("description"))
            if about:
                self.updates.beside(f"{q['question']}\n\n{about}")
            chosen = self.permission({"toolCallId": call_id, "status": "pending", "title": q["question"], "kind": "other",
                                      **({"content": [text_block(about)]} if about else {})}, options)
            if chosen in (None, "skip"):
                return None
            answers.append({"choices": [q["options"][int(chosen[1:])]["label"]], "text": ""})
        return answers

    # -- a message -------------------------------------------------------------------------------------------------
    def read_prompt(self, blocks):
        """(text, attachments, mentions) of a prompt. A file the editor points at is read by Studio; one whose text differs from
        the disk (unsaved, or a part of it) goes in as the editor sent it."""
        text, attachments, mentions = [], [], []

        def inside(uri):
            parts = urllib.parse.urlsplit(uri or "")
            if parts.scheme not in ("file", "") or not parts.path:
                return None
            path = os.path.realpath(urllib.parse.unquote(parts.path))
            return os.path.relpath(path, self.folder.cwd) if path.startswith(self.folder.cwd.rstrip(os.sep) + os.sep) else None
        for b in blocks:
            kind = b.get("type")
            if kind == "text":
                text.append(str(b.get("text") or ""))
            elif kind == "image":
                attachments.append({"kind": "image", "name": "picture", "data": f"data:{b.get('mimeType')};base64,{b.get('data')}"})
            elif kind == "resource_link":
                rel = inside(b.get("uri"))
                text.append(f"@{rel}" if rel else str(b.get("uri") or b.get("name") or ""))
                if rel and os.path.isfile(os.path.join(self.folder.cwd, rel)):
                    mentions.append(rel)
            elif kind == "resource":
                res = b.get("resource") or {}
                uri, rel = str(res.get("uri") or ""), inside(res.get("uri"))
                text.append(f"@{rel}" if rel else uri)
                if not isinstance(res.get("text"), str):
                    raise RpcError(BAD_PARAMS, f"{uri}: only text can be embedded; attach pictures as pictures")
                disk = None
                if rel and "#" not in uri:
                    with contextlib.suppress(OSError, UnicodeDecodeError), open(os.path.join(self.folder.cwd, rel), encoding="utf-8") as fh:
                        disk = fh.read()
                if disk == res["text"]:
                    mentions.append(rel)
                else:
                    part = urllib.parse.urlsplit(uri).fragment
                    what = (rel or uri or "text").replace("/", " › ") + (f" ({part})" if part else " (as open in the editor, not saved)" if rel else "")
                    attachments.append({"kind": "text", "name": what[-118:], "text": res["text"]})
            else:
                raise RpcError(BAD_PARAMS, f"content of type {kind!r} is not supported")
        mentions = list(dict.fromkeys(mentions))[:5]
        if len(attachments) > MAX_ATTACHMENTS:
            raise RpcError(BAD_PARAMS, f"at most {MAX_ATTACHMENTS} pictures and open files can go with one message")
        joined = "".join(t if t[:1].isspace() or not i else (" " + t if t.startswith("@") and not text[i - 1][-1:].isspace() else t) for i, t in enumerate(text)).strip()
        return joined or ("Look at what I attached." if attachments else ""), attachments, mentions

    def prompt(self, blocks):
        with self.lock:
            if self.busy:
                raise RpcError(INVALID, "The agent is still working on the message before; stop it first.")
            self.busy = True
        try:
            return {"stopReason": self._prompt(blocks)}
        finally:
            self.run, self.busy = None, False

    def _prompt(self, blocks):
        text, attachments, mentions = self.read_prompt(blocks)
        if not text:
            raise RpcError(BAD_PARAMS, "the message is empty")
        if not self.titled:
            self.titled = True
            self.update({"sessionUpdate": "session_info_update", "title": text.splitlines()[0][:60]})
        word, _, rest = text.partition(" ") if text.startswith("/") else ("", "", "")
        rest, extra = rest.strip(), {}
        studio, ws = self.folder.studio, self.folder.ws
        if word == "/compact":
            return self.follow("/api/agent/compact", {"ws": ws, "session": self.id, "model": self.model})
        if word == "/continue":
            text = "Continue from where you stopped."
        elif word == "/goal" and rest in ("pause", "resume", "clear"):
            goal = studio.call("POST", "/api/agent/goal", {"ws": ws, "id": self.id, "action": rest}).get("goal")
            self.say(f"Goal {goal['state']}: {goal.get('text')}" if goal else "The goal is cleared.")
            if rest != "resume":
                return "end_turn"
            text = "Continue from where you stopped."
        elif word and (own := self.folder.commands().get(word[1:].lower())):
            text = expand_command(own["text"], rest)
        elif word in ("/goal", "/plan"):
            if not rest:
                self.say(f"Write it after {word}, in the same message.")
                return "end_turn"
            text, extra = rest, {"goal": True} if word == "/goal" else {"plan_mode": True}
        while True:
            edits, commands = AUTO[self.mode]
            planning = self.planning = bool(extra.get("plan_mode")) or self.mode == "plan"
            body = {"session": self.id, "ws": ws, "message": text, "model": self.model, "auto_apply": edits and not planning, "auto_commands": commands and not planning, "auto_box": self.mode == "box" and not planning,
                    "tool_set": {"set": self.tools, "off": []}, **extra, **({"plan_mode": True} if planning else {})}
            reason = self.follow("/api/agent/send", {**body, **({"attachments": attachments} if attachments else {}), **({"mentions": mentions} if mentions else {})})
            if reason != "end_turn" or not planning or self.updates.done.get("reason") not in ("answered", "finished"):
                return reason
            chosen = self.permission({"toolCallId": f"plan-{self.tag}", "title": "Carry out this plan?", "kind": "switch_mode", "status": "pending"},
                                     [{"optionId": "ask", "name": "Yes, asking before each change", "kind": "allow_once"},
                                      {"optionId": "edits", "name": "Yes, and apply edits by themselves", "kind": "allow_always"},
                                      {"optionId": "stay", "name": "No, keep planning", "kind": "reject_once"}])
            if self.cancelled:
                return "cancelled"
            if chosen not in ("ask", "edits"):
                return "end_turn"
            self.set_mode(chosen, tell=True)
            text, extra, attachments, mentions = "Carry out the plan above.", {}, [], []

    def say(self, text):
        self.update({"sessionUpdate": "agent_message_chunk", "content": {"type": "text", "text": text}})

    def follow(self, route, body):
        """Starts a run, shows it to its end and gives ACP's reason for the end."""
        self.count += 1
        self.tag = f"{self.count}-{int(time.time())}"
        self.updates = updates = Updates(self)
        gone = "Eidoloom stopped. Open the chat again and send /continue to carry on."
        try:
            run = Run(self.folder.studio, self.folder.studio.call("POST", route, body)["run"], self.folder.ws, self.id)
        except OSError as exc:
            raise RpcError(INTERNAL, gone) from exc
        self.run = run
        if self.cancelled:           # the person pressed Stop while the message was on its way
            run.stop()
        with contextlib.suppress(OSError, http.client.HTTPException):
            for ev in run.events(timeout=7 * 86400):
                updates.handle(ev)
        self.run = None
        reason = (updates.done or {}).get("reason")
        if self.cancelled or reason == "stopped":
            return "cancelled"
        if reason in (None, "error"):
            raise RpcError(INTERNAL, updates.last_error or gone)
        return {"max_turns": "max_turn_requests", "cut_off": "max_tokens"}.get(reason, "end_turn")

    def cancel(self):
        self.cancelled = True
        self.server.drop_requests(self.id)
        run = self.run
        if run:
            run.stop()

    def replay(self, chat):
        updates = Updates(self, replay=True)
        for ev in chat.get("events") or []:
            self.tag = f"r{ev.get('seq') or 0}"
            if ev.get("type") in ("user", "done"):
                updates.handle(ev)
                updates.calls, updates.cards, updates.current = {}, {}, None
            else:
                updates.handle(ev)
        updates.flush()
        self.titled = True


# ---------------------------------------------------------------------------
# The protocol
# ---------------------------------------------------------------------------

class Server:
    def __init__(self, opts, stdin, stdout):
        self.opts, self.stdin, self.stdout = opts, stdin, stdout
        self.out_lock, self.lock, self.folder_lock = threading.Lock(), threading.Lock(), threading.Lock()
        self.client, self.ready, self.n = {}, False, 0
        self.shows_notes = False        # whether the editor shows the text on a card; see Updates.beside
        self.waiting, self.folders, self.sessions, self.prompts = {}, [], {}, {}
        self.known, self.closing = {}, False

    # -- messages --------------------------------------------------------------------------------------------------
    def write(self, message):
        line = json.dumps({"jsonrpc": "2.0", **message}, ensure_ascii=False).replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
        with self.out_lock:
            try:
                self.stdout.write(line.encode("utf-8", "replace") + b"\n")
                self.stdout.flush()
            except (OSError, ValueError):
                pass                      # the editor has gone; the end of standard input ends this process

    def notify(self, method, params):
        self.write({"method": method, "params": params})

    def request(self, method, params):
        """Asks the editor something and waits for its answer."""
        with self.lock:
            self.n += 1
            rid = f"e{self.n}"
            slot = self.waiting[rid] = {"event": threading.Event(), "session": params.get("sessionId"), "answer": {"result": None}}
        self.write({"id": rid, "method": method, "params": params})
        slot["event"].wait()
        with self.lock:
            self.waiting.pop(rid, None)
        if "error" in slot["answer"]:
            raise RpcError(INTERNAL, str((slot["answer"]["error"] or {}).get("message")))
        return slot["answer"].get("result")

    def drop_requests(self, session):
        """A cancelled turn's open questions count as unanswered, whatever the editor sends later."""
        with self.lock:
            for slot in self.waiting.values():
                if session is None or slot["session"] == session:
                    slot["event"].set()

    def serve(self):
        for raw in self.stdin:
            if not raw.strip():
                continue
            try:
                message = json.loads(raw)
            except ValueError:
                self.write({"id": None, "error": {"code": PARSE, "message": "not JSON"}})
                continue
            if not isinstance(message, dict):
                self.write({"id": None, "error": {"code": INVALID, "message": "a message must be an object"}})
                continue
            if "method" not in message:
                with self.lock:
                    slot = self.waiting.get(message.get("id")) if isinstance(message.get("id"), str) else None
                if slot and not slot["event"].is_set():
                    slot["answer"] = message
                    slot["event"].set()
                continue
            params = message.get("params") if isinstance(message.get("params"), dict) else {}
            if "id" not in message:
                self.notification(message["method"], params)
            elif message["method"] == "initialize":
                self.answer(message, params)                   # in order: nothing else is answered before it
            else:
                if message["method"] == "session/prompt":          # here, in the order they came: a Stop right behind it must count
                    session = self.sessions.get(params.get("sessionId")) if isinstance(params.get("sessionId"), str) else None
                    if session and not session.busy:
                        session.cancelled = False
                    if isinstance(message["id"], (str, int)):
                        self.prompts[message["id"]] = session
                threading.Thread(target=self.answer, args=(message, params), daemon=True).start()

    def notification(self, method, params):
        if method == "session/cancel":
            session = self.sessions.get(params.get("sessionId"))
        elif method == "$/cancel_request":
            session = self.prompts.get(params.get("requestId", params.get("id")))
        else:
            return
        if session:
            session.cancel() if session.run is None else threading.Thread(target=session.cancel, daemon=True).start()

    def answer(self, message, params):
        rid, after = message["id"], None
        try:
            handler = self.METHODS.get(message["method"])
            if not self.ready and message["method"] != "initialize":
                raise RpcError(INVALID, "initialize first")
            if not handler:
                raise RpcError(NO_METHOD, f"unknown method: {message['method']}")
            result = handler(self, params)
            result, after = result if isinstance(result, tuple) else (result, None)
            self.write({"id": rid, "result": result})
        except RpcError as exc:
            self.write({"id": rid, "error": {"code": exc.code, "message": named(exc.message), **({"data": exc.data} if exc.data else {})}})
        except StudioError as exc:
            self.write({"id": rid, "error": {"code": INTERNAL, "message": named(str(exc.message))}})
        except Exception as exc:                      # an answer is owed whatever happens; the trace goes to the editor's log
            import traceback
            traceback.print_exc()
            self.write({"id": rid, "error": {"code": INTERNAL, "message": f"{type(exc).__name__}: {exc}"}})
        finally:
            self.prompts.pop(rid, None) if isinstance(rid, (str, int)) else None
        if after:
            after()

    # -- what chats need -------------------------------------------------------------------------------------------
    def folder(self, cwd, slot=None):
        if not isinstance(cwd, str) or not os.path.isabs(cwd):
            raise RpcError(BAD_PARAMS, "cwd must be an absolute path")
        if not os.path.isdir(cwd):
            raise RpcError(BAD_PARAMS, f"no folder {cwd}")
        with self.folder_lock:
            if self.closing:
                raise RpcError(INTERNAL, "closing")
            real = os.path.realpath(cwd)
            for f in self.folders:
                process = f.studio.process
                if process is not None and process.poll() is not None:       # its Studio died: a new one takes over its data
                    f.close()
                    self.folders.remove(f)
                    for s in [s for s in self.sessions.values() if s.folder is f]:
                        del self.sessions[s.id]
                    break
            for f in self.folders:
                if f.cwd == real and (slot is None or not f.private or f.slot == slot):
                    return f
            f = Folder(self.opts, real, slot)
            f.slot = int(os.path.basename(f.studio.data_dir)) if f.private else None
            f.forget_servers()
            self.folders.append(f)
            return f

    def models(self, folder):
        """The models that can use tools, kept for a minute so that a menu opens at once."""
        at, models = self.known.get(id(folder), (0, []))
        if time.time() - at > 60 or not models:
            try:
                models = [m for m in folder.studio.models() if m.get("tools") is not False]
            except (StudioError, OSError) as exc:
                log(f"no list of models: {exc}")
                models = []
            self.known[id(folder)] = (time.time(), models)
        return models

    def prefs(self):
        return read_json(os.path.join(data_root(), "prefs.json")) or {}

    def remember_model(self, name):
        with contextlib.suppress(OSError):
            os.makedirs(data_root(), mode=0o700, exist_ok=True)
            with open(os.path.join(data_root(), "prefs.json"), "w", encoding="utf-8") as fh:
                json.dump({**self.prefs(), "model": name}, fh)

    def first_model(self, folder):
        names = [m["name"] for m in self.models(folder)]
        for name in (self.opts.model, self.prefs().get("model"), self.opts.default_model):
            if name and (name in names or name == self.opts.model):
                return name
        return names[0] if names else self.opts.default_model or ""

    def session(self, params):
        session = self.sessions.get(params.get("sessionId"))
        if not session:
            raise RpcError(NOT_FOUND, "unknown session", {"sessionId": params.get("sessionId")})
        return session

    def opened(self, session):
        """A chat's settings for the editor, and what it hears right after."""
        self.sessions[session.id] = session
        commands = [{"name": n, "description": d, **({"input": {"hint": h}} if h else {})} for n, d, h in COMMANDS]
        commands += [{"name": name, "description": c["description"] or f"From the project: {c['file']}", "input": {"hint": "more words"}}
                     for name, c in session.folder.commands().items()]
        return ({"modes": session.modes(), "configOptions": session.options()},
                lambda: session.update({"sessionUpdate": "available_commands_update", "availableCommands": commands}))

    # -- the methods -----------------------------------------------------------------------------------------------
    def initialize(self, params):
        self.client, self.ready = params.get("clientCapabilities") or {}, True
        self.shows_notes = str((params.get("clientInfo") or {}).get("name") or "").lower().startswith("zed")
        return {"protocolVersion": PROTOCOL, "authMethods": [],
                "agentInfo": {"name": "eidoloom", "title": "Eidoloom", "version": self.opts.version},
                "agentCapabilities": {"loadSession": True, "promptCapabilities": {"image": True, "audio": False, "embeddedContext": True},
                                      "mcpCapabilities": {"http": True, "sse": False},
                                      "sessionCapabilities": {"list": {}, "resume": {}, "close": {}, "delete": {}}}}

    def new(self, params):
        folder = self.folder(params.get("cwd"))
        folder.add_servers(params.get("mcpServers"))
        session = Session(self, folder, folder.studio.new_chat(folder.ws), self.first_model(folder), self.opts.mode, tools=self.opts.tools)
        result, after = self.opened(session)
        return {"sessionId": session.id, **result}, after

    def bring_back(self, params):
        sid, cwd = params.get("sessionId"), params.get("cwd")
        unknown = RpcError(NOT_FOUND, "unknown session", {"sessionId": sid})
        if not isinstance(sid, str) or not re.fullmatch(r"[0-9a-f]{12}", sid):
            raise unknown
        if not isinstance(cwd, str) or not os.path.isabs(cwd):
            raise RpcError(BAD_PARAMS, "cwd must be an absolute path")
        open_one = self.sessions.get(sid)
        if open_one and open_one.busy:
            raise RpcError(INVALID, "the agent is working in this chat")
        slot = None
        if not self.opts.url:
            slot = next((s for f, s, c in saved_chats(cwd) if c["id"] == sid), None)
            if slot is None and not open_one:
                raise unknown
            slot = slot if slot is not None else open_one.folder.slot
        folder = self.folder(cwd, slot)
        folder.add_servers(params.get("mcpServers"))
        try:
            chat = folder.studio.chat(sid)
        except StudioError:
            raise unknown from None
        if chat.get("ws") != folder.ws:
            raise unknown
        kept = open_one or self
        session = Session(self, folder, sid, chat.get("model") or self.first_model(folder), kept.mode if open_one else self.opts.mode, chat.get("effort") or "",
                          "lean" if (chat.get("tool_set") or {}).get("set") == "lean" else "full")
        session.titled = True
        return session, chat

    def load(self, params):
        session, chat = self.bring_back(params)
        self.sessions[session.id] = session
        session.replay(chat)
        return self.opened(session)

    def resume(self, params):
        return self.opened(self.bring_back(params)[0])

    def list(self, params):
        cwd = params.get("cwd")
        if cwd is not None and (not isinstance(cwd, str) or not os.path.isabs(cwd)):
            raise RpcError(BAD_PARAMS, "cwd must be an absolute path")
        if params.get("cursor"):
            raise RpcError(BAD_PARAMS, "unknown cursor")
        if self.opts.url:
            folders = [self.folder(cwd)] if cwd else self.folders
            found = [(f.cwd, s["id"], s["title"], s["updated"]) for f in folders
                     for s in f.studio.call("GET", f"/api/agent/sessions?ws={f.ws}")["sessions"] if not s.get("by")]
        else:
            found = [(folder, c["id"], c.get("title") or "", c.get("updated") or 0) for folder, _, c in saved_chats(cwd)]
        found.sort(key=lambda s: s[3], reverse=True)
        return {"sessions": [{"sessionId": i, "cwd": folder, "title": title, "updatedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(at))}
                             for folder, i, title, at in found[:500]]}

    def close_session(self, params):
        session = self.sessions.pop(params.get("sessionId"), None)
        if session:
            session.cancel()
        return {}

    def delete(self, params):
        sid = params.get("sessionId")
        session = self.sessions.get(sid)
        if session and session.busy:
            raise RpcError(INVALID, "the agent is working in this chat; stop it first")
        folder = session.folder if session else None
        if not folder and not self.opts.url:
            found = next(((f, s) for f, s, c in saved_chats() if c["id"] == sid), None)
            folder = self.folder(*found) if found else None
        if folder:
            with contextlib.suppress(StudioError):
                folder.studio.call("POST", "/api/agent/session/delete", {"id": sid})
        self.sessions.pop(sid, None)
        return {}

    def prompt(self, params):
        if not isinstance(params.get("prompt"), list) or not all(isinstance(b, dict) for b in params["prompt"]):
            raise RpcError(BAD_PARAMS, "prompt must be a list of content blocks")
        return self.session(params).prompt(params["prompt"])

    def mode(self, params):
        session = self.session(params)
        session.set_mode(params.get("modeId"))
        return {}, lambda: session.update({"sessionUpdate": "config_option_update", "configOptions": session.options()})

    def option(self, params):
        session = self.session(params)
        session.set_option(params.get("configId"), params.get("value"))
        return {"configOptions": session.options()}

    METHODS = {"initialize": initialize, "authenticate": lambda self, params: {}, "session/new": new, "session/load": load, "session/resume": resume,
               "session/list": list, "session/close": close_session, "session/delete": delete, "session/prompt": prompt,
               "session/set_mode": mode, "session/set_config_option": option}

    def shutdown(self):
        self.closing = True
        for session in [*self.sessions.values()]:
            if session.busy:
                session.cancel()
        self.drop_requests(None)
        with self.folder_lock:
            workers = [threading.Thread(target=f.close) for f in self.folders]
            for w in workers:
                w.start()
            for w in workers:
                w.join()


def main(opts):
    """Runs until the editor closes standard input or stops this process."""
    out = os.fdopen(os.dup(1), "wb", buffering=0)
    os.dup2(2, 1)                                 # a stray print must not break the protocol

    def on_term(signum, frame):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, on_term)
    server = Server(opts, sys.stdin.buffer, out)
    try:
        server.serve()
    except KeyboardInterrupt:
        pass
    finally:
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        server.shutdown()
    return 0

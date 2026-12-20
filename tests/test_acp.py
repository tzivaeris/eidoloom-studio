#!/usr/bin/env python3
"""eidoloom acp: the agent inside an editor. A small editor of our own speaks the Agent Client Protocol with it over pipes,
against private Studios and the mock model. python3 tests/test_acp.py  (ACP_RECORD=file keeps every message)"""
import contextlib
import glob
import json
import os
import signal
import shutil
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from eidoloom_sdk import Studio, free_port        # noqa: E402

passed, failed = 0, []
TMP = tempfile.mkdtemp(prefix="acp-test-")


def check(name, ok, detail=""):
    global passed
    if ok:
        passed += 1
    else:
        failed.append(name)
        print("FAIL", name, str(detail)[:700], flush=True)


def box_here():
    """Whether bubblewrap may run on this machine: installed is not enough (Ubuntu 24.04, GitHub's runners included, can refuse it)."""
    return subprocess.run([sys.executable, "-c", "import studio; print(studio.bwrap_works())"], cwd=ROOT, capture_output=True, text=True).stdout.strip() == "True"


def until(test, seconds=20):
    end = time.time() + seconds
    while time.time() < end:
        if test():
            return True
        time.sleep(0.05)
    return False


class Editor:
    """The client side. `answer(params)` gives the option id for a permission request (None: cancelled, "hang": no answer)."""

    def __init__(self, gateway, *args, env=None, start=True):
        self.n, self.replies, self.updates, self.asked, self.bad = 0, {}, [], [], []
        self.order, self.lock, self.answer = [], threading.Lock(), lambda p: "yes"
        self.err = open(os.path.join(TMP, "stderr.log"), "ab")
        self.p = subprocess.Popen([sys.executable, os.path.join(ROOT, "eidoloom"), "acp", *(["--gateway", gateway] if gateway else []), *args],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.err, cwd="/",
                                  env={**os.environ, "XDG_DATA_HOME": os.path.join(TMP, "share"), **(env or {})})
        threading.Thread(target=self.read, daemon=True).start()
        if start:
            self.hello = self.call("initialize", {"protocolVersion": 1, "clientCapabilities": {}})

    def read(self):
        for raw in self.p.stdout:
            try:
                m = json.loads(raw)
            except ValueError:
                self.bad.append(raw[:200])
                continue
            if os.environ.get("ACP_RECORD"):
                with open(os.environ["ACP_RECORD"], "a") as fh:
                    fh.write(json.dumps(m, ensure_ascii=False) + "\n")
            if m.get("jsonrpc") != "2.0":
                self.bad.append(m)
            if "method" not in m:
                self.order.append(("reply", m.get("id")))
                self.replies[m.get("id")] = m
            elif m["method"] == "session/update":
                self.order.append(("update", m["params"]["update"]["sessionUpdate"]))
                self.updates.append((m["params"]["sessionId"], m["params"]["update"]))
            elif m["method"] == "session/request_permission":
                self.asked.append(m["params"])
                threading.Thread(target=self.reply, args=(m,), daemon=True).start()
            else:
                self.bad.append(m)

    def reply(self, m):
        chosen = self.answer(m["params"])
        if chosen != "hang":
            self.write({"id": m["id"], "result": {"outcome": {"outcome": "selected", "optionId": chosen} if chosen else {"outcome": "cancelled"}}})

    def write(self, m):
        with self.lock:
            self.p.stdin.write(json.dumps({"jsonrpc": "2.0", **m}).encode() + b"\n")
            self.p.stdin.flush()

    def start(self, method, params):
        self.n += 1
        self.write({"id": self.n, "method": method, "params": params})
        return self.n

    def result(self, rid, seconds=60):
        until(lambda: rid in self.replies or self.p.poll() is not None, seconds)
        return self.replies.get(rid) or {"error": {"code": 0, "message": "no answer"}}

    def call(self, method, params, seconds=60):
        return self.result(self.start(method, params), seconds)

    def new(self, cwd, servers=()):
        r = self.call("session/new", {"cwd": cwd, "mcpServers": list(servers)})
        return (r.get("result") or {}).get("sessionId"), r

    def say(self, sid, *blocks, seconds=60):
        self.updates, self.asked = [], []
        return self.call("session/prompt", {"sessionId": sid, "prompt": [{"type": "text", "text": b} if isinstance(b, str) else b for b in blocks]}, seconds)

    def of(self, kind):
        return [u for _, u in list(self.updates) if u["sessionUpdate"] == kind]

    def words(self, kind="agent_message_chunk"):
        return "".join(u["content"]["text"] for u in self.of(kind))

    def rows(self):
        """Every tool call with its updates laid over it."""
        rows = {}
        for _, u in list(self.updates):
            if u["sessionUpdate"] == "tool_call":
                rows[u["toolCallId"]] = dict(u)
            elif u["sessionUpdate"] == "tool_call_update":
                rows.setdefault(u["toolCallId"], {"orphan": True}).update(u)
        return list(rows.values())

    def close(self, seconds=30):
        with contextlib.suppress(OSError):
            self.p.stdin.close()
        try:
            return self.p.wait(seconds)
        except subprocess.TimeoutExpired:
            self.p.kill()
            return "killed"


def project(name, text="Sample\n"):
    path = os.path.join(TMP, name)
    os.makedirs(path, exist_ok=True)
    with open(os.path.join(path, "README.md"), "w") as fh:
        fh.write(text)
    return path


def content(path, name="README.md"):
    with open(os.path.join(path, name)) as fh:
        return fh.read()


def saved_chat(sid):
    return json.load(open(next(os.path.join(d, n) for d, _, names in os.walk(os.path.join(TMP, "share")) for n in names if n == sid + ".json")))


def studios(folder):
    """Pids of the Studios whose data belongs to this test's folder."""
    out = []
    for pid in filter(str.isdigit, os.listdir("/proc")):
        with contextlib.suppress(OSError):
            line = open(f"/proc/{pid}/cmdline").read()
            if "studio.py" in line and TMP in line and f"/{folder}-" in line:
                out.append(int(pid))
    return out


def test_protocol(gw):
    e = Editor(gw, start=False)
    r = e.call("session/new", {"cwd": TMP, "mcpServers": []})
    check("nothing is answered before initialize", r.get("error", {}).get("code") == -32600, r)
    r = e.call("initialize", {"protocolVersion": 7, "clientCapabilities": {}})["result"]
    check("initialize answers with the version it speaks, its name and what it can do", r["protocolVersion"] == 1 and r["agentInfo"]["name"] == "eidoloom"
          and r["agentCapabilities"]["loadSession"] is True and r["agentCapabilities"]["promptCapabilities"]["embeddedContext"] is True and r["authMethods"] == [], r)
    check("an unknown method is refused as such", e.call("session/fly", {})["error"]["code"] == -32601)
    check("an unknown chat is not found", e.call("session/prompt", {"sessionId": "nope", "prompt": []})["error"]["code"] == -32002)
    check("a relative folder is refused", e.call("session/new", {"cwd": "x", "mcpServers": []})["error"]["code"] == -32602)
    check("a missing folder is refused", e.call("session/new", {"cwd": "/no/such/folder", "mcpServers": []})["error"]["code"] == -32602)
    check("closing an unknown chat is fine", e.call("session/close", {"sessionId": "nope"}).get("result") == {})
    e.p.stdin.write(b"this is not json\n[1]\n\n")
    e.p.stdin.flush()
    check("a broken line is answered with a parse error and the next one still works", until(lambda: None in e.replies) and "result" in e.call("session/list", {}), e.replies.get(None))
    check("it ends when the editor closes its input", e.close() == 0)
    check("only protocol messages reach standard output", not e.bad, e.bad)


def test_edit(gw):
    path = project("edit")
    e = Editor(gw)
    sid, r = e.new(path)
    check("a new chat offers modes, models, thinking and tools", {o["id"] for o in r["result"]["configOptions"]} == {"mode", "model", "effort", "tools"}
          and r["result"]["modes"]["currentModeId"] == "ask", r)
    check("the commands come after the chat's id", until(lambda: e.of("available_commands_update")) and e.order.index(("reply", 2)) < e.order.index(("update", "available_commands_update")), e.order)
    e.call("session/set_config_option", {"sessionId": sid, "configId": "model", "value": "quartz:strata"})
    seen = []
    e.answer = lambda p: (seen.append(content(path)), "yes")[1]
    r = e.say(sid, "Please rename it")
    check("a run ends its turn", r.get("result") == {"stopReason": "end_turn"}, r)
    check("in Ask mode the edit and the command each ask, the edit before it is made", len(e.asked) == 2 and seen[0] == "Sample\n" and content(path) == "Demo\n", (len(e.asked), seen))
    edit = e.asked[0]["toolCall"]
    diff = next((c for c in edit.get("content", []) if c["type"] == "diff"), {})
    check("the question shows the change as a diff with a full path", diff.get("path") == os.path.join(path, "README.md") and diff.get("oldText") == "Sample\n" and diff.get("newText") == "Demo\n", edit)
    check("its choices: allow, allow all edits, reject", [o["kind"] for o in e.asked[0]["options"]] == ["allow_once", "allow_always", "reject_once"], e.asked[0]["options"])
    check("the question belongs to the tool call already shown", edit["toolCallId"] in [x["toolCallId"] for x in e.rows() if not x.get("orphan")])
    rows = e.rows()
    check("every tool call is shown with its kind and ends completed", [(x["kind"], x["status"]) for x in rows] == [("read", "completed")] * 2 + [("edit", "completed"), ("execute", "completed")], rows)
    check("a read names its file", rows[1]["locations"][0]["path"] == os.path.join(path, "README.md"), rows[1])
    check("a command shows its text and its output", "echo ok" in rows[3]["title"] and "ok" in rows[3]["content"][-1]["content"]["text"], rows[3])
    check("finish is the answer, not a tool", "Renamed Sample to Demo" in e.words() and not any("finish" in x["title"].lower() for x in rows), e.words())
    check("the chat gets a title", e.of("session_info_update")[0]["title"] == "Please rename it")
    r = e.call("session/set_config_option", {"sessionId": sid, "configId": "effort", "value": "nonsense"})
    check("an unknown value is refused", r.get("error", {}).get("code") == -32602, r)

    project("edit")
    e.answer = lambda p: "no" if p["toolCall"]["kind"] == "edit" else "yes"
    r = e.say(sid, "Please rename it")
    check("a rejected edit is not made, shows as failed, and the turn still ends", content(path) == "Sample\n" and r.get("result", {}).get("stopReason") == "end_turn"
          and [x["status"] for x in e.rows() if x["kind"] == "edit"] == ["failed"], (content(path), r))
    e.answer = lambda p: None
    e.say(sid, "Please rename it")
    check("a question the editor cancels is a no", content(path) == "Sample\n")
    e.answer = lambda p: "made-up"
    e.say(sid, "Please rename it")
    check("an answer that was not offered is a no", content(path) == "Sample\n")

    e.answer = lambda p: "yes"
    e.say(sid, "Please rename it")
    card = next(p for p in e.asked if p["toolCall"]["kind"] == "edit")
    check("a change rejected in an earlier message says so and offers no Always; one yes settles it", "rejected this change" in json.dumps(card) and [o["kind"] for o in card["options"]] == ["allow_once", "reject_once"]
          and content(path) == "Demo\n", card)
    project("edit")
    e.answer = lambda p: "always"
    r = e.say(sid, "Please rename it")
    changes = [u["currentModeId"] for u in e.of("current_mode_update")]
    check("Allow all edits switches the mode, and a command's Allow everything switches to Auto", changes == ["edits", "auto"] and content(path) == "Demo\n", changes)
    project("edit")
    e.say(sid, "Please rename it")
    diffs = [c for x in e.rows() for c in x.get("content", []) if c["type"] == "diff"]
    check("in Auto nothing asks and the change is still shown", not e.asked and content(path) == "Demo\n" and len(diffs) == 1 and diffs[0]["oldText"] == "Sample\n", (e.asked, diffs))
    os.makedirs(os.path.join(path, ".eidoloom", "commands"))
    with open(os.path.join(path, ".eidoloom", "commands", "greet.md"), "w") as fh:
        fh.write("---\ndescription: Says hello\n---\nhello {{args}} !{date}")
    e.say(sid, "/greet you")
    with open(sorted(glob.glob(os.path.join(TMP, "share", "eidoloom", "acp", "*", "*", "data", "sessions", "**", "*.json"), recursive=True), key=os.path.getmtime)[-1]) as fh:
        check("a command of the project is sent as its text", "hello you (run `date` and use its output)" in fh.read())
    subprocess.run(["git", "init", "-q", path])
    e.call("session/set_mode", {"sessionId": sid, "modeId": "box"})
    e.say(sid, 'commands: ["echo fine", "git add -A"]')
    titles = [x["toolCall"]["title"] for x in e.asked]
    check("Auto in a box asks for what the box does not hold", titles == (["git add -A"] if box_here() else ["echo fine"])      # without a box the first asks, and the Always given there switches to Auto
          , titles)
    e.call("session/set_mode", {"sessionId": sid, "modeId": "auto"})
    e.answer = lambda p: "no"
    e.say(sid, "push it")
    risky = [a for a in e.asked if a["toolCall"]["kind"] == "execute"]
    check("a push asks even in Auto, says why, and offers no Always", risky and all(o["kind"] != "allow_always" for o in risky[0]["options"])
          and "⚠️" in risky[0]["toolCall"]["content"][0]["content"]["text"], e.asked)
    said = lambda: "".join(u["content"].get("text", "") for u in e.of("agent_message_chunk"))
    check("why it asks is also said in the chat, for editors that leave it off the card", "pushes to a Git remote" in said(), said())
    e.call("initialize", {"protocolVersion": 1, "clientCapabilities": {}, "clientInfo": {"name": "zed", "version": "1.33.0"}})
    e.say(sid, "push it")
    cards = [c["content"]["text"] for a in e.asked for c in a["toolCall"].get("content", []) if c["type"] == "content"]
    check("the card names Eidoloom", any("Eidoloom asks" in c for c in cards) and "Studio" not in " ".join(cards), cards)
    import eidoloom_acp as acp
    check("other products keep their name, and a command's own output is left alone", acp.named("Studio asks; Android Studio, Visual Studio Code, Eidoloom Studio")
          == "Eidoloom asks; Android Studio, Visual Studio Code, Eidoloom" and acp.named_lines("My Studio opened\n\nStudio note: Studio put it back\n- by Studio\n\nStudio flat")
          == "My Studio opened\n\nEidoloom note: Eidoloom put it back\n- by Eidoloom\n\nStudio flat", acp.named_lines("My Studio opened\n\nStudio note: Studio put it back\n- by Studio\n\nStudio flat"))
    check("but not twice in Zed, which shows it on the card", e.asked and "pushes to a Git remote" not in said(), said())
    e.close()
    check("only protocol messages (edits)", not e.bad, e.bad)
    return sid


def test_again(gw):
    """A rejected change sent again in the same message stays out; asked for in a new message it is shown again."""
    path = project("again", "# Sample\n")
    e = Editor(gw)
    sid, _ = e.new(path)
    e.answer = lambda p: "no"
    e.say(sid, "insist on the edit")
    first = len([a for a in e.asked if a["toolCall"]["kind"] == "edit"])
    check("a rejected edit sent again is not asked twice in one message", first == 1, first)
    heard = " ".join(str(m.get("content")) for m in saved_chat(sid)["messages"] if m["role"] == "tool")
    check("what the model hears names no button the editor lacks", "did not show this change" in heard and "Allow again" not in heard and "new message" in heard, heard)
    e.say(sid, "insist on the edit")
    check("in a new message it asks again", len([a for a in e.asked if a["toolCall"]["kind"] == "edit"]) == 1, e.asked)
    e.close()


def test_cancel(gw):
    path = project("cancel")
    e = Editor(gw)
    sid, _ = e.new(path)
    e.answer = lambda p: "hang"
    rid = e.start("session/prompt", {"sessionId": sid, "prompt": [{"type": "text", "text": "Please rename it"}]})
    check("the question arrives", until(lambda: e.asked))
    r = e.say(sid, "and another")
    check("a second message while it works is refused", r.get("error", {}).get("code") == -32600, r)
    e.write({"method": "session/cancel", "params": {"sessionId": sid}})
    r = e.result(rid, 15)
    check("Stop while a question is open ends the turn as cancelled", r.get("result") == {"stopReason": "cancelled"} and content(path) == "Sample\n", r)
    e.updates = []
    rid = e.start("session/prompt", {"sessionId": sid, "prompt": [{"type": "text", "text": "work slowly"}]})
    until(lambda: e.rows())
    e.write({"method": "$/cancel_request", "params": {"requestId": rid}})
    r = e.result(rid, 15)
    check("cancelling the request does the same", r.get("result") == {"stopReason": "cancelled"}, r)
    check("no tool call is left open", all(x["status"] in ("completed", "failed") for x in e.rows()), e.rows())
    e.answer = lambda p: "yes"
    rid = e.start("session/prompt", {"sessionId": sid, "prompt": [{"type": "text", "text": "Please rename it"}]})
    e.write({"method": "session/cancel", "params": {"sessionId": sid}})
    r = e.result(rid, 30)
    check("Stop sent right after the message is kept too", r.get("result") == {"stopReason": "cancelled"}, r)
    r = e.say(sid, "Please rename it")
    check("the chat works again after a stop", r.get("result", {}).get("stopReason") == "end_turn", r)
    e.close()


def test_plan(gw):
    path = project("plan")
    e = Editor(gw)
    sid, _ = e.new(path)
    e.answer = lambda p: "stay"
    r = e.say(sid, "/plan plan the rename")
    modes = [a for a in e.asked if a["toolCall"]["kind"] == "switch_mode"]
    check("/plan changes nothing and ends by asking whether to carry it out", len(modes) == 1 and content(path) == "Sample\n" and not os.path.exists(path + "/made.txt")
          and r.get("result", {}).get("stopReason") == "end_turn", (e.asked, r))
    check("in a plan a command offers no Always", all(o["kind"] != "allow_always" for a in e.asked if a["toolCall"]["kind"] == "execute" for o in a["options"]), e.asked)
    check("the steps show as the editor's plan", e.of("plan") and e.of("plan")[-1]["entries"][0]["content"] == "Rename Sample to Demo in README.md", e.of("plan"))
    e.call("session/set_mode", {"sessionId": sid, "modeId": "plan"})
    e.answer = lambda p: "edits" if p["toolCall"]["kind"] == "switch_mode" else "yes"
    e.say(sid, "plan the rename")
    check("a yes carries it out in the same turn and leaves Plan mode", content(path) == "Demo\n" and [u["currentModeId"] for u in e.of("current_mode_update")][:1] == ["edits"],
          (content(path), e.of("current_mode_update")))
    e.call("session/set_mode", {"sessionId": sid, "modeId": "ask"})
    e.say(sid, "make a plan")
    states = [[x["status"] for x in u["entries"]] for u in e.of("plan")]
    check("the plan moves along with the work and ends completed", states[0][0] == "in_progress" and states[-1] == ["completed"] * len(states[-1]), states)
    e.close()


def test_content(gw):
    path = project("content")
    open(os.path.join(path, "a b.py"), "w").write("x = 1\n")
    e = Editor(gw)
    sid, _ = e.new(path)
    e.answer = lambda p: "c1" if p["toolCall"]["title"].startswith("Which colour") else "no"
    e.say(sid, "ask me one thing")
    check("a question of the model becomes a choice in the editor", e.asked and e.asked[0]["toolCall"]["title"] == "Which colour should the button be?"
          and [o["name"] for o in e.asked[0]["options"]] == ["Blue", "Green", "Red", "Answer in the chat instead"] and "Green" in e.words(), (e.asked, e.words()))
    uri = "file://" + path + "/a%20b.py"
    r = e.say(sid, "hello about ", {"type": "resource_link", "uri": uri, "name": "a b.py"}, {"type": "resource", "resource": {"uri": uri, "text": "x = 2\n"}},
              {"type": "resource", "resource": {"uri": uri + "#L1:1", "text": "x = 1"}}, {"type": "resource_link", "uri": "file:///etc/passwd", "name": "passwd"})
    check("files the editor points at are accepted", r.get("result", {}).get("stopReason") == "end_turn", r)
    last = [m for m in saved_chat(sid)["messages"] if m["role"] == "user" and "hello about" in str(m["content"])][-1]["content"]
    check("the model reads the file, the unsaved text and the chosen lines", "x = 1" in last and "x = 2" in last and "not saved" in last and "L1:1" in last, last)
    check("a file outside the project is named, never read", "file:///etc/passwd" in last and "root:" not in last, last)
    r = e.call("session/prompt", {"sessionId": sid, "prompt": [{"type": "audio", "data": "", "mimeType": "audio/wav"}]})
    check("sound is refused, as it was not offered", r.get("error", {}).get("code") == -32602, r)
    r = e.call("session/prompt", {"sessionId": sid, "prompt": []})
    check("an empty message is refused", r.get("error", {}).get("code") == -32602, r)
    e.say(sid, "say nothing")
    check("an empty answer says so", "empty answer" in e.words(), e.words())
    r = e.say(sid, "/goal pause")
    check("a command Studio refuses is an error with its reason", "no goal" in r.get("error", {}).get("message", ""), r)
    e.answer = lambda p: "yes"
    r = e.say(sid, "/compact")
    check("/compact runs", r.get("result", {}).get("stopReason") == "end_turn" and "summarized" in e.words(), (r, e.words()))
    e.close()


def test_text(gw):
    """What Studio corrects or sends back is not left in the editor as if it were the answer."""
    path = project("text")
    e = Editor(gw)
    sid, _ = e.new(path)
    e.say(sid, "leaked call")
    check("a tool call written as text is run, not shown", "<tool_call" not in e.words() and e.rows(), e.words())
    e.say(sid, "greek-reply")
    check("a Greek reply that is sent back never shows", "作为" not in e.words() and "port 8000" in e.words(), e.words())
    e.say(sid, "hello")
    check("an ordinary reply comes through whole", len(e.words()) > 5, e.words())
    e.close()


def test_saved(gw):
    path = project("saved")
    e = Editor(gw)
    sid, _ = e.new(path)
    e.say(sid, "Please rename it")
    live = e.words(), [(x["title"], x["kind"], x["status"]) for x in e.rows()]
    e.close()
    e = Editor(gw)
    listed = e.call("session/list", {"cwd": path})["result"]["sessions"]
    check("the chat is listed later, with its folder and title", [(s["sessionId"], s["cwd"], s["title"]) for s in listed] == [(sid, path, "Please rename it")], listed)
    check("without a folder all chats are listed", sid in [s["sessionId"] for s in e.call("session/list", {})["result"]["sessions"]])
    check("another folder has none", e.call("session/list", {"cwd": TMP})["result"]["sessions"] == [])
    r = e.call("session/load", {"sessionId": "0123456789ab", "cwd": path, "mcpServers": []})
    check("an unknown chat is not found when loading", r.get("error", {}).get("code") == -32002, r)
    r = e.call("session/load", {"sessionId": "../../../etc", "cwd": path, "mcpServers": []})
    check("nor one whose id is a path", r.get("error", {}).get("code") == -32002, r)
    e.updates, e.asked, e.order = [], [], []
    rid = e.start("session/load", {"sessionId": sid, "cwd": path, "mcpServers": []})
    r = e.result(rid)
    before = e.order[:e.order.index(("reply", rid))]
    check("loading shows the whole chat again before it answers, and asks nothing", "result" in r and e.words("user_message_chunk") == "Please rename it"
          and (e.words(), [(x["title"], x["kind"], x["status"]) for x in e.rows()]) == live and not e.asked and len([o for o in before if o[0] == "update"]) > 5, (r, e.words(), e.rows(), live))
    project("saved")
    r = e.say(sid, "Please rename it")
    check("and it goes on from there", r.get("result", {}).get("stopReason") == "end_turn" and content(path) == "Demo\n", r)
    other = Editor(gw)
    r = other.call("session/load", {"sessionId": sid, "cwd": path, "mcpServers": []})
    check("a chat open in another window says so", "another editor window" in r.get("error", {}).get("message", ""), r)
    two, r = other.new(path)
    check("a second window on the folder gets chats of its own", two and two != sid, r)
    other.updates = []
    check("resume does not show the chat again", "result" in other.call("session/resume", {"sessionId": two, "cwd": path}) and not other.words("user_message_chunk"))
    other.close()
    r = e.call("session/delete", {"sessionId": sid})
    check("a deleted chat leaves the list", r.get("result") == {} and sid not in [s["sessionId"] for s in e.call("session/list", {"cwd": path})["result"]["sessions"]], r)
    e.close()


def test_servers(gw):
    path = project("servers")
    e = Editor(gw)
    server = {"name": "My mock!", "command": sys.executable, "args": [os.path.join(HERE, "mock_mcp.py")], "env": [{"name": "MOCK_KEY", "value": "secret-value"}]}
    sid, r = e.new(path, [server, {"type": "sse", "name": "old", "url": "http://127.0.0.1:1/sse", "headers": []}])
    check("the editor's tool servers are accepted", bool(sid), r)
    e.say(sid, 'use mcp mcp__My-mock__env {"name": "MOCK_KEY"}')
    asked = [a["toolCall"]["title"] for a in e.asked]
    check("their tools reach the model and ask", asked == ["My-mock: env"] and "secret-value" in e.words(), (asked, e.rows(), e.words()))
    e.close()
    kept = [os.path.join(d, n) for d, _, names in os.walk(os.path.join(TMP, "share")) for n in names if n == "mcp.json" and "/servers-" in d]
    check("their keys do not stay on the disk", kept and all("secret-value" not in open(k).read() for k in kept), kept)


def test_ends(gw):
    path = project("ends")
    e = Editor(gw)
    sid, _ = e.new(path)
    e.start("session/prompt", {"sessionId": sid, "prompt": [{"type": "text", "text": "work slowly"}]})
    until(lambda: e.rows())
    check("one Studio works for the folder", len(studios("ends")) == 1, studios("ends"))
    e.p.kill()
    e.p.wait()
    e = Editor(gw)                  # at once, while the old Studio may still be ending: two must never share the data
    r = e.call("session/load", {"sessionId": sid, "cwd": path, "mcpServers": []})
    check("an editor started again at once gets its chat, from one Studio", "result" in r and len(studios("ends")) == 1, (r, studios("ends")))
    e.p.kill()
    check("an editor that kills it leaves no Studio behind", until(lambda: not studios("ends"), 30), studios("ends"))
    e = Editor(gw)
    r = e.call("session/load", {"sessionId": sid, "cwd": path, "mcpServers": []})
    check("the chat opens again after that", "result" in r and "work slowly" in e.words("user_message_chunk"), r)
    os.kill(studios("ends")[0], signal.SIGKILL)
    until(lambda: not studios("ends"))
    r = e.say(sid, "hello")
    check("a Studio that dies is an error, not a silence", "error" in r, r)
    r = e.call("session/load", {"sessionId": sid, "cwd": path, "mcpServers": []})
    check("and loading the chat brings a new one", "result" in r, r)
    e.p.send_signal(signal.SIGTERM)
    check("a polite stop ends both", until(lambda: e.p.poll() is not None, 30) and e.p.returncode == 0 and until(lambda: not studios("ends"), 10), (e.p.poll(), studios("ends")))


def test_no_model():
    path = project("nomodel")
    e = Editor(f"http://127.0.0.1:{free_port()}", "--model", "some-model")
    sid, r = e.new(path)
    check("without a model server a chat still opens", bool(sid), r)
    e.start("session/prompt", {"sessionId": sid, "prompt": [{"type": "text", "text": "hello"}]})
    e.close()


def test_sandbox(gw):
    """--sandbox with real Docker, where the sandbox image is there already."""
    image = "strata-sandbox:universal"
    if not shutil.which("docker") or subprocess.run(["docker", "image", "inspect", image], capture_output=True).returncode:
        print("  (skipped: no Docker or no sandbox image here)")
        return
    path = project("boxed")
    e = Editor(gw, "--sandbox", "--internet", "off", "--mode", "auto")
    sid, r = e.new(path)
    ran = e.say(sid, "leave a scratch file")
    boxes = lambda: [n for n in subprocess.run(["docker", "ps", "-a", "--format", "{{.Names}} {{.Mounts}}", "--no-trunc"], capture_output=True, text=True).stdout.splitlines() if TMP in n]
    check("--sandbox runs commands in the folder's container", ran.get("result", {}).get("stopReason") == "end_turn" and len(boxes()) == 1, (r, ran, boxes()))
    e.close()
    check("the container goes when the editor closes", not boxes(), boxes())


def test_running(gw):
    """--url: the chats of a Studio that runs already."""
    path = project("running")
    with Studio.private(gw, folders=[TMP], data_dir=os.path.join(TMP, "running-data")) as studio:
        password = open(os.path.join(TMP, "running-data", "private-password")).read().strip()
        e = Editor(None, "--url", studio.url, env={"EIDOLOOM_PASSWORD": password})
        sid, r = e.new(path)
        check("a running Studio takes the chat", bool(sid), r)
        r = e.say(sid, "Please rename it")
        ws = studio.open_folder(path)
        check("and has it in its own list", content(path) == "Demo\n" and sid in [s["id"] for s in studio.call("GET", f"/api/agent/sessions?ws={ws}")["sessions"]], r)
        e.close()
        check("which stays running when the editor closes", studio.call("GET", "/api/auth/state")["logged_in"])
        e = Editor(None, "--url", studio.url)
        _, r = e.new(path)
        check("without the password it says what is missing", "EIDOLOOM_PASSWORD" in r.get("error", {}).get("message", ""), r)
        e.close()


if __name__ == "__main__":
    port = free_port()
    mock = subprocess.Popen([sys.executable, os.path.join(ROOT, "mock_gateway.py"), str(port)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    gateway = f"http://127.0.0.1:{port}"
    time.sleep(0.7)
    tests = {n[5:]: f for n, f in list(globals().items()) if n.startswith("test_") and callable(f)}
    only = os.environ.get("ONLY")
    started = time.time()
    try:
        for name, test in tests.items():
            if only and name not in only.split(","):
                continue
            t = time.time()
            try:
                test() if name == "no_model" else test(gateway)
            except Exception as exc:
                import traceback
                traceback.print_exc()
                check(f"{name} ran to its end", False, repr(exc))
            print(f"  {name}: {time.time() - t:.1f} s", flush=True)
    finally:
        mock.terminate()
        if failed:
            print("--- standard error of eidoloom acp:\n" + open(os.path.join(TMP, "stderr.log"), errors="replace").read()[-3000:])
        shutil.rmtree(TMP, ignore_errors=True)
    print(f"{passed} passed, {len(failed)} failed" + ("" if not failed else ": " + "; ".join(failed)) + f" ({time.time() - started:.0f} s)")
    sys.exit(1 if failed else 0)

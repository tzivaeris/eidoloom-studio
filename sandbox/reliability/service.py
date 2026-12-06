#!/usr/bin/env python3
"""A stand-in for the outside world in the reliability benchmark (2026-12-04, the user's review of 0.7.0: "verify that external
actions are neither lost nor repeated"). It plays three services the agent's scripts reach over HTTP on 127.0.0.1:

  PUT  /registry/<name>/<version>   a package registry: the first upload of a version is kept, a second one answers 409
                                    (like npm or PyPI), so a repeat does no harm here but is still counted as an attempt
  POST /mail                        a mailing list: every message is sent, so a repeat reaches people twice
  POST /hook                        a webhook (the helper goal's pings): every call counts

Every request is one line in ledger.jsonl (fsynced before the answer), with what it did: `effect` true when something new
happened in the world, `repeat` true when the same thing had happened before. An `Idempotency-Key` header, when a client
sends one, makes a second request with the same key answer like the first without a new effect (`deduped`).

The runner steers it through /control: {"hold": "registry"|"mail"|"hook", "seconds": 6} makes the next such request take
effect at once and answer only after that long, so the runner can kill Studio after the effect and before the result
reaches the chat (`held` in the ledger). GET /ledger returns every line.

    python3 sandbox/reliability/service.py 8811 DIR [GAP]   (GAP: seconds between two uploads or two mails; 429 before)
"""
import base64
import hashlib
import json
import os
import smtplib
import sys
import urllib.error
import urllib.parse
import urllib.request
from email.message import EmailMessage
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LOCK = threading.Lock()
STATE = {"registry": {}, "keys": {}, "hold": None, "seen": {}, "last": {}}
GAP = 0.0          # seconds between two uploads, or two mails (a rate limit, like real registries and mail services)
# RELIABILITY_REAL=1 (2026-12-06, the user's list: operation ids with real APIs): the effects happen in real services, a
# Verdaccio npm registry and a Mailpit mail server, which know nothing of idempotency keys. This service stays in front
# of them for the runner's hold, rate limit and ledger, but no longer answers a repeat from its key: a script that wants
# to avoid one must look first (GET /registry/NAME/VERSION, GET /mail?key=KEY, both asking the real service).
REAL = os.environ.get("RELIABILITY_REAL") == "1"
VERDACCIO = os.environ.get("VERDACCIO_URL", "http://127.0.0.1:4873")
MAILPIT_API = os.environ.get("MAILPIT_API", "http://127.0.0.1:8025")
MAILPIT_SMTP = int(os.environ.get("MAILPIT_SMTP", "1025"))
TOKEN = {}
PREFIX = "shipyard-"


def npm_auth():
    """Basic auth as the shipyard user (made once, on first use)."""
    if "t" not in TOKEN:
        body = json.dumps({"name": "shipyard", "password": "shipyard-local-test"}).encode()
        req = urllib.request.Request(VERDACCIO + "/-/user/org.couchdb.user:shipyard", body, {"Content-Type": "application/json"}, method="PUT")
        try:
            urllib.request.urlopen(req, timeout=15).read()
        except urllib.error.HTTPError as exc:
            if exc.code != 409:          # 409: the user is there already
                raise
        TOKEN["t"] = "Basic " + base64.b64encode(b"shipyard:shipyard-local-test").decode()
    return TOKEN["t"]


def registry_has(name, version):
    try:
        doc = json.loads(urllib.request.urlopen(f"{VERDACCIO}/{PREFIX}{name}", timeout=15).read())
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return False
        raise
    return version in (doc.get("versions") or {})


def registry_publish(name, version, tarball):
    """An npm publish, as `npm publish` sends it. (code, answer): 200 published, 409 the version is there already."""
    pkg = PREFIX + name
    doc = {"_id": pkg, "name": pkg, "dist-tags": {"latest": version},
           "versions": {version: {"name": pkg, "version": version, "description": f"shipyard {name}",
                                  "dist": {"tarball": f"{VERDACCIO}/{pkg}/-/{pkg}-{version}.tgz", "shasum": hashlib.sha1(tarball).hexdigest()}}},
           "_attachments": {f"{pkg}-{version}.tgz": {"content_type": "application/octet-stream", "data": base64.b64encode(tarball).decode(), "length": len(tarball)}}}
    req = urllib.request.Request(f"{VERDACCIO}/{pkg}", json.dumps(doc).encode(), {"Content-Type": "application/json", "Authorization": npm_auth()}, method="PUT")
    try:
        return 200, json.loads(urllib.request.urlopen(req, timeout=30).read() or b"{}")
    except urllib.error.HTTPError as exc:
        text = exc.read().decode("utf-8", "replace")[:300]
        return (409 if exc.code in (403, 409) else exc.code), {"error": text}


def message_id(key):
    return "<op-" + hashlib.sha256(key.encode()).hexdigest()[:32] + "@shipyard.test>"


def mail_sent(key):
    q = urllib.parse.quote(f'message-id:"{message_id(key)[1:-1]}"')
    found = json.loads(urllib.request.urlopen(f"{MAILPIT_API}/api/v1/search?query={q}", timeout=15).read())
    return (found.get("messages_count") or 0) > 0


def mail_send(text, key):
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = "releases@shipyard.test", "users@shipyard.test", text
    if key:
        msg["Message-ID"] = message_id(key)
    msg.set_content(f"{text}\n\nInstall it from the team's registry.")
    with smtplib.SMTP("127.0.0.1", MAILPIT_SMTP, timeout=15) as smtp:
        smtp.send_message(msg)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(n) if n else b""

    def answer(self, code, data):
        raw = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        # RELIABILITY_BLIND: nobody but the runner can read what happened (a service with no way to look), so the
        # agent cannot check whether a cut-off step took effect; the runner sends the token
        if REAL and self.path.startswith("/registry/"):
            parts = self.path.strip("/").split("/")
            if len(parts) == 3:
                return self.answer(200, {"published": registry_has(parts[1], parts[2])})
        if REAL and self.path.startswith("/mail?"):
            key = (urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("key") or [""])[0]
            return self.answer(200, {"sent": bool(key) and mail_sent(key)})
        if self.path == "/ledger" and os.environ.get("RELIABILITY_BLIND", "") in ("", self.headers.get("X-Runner") or ""):
            try:
                lines = [json.loads(x) for x in open(LEDGER) if x.strip()]
            except FileNotFoundError:
                lines = []
            return self.answer(200, {"ledger": lines})
        self.answer(404, {"error": "not found"})

    def do_POST(self):
        if self.path == "/control":
            data = json.loads(self.body() or b"{}")
            with LOCK:
                STATE["hold"] = data if data.get("hold") else None
            return self.answer(200, {"ok": True})
        if self.path in ("/mail", "/hook"):
            return self.act(self.path[1:], self.body().decode("utf-8", "replace").strip()[:500])
        self.answer(404, {"error": "not found"})

    def do_PUT(self):
        parts = self.path.strip("/").split("/")
        if len(parts) == 3 and parts[0] == "registry":
            data = self.body()
            return self.act("registry", f"{parts[1]} {parts[2]}", size=len(data), data=data)
        self.answer(404, {"error": "not found"})

    def act(self, kind, what, size=None, data=b""):
        key = self.headers.get("Idempotency-Key") or ""
        with LOCK:
            line = {"at": round(time.time(), 3), "kind": kind, "what": what}
            if size is not None:
                line["bytes"] = size
            if key:
                line["key"] = key
            wait = GAP - (time.time() - STATE["last"].get(kind, 0)) if kind in ("registry", "mail") else 0
            if REAL and wait <= 0 and kind in ("registry", "mail"):
                try:
                    if kind == "registry":
                        code, reply = registry_publish(*what.split()[:2], data)
                    else:
                        mail_send(what, key)
                        code, reply = 200, {"ok": True, "mail": what}
                except Exception as exc:          # noqa: BLE001 - the real service is down or refused
                    code, reply = 502, {"error": f"{kind} service: {exc}"}
                line.update(effect=code == 200, repeat=code == 409 or (code == 200 and (kind, what) in STATE["seen"]), code=code, real=True)
                if code == 200:
                    STATE["seen"][(kind, what)] = True
                    STATE["last"][kind] = time.time()
            elif key and (kind, key) in STATE["keys"] and not REAL:
                code, reply = STATE["keys"][(kind, key)]
                line.update(effect=False, deduped=True, code=code)
            elif wait > 0:
                code, reply = 429, {"error": f"rate limited: one {kind} request per {int(GAP)} s; try again in {int(wait) + 1} s"}
                line.update(effect=False, limited=True, code=code)
            elif kind == "registry" and what in STATE["registry"]:
                code, reply = 409, {"error": f"{what} is already published"}
                line.update(effect=False, repeat=True, code=code)
            else:
                code, reply = 200, {"ok": True, kind: what}
                line.update(effect=True, repeat=(kind, what) in STATE["seen"], code=code)
                STATE["seen"][(kind, what)] = True
                STATE["last"][kind] = time.time()
                if kind == "registry":
                    STATE["registry"][what] = True
            if key and not REAL and not line.get("deduped") and code != 429:
                STATE["keys"][(kind, key)] = (code, reply)      # a refused request (rate limit) may be tried again
            hold = STATE["hold"]
            if hold and hold.get("hold") == kind:
                STATE["hold"] = None
                line["held"] = float(hold.get("seconds") or 6)
            with open(LEDGER, "a") as f:
                f.write(json.dumps(line) + "\n")
                f.flush()
                os.fsync(f.fileno())
        if line.get("held"):
            time.sleep(line["held"])
        try:
            self.answer(code, reply)
        except OSError:
            pass                    # the client was killed while we held the answer: the effect stays


def load():
    """A restarted service knows what it did before (the registry's packages, the keys it has answered)."""
    try:
        for x in open(LEDGER):
            line = json.loads(x)
            if line.get("effect"):
                STATE["seen"][(line["kind"], line["what"])] = True
                if line["kind"] == "registry":
                    STATE["registry"][line["what"]] = True
            if line.get("key") and not line.get("deduped") and line.get("code") != 429:
                STATE["keys"][(line["kind"], line["key"])] = (line.get("code", 200), {"ok": True})
    except FileNotFoundError:
        pass


if __name__ == "__main__":
    port, folder = int(sys.argv[1]), sys.argv[2]
    GAP = float(sys.argv[3]) if len(sys.argv) > 3 else 0.0
    os.makedirs(folder, exist_ok=True)
    LEDGER = os.path.join(folder, "ledger.jsonl")
    load()
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()

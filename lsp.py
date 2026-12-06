"""Language servers for Studio's agent: errors after each edit, a name's definition and uses, and renames, from the real
analysers of a language (pyright for Python, typescript-language-server for JavaScript and TypeScript) over the Language
Server Protocol (JSON-RPC on the server's stdin and stdout). Standard library only.

A server reads every file of the project on this machine, so Studio starts one only for folders whose commands already run
here (the Sandbox off). Tried with a hostile project on 2026-12-06 (the user's code review), neither ran its code: tsserver
loads tsconfig plugins only from its own install (no allowLocalPluginLoads), and pyright found a virtualenv named in
pyproject.toml by its folders without running its python, nor imported the project's json.py or os.py. A bug in a server
could still be aimed at, hence the Sandbox rule. Servers stop after LSP_IDLE_S unused.

    pool = LspPool(servers_dir="~/.local/opt/lsp")
    errors = pool.edit_errors(root, "app.py", old_text, new_text)        # [(line, message)] new since the edit
    pool.definition(root, "app.py", line, column)                         # [(path, line, text)]
"""
import json
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.parse
import urllib.request

LSP_IDLE_S = 600
LSP_MAX = 4                       # servers at once; the least recently used stops first
FIRST_WAIT_S = 25.0               # a server's first analysis of a project (pyright reads the standard library's stubs)
WAIT_S = 6.0
TS_CHANGE_WAIT_S = 3.0
OTHERS_WAIT_S = 1.5             # after the edited file's diagnostics, how long the files that import it may take
SETTLE_S = 0.4                    # more diagnostics may follow the first answer
LANGS = {".py": "python", ".pyi": "python", ".js": "typescript", ".jsx": "typescript", ".mjs": "typescript", ".cjs": "typescript",
         ".ts": "typescript", ".tsx": "typescript", ".mts": "typescript", ".cts": "typescript"}
LANGUAGE_IDS = {".py": "python", ".pyi": "python", ".js": "javascript", ".jsx": "javascriptreact", ".mjs": "javascript", ".cjs": "javascript",
                ".ts": "typescript", ".tsx": "typescriptreact", ".mts": "typescript", ".cts": "typescript"}
# Errors about what is not installed say nothing about the edit: a missing package, its stubs, a module path.
NOT_ABOUT_EDIT = {"reportMissingImports", "reportMissingModuleSource", "reportMissingTypeStubs", 2307, 2792, 7016, 2688, 2580, 2591}


class LspError(Exception):
    pass


def uri(path):
    return "file://" + urllib.parse.quote(os.path.abspath(path))


def path_of(u):
    return urllib.request.url2pathname(urllib.parse.urlparse(u).path)


def server_command(lang, servers_dir):
    """The argv that starts a language's server, or None when it is not installed."""
    base = os.path.expanduser(servers_dir or "")
    node = shutil.which("node", path=os.path.expanduser("~/.local/opt/node/bin") + os.pathsep + os.environ.get("PATH", ""))
    if lang == "python":
        script = os.path.join(base, "node_modules", "pyright", "langserver.index.js")
        if node and os.path.isfile(script):
            return [node, script, "--stdio"]
        found = shutil.which("pyright-langserver")
        return [found, "--stdio"] if found else None
    if lang == "typescript":
        script = os.path.join(base, "node_modules", "typescript-language-server", "lib", "cli.mjs")
        if node and os.path.isfile(script):
            return [node, script, "--stdio"]
        found = shutil.which("typescript-language-server")
        return [found, "--stdio"] if found else None
    return None


def tsserver_path(servers_dir):
    lib = os.path.join(os.path.expanduser(servers_dir or ""), "node_modules", "typescript", "lib")
    return lib if os.path.isfile(os.path.join(lib, "tsserver.js")) else None


class LspClient:
    """One running language server for one project folder."""

    def __init__(self, argv, root, lang, servers_dir=None, log=None):
        self.root, self.lang, self.used = os.path.realpath(root), lang, time.monotonic()
        self.next_id, self.pending, self.lock = 1, {}, threading.Lock()
        self.cond = threading.Condition()
        self.diags, self.published = {}, {}          # uri → [diagnostic], uri → count of publishes
        self.opened, self.versions, self.analysed = set(), {}, False
        self.log = log
        self.proc = subprocess.Popen(argv, cwd=self.root, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                     start_new_session=True, env={**os.environ, "NODE_OPTIONS": "--max-old-space-size=3072"})
        threading.Thread(target=self._reader, daemon=True).start()
        init = {"processId": os.getpid(), "rootUri": uri(self.root), "workspaceFolders": [{"uri": uri(self.root), "name": os.path.basename(self.root)}],
                "capabilities": {"textDocument": {"publishDiagnostics": {"relatedInformation": False, "versionSupport": True},
                                                  "synchronization": {"didSave": True}, "definition": {}, "references": {}, "rename": {"prepareSupport": False},
                                                  "hover": {"contentFormat": ["plaintext", "markdown"]}},
                                 "workspace": {"configuration": True, "workspaceFolders": True, "workspaceEdit": {"documentChanges": True}}}}
        ts = tsserver_path(servers_dir)
        if lang == "typescript" and ts:
            init["initializationOptions"] = {"tsserver": {"path": ts}, "preferences": {"includeCompletionsForModuleExports": False}}
        self.server_caps = (self.request("initialize", init, timeout=30) or {}).get("capabilities") or {}
        self.notify("initialized", {})

    # -- the wire ---------------------------------------------------------------------------------------------------
    def _send(self, msg):
        data = json.dumps(msg).encode()
        with self.lock:
            try:
                self.proc.stdin.write(b"Content-Length: %d\r\n\r\n" % len(data) + data)
                self.proc.stdin.flush()
            except (OSError, ValueError) as exc:
                raise LspError(f"the language server stopped: {exc}") from exc

    def _reader(self):
        out = self.proc.stdout
        while True:
            length = None
            while True:
                line = out.readline()
                if not line:
                    self._closed()
                    return
                line = line.strip()
                if not line:
                    break
                if line.lower().startswith(b"content-length:"):
                    length = int(line.split(b":")[1])
            if length is None:
                continue
            try:
                msg = json.loads(out.read(length))
            except ValueError:
                continue
            self._handle(msg)

    def _closed(self):
        with self.cond:
            for slot in self.pending.values():
                slot["error"] = "the language server stopped"
            self.cond.notify_all()

    def _handle(self, msg):
        if "id" in msg and "method" in msg:              # a request from the server
            self._answer(msg)
            return
        if "id" in msg:
            with self.cond:
                slot = self.pending.get(msg["id"])
                if slot is not None:
                    slot["result"], slot["error"] = msg.get("result"), (msg.get("error") or {}).get("message")
                    slot["done"] = True
                    self.cond.notify_all()
            return
        if msg.get("method") == "textDocument/publishDiagnostics":
            p = msg.get("params") or {}
            with self.cond:
                self.diags[p.get("uri")] = p.get("diagnostics") or []
                self.published[p.get("uri")] = self.published.get(p.get("uri"), 0) + 1
                self.cond.notify_all()

    def _answer(self, msg):
        method, result = msg["method"], None
        if method == "workspace/configuration":
            result = []
            for item in (msg.get("params") or {}).get("items") or []:
                section = item.get("section") or ""
                if section == "python.analysis":
                    result.append({"diagnosticMode": "openFilesOnly", "typeCheckingMode": "basic", "autoSearchPaths": True})
                elif section == "python":
                    result.append({"analysis": {"diagnosticMode": "openFilesOnly", "typeCheckingMode": "basic"}})
                else:
                    result.append(None)
        elif method == "workspace/workspaceFolders":
            result = [{"uri": uri(self.root), "name": os.path.basename(self.root)}]
        self._send({"jsonrpc": "2.0", "id": msg["id"], "result": result})

    def request(self, method, params, timeout=15):
        with self.cond:
            rid = self.next_id
            self.next_id += 1
            slot = self.pending[rid] = {"done": False, "result": None, "error": None}
        self._send({"jsonrpc": "2.0", "id": rid, "method": method, "params": params})
        end = time.monotonic() + timeout
        with self.cond:
            while not slot["done"] and slot["error"] is None:
                left = end - time.monotonic()
                if left <= 0:
                    break
                self.cond.wait(left)
            self.pending.pop(rid, None)
        if slot["error"]:
            raise LspError(slot["error"])
        if not slot["done"]:
            raise LspError(f"no answer to {method} within {timeout:.0f} s")
        self.used = time.monotonic()
        return slot["result"]

    def notify(self, method, params):
        self._send({"jsonrpc": "2.0", "method": method, "params": params})

    def alive(self):
        return self.proc.poll() is None

    def stop(self):
        try:
            self.request("shutdown", None, timeout=3)
            self.notify("exit", None)
        except LspError:
            pass
        try:
            self.proc.wait(3)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(self.proc.pid, 9)
            except OSError:
                pass

    # -- documents ----------------------------------------------------------------------------------------------------
    def show(self, path, text):
        """Opens or changes a document to text; returns the publish count before, to wait for the next."""
        u = uri(path)
        with self.cond:
            before = self.published.get(u, 0)
        version = self.versions.get(u, 0) + 1
        self.versions[u] = version
        if u in self.opened:
            self.notify("textDocument/didChange", {"textDocument": {"uri": u, "version": version}, "contentChanges": [{"text": text}]})
        else:
            self.opened.add(u)
            self.notify("textDocument/didOpen", {"textDocument": {"uri": u, "languageId": LANGUAGE_IDS.get(os.path.splitext(path)[1].lower(), self.lang),
                                                                  "version": version, "text": text}})
        self.used = time.monotonic()
        return before

    def wait_diags(self, path, before, timeout):
        """The document's diagnostics once the server has published after `before`; None when it did not in time."""
        u, end = uri(path), time.monotonic() + timeout
        with self.cond:
            while self.published.get(u, 0) <= before:
                left = end - time.monotonic()
                if left <= 0 or not self.alive():
                    return None
                self.cond.wait(left)
            # a server may publish an empty list first and the real one just after
            settle = time.monotonic() + SETTLE_S
            count = self.published.get(u, 0)
            while time.monotonic() < settle:
                self.cond.wait(settle - time.monotonic())
                if self.published.get(u, 0) != count:
                    count = self.published.get(u, 0)
                    settle = time.monotonic() + SETTLE_S
            self.analysed = True
            return list(self.diags.get(u) or [])

    def published_count(self, path):
        with self.cond:
            return self.published.get(uri(path), 0)

    def wait_many(self, marks, timeout, first=None):
        """{path: diagnostics} once each document has been published after its mark; the ones still waiting at the
        timeout keep their last diagnostics (None when they have none). With `first`, the others get at most
        OTHERS_WAIT_S after it: typescript-language-server publishes a file again only when its errors change, so an
        edit that breaks nothing elsewhere waited the whole timeout (7 s an edit)."""
        end = time.monotonic() + timeout
        keys = {path: uri(path) for path in marks}
        with self.cond:
            if first in keys:
                while self.published.get(keys[first], 0) <= marks[first]:
                    left = end - time.monotonic()
                    if left <= 0 or not self.alive():
                        break
                    self.cond.wait(left)
                end = min(end, time.monotonic() + OTHERS_WAIT_S)
            while any(self.published.get(u, 0) <= marks[p] for p, u in keys.items()):
                left = end - time.monotonic()
                if left <= 0 or not self.alive():
                    break
                self.cond.wait(left)
            settle = time.monotonic() + SETTLE_S
            counts = {u: self.published.get(u, 0) for u in keys.values()}
            while time.monotonic() < settle:
                self.cond.wait(settle - time.monotonic())
                now = {u: self.published.get(u, 0) for u in keys.values()}
                if now != counts:
                    counts, settle = now, time.monotonic() + SETTLE_S
            if any(self.published.get(u, 0) > marks[p] for p, u in keys.items()):
                self.analysed = True
            return {p: (list(self.diags.get(u) or []) if self.published.get(u, 0) > 0 else None) for p, u in keys.items()}

    def close_doc(self, path):
        u = uri(path)
        if u in self.opened:
            self.opened.discard(u)
            self.notify("textDocument/didClose", {"textDocument": {"uri": u}})


MAX_DEPENDENTS = 30
IMPORT_LINE_RE = re.compile(r"^\s*(?:import\b|from\b|export\b[^\n]*\bfrom\b)|\brequire\s*\(|\bimport\s*\(", re.M)
SKIP_DIRS = {"node_modules", ".git", "dist", "build", "__pycache__", ".venv", "venv", ".next", "coverage"}


def dependents(root, path, lang, limit=MAX_DEPENDENTS):
    """Files of the same language that import `path`, directly or through files that do (a re-export, a package's
    __init__), judged by the module's name in their import lines."""
    files = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")]
        for f in filenames:
            if LANGS.get(os.path.splitext(f)[1].lower()) == lang:
                rel = os.path.relpath(os.path.join(dirpath, f), root)
                if rel != path:
                    files.append(rel)
        if len(files) > 3000:
            break
    imports = {}
    for rel in files:
        try:
            if os.path.getsize(os.path.join(root, rel)) > 1_000_000:
                continue
            text = open(os.path.join(root, rel), encoding="utf-8", errors="replace").read()
        except OSError:
            continue
        lines = [m.string[m.start():m.string.find("\n", m.start())] for m in IMPORT_LINE_RE.finditer(text)]
        imports[rel] = " ".join(lines)

    def names(rel):            # a package's __init__ or index is imported by its folder's name too
        base = os.path.splitext(os.path.basename(rel))[0]
        folder = os.path.basename(os.path.dirname(rel))
        return [n for n in ([base, folder] if base in ("__init__", "index") else [base]) if n and n != "__init__"]
    found, queue = [], [path]
    while queue and len(found) < limit:
        targets = names(queue.pop(0))
        if not targets:
            continue
        word = re.compile(r"(?<![\w-])(?:" + "|".join(re.escape(t) for t in targets) + r")(?![\w-])")
        for rel, line in imports.items():
            if rel not in found and rel != path and word.search(line):
                found.append(rel)
                queue.append(rel)
                if len(found) >= limit:
                    break
    return found


def errors_of(diags):
    """(line, message, code) of the errors, without the ones about what is not installed."""
    out = []
    for d in diags or []:
        if d.get("severity", 1) != 1:
            continue
        code = d.get("code")
        if code in NOT_ABOUT_EDIT:
            continue
        msg = " ".join(str(d.get("message") or "").split())
        out.append((d["range"]["start"]["line"] + 1, msg[:300], code))
    return out


def locations(result):
    """[(path, line, column)] from a Location, Location[] or LocationLink[] answer."""
    if not result:
        return []
    items = result if isinstance(result, list) else [result]
    out = []
    for it in items:
        u = it.get("uri") or it.get("targetUri")
        rng = it.get("range") or it.get("targetSelectionRange") or it.get("targetRange")
        if u and rng:
            out.append((path_of(u), rng["start"]["line"] + 1, rng["start"]["character"] + 1))
    return out


class LspPool:
    """Language servers by (project folder, language), started when first needed and stopped when idle."""

    def __init__(self, servers_dir="~/.local/opt/lsp"):
        self.servers_dir, self.clients, self.lock = servers_dir, {}, threading.Lock()
        self.starting = {}
        threading.Thread(target=self._janitor, daemon=True).start()

    def available(self, lang=None):
        langs = [lang] if lang else ["python", "typescript"]
        return [l for l in langs if server_command(l, self.servers_dir)]

    def name_of(self, lang):
        return {"python": "pyright", "typescript": "typescript-language-server"}.get(lang, lang)

    def client(self, root, path):
        lang = LANGS.get(os.path.splitext(path)[1].lower())
        if not lang:
            return None
        argv = server_command(lang, self.servers_dir)
        if not argv:
            return None
        key = (os.path.realpath(root), lang)
        with self.lock:
            c = self.clients.get(key)
            if c and c.alive():
                return c
            if len([k for k, v in self.clients.items() if v.alive()]) >= LSP_MAX:
                oldest = min(self.clients.items(), key=lambda kv: kv[1].used)
                self.clients.pop(oldest[0])
                threading.Thread(target=oldest[1].stop, daemon=True).start()
            lock = self.starting.setdefault(key, threading.Lock())
        with lock:
            with self.lock:
                c = self.clients.get(key)
                if c and c.alive():
                    return c
            c = LspClient(argv, root, lang, self.servers_dir)
            with self.lock:
                self.clients[key] = c
            return c

    def _janitor(self):
        while True:
            time.sleep(30)
            now = time.monotonic()
            with self.lock:
                idle = [(k, c) for k, c in self.clients.items() if now - c.used > LSP_IDLE_S or not c.alive()]
                for k, _ in idle:
                    self.clients.pop(k, None)
            for _, c in idle:
                c.stop()

    def stop_all(self):
        with self.lock:
            clients, self.clients = list(self.clients.values()), {}
        for c in clients:
            c.stop()

    # -- what Studio asks -------------------------------------------------------------------------------------------
    def edit_errors(self, root, path, old, new):
        """Errors the language server finds after an edit that were not there before (matched by message, wherever the
        line), in the edited file and in the files that import it (directly or through others, at most MAX_DEPENDENTS),
        as [(rel, line, message)]; None when no server answers in time. old None means a new file: its errors all count.
        A changed signature breaks its callers, not itself: Qwen4 gave slugify a required argument and missed a caller
        behind a re-export in 2 of 2 runs (2026-12-06)."""
        c = self.client(root, path)
        if not c:
            return None
        full = os.path.join(root, path)
        users = dependents(root, path, c.lang)
        texts = {}
        for rel in users:
            try:
                texts[rel] = open(os.path.join(root, rel), encoding="utf-8", errors="replace").read()
            except OSError:
                pass
        wait = WAIT_S if c.analysed else FIRST_WAIT_S
        before = {}
        try:
            marks = {path: c.show(full, old if old is not None else new)}
            for rel, text in texts.items():
                marks[rel] = c.show(os.path.join(root, rel), text)
            got = c.wait_many({os.path.join(root, r): m for r, m in marks.items()}, wait, first=full)
            if got.get(full) is None:
                return None
            if old is not None:
                before = {r: errors_of(got.get(os.path.join(root, r))) for r in marks}
                marks = {r: c.published_count(os.path.join(root, r)) for r in marks}
                marks[path] = c.show(full, new)
                # typescript-language-server sends a file's diagnostics again only when they change, and has no way to
                # ask for them: no answer within a short wait means the same as before
                got = c.wait_many({os.path.join(root, r): m for r, m in marks.items()}, TS_CHANGE_WAIT_S if c.lang == "typescript" else WAIT_S, first=full)
                if got.get(full) is None:
                    return None
            fresh = []
            for rel in [path] + [r for r in texts if r != path]:
                after = got.get(os.path.join(root, rel))
                if after is None:
                    continue
                seen = {}
                for _, msg, code in before.get(rel, []):
                    seen[(msg, code)] = seen.get((msg, code), 0) + 1
                for line, msg, code in errors_of(after):
                    if seen.get((msg, code), 0) > 0:
                        seen[(msg, code)] -= 1
                        continue
                    fresh.append((rel, line, msg))
            return fresh
        finally:
            c.close_doc(full)
            for rel in texts:
                c.close_doc(os.path.join(root, rel))

    def _at(self, root, path, line, column, method, extra=None, timeout=20, word=None):
        c = self.client(root, path)
        if not c:
            return None, None
        full = os.path.join(root, path)
        text = open(full, encoding="utf-8", errors="replace").read()
        others = self._open_users(c, root, full, word) if word and c.lang == "typescript" else []
        mark = c.show(full, text)
        if not c.analysed:
            c.wait_diags(full, mark, FIRST_WAIT_S)
        params = {"textDocument": {"uri": uri(full)}, "position": {"line": line - 1, "character": column - 1}, **(extra or {})}
        try:
            return c, c.request(method, params, timeout=timeout)
        finally:
            for other in [full] + others:
                c.close_doc(other)

    def _open_users(self, c, root, full, word, limit=80):
        """tsserver knows only open files when a project has no tsconfig.json: open the ones that use the name."""
        if os.path.exists(os.path.join(root, "tsconfig.json")) or os.path.exists(os.path.join(root, "jsconfig.json")):
            return []
        opened = []
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in ("node_modules", ".git", "dist", "build") and not d.startswith(".")]
            for f in filenames:
                p = os.path.join(dirpath, f)
                if LANGS.get(os.path.splitext(f)[1].lower()) != "typescript" or p == full or len(opened) >= limit:
                    continue
                try:
                    if os.path.getsize(p) > 2_000_000:
                        continue
                    text = open(p, encoding="utf-8", errors="replace").read()
                except OSError:
                    continue
                if word in text:
                    c.show(p, text)
                    opened.append(p)
        return opened

    def definition(self, root, path, line, column):
        c, result = self._at(root, path, line, column, "textDocument/definition")
        return None if c is None else locations(result)

    def references(self, root, path, line, column, word=None):
        c, result = self._at(root, path, line, column, "textDocument/references", {"context": {"includeDeclaration": True}}, timeout=40, word=word)
        return None if c is None else locations(result)

    def hover(self, root, path, line, column):
        c, result = self._at(root, path, line, column, "textDocument/hover")
        if c is None:
            return None
        contents = (result or {}).get("contents")
        if isinstance(contents, dict):
            return contents.get("value") or ""
        if isinstance(contents, list):
            return "\n".join(x.get("value", "") if isinstance(x, dict) else str(x) for x in contents)
        return str(contents or "")

    def rename(self, root, path, line, column, new_name, word=None):
        """{path: [(start_line, start_col, end_line, end_col, new_text)]} of a rename, or None without a server."""
        c, result = self._at(root, path, line, column, "textDocument/rename", {"newName": new_name}, timeout=40, word=word)
        if c is None:
            return None
        edits = {}
        for u, changes in ((result or {}).get("changes") or {}).items():
            edits.setdefault(path_of(u), []).extend(changes)
        for doc in (result or {}).get("documentChanges") or []:
            if "textDocument" in doc:
                edits.setdefault(path_of(doc["textDocument"]["uri"]), []).extend(doc.get("edits") or [])
            else:
                raise LspError("the rename would create, move or delete files, which Studio does not do this way")
        return {p: [(e["range"]["start"]["line"], e["range"]["start"]["character"], e["range"]["end"]["line"], e["range"]["end"]["character"],
                     e["newText"]) for e in es] for p, es in edits.items()}


def apply_text_edits(text, edits):
    """The text after LSP edits [(start_line, start_col, end_line, end_col, new_text)] (0-based, UTF-16 columns)."""
    lines = text.split("\n")

    def offset(line, col):
        line = min(line, len(lines) - 1)
        prefix = sum(len(l) + 1 for l in lines[:line])
        units, chars = 0, 0
        for ch in lines[line]:
            if units >= col:
                break
            units += 2 if ord(ch) > 0xFFFF else 1
            chars += 1
        return prefix + chars
    for sl, sc, el, ec, new in sorted(edits, key=lambda e: (e[0], e[1]), reverse=True):
        a, b = offset(sl, sc), offset(el, ec)
        text = text[:a] + new + text[b:]
    return text

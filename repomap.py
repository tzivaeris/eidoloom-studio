"""A map of a project's code: its files with the classes, functions and methods they define, ranked by how much the rest of
the project uses them, and a symbol's definitions and uses. Standard library only: Python by its own parser, other languages
by patterns per line, which miss some definitions but never run project code. Studio's repo_map and find_symbol tools use it
(2026-12-05, the user's request after comparing harnesses: a repo map and LSP-like navigation).

    index = RepoIndex()                      # keeps parsed files by size and time, so a second map is quick
    print(index.map("/path/to/project", focus="billing invoice", max_chars=6000))
    print(index.find("/path/to/project", "Invoice"))
"""
import ast
import os
import re
import threading
import time
import warnings

IGNORE_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "env", "dist", "build", "target", ".next", ".nuxt", "vendor",
               ".mypy_cache", ".pytest_cache", ".tox", ".idea", ".vscode", "coverage", ".gradle", "Pods", ".eidoloom-data", ".strata-studio", ".cache"}
MAX_FILES = 4000
MAX_FILE_BYTES = 4_000_000
SCAN_SECONDS = 8.0
PER_FILE = 40
KEEP_FILES = 30000
LANGS = {".py": "python", ".pyi": "python", ".js": "js", ".jsx": "js", ".mjs": "js", ".cjs": "js", ".ts": "js", ".tsx": "js",
         ".go": "go", ".rs": "rust", ".java": "java", ".kt": "java", ".kts": "java", ".cs": "java", ".scala": "java",
         ".c": "c", ".h": "c", ".cc": "c", ".cpp": "c", ".cxx": "c", ".hpp": "c", ".hh": "c", ".rb": "ruby", ".php": "php",
         ".swift": "swift", ".sh": "shell", ".bash": "shell", ".lua": "lua", ".dart": "java"}
WORD_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
KEYWORDS = {"if", "for", "while", "switch", "catch", "return", "function", "else", "do", "try", "with", "new", "typeof", "await",
            "sizeof", "elif", "case", "match", "loop", "unless", "until", "foreach", "using", "lock", "fixed", "checked", "constructor"}

# name group 2 everywhere; group 1 is the kind word when there is one
PATTERNS = {
    "js": [
        (re.compile(r"^\s*(?:export\s+)?(?:default\s+)?(?:abstract\s+)?(class|interface|enum|type)\s+([A-Za-z_$][\w$]*)"), None),
        (re.compile(r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?(function)\s*\*?\s*([A-Za-z_$][\w$]*)\s*(\([^)]*\)?)"), None),
        (re.compile(r"^(?:export\s+)?(?:const|let|var)\s+()([A-Za-z_$][\w$]*)\s*(?::[^=]+)?=\s*(?:async\s+)?(?:function\b|\([^)]*\)\s*(?::\s*[^=]+)?=>|[A-Za-z_$][\w$]*\s*=>)"), "function"),
        (re.compile(r"^\s{2,}(?:(?:public|private|protected|static|async|readonly|override|get|set)\s+)*()([A-Za-z_$][\w$]*)\s*(\([^)]*\))\s*(?::\s*[^{]+)?\{\s*$"), "method"),
    ],
    "go": [
        (re.compile(r"^(func)\s+(?:\([^)]*\)\s*)?([A-Za-z_]\w*)\s*(\([^)]*\))"), None),
        (re.compile(r"^(type)\s+([A-Za-z_]\w*)\s+(struct|interface|func|\w+)"), None),
    ],
    "rust": [
        (re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?(?:unsafe\s+)?(fn)\s+([A-Za-z_]\w*)\s*(?:<[^>]*>)?\s*(\([^)]*\)?)"), None),
        (re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?(struct|enum|trait|union|type|mod)\s+([A-Za-z_]\w*)"), None),
        (re.compile(r"^\s*(impl)(?:<[^>]*>)?\s+(?:[\w:<>, ]+\s+for\s+)?([A-Za-z_]\w*)"), None),
    ],
    "java": [
        (re.compile(r"^\s*(?:(?:public|private|protected|internal|static|final|abstract|sealed|open|data|partial)\s+)*(class|interface|enum|record|struct|object|trait)\s+([A-Za-z_]\w*)"), None),
        (re.compile(r"^\s*(?:(?:public|private|protected|internal|static|final|abstract|override|virtual|async|synchronized|suspend|open)\s+)+(?:fun\s+)?(?:[\w<>\[\],.? ]+\s+)?()([A-Za-z_]\w*)\s*(\([^)]*\)?)\s*(?::\s*[\w<>?, ]+)?\s*(?:throws [\w., ]+)?\s*\{?\s*$"), "method"),
        (re.compile(r"^\s*(fun)\s+(?:<[^>]*>\s*)?(?:[\w.]+\.)?([A-Za-z_]\w*)\s*(\([^)]*\)?)"), "function"),
    ],
    "c": [
        (re.compile(r"^(?:typedef\s+)?(struct|class|enum|union|namespace)\s+([A-Za-z_]\w*)\s*(?:[:{]|$)"), None),
        (re.compile(r"^(?!(?:return|else|if|while|for|switch|case|do)\b)[A-Za-z_][\w\s\*&:<>,]*?[\s\*&]()([A-Za-z_][\w:~]*)\s*(\([^;]*\)?)\s*(?:const)?\s*\{?\s*$"), "function"),
    ],
    "ruby": [(re.compile(r"^\s*(class|module|def)\s+(?:self\.)?([A-Za-z_]\w*[?!=]?)\s*(\([^)]*\))?"), None)],
    "php": [
        (re.compile(r"^\s*(?:abstract\s+|final\s+)?(class|interface|trait|enum)\s+([A-Za-z_]\w*)"), None),
        (re.compile(r"^\s*(?:(?:public|private|protected|static|abstract|final)\s+)*(function)\s+&?([A-Za-z_]\w*)\s*(\([^)]*\)?)"), None),
    ],
    "swift": [
        (re.compile(r"^\s*(?:(?:public|private|internal|open|fileprivate|final)\s+)*(class|struct|enum|protocol|extension|actor)\s+([A-Za-z_]\w*)"), None),
        (re.compile(r"^\s*(?:(?:public|private|internal|open|fileprivate|static|override|mutating|final|@\w+)\s+)*(func)\s+([A-Za-z_]\w*)\s*(?:<[^>]*>)?\s*(\([^)]*\)?)"), None),
    ],
    "shell": [(re.compile(r"^\s*(?:(function)\s+)?([A-Za-z_][\w-]*)\s*\(\)\s*\{?"), "function")],
    "lua": [(re.compile(r"^\s*(?:local\s+)?(function)\s+([A-Za-z_][\w.:]*)\s*(\([^)]*\))"), None)],
}


def python_symbols(text):
    """(kind, name, line, signature, parent) for a Python file's classes, functions and methods; None when it does not parse."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")           # a project's odd escapes are its own business
            tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return None
    out = []

    def sig(fn):
        try:
            return "(" + ast.unparse(fn.args) + ")" + (" -> " + ast.unparse(fn.returns) if fn.returns else "")
        except Exception:    # noqa: BLE001 - an odd node is shown without its arguments
            return "(…)"

    def walk(body, parent, depth):
        for node in body:
            if isinstance(node, ast.ClassDef):
                bases = ", ".join(ast.unparse(b) for b in node.bases) if node.bases else ""
                out.append(("class", node.name, node.lineno, f"({bases})" if bases else "", parent))
                if depth < 2:
                    walk(node.body, node.name, depth + 1)
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                out.append(("method" if parent else "def", node.name, node.lineno, sig(node), parent))
            elif isinstance(node, ast.Assign) and not parent and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) \
                    and node.targets[0].id.isupper() and len(node.targets[0].id) > 2:
                out.append(("const", node.targets[0].id, node.lineno, "", None))
    walk(tree.body, None, 0)
    return out


def pattern_symbols(text, lang):
    out, parent, parent_indent = [], None, -1
    for no, line in enumerate(text.splitlines(), 1):
        if len(line) > 400 or not line.strip() or line.lstrip().startswith(("//", "#", "*", "/*", "--")):
            continue
        indent = len(line) - len(line.lstrip())
        if parent and indent <= parent_indent and line.strip() not in ("}", "};", "end"):
            parent = None
        for rx, kind in PATTERNS.get(lang, ()):
            m = rx.match(line)
            if not m:
                continue
            name = m.group(2)
            if name in KEYWORDS:
                continue
            k = kind or m.group(1)
            if k == "method" and not parent and lang == "js":
                continue      # an indented call that looks like a method outside a class
            s = (m.group(3) or "") if m.lastindex and m.lastindex >= 3 else ""
            s = s if s.startswith("(") else ""
            out.append((k, name, no, s[:120], parent if k in ("method", "function", "fn", "func", "def") and indent > parent_indent else None))
            if k in ("class", "interface", "struct", "impl", "trait", "module", "object", "enum", "record", "extension", "actor", "protocol"):
                parent, parent_indent = name, indent
            break
    return out


def file_symbols(path, lang):
    try:
        text = open(path, encoding="utf-8", errors="replace").read()
    except OSError:
        return [], ""
    if lang == "python":
        syms = python_symbols(text)
        if syms is not None:
            return syms, text
        return pattern_symbols(text, "ruby"), text      # a file that does not parse: at least its def and class lines
    return pattern_symbols(text, lang), text


class RepoIndex:
    """Parsed files of any number of projects, kept by path, size and time."""

    def __init__(self):
        self.files, self.lock = {}, threading.Lock()

    def scan(self, root, path=""):
        """{rel: (symbols, words)} for the project's code files, and whether the scan stopped early."""
        out, started, cut = {}, time.monotonic(), False
        queue = [os.path.join(root, path) if path else root]                    # breadth first: a project's own top files before deep folders of copies
        while queue:
            dirpath = queue.pop(0)
            try:
                entries = sorted(os.scandir(dirpath), key=lambda e: e.name)
            except OSError:
                continue
            queue += [e.path for e in entries if e.is_dir(follow_symlinks=False) and e.name not in IGNORE_DIRS and not e.name.startswith(".")]
            filenames = [e.name for e in entries if e.is_file(follow_symlinks=False)]
            for fname in filenames:
                lang = LANGS.get(os.path.splitext(fname)[1].lower())
                if not lang:
                    continue
                if len(out) >= MAX_FILES or time.monotonic() - started > SCAN_SECONDS:
                    return out, True
                path = os.path.join(dirpath, fname)
                try:
                    st = os.stat(path)
                except OSError:
                    continue
                if st.st_size > MAX_FILE_BYTES:
                    continue
                key = (st.st_size, st.st_mtime_ns)
                with self.lock:
                    kept = self.files.get(path)
                if kept and kept[0] == key:
                    syms, words = kept[1], kept[2]
                else:
                    syms, text = file_symbols(path, lang)
                    words = {}
                    for w in WORD_RE.findall(text):
                        if len(w) > 2:
                            words[w] = words.get(w, 0) + 1
                    with self.lock:
                        if len(self.files) >= KEEP_FILES:      # a long-lived Studio: start again rather than grow without end
                            self.files.clear()
                        self.files[path] = (key, syms, words)
                out[os.path.relpath(path, root)] = (syms, words)
        return out, cut

    def ranked(self, root, focus="", path=""):
        files, cut = self.scan(root, path)
        defined = {}
        for rel, (syms, _) in files.items():
            for s in syms:
                if len(s[1]) > 2:
                    defined.setdefault(s[1], set()).add(rel)
        uses = {}           # how often other files use the names a file defines
        for rel, (_, words) in files.items():
            for w, n in words.items():
                for owner in defined.get(w, ()):
                    if owner != rel:
                        uses[owner] = uses.get(owner, 0) + min(n, 5)
        terms = [t.lower() for t in WORD_RE.findall(focus or "") if len(t) > 2] + \
                [t.lower() for t in re.findall(r"[\w./-]+/[\w./-]+|[\w-]+\.\w{1,5}", focus or "")]
        scores = {}
        for rel, (syms, words) in files.items():
            score = uses.get(rel, 0) + len(syms) * 0.5
            if terms:
                low = rel.lower()
                hit = sum(3 for t in terms if t in low) + sum(2 for t in terms for s in syms if t in s[1].lower()) \
                    + sum(1 for t in terms if any(t == w.lower() for w in words))
                score = score * (1 + hit) + hit * 20
            if "/test" in "/" + rel.lower() or rel.lower().startswith("test"):
                score *= 0.6
            scores[rel] = score
        return files, scores, cut

    def map(self, root, focus="", max_chars=6000, path=""):
        """The ranked map as text: each file, then its symbols with line numbers, until max_chars."""
        path = path.strip("/")
        if path and os.path.isfile(os.path.join(root, path)):
            lang = LANGS.get(os.path.splitext(path)[1].lower())
            syms = file_symbols(os.path.join(root, path), lang)[0] if lang else []
            return f"{path}:\n" + ("\n".join(f"  {s[2]:>5}  {'  ' if s[4] else ''}{s[0]} {s[1]}{s[3]}" for s in syms) or "  (no definitions found)")
        files, scores, cut = self.ranked(root, focus, path)
        if not files:
            return "No code files found" + (f" under {path}" if path else "") + "."
        order = sorted(files, key=lambda r: (-scores.get(r, 0), r))
        terms = [t.lower() for t in WORD_RE.findall(focus or "") if len(t) > 2]
        lines, used, left_out = [], 0, 0
        for rel in order:
            syms = [s for s in files[rel][0] if s[0] != "const" or any(t in s[1].lower() for t in terms)]
            shown = syms
            if len(syms) > PER_FILE:
                # a large file: the symbols the focus names (with their classes), else its classes and top-level functions
                hits = [s for s in syms if any(t in s[1].lower() for t in terms)]
                owners = {s[4] for s in hits if s[4]}
                picked = [s for s in syms if s in hits or (s[1] in owners and not s[4])] if hits else \
                         [s for s in syms if not s[4]][:PER_FILE]
                shown = picked[:PER_FILE]
            block = [rel + ":"] + [f"  {s[2]:>5}  {'  ' if s[4] else ''}{s[0]} {s[1]}{s[3]}" for s in shown]
            if len(syms) > len(shown):
                block.append(f"         … {len(syms) - len(shown)} more (path={rel} or focus for them)")
            if not syms:
                block = [rel]
            text = "\n".join(block)
            if used + len(text) > max_chars and lines:
                left_out += 1
                continue
            lines.append(text)
            used += len(text) + 1
        head = f"{len(files)} code files, most used first" + (f", ranked for «{focus}»" if focus else "") + \
               ("; the scan stopped early (a large project): narrow it with path" if cut else "") + ". Line numbers on the left."
        tail = f"\n[{left_out} more files not shown: give path or focus, or a larger max_chars]" if left_out else ""
        return head + "\n\n" + "\n".join(lines) + tail

    def find(self, root, name, max_uses=60):
        """Where `name` is defined and where it is used, as text with file:line."""
        files, _ = self.scan(root)
        defs = [(rel, s) for rel, (syms, _) in files.items() for s in syms if s[1] == name or s[1].endswith("." + name)]
        users = sorted(rel for rel, (_, words) in files.items() if name in words)
        word = re.compile(r"(?<![\w$])" + re.escape(name) + r"(?![\w$])")
        def_lines = {(rel, s[2]) for rel, s in defs}
        uses, total = [], 0
        for rel in users:
            try:
                with open(os.path.join(root, rel), encoding="utf-8", errors="replace") as fh:
                    for no, line in enumerate(fh, 1):
                        if word.search(line) and (rel, no) not in def_lines:
                            total += 1
                            if len(uses) < max_uses:
                                uses.append(f"{rel}:{no}: {line.strip()[:200]}")
            except OSError:
                continue
        if not defs and not uses:
            return f"No definition or use of {name} found in the project's code files."
        out = [f"Definitions of {name}:" if defs else f"No definition of {name} found (it may come from a library)."]
        out += [f"  {rel}:{s[2]}: {s[0]} {s[1]}{s[3]}" + (f" (in {s[4]})" if s[4] else "") for rel, s in defs]
        out.append(f"\nUses ({total} in {len(users)} files" + (f", first {max_uses}" if total > max_uses else "") + "):")
        out += ["  " + u for u in uses]
        return "\n".join(out)

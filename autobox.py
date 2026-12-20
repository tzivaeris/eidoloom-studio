"""Auto-run in a box (2026-12-20): which of the agent's commands may run without asking because a wall holds them, and which
ask. The wall does the work, not the reading: on this machine each command runs in bubblewrap, where only the project can be
written, .git cannot, the network is off and the home folder is empty but for program folders; in a folder with the Sandbox on
it is the folder's container. `needs_yes` names what the wall does not cover (the project's own files deleted or moved, Git
history) and what would only fail inside it (the internet, servers left running, files elsewhere), so those ask at once."""
import os
import re
import shlex

TMP = ("/tmp", "/var/tmp")
SYSTEM = ("/usr", "/bin", "/sbin", "/lib", "/lib64", "/etc", "/dev", "/proc", "/opt", "/sys")      # reading these fails or is harmless
LOOK_GIT = {"status", "log", "diff", "show", "ls-files", "blame", "grep", "rev-parse", "describe", "shortlog", "ls-tree", "cat-file"}
MADE_ANEW = {"__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".coverage"}             # caches anyone may delete
WRAPPERS = {"time", "nice", "command", "exec", "env", "stdbuf", "timeout", "nohup", "setsid", "xargs"}
KEYWORDS = {"if", "then", "else", "elif", "fi", "do", "done", "while", "until", "!", "{", "}", "(", ")"}
INSTALL = re.compile(r"(?:^|[\s;&|(/])(?:pip3?|npm|pnpm|yarn|bun|cargo|gem|composer|uv|pipx|poetry|apt|apt-get|go|brew|bundle)\s+(?:-\S+\s+)*"
                     r"(?:(?:pip\s+)?install|add|i|ci|get|update|upgrade|sync|fetch|download)\b|\bgit\s+(?:clone|fetch|pull|ls-remote|submodule)\b", re.I)
FETCH = re.compile(r"(?:^|[\s;&|(])(?:curl|wget|http|https|xh|nc|ncat|telnet|ping|dig|nslookup)\s[^\n;|&]*", re.I)
LOCAL = re.compile(r"(?:localhost|127(?:\.\d+){3}|0\.0\.0\.0|\[::1\])", re.I)
BACKGROUND = re.compile(r"(?<![&>])&(?![&>\d])\s*(?:$|[\s;)])|(?:^|[\s;&|(])(?:nohup|setsid|disown)\b")
HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1([^\n]*)\n.*?^\s*\2\s*$", re.S | re.M)
MAX_READ = 200000
INNER = re.compile(r"\$\(([^()]+)\)|`([^`]+)`")
DELETES = re.compile(r"\s-delete\b|\s-(?:exec|execdir|ok)\s+(?:\S*/)?(?:rm|mv|shred|unlink|truncate|bash|sh|busybox)\b|\bxargs\b[^|;&\n]*[\s/](?:rm|mv|shred|unlink|truncate|sh|bash|busybox)\b")
# What a command says when the wall stopped it: then the person is asked whether it may run outside.
STOPPED = re.compile(r"Read-only file system|\bEROFS\b|Network is unreachable|\bENETUNREACH\b|Could not resolve|[Nn]ame resolution|\bEAI_AGAIN\b|\bENOTFOUND\b|"
                     r"getaddrinfo|Name or service not known|\bECONNREFUSED\b|ConnectionRefusedError|(?:127\.0\.0\.1|localhost)[^\n]{0,80}refused|refused[^\n]{0,80}(?:127\.0\.0\.1|localhost)")


def under(path, *roots):
    return any(path == r or path.startswith(r.rstrip("/") + "/") for r in roots)


def steps(command):
    """The simple commands of a text as word lists, quotes respected; None when it cannot be read."""
    text = re.sub(r"\\\n", " ", HEREDOC.sub(lambda m: "<<EOF" + m.group(3) + "\n", command))
    try:
        lexer = shlex.shlex(text, posix=True, punctuation_chars=";&|()\n")
        lexer.whitespace, lexer.whitespace_split, lexer.commenters = " \t\r", True, ""
        out = [[]]
        for tok in lexer:
            if tok and set(tok) <= set(";&|()\n"):
                out.append([])
            else:
                out[-1].append(tok)
    except ValueError:
        return None
    return [w for w in out if w]


def unwrapped(words):
    """The words from the real program on: without VAR=1, shell keywords and timeout, env and the like."""
    i = 0
    while i < len(words):
        w = words[i]
        if w in KEYWORDS or re.match(r"^[A-Za-z_]\w*=", w):
            i += 1
        elif os.path.basename(w) in WRAPPERS:
            i += 1
            if os.path.basename(w) == "env" and i < len(words) and re.match(r"^(-S|--split-string)", words[i]):
                return ["eval"]                              # env -S takes its command as one text
            while i < len(words) and (words[i].startswith("-") or re.match(r"^\d+(\.\d+)?[smhd]?$", words[i])):
                i += 1
        else:
            break
    return words[i:]


def needs_yes(command, root, boxed=False, made=lambda rel: False, folder=None):
    """Why this command asks, or "". root: the project (its path on this machine); boxed: the folder's container is the wall
    (there the project is /work); made(rel): the agent made that file in this run; folder: the project on this disk, to see which files are there."""
    if len(command) > MAX_READ or command.count("<<") > 40:
        return "it is too long for Studio to read first"
    top = "/work" if boxed else root
    if BACKGROUND.search(HEREDOC.sub("\n", command)) and not re.search(r"(?:^|[\s;&|(])kill\s", command) and not boxed:
        return "it leaves a program running, which the box would end with the command"
    if not boxed:
        if INSTALL.search(command):
            return "it fetches something from the internet, which the box does not have"
        for part in FETCH.findall(command):
            if not LOCAL.search(part):
                return "it uses the internet, which the box does not have"
            if not BACKGROUND.search(command):
                return "it talks to a server outside the box"
    if DELETES.search(command):
        return "it deletes or moves files it finds"
    parts = steps(command)
    if parts is None:
        return "Studio could not read it"
    for inner in INNER.findall(command):            # "$(…)" and `…` run too, also inside double quotes
        why = needs_yes(inner[0] or inner[1], root, boxed, made, folder)
        if why:
            return why
    cwd = top
    for words in parts:
        words = unwrapped(words)
        if not words:
            continue
        if os.path.basename(words[0]) == "busybox" and len(words) > 1:
            words = words[1:]
        program, rest = os.path.basename(words[0]), words[1:]
        if program in ("cd", "pushd"):
            target = next((w for w in rest if not w.startswith("-")), "~")
            cwd = place(cwd, target)
            if cwd is None:
                cwd = "/unknown"
            continue
        if program in ("bash", "sh", "zsh", "dash") and any(re.match(r"^-\w*c$", w) for w in rest):
            inner = rest[next(i for i, w in enumerate(rest) if re.match(r"^-\w*c$", w)) + 1:]
            why = needs_yes(inner[0], root, boxed, made, folder) if inner else ""
            if why:
                return why
            continue
        if program == "eval" or re.search(r"[$`]", words[0]) and not re.search(r"(?:^|/)(?:python|node|py|bin)\w*$|PY|NODE|BIN|PWD|ROOT|DIR", words[0]):
            return "it builds its command as it runs"
        if program == "git":
            sub = git_sub(rest)
            if sub and sub not in LOOK_GIT and not (sub in ("branch", "tag", "remote", "stash") and listing(rest, sub)):
                if not scratch(git_place(cwd, rest), top):
                    return f"git {sub} changes the repository"
        if program in ("rm", "rmdir", "unlink", "shred", "truncate", "mv"):
            for target in [w for w in rest if not w.startswith("-") and not re.match(r"^\d*[<>]", w)]:
                path = place(cwd, target)
                if path is None or not (scratch(path, top) or deletable(path, top, made)):
                    return f"it {'moves' if program == 'mv' else 'empties' if program == 'truncate' else 'deletes'} {target}"
        if program in ("cp", "ln", "install") and folder:
            names = [w for w in rest if not w.startswith("-")]
            path = place(cwd, names[-1]) if len(names) > 1 else None
            if path and under(path, top) and not scratch(path, top):
                for rel in {os.path.relpath(path, top), os.path.relpath(os.path.join(path, os.path.basename(names[0])), top)}:
                    if os.path.isfile(os.path.join(folder, rel)) and not made(rel):
                        return f"it writes over {rel}"
    if not boxed:
        # files elsewhere on this machine are not in the box: the command would only fail there
        for word in {w for p in parts for w in p}:
            for path in re.findall(r"(?:^|[=:,])((?:~|/)[\w.@+~/-]+)", word):
                full = os.path.normpath(os.path.expanduser(path))
                if path.count("/") > 1 and os.path.lexists(full) and not under(full, root, os.path.realpath(root), *TMP, *SYSTEM):
                    return f"it uses {path}, outside the project"
    return ""


def place(cwd, target):
    """Where a path points from cwd, or None when the shell decides it (a variable, a substitution)."""
    if re.search(r"[$`]", target) or cwd == "/unknown" and not target.startswith("/"):
        return None
    return os.path.normpath(os.path.join(cwd, os.path.expanduser(target)))


def scratch(path, top):
    """In the box's own /tmp, and not the project when that itself lies in /tmp."""
    return path is not None and under(path, *TMP) and not under(path, top) and not under(top, path)


def deletable(path, top, made):
    if not under(path, top) or path == top:
        return False
    rel = os.path.relpath(path, top)
    if set(rel.split("/")) & MADE_ANEW:
        return True
    return not re.search(r"[*?\[{]", rel) and made(rel)


def git_sub(rest):
    i = 0
    while i < len(rest):
        if rest[i] in ("-C", "-c", "--git-dir", "--work-tree"):
            i += 2
        elif rest[i].startswith("-"):
            i += 1
        else:
            return rest[i]
    return ""


def git_place(cwd, rest):
    for i, w in enumerate(rest[:-1]):
        if w == "-C":
            return place(cwd, rest[i + 1])
    return cwd


def listing(rest, sub):
    after = rest[rest.index(sub) + 1:]
    return all(w in ("-v", "-vv", "-a", "-l", "--list", "-r", "--all", "list", "--show-current") for w in after) and not (sub == "stash" and not after)

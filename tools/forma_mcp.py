#!/usr/bin/env python3
"""An MCP server (stdio) for Forma, a small headless 3D modelling engine for agents (github.com/wrong-nebula/sculta, renamed Sculta after 0.4.6,
GPL-3.0-or-later, run here as a separate program): forma_spec and forma_build.

The model writes a Forma-Pipe script (primitives, booleans, bevels, shells, materials; a few lines for a mug), and
forma_build runs it, checks that every part is watertight, lints the assembly, and returns the facts of each part and a
picture of the result, so a model that can see checks its own work. It can save the model as .glb, .obj, .stl, .3mf or
.step and the script itself as .forma into the project.

Forma runs in a temporary folder with no file access of its own (--no-fs; with `path`, it may read the script's folder
for load()), in a bubblewrap jail that holds only its own program and those folders, with no network and an empty
environment. Without a working bubblewrap it does not run, unless FORMA_ALLOW_UNJAILED=1. Files are written only inside FORMA_ROOTS
(default: ~/Projects), and a file that is replaced goes to its project's trash (.eidoloom-data/trash).
"""
import base64
import datetime
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOTS = [os.path.realpath(os.path.expanduser(p)) for p in os.environ.get("FORMA_ROOTS", "~/Projects").split(":") if p.strip()]
PROTOCOL = "2025-06-18"
TIMEOUT_S = int(os.environ.get("FORMA_TIMEOUT_S", "60"))
EXPORTS = (".glb", ".obj", ".stl", ".3mf", ".step")
VIEWS = ("quad", "iso", "front", "back", "right", "left", "top")
UNITS = ("m", "cm", "mm", "um", "in", "ft")
TOPICS = ("deform", "curves", "uv", "remesh", "scene")
MAX_SCRIPT = 200_000


def forma_binary():
    """FORMA_BIN, else the newest ~/.local/opt/forma/<version>/forma, else forma on the PATH."""
    if os.environ.get("FORMA_BIN"):
        return os.path.expanduser(os.environ["FORMA_BIN"])
    found = sorted(glob.glob(os.path.expanduser("~/.local/opt/forma/*/forma")),
                   key=lambda p: [int(x) if x.isdigit() else 0 for x in os.path.basename(os.path.dirname(p)).split(".")])
    return found[-1] if found else (shutil.which("forma") or "forma")


TOOLS = [
    {"name": "forma_spec",
     "description": "The Forma-Pipe language in brief (about 400 tokens): primitives, operations, materials, units. Read it "
                    "before your first forma_build; a topic (deform, curves, uv, remesh, scene) adds the details of that part.",
     "inputSchema": {"type": "object", "properties": {
         "topic": {"type": "string", "enum": list(TOPICS), "description": "Optional: the details of one part of the language"}}}},
    {"name": "forma_build",
     "description": "Build a 3D model from a Forma-Pipe script and look at it. Operations take a part through |, one "
                    "name per line: `body = cyl(4, 9, segs=48) | shell(0.4, open_top=true)` then "
                    "`mug = body | add(torus(2.4, 0.4, rot=(90,0,0)), at=(4.3,0,0)) | mat(\"ceramic\", color=(0.95,0.95,0.92))` "
                    "(mat, smooth, bevel, add, cut and the rest are never called with the part as an argument). Returns each part's facts (size, volume, "
                    "watertight, faces), the lint findings (floating pieces, parts that cut into each other) and a picture of "
                    "the result (four views by default), so you can check it matches what was asked. By default only the last "
                    "part named in the script is exported and drawn, so name the finished object last, or set scene: true for "
                    "an assembly of named parts. In an assembly each named part is one piece: shapes joined into one name (add, radial copies) "
                    "are one piece, so give every piece that must stay separate, such as each blade of a fan, its own name. A script that leaves an open or broken mesh is refused with the line and why "
                    "(strict). save writes the model into the project (.glb .obj .stl .3mf .step; full paths); save_script "
                    "keeps the script as a .forma file there so it can be built again.",
     "inputSchema": {"type": "object", "properties": {
         "script": {"type": "string", "description": "The Forma-Pipe script"},
         "path": {"type": "string", "description": "Instead of script: full path of a .forma file in the project"},
         "save": {"type": "array", "items": {"type": "string"}, "description": "Full paths to save the model to, e.g. [\".../mug.glb\"]"},
         "save_script": {"type": "string", "description": "Full path of a .forma file to keep the script in"},
         "scene": {"type": "boolean", "description": "Export and draw every named part together (default false: the last part)"},
         "view": {"type": "string", "enum": list(VIEWS), "description": "Picture: quad (four views, default) or one view"},
         "size": {"type": "integer", "description": "Picture size in pixels, 256 to 1024 (default 512)"},
         "unit": {"type": "string", "enum": list(UNITS), "description": "Model unit (default m, or what the script sets)"},
         "strict": {"type": "boolean", "description": "Refuse open or broken meshes (default true)"},
         "overwrite": {"type": "boolean", "description": "Allow save to replace files that are there (they go to the trash)"}}}},
]


class Failure(Exception):
    pass


def allowed(path, must_exist=True):
    if not isinstance(path, str) or not os.path.isabs(os.path.expanduser(path)):
        raise Failure(f"{path!r} is not a full path; use the project folder's full path")
    real = os.path.realpath(os.path.expanduser(path))
    if not any(real == root or real.startswith(root + os.sep) for root in ROOTS):
        raise Failure(f"{path} is outside the folders this tool may use: {', '.join(ROOTS)}")
    if os.sep + ".git" + os.sep in real + os.sep:
        raise Failure("not inside .git")
    if must_exist and not os.path.isfile(real):
        raise Failure(f"no file {path}")
    return real


def project_root(path):
    """The nearest folder above path with an .eidoloom-data folder (a Studio project), else the file's own folder."""
    folder = os.path.dirname(path)
    while True:
        if any(os.path.isdir(os.path.join(folder, name)) for name in (".eidoloom-data", ".strata-studio")):   # the second: its name until 2026-12-20
            return folder
        parent = os.path.dirname(folder)
        if parent == folder or not any(parent == r or parent.startswith(r + os.sep) for r in ROOTS):
            return os.path.dirname(path)
        folder = parent


def to_trash(path):
    root = project_root(path)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    dest = os.path.join(root, ".eidoloom-data", "trash", stamp, os.path.relpath(path, root))
    n = 1
    while os.path.lexists(dest):
        n += 1
        dest = os.path.join(root, ".eidoloom-data", "trash", f"{stamp}-{n}", os.path.relpath(path, root))
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    shutil.move(path, dest)
    return dest


JAIL_OK = {}


# What bubblewrap itself is started with: a program in the jail can read it in /proc/1/environ, so never this server's own.
BARE_ENV = {"PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"}


def bwrap_path():
    return os.environ.get("FORMA_BWRAP") or shutil.which("bwrap") or ""


NO_USERNS = {}


def no_userns(bwrap):
    """Flags that keep Forma, inside its jail, from making user namespaces of its own (bubblewrap 0.8+): the studio-bwrap
    AppArmor profile lets bubblewrap make its namespace, not what runs in it (the user's review of 0.10.1)."""
    if bwrap not in NO_USERNS:
        try:
            text = subprocess.run([bwrap, "--help"], capture_output=True, text=True, timeout=10).stdout
        except (OSError, subprocess.TimeoutExpired):
            text = ""
        NO_USERNS[bwrap] = ["--unshare-user", "--disable-userns"] if "--disable-userns" in text else []
    return NO_USERNS[bwrap]


def jail_argv(work, readable=None):
    binary = os.path.realpath(forma_binary())
    argv = [bwrap_path(), "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp", "--ro-bind", binary, binary]
    if readable:
        argv += ["--ro-bind", readable, readable]
    return argv + ["--bind", work, work, "--chdir", work, "--unshare-all", *no_userns(argv[0]), "--die-with-parent", "--new-session", "--clearenv",
                   "--setenv", "HOME", work, "--setenv", "PATH", "/nonexistent"]


def jail_works():
    """Whether Forma starts inside its bubblewrap jail here (bubblewrap installed and allowed: AppArmor can stop it);
    tried once with `forma version`."""
    if "ok" not in JAIL_OK:
        bwrap = bwrap_path()
        try:
            with tempfile.TemporaryDirectory(prefix="studio-forma-") as work:
                if not (bwrap and os.path.exists(bwrap)):
                    JAIL_OK.update(ok=False, why="bubblewrap is not installed here (sudo apt install bubblewrap)")
                else:
                    proc = subprocess.run(jail_argv(work) + [os.path.realpath(forma_binary()), "version"],
                                          capture_output=True, text=True, timeout=20, env=BARE_ENV)
                    JAIL_OK["ok"] = proc.returncode == 0 and bool(no_userns(bwrap))
                    err = (proc.stderr or "").strip().splitlines()[-1:] or [""]
                    if proc.returncode == 0 and not no_userns(bwrap):     # 0.8+ only (the user's review of 0.10.1)
                        JAIL_OK["why"] = ("bubblewrap here is older than 0.8, so it cannot keep Forma from making user namespaces "
                                          "of its own (--disable-userns); update it (Ubuntu 24.04 and Debian 12 have 0.8 or newer)")
                    else:
                        JAIL_OK["why"] = "" if proc.returncode == 0 else (f"bubblewrap may not run here ({err[0][:200]})" + (
                        ": AppArmor stops its user namespaces; Account & settings → Tools & setup → 3D modelling (Forma) "
                        "makes the root script that allows them" if "uid map" in err[0] or "Permission denied" in err[0] else ""))
        except (OSError, subprocess.TimeoutExpired) as e:
            JAIL_OK.update(ok=False, why=f"bubblewrap did not start ({e})")
    return JAIL_OK["ok"]


def jail(work, readable=None):
    """bubblewrap around Forma, an allowlist: its own static program, the work folder writable, the script's folder
    readable, /dev and /proc, nothing else of this machine, no network and an empty environment; [] when it may run
    without one (FORMA_ALLOW_UNJAILED=1). Without a working bubblewrap and that setting, Forma does not run at all
    (the user's review of 0.10.0, 2026-12-07: a script from a model is not to be trusted)."""
    if not jail_works():
        if os.environ.get("FORMA_ALLOW_UNJAILED") == "1":
            return []
        raise Failure("Forma runs only inside bubblewrap, and " + JAIL_OK.get("why", "bubblewrap may not run here") +
                      ". To run it without that wall anyway, an admin sets FORMA_ALLOW_UNJAILED=1 in the forma "
                      "server's settings; then Forma still has no file access of its own, but runs with Studio's rights.")
    return jail_argv(work, readable)


def forma(work, args, script, readable=None):
    """Runs forma with the script on its input, in work; (exit code, stdout, stderr)."""
    binary = forma_binary()
    if not os.path.exists(binary) and not shutil.which(binary):
        raise Failure("Forma is not installed here: Account & settings → Tools & setup → 3D modelling (Forma)")
    try:
        proc = subprocess.run(jail(work, readable) + [os.path.realpath(binary) if os.path.exists(binary) else binary] + args,
                              input=script, capture_output=True, text=True, timeout=TIMEOUT_S, cwd=work, env=BARE_ENV)
    except subprocess.TimeoutExpired:
        raise Failure(f"Forma took more than {TIMEOUT_S} s; make the model simpler (fewer segments, subsurf levels or array copies)") from None
    return proc.returncode, proc.stdout, proc.stderr


def summary(data):
    """The words the model reads: Forma's own text block, the lint findings, and what was not checked."""
    lines = [data.get("text", "").strip()]
    lint = data.get("lint") or {}
    found = lint.get("findings") or []
    if found:
        lines.append("Lint:")
        lines += [f"- {f.get('severity', '')} {f.get('code', '')} ({f.get('part', '')}): {f.get('message', '')}" for f in found[:20]]
    elif lint:
        lines.append("Lint: clean.")
    return "\n".join(line for line in lines if line)


def build(args):
    script, readable = args.get("script"), None
    if args.get("path"):
        path = allowed(args["path"])
        if not path.endswith(".forma"):
            raise Failure("path must be a .forma file")
        script, readable = open(path, encoding="utf-8").read(), os.path.dirname(path)
    if not isinstance(script, str) or not script.strip():
        raise Failure("give the script, or path: a .forma file")
    if len(script) > MAX_SCRIPT:
        raise Failure(f"the script is longer than {MAX_SCRIPT} characters")
    saves = args.get("save") or []
    if isinstance(saves, str):
        saves = [saves]
    targets = []
    for target in saves:
        real = allowed(target, must_exist=False)
        if os.path.splitext(real)[1].lower() not in EXPORTS:
            raise Failure(f"{target}: Forma saves {', '.join(EXPORTS)}")
        if os.path.exists(real) and not args.get("overwrite"):
            raise Failure(f"{target} is there already; set overwrite: true to replace it (the old one goes to the trash)")
        targets.append(real)
    keep = None
    if args.get("save_script"):
        keep = allowed(args["save_script"], must_exist=False)
        if not keep.endswith(".forma"):
            raise Failure("save_script must end in .forma")
        if os.path.exists(keep) and not args.get("overwrite") and os.path.realpath(keep) != os.path.realpath(args.get("path") or ""):
            raise Failure(f"{args['save_script']} is there already; set overwrite: true to replace it")
    view = args.get("view") if args.get("view") in VIEWS else "quad"
    size = args.get("size") if isinstance(args.get("size"), int) else 512
    size = max(256, min(1024, size))
    common = ["--json", "--critique"] + (["--scene"] if args.get("scene") else []) + \
             (["--unit", args["unit"]] if args.get("unit") in UNITS else []) + \
             (["--no-strict"] if args.get("strict") is False else ["--strict"]) + \
             (["--allow-import-dir", readable] if readable else ["--no-fs"])
    with tempfile.TemporaryDirectory(prefix="studio-forma-") as work:
        code, out, err = forma(work, ["eval", *common, "--render", "preview.png", "--view", view, "--size", str(size), "-"], script, readable)
        try:
            data = json.loads(out.strip().splitlines()[-1]) if out.strip() else {}
        except ValueError:
            data = {}
        if code != 0 or not data.get("ok"):
            why = data.get("error") or (err or out).strip()[-1500:] or f"Forma exited with {code}"
            raise Failure(f"the script did not build: {why}")
        content = [{"type": "text", "text": ""}]
        picture = os.path.join(work, "preview.png")
        if os.path.isfile(picture):
            with open(picture, "rb") as fh:
                content.append({"type": "image", "data": base64.b64encode(fh.read()).decode(), "mimeType": "image/png"})
        saved = []
        for i, target in enumerate(targets):
            name = f"out{i}{os.path.splitext(target)[1].lower()}"
            code, out, err = forma(work, ["eval", *common, "--out", name, "-"], script, readable)
            made = os.path.join(work, name)
            if code != 0 or not os.path.isfile(made):
                raise Failure(f"could not save {target}: {(err or out).strip()[-600:]}")
            os.makedirs(os.path.dirname(target), exist_ok=True)
            old = to_trash(target) if os.path.exists(target) else None
            shutil.move(made, target)
            saved.append(f"{target} ({os.path.getsize(target):,} bytes)" + (f"; the old one is in {old}" if old else ""))
        if keep:
            os.makedirs(os.path.dirname(keep), exist_ok=True)
            if os.path.exists(keep) and os.path.realpath(keep) != os.path.realpath(args.get("path") or ""):
                to_trash(keep)
            with open(keep, "w", encoding="utf-8") as fh:
                fh.write(script if script.endswith("\n") else script + "\n")
            saved.append(f"{keep} (the script)")
    text = summary(data)
    if not jail_works():
        text += "\nNote: Forma ran without bubblewrap here (FORMA_ALLOW_UNJAILED=1)."
    notes = [line for line in err.splitlines() if line.startswith("NOTE:")][:3]
    if notes:
        text += "\n" + "\n".join(notes)
    if saved:
        text += "\nSaved:\n" + "\n".join("- " + s for s in saved)
    content[0]["text"] = text
    return content


def call(name, args):
    if name == "forma_spec":
        topic = args.get("topic")
        extra = ["--topic", topic] if topic in TOPICS else []
        with tempfile.TemporaryDirectory(prefix="studio-forma-") as work:
            code, out, err = forma(work, ["spec", *extra], "")
        if code != 0:
            raise Failure((err or out).strip()[-600:] or f"forma spec exited with {code}")
        return [{"type": "text", "text": out.strip()}]
    if name == "forma_build":
        return build(args)
    raise Failure(f"unknown tool {name}")


def answer(msg_id, result=None, error=None):
    reply = {"jsonrpc": "2.0", "id": msg_id}
    reply.update({"error": error} if error else {"result": result})
    sys.stdout.write(json.dumps(reply, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def main():
    for line in sys.stdin:
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        method, msg_id = msg.get("method"), msg.get("id")
        if msg_id is None:
            continue
        if method == "initialize":
            answer(msg_id, {"protocolVersion": PROTOCOL, "capabilities": {"tools": {}}, "serverInfo": {"name": "forma-local", "version": "1.0"}})
        elif method == "ping":
            answer(msg_id, {})
        elif method == "tools/list":
            answer(msg_id, {"tools": TOOLS})
        elif method == "tools/call":
            params = msg.get("params") or {}
            if params.get("name") not in {tool["name"] for tool in TOOLS}:
                answer(msg_id, error={"code": -32602, "message": f"unknown tool {params.get('name')!r}"})
                continue
            try:
                content, failed = call(params.get("name"), params.get("arguments") or {}), False
            except Failure as exc:
                content, failed = [{"type": "text", "text": f"Error: {exc}"}], True
            except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError) as exc:
                content, failed = [{"type": "text", "text": f"Error: {type(exc).__name__}: {exc}"}], True
            answer(msg_id, {"content": content, "isError": failed})
        else:
            answer(msg_id, error={"code": -32601, "message": f"unknown method {method!r}"})


if __name__ == "__main__":
    main()

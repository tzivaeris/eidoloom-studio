#!/usr/bin/env python3
"""Two users' Android sandboxes side by side, with real Docker and real emulators (the review of 2026-12-16: the rights
checks in test_android.py use a fake adb and a fake docker; this tests the isolation itself).

    python3 tests/android_isolation.py            # needs Docker, /dev/kvm and the strata-sandbox:android image
    STUDIO_TEST_REPORT=path python3 tests/android_isolation.py

Two throwaway folders on the Android image, internet on (the shared sandbox bridge, the riskiest mode), each with its
own emulator started the way Studio starts it (`android_hub`, `ensure_sandbox`, the same flags), both booting at once.
Then, from each side: adb lists only its own emulator; the other's adb server, emulator console and adb ports cannot
be reached at its address, nor by `adb connect` or `adb -H`; the other's processes, folder and emulator files are not
there; a setting or a screen size changed on one is not seen on the other; both are used at the same time. Then the
interruptions: one emulator killed, one container restarted, Studio itself restarted (a new hub on an emulator still
running), each without touching the other; a third emulator is refused at the limit; and a screen change whose second
step fails is put back on the real device. Each part prints ok, FAIL or skip; nothing runs on the host but Docker and
a temporary folder, which is removed at the end with its containers. Takes about 5-10 minutes. Not in the CI (the
image is 13 GB and the runners have no KVM)."""
import importlib.util, json, os, re, shutil, subprocess, sys, tempfile, threading, time, types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULTS = {"passed": 0, "failed": 0, "skipped": []}


def check(name, ok, detail=""):
    RESULTS["passed" if ok else "failed"] += 1
    print(f"  {'ok  ' if ok else 'FAIL'}  {name}" + ("" if ok or not detail else f"   [{str(detail)[:400]}]"), flush=True)


def skip(name, why):
    RESULTS["skipped"].append({"part": name, "why": why})
    print(f"  skip  {name}: {why}", flush=True)


def load_studio(data_dir):
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    spec = importlib.util.spec_from_file_location("studio_droid_iso", os.path.join(ROOT, "studio.py"))
    sm = importlib.util.module_from_spec(spec)
    argv, sys.argv = sys.argv, ["studio.py"]
    try:
        spec.loader.exec_module(sm)
    finally:
        sys.argv = argv
    cfg = dict(sm.DEFAULT_CONFIG, sandbox_memory="6g", android_sandbox_max=2)
    sm.APP = types.SimpleNamespace(cfg=cfg, data_dir=data_dir, lock=threading.RLock(), workspaces={})
    return sm


def inside(name, script, timeout=60):
    r = subprocess.run(["docker", "exec", "-w", "/", name, "bash", "-c", script], capture_output=True, text=True, timeout=timeout)
    return r.returncode, (r.stdout + r.stderr).strip()


CONNECT = ("python3 -c \"import socket; s=socket.socket(); s.settimeout(3)\n"
           "try:\n s.connect(('{host}', {port})); print('OPEN')\nexcept Exception as e: print('CLOSED', type(e).__name__)\"")


def reaches(name, host, port):
    return inside(name, CONNECT.format(host=host, port=port), timeout=30)[1].startswith("OPEN")


def listening(name):
    """[(address, port)] of the TCP sockets listening in the container, from /proc/net/tcp and tcp6."""
    found = []
    for table in ("/proc/net/tcp", "/proc/net/tcp6"):
        _, out = inside(name, f"cat {table} 2>/dev/null")
        for line in out.splitlines()[1:]:
            f = line.split()
            if len(f) > 3 and f[3] == "0A":
                addr, port = f[1].split(":")
                found.append((addr, int(port, 16)))
    return found


def loopback(addr):
    """127.x.x.x in /proc/net/tcp (little-endian hex), or ::1 / ::ffff:127.x.x.x in tcp6."""
    if len(addr) == 8:
        return addr[-2:] == "7F"
    return addr == "00000000000000000000000001000000" or (addr[:24] == "0000000000000000FFFF0000" and addr[-2:] == "7F")


def address_of(name):
    r = subprocess.run(["docker", "inspect", "-f", "{{range .NetworkSettings.Networks}}{{.IPAddress}} {{end}}", name],
                       capture_output=True, text=True)
    return [a for a in r.stdout.split() if a]


def emulators(name):
    _, out = inside(name, "ps -eo args | grep -E 'qemu-system' | grep -v grep || true")
    return [l for l in out.splitlines() if l.strip()]


def folder(sm, tmp, key):
    proj = os.path.join(tmp, f"user-{key}")
    os.makedirs(proj, exist_ok=True)
    open(os.path.join(proj, f"secret-{key}.txt"), "w").write(f"only {key} may read this\n")
    ws = {"id": f"droidiso{os.getpid()}{key}", "path": proj, "sandbox": True, "sandbox_network": "on",
          "sandbox_image": sm.android_image(), "owner": f"user{key}"}
    sm.APP.workspaces[ws["id"]] = ws
    return ws


def boot_both(sm, a, b):
    hubs, errors, took = {}, {}, {}

    def boot(ws):
        t0 = time.time()
        try:
            hub = sm.android_hub(ws)
            hub.start(wait=True)
            hubs[ws["id"]] = hub
        except Exception as e:      # noqa: BLE001 - reported as a failed check
            errors[ws["id"]] = e
        took[ws["id"]] = time.time() - t0

    threads = [threading.Thread(target=boot, args=(ws,)) for ws in (a, b)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    return hubs, errors, took


def isolation(sm, a, b, ha, hb):
    na, nb = sm.sandbox_name(a), sm.sandbox_name(b)
    print("Each side sees and reaches only its own emulator")
    for ws, hub, name in ((a, ha, "A"), (b, hb, "B")):
        devs = [l.split()[0] for l in hub.adb("devices").splitlines()[1:] if l.strip()]
        check(f"{name}: adb lists only its own emulator", devs == ["emulator-5580"], devs)
    for (src, dst, label) in ((na, nb, "A to B"), (nb, na, "B to A")):
        ports = listening(dst)
        open_out = [(ad, p) for ad, p in ports if not loopback(ad)]
        check(f"{label}: the emulator and adb in {label[-1]} listen on its loopback only", not open_out, open_out)
        targets = sorted({p for _, p in ports} | {5037} | set(range(5554, 5592)))
        addrs = address_of(dst)
        if not addrs:
            skip(f"{label}: reaching the other's address", "the container has no network address")
            continue
        reached = [(ad, p) for ad in addrs for p in targets if reaches(src, ad, p)]
        check(f"{label}: none of the other's ports answers at its address ({len(targets)} ports tried, adb 5037, "
              "the emulator's console and adb ports among them)", not reached, reached)
        code, out = inside(src, f"timeout 20 adb connect {addrs[0]}:5581 2>&1; timeout 10 adb devices")
        check(f"{label}: adb connect to the other's emulator fails, and lists nothing new",
              "connected to" not in out and addrs[0] not in out.split("List of devices attached")[-1], out)
        code, out = inside(src, f"timeout 15 adb -H {addrs[0]} -P 5037 devices 2>&1")
        check(f"{label}: adb -H cannot use the other's adb server", "emulator-" not in out, out)

    print("Files, processes and state are each side's own")
    for (ws, other, name, cont) in ((a, b, "A", na), (b, a, "B", nb)):
        qemu = emulators(cont)
        check(f"{name}: one emulator process in its container, its own", len(qemu) == 1, qemu)
        code, out = inside(cont, f"ls /work; test -e '{other['path']}' && echo SEEN-PATH; "
                                 f"timeout 60 find / -xdev -name 'secret-*.txt' 2>/dev/null; "
                                 f"ls ~/.android/avd 2>/dev/null")
        mine = f"secret-{name}.txt"
        check(f"{name}: its /work is its own folder, the other's folder and files are not there",
              mine in out and f"secret-{other['owner'][-1]}.txt" not in out and "SEEN-PATH" not in out, out)
        code, out = inside(cont, f"ps -eo args | grep -F '{other['id']}' | grep -v grep || true")
        check(f"{name}: no process of the other's container is visible", not out.strip(), out)
    ha.adb("shell", "settings", "put", "global", "studio_iso_mark", "A", timeout=20)
    mark_b = hb.adb("shell", "settings", "get", "global", "studio_iso_mark", timeout=20).strip()
    check("a setting changed on A is not on B", mark_b in ("null", ""), mark_b)
    ha.set_screen("1600x2560", 320)
    check("a screen size set on A is A's only", ha.screen_override() == {"size": "1600x2560", "density": "320"}
          and hb.screen_override() == {"size": "", "density": ""}, (ha.screen_override(), hb.screen_override()))

    print("Both used at the same time")
    done = {}

    def use(hub, key):
        ok = 0
        for i in range(8):
            try:
                hub.adb("shell", "input", "tap", str(100 + 10 * i), str(300), timeout=20)
                if hub.screenshot()[:8] == b"\x89PNG\r\n\x1a\n":
                    ok += 1
            except Exception as e:      # noqa: BLE001
                done.setdefault(key + "-errors", []).append(str(e)[:120])
        done[key] = ok

    threads = [threading.Thread(target=use, args=(ha, "A")), threading.Thread(target=use, args=(hb, "B"))]
    [t.start() for t in threads]
    [t.join() for t in threads]
    check("taps and screenshots on both at once all work", done.get("A") == 8 and done.get("B") == 8, done)


def rollback_real(ha):
    print("A screen change whose second step fails is put back on the real device")
    ha.set_screen("", 0)
    ha.set_screen("1200x1920", 300)
    before = ha.screen_override()
    real = ha.adb

    def failing(*args, **kw):
        if args[:4] == ("shell", "wm", "density", "320"):
            raise sys.modules[type(ha).__module__].AndroidError("injected: wm density refused")
        return real(*args, **kw)

    ha.adb = failing
    try:
        try:
            ha.set_screen("1600x2560", 320)
            err = ""
        except Exception as e:      # noqa: BLE001
            err = str(e)
    finally:
        ha.adb = real
    after = ha.screen_override()
    check("wm size worked, wm density failed: the size is back as it was", "put back" in err and after == before, (err, before, after))
    ha.set_screen("", 0)
    check("a reset afterwards clears both", ha.screen_override() == {"size": "", "density": ""}, ha.screen_override())


def interruptions(sm, a, b, ha, hb):
    na, nb = sm.sandbox_name(a), sm.sandbox_name(b)
    booted = lambda hub: hub.adb("shell", "getprop", "sys.boot_completed", timeout=15).strip() == "1"

    print("Interruptions: an emulator killed, a container restarted, Studio restarted")
    inside(na, "pkill -9 -f qemu-system; true")
    time.sleep(3)
    check("A's emulator killed: B still runs", booted(hb) and len(emulators(nb)) == 1, emulators(nb))
    t0 = time.time()
    try:
        ha.ready()
        check(f"A's emulator killed: A boots again on its next use ({time.time() - t0:.0f} s)", booted(ha) and len(emulators(na)) == 1, emulators(na))
    except Exception as e:      # noqa: BLE001
        check("A's emulator killed: A boots again on its next use", False, e)

    subprocess.run(["docker", "restart", "-t", "2", na], capture_output=True, text=True, timeout=120)
    time.sleep(2)
    check("A's container restarted: B still runs", booted(hb) and len(emulators(nb)) == 1, emulators(nb))
    t0 = time.time()
    try:
        ha.ready()
        check(f"A's container restarted: A boots again on its next use ({time.time() - t0:.0f} s)", booted(ha) and len(emulators(na)) == 1, emulators(na))
    except Exception as e:      # noqa: BLE001
        check("A's container restarted: A boots again on its next use", False, e)

    # Studio restarted: its hubs are gone, the emulators live on in the containers; a new hub takes B over
    sm.APP.android_ws = {}
    hb2 = sm.android_hub(b)
    t0 = time.time()
    try:
        hb2.start(wait=True)
        check(f"Studio restarted: a new hub on B's emulator, still running, starts one emulator, not two ({time.time() - t0:.0f} s)",
              booted(hb2) and len(emulators(nb)) == 1, emulators(nb))
    except Exception as e:      # noqa: BLE001
        check("Studio restarted: a new hub on B's emulator starts one emulator, not two", False, e)
    check("Studio restarted: A was not touched", len(emulators(na)) == 1, emulators(na))
    ha2 = sm.android_hub(a)
    ha2.start(wait=True)
    return ha2, hb2


def limit(sm, tmp):
    print("A third emulator is refused at the limit (android_sandbox_max 2)")
    c = folder(sm, tmp, "C")
    try:
        sm.android_hub(c).start(wait=True)
        check("a third sandboxed emulator is refused", False)
    except Exception as e:      # noqa: BLE001
        check("a third sandboxed emulator is refused, naming the limit", "at most 2" in str(e), e)
    return c


def main():
    if shutil.which("docker") is None or subprocess.run(["docker", "info"], capture_output=True).returncode:
        skip("everything", "Docker is not available")
    elif not os.access("/dev/kvm", os.R_OK | os.W_OK):
        skip("everything", "this account cannot use /dev/kvm")
    else:
        tmp = tempfile.mkdtemp(prefix="studio-droid-iso-")
        sm = load_studio(os.path.join(tmp, "data"))
        folders = []
        try:
            if subprocess.run(["docker", "image", "inspect", sm.android_image()], capture_output=True).returncode:
                skip("everything", f"the image {sm.android_image()} is not built (Sandbox settings → Android apps)")
            else:
                a, b = folder(sm, tmp, "A"), folder(sm, tmp, "B")
                folders = [a, b]
                print("Two users' Android sandboxes, internet on, booting at once")
                hubs, errors, took = boot_both(sm, a, b)
                check("both emulators boot at the same time, each in its own container", not errors and len(hubs) == 2,
                      {k: str(v)[:200] for k, v in errors.items()})
                print("  boot times: " + ", ".join(f"{k[-1]} {v:.0f} s" for k, v in took.items()), flush=True)
                if len(hubs) == 2:
                    ha, hb = hubs[a["id"]], hubs[b["id"]]
                    isolation(sm, a, b, ha, hb)
                    rollback_real(ha)
                    ha, hb = interruptions(sm, a, b, ha, hb)
                    folders.append(limit(sm, tmp))
                    isolation(sm, a, b, ha, hb) if os.environ.get("ANDROID_ISO_TWICE") else None
        finally:
            for ws in folders:
                try:
                    sm.remove_sandbox(ws)
                except Exception:       # noqa: BLE001
                    subprocess.run(["docker", "rm", "-f", sm.sandbox_name(ws)], capture_output=True)
            shutil.rmtree(tmp, ignore_errors=True)
    tail = f", {len(RESULTS['skipped'])} parts skipped here" if RESULTS["skipped"] else ""
    print(f"\n{RESULTS['passed']} passed, {RESULTS['failed']} failed{tail}")
    for s in RESULTS["skipped"]:
        print(f"  skipped: {s['part']}: {s['why']}")
    if os.environ.get("STUDIO_TEST_REPORT"):
        json.dump(RESULTS, open(os.environ["STUDIO_TEST_REPORT"], "w"), indent=1)
    sys.exit(1 if RESULTS["failed"] else 0)


if __name__ == "__main__":
    main()

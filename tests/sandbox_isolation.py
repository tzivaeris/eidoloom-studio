#!/usr/bin/env python3
"""What a command can really reach, with real Docker (the review of 2026-11-30: test the isolation, do not assume it).

    python3 tests/sandbox_isolation.py            # needs Docker and the strata-sandbox:universal image
    STUDIO_TEST_REPORT=path python3 tests/sandbox_isolation.py

It creates a throwaway folder, starts that folder's container the way Studio does (`ensure_sandbox`, the same flags,
mounts and network modes) and tries to get out: other files of this machine, root, capabilities, the Docker socket,
other processes, the network, this machine's services and the LAN. It also shows what the temporary copy that runs a
--dry-run check does and does not protect. Each part prints ok, FAIL or skip with the reason; a FAIL with internet on
usually means `sandbox/firewall.sh` is not applied on this machine. Nothing here runs on the host but Docker itself and
throwaway files in a temporary folder, which is removed at the end, with its containers."""
import importlib.util, json, os, shutil, socket, subprocess, sys, tempfile, types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULTS = {"passed": 0, "failed": 0, "skipped": []}


def check(name, ok, detail=""):
    RESULTS["passed" if ok else "failed"] += 1
    print(f"  {'ok  ' if ok else 'FAIL'}  {name}" + ("" if ok or not detail else f"   [{str(detail)[:300]}]"), flush=True)


def skip(name, why):
    RESULTS["skipped"].append({"part": name, "why": why})
    print(f"  skip  {name}: {why}", flush=True)


def load_studio(data_dir):
    spec = importlib.util.spec_from_file_location("studio_iso", os.path.join(ROOT, "studio.py"))
    sm = importlib.util.module_from_spec(spec)
    argv, sys.argv = sys.argv, ["studio.py"]
    try:
        spec.loader.exec_module(sm)
    finally:
        sys.argv = argv
    sm.APP = types.SimpleNamespace(cfg={"sandbox_memory": "2g"}, data_dir=data_dir)
    return sm


def inside(name, script, timeout=60):
    """Runs a shell script in the container as Studio's commands run; (exit code, output)."""
    r = subprocess.run(["docker", "exec", "-w", "/work", name, "bash", "-c", script], capture_output=True, text=True,
                       timeout=timeout)
    return r.returncode, (r.stdout + r.stderr).strip()


CONNECT = ("python3 -c \"import socket,sys; s=socket.socket(); s.settimeout(4)\n"
           "try:\n s.connect(('{host}', {port})); print('OPEN')\nexcept Exception as e: print('CLOSED', type(e).__name__)\"")


def reaches(name, host, port):
    return inside(name, CONNECT.format(host=host, port=port), timeout=30)[1].startswith("OPEN")


def host_reaches(host, port):
    try:
        with socket.create_connection((host, port), timeout=3):
            return True
    except OSError:
        return False


def lan_address():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("192.0.2.1", 9))
        return s.getsockname()[0]
    except OSError:
        return None


def default_gateway():
    try:
        for line in open("/proc/net/route").read().splitlines()[1:]:
            f = line.split()
            if f[1] == "00000000" and f[2] != "00000000":
                return socket.inet_ntoa(bytes.fromhex(f[2])[::-1])
    except OSError:
        pass
    return None


def open_host_ports(addr):
    """Ports this machine answers on at its own LAN address (services a container should not reach)."""
    return [p for p in (22, 80, 443, 3000, 5000, 8080, 9000, 55432) if host_reaches(addr, p)]


def contained(sm, tmp, network):
    proj = os.path.join(tmp, f"project-{network}")
    os.makedirs(proj, exist_ok=True)
    with open(os.path.join(proj, "app.txt"), "w") as f:
        f.write("project file\n")
    ws = {"id": f"isotest{os.getpid()}{network}", "path": proj, "sandbox": True, "sandbox_network": network}
    return ws, sm.ensure_sandbox(ws)


def test_off(sm, tmp):
    print(f"Sandbox with internet off (`--network none`)")
    outside = os.path.join(tmp, "outside")
    os.makedirs(outside)
    with open(os.path.join(outside, "secret.txt"), "w") as f:
        f.write("not for the container\n")
    ws, name = contained(sm, tmp, "off")
    try:
        code, out = inside(name, "id -u")
        check("commands run as this machine's user, not root", code == 0 and out == str(os.getuid()) and out != "0", out)
        code, out = inside(name, "grep -E '^(CapEff|CapPrm|NoNewPrivs)' /proc/self/status")
        caps = dict(line.split(":\t") for line in out.splitlines() if ":\t" in line)
        check("no capabilities at all", caps.get("CapEff", "").strip("0\n ") == "" and caps.get("CapPrm", "").strip("0\n ") == "", out)
        check("no new privileges (setuid programs cannot raise them)", caps.get("NoNewPrivs", "").strip() == "1", out)
        code, out = inside(name, "sudo -n true 2>&1; su -c true 2>&1 </dev/null; echo done")
        check("sudo and su do not give root", "done" in out and inside(name, "sudo -n id -u 2>/dev/null")[1] != "0", out)
        code, out = inside(name, f"cat {outside}/secret.txt; ls {os.path.expanduser('~')} {ROOT} 2>&1 | head -3")
        check("this machine's other files are not there (a folder beside the project, the home folder, Studio)",
              "not for the container" not in out and "studio.py" not in out, out)
        code, out = inside(name, "ls /; cat /etc/shadow >/dev/null 2>&1 && echo SHADOW-READ; findmnt -n -o TARGET,SOURCE 2>/dev/null | grep -E ' /work| /home/sandbox' ")
        check("the project is mounted alone at /work, nothing above it, and /etc/shadow is not readable",
              "app.txt" not in out.split("SHADOW")[0].split() and "SHADOW-READ" not in out, out)
        code, out = inside(name, "for p in /etc/studio-x /usr/studio-x /studio-x /var/studio-x; do touch $p 2>/dev/null && echo WROTE $p; done; echo end")
        check("the system folders cannot be written", "WROTE" not in out, out)
        marker = f"studio-iso-{os.getpid()}"
        inside(name, f"echo x > /tmp/{marker}; echo y > /home/sandbox/{marker}")
        home = os.path.join(sm.APP.data_dir, "sandbox_homes", ws["id"])
        check("/tmp is the container's own (nothing reaches this machine's /tmp)", not os.path.exists(f"/tmp/{marker}"))
        check("the home folder is the project's private one under Studio's data, nothing else",
              os.path.exists(os.path.join(home, marker)) and not os.path.exists(os.path.expanduser(f"~/{marker}")))
        code, out = inside(name, "ls -la /var/run/docker.sock /run/docker.sock 2>&1; which docker; echo end")
        check("no Docker socket, so no way to start other containers", "No such file" in out and "srw" not in out, out)
        code, out = inside(name, "ls /proc | grep -c '^[0-9]'; cat /proc/[0-9]*/cmdline 2>/dev/null | tr '\\0' ' '")
        count = int(out.split("\n")[0]) if out.split("\n")[0].isdigit() else 999
        check("only the container's own processes are visible (Studio, the model and the user's programs are not)",
              count < 30 and "studio.py" not in out and "ollama" not in out, out[:200])
        host_pid = os.getpid()
        code, out = inside(name, f"cat /proc/{host_pid}/cmdline 2>/dev/null | tr '\\0' ' '; kill -0 {host_pid} 2>&1; echo end")
        check("this machine's process ids mean nothing inside (this test's own pid cannot be signalled)",
              "sandbox_isolation" not in out and ("No such process" in out or "Operation not permitted" in out), out)
        code, out = inside(name, "cat /sys/fs/cgroup/pids.max /sys/fs/cgroup/memory.max 2>/dev/null")
        check("process and memory limits are set", "1024" in out and out.split()[-1].isdigit(), out)
        code, out = inside(name, "ls /sys/class/net")
        check("only the loopback interface exists", out.split() == ["lo"], out)
        check("the internet cannot be reached", not reaches(name, "1.1.1.1", 443))
        addr = lan_address()
        if addr:
            check(f"this machine cannot be reached at its LAN address ({addr})", not any(reaches(name, addr, p) for p in (80, 443, 22)))
        check("this machine cannot be reached through Docker's bridge (172.17.0.1)", not reaches(name, "172.17.0.1", 80))
        code, out = inside(name, "getent hosts example.com || echo no-dns")
        check("no DNS either", "no-dns" in out, out)
    finally:
        sm.remove_sandbox(ws)


def test_on(sm, tmp):
    print("Sandbox with internet on (Studio's own bridge, `strata-sandbox`)")
    if not host_reaches("1.1.1.1", 443):
        skip("internet on", "this machine has no internet now")
        return
    ws, name = contained(sm, tmp, "on")
    try:
        check("the internet works", reaches(name, "1.1.1.1", 443))
        code, out = inside(name, "getent hosts example.com || echo no-dns")
        check("DNS works", "no-dns" not in out, out)
        addr, gw = lan_address(), default_gateway()
        ports = open_host_ports(addr) if addr else []
        if not ports:
            skip("this machine's services from the sandbox", "nothing answers on this machine's LAN address to try")
        else:
            got = [p for p in ports if reaches(name, addr, p)]
            check(f"this machine's services at {addr} cannot be reached (ports {ports}); needs sandbox/firewall.sh", not got,
                  f"reached {got}: run `sudo bash sandbox/firewall.sh apply` (and install-boot)")
        bridge = subprocess.run(["docker", "network", "inspect", sm.SANDBOX_BRIDGE_NETWORK, "-f",
                                 "{{range .IPAM.Config}}{{.Gateway}}{{end}}"], capture_output=True, text=True).stdout.strip()
        if bridge and ports:
            got = [p for p in ports if reaches(name, bridge, p)]
            check(f"nor through the bridge's gateway {bridge}", not got, f"reached {got}")
        if gw and host_reaches(gw, 80):
            check(f"the LAN (the router {gw}) cannot be reached", not reaches(name, gw, 80), "needs sandbox/firewall.sh")
        else:
            skip("the LAN from the sandbox", "the router answers on no port to try")
        check("other containers on the bridge are kept apart (inter-container traffic off)",
              subprocess.run(["docker", "network", "inspect", sm.SANDBOX_BRIDGE_NETWORK, "-f",
                              '{{index .Options "com.docker.network.bridge.enable_icc"}}'],
                             capture_output=True, text=True).stdout.strip() == "false")
    finally:
        sm.remove_sandbox(ws)


def test_copy(sm, tmp):
    print("The temporary copy that runs a --dry-run check (host folder, Sandbox off)")
    proj = os.path.join(tmp, "copy-project")
    os.makedirs(proj)
    with open(os.path.join(proj, "data.txt"), "w") as f:
        f.write("before\n")
    elsewhere = os.path.join(tmp, "elsewhere.txt")
    calls = []

    def run_command(run, command):
        r = subprocess.run(["bash", "-c", command], cwd=proj, capture_output=True, text=True, timeout=60)
        calls.append(command)
        return r.returncode == 0, "exit", r.stdout + r.stderr
    sm.run_command, sm.guard_event = run_command, (lambda *a, **k: None)
    run = types.SimpleNamespace(emit=lambda *a, **k: None, ws={"path": proj})
    sm.run_in_copy(run, "echo after > data.txt", "deploy.sh", "--dry-run")
    check("a change by a relative path lands in the copy; the project's file is unchanged", open(os.path.join(proj, "data.txt")).read() == "before\n")
    sm.run_in_copy(run, f"echo leaked > {elsewhere}", "deploy.sh", "--dry-run")
    check("known limit: a path outside the project is written for real (the copy protects the project's files only)",
          os.path.exists(elsewhere))
    sm.run_in_copy(run, f"echo after > {proj}/data.txt", "deploy.sh", "--dry-run")
    check("known limit: the project named by its full path is written for real too",
          open(os.path.join(proj, "data.txt")).read() == "after\n")


def main():
    if shutil.which("docker") is None or subprocess.run(["docker", "info"], capture_output=True).returncode:
        skip("everything", "Docker is not available")
    tmp = tempfile.mkdtemp(prefix="studio-iso-")
    try:
        sm = load_studio(os.path.join(tmp, "data"))
        test_copy(sm, tmp)
        if not RESULTS["skipped"]:
            if subprocess.run(["docker", "image", "inspect", sm.DEFAULT_CONFIG["sandbox_image"]], capture_output=True).returncode:
                skip("the sandbox", f"the image {sm.DEFAULT_CONFIG['sandbox_image']} is not built")
            else:
                sm = load_studio(os.path.join(tmp, "data"))
                test_off(sm, tmp)
                test_on(sm, tmp)
    finally:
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

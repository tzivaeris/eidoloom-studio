"""Android for Studio's agent and editor: one emulator on this machine (Android's own, headless, with KVM), the apps a
project builds installed and run in it, its screen streamed live to the Android tab, and the agent's look-and-act tools
(a screenshot, the screen's elements as text, taps, typing, keys, swipes, the crash log). Standard library, plus the
Android SDK (adb, emulator) and ffmpeg as separate programs.

Tried on 2026-12-13 with the SDK in ~/.local/opt/android (Temurin 17, cmdline-tools 24, emulator 37.3.10, Android 36
Google APIs x86_64, Gradle 9.9.4): the emulator boots without a window in about 30 s, `screencap -p` takes about 0.6 s,
and `screenrecord --output-format=h264` piped through ffmpeg gives about 10 JPEG frames a second at 540 pixels wide.

The app runs inside Android's virtual machine, not on this machine; adb only reaches that emulator (its serial).

    hub = AndroidHub("~/.local/opt/android", "/path/to/data")
    hub.start()                                    # boots the AVD, waits for sys.boot_completed
    pkg = hub.install("/project/app/build/outputs/apk/debug/app-debug.apk")
    hub.launch(pkg); hub.ui(); hub.tap(540, 360); hub.screenshot()   # PNG bytes
"""
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import threading
import time
import math
import xml.etree.ElementTree as ET

AVD_NAME = "studio-36"
SYSTEM_IMAGE = "system-images;android-36;google_apis;x86_64"
# The emulator's devices (2026-12-15, the user's request: phones and tablets to choose from): one AVD each, made the first
# time it is chosen from the same Android 16 image, so nothing is downloaded. key: (label, avdmanager's device id, AVD name)
DEVICES = {"phone": ("Pixel 7", "pixel_7", AVD_NAME), "small": ("Small phone", "small_phone", AVD_NAME + "-small"),
           "tablet": ("Pixel Tablet", "pixel_tablet", AVD_NAME + "-tablet"), "fold": ("Pixel Fold", "pixel_fold", AVD_NAME + "-fold")}
# each device's own screen, for the tab's drawing before (or without) a frame from the emulator
DEVICE_SCREENS = {"phone": (1080, 2400), "small": (720, 1280), "tablet": (2560, 1600), "fold": (2208, 1840)}
ORIENTATIONS = ("portrait", "landscape", "turn")
SIZE_RE = re.compile(r"^(\d{3,4})x(\d{3,4})$")
ROUTE_STEP_S = 1.0                  # a route moves the emulator's position once a second
MAX_ROUTE = 5000                    # points in a route
SYS_PCI = os.environ.get("STUDIO_SYS_PCI", "/sys/bus/pci/devices")   # tests point it at a fake folder
PORT = 5580                         # the emulator's console port; adb sees it as emulator-5580
BOOT_S = 240
IDLE_S = 30 * 60                    # an emulator nobody used for this long stops
FRAME_W = 540
FRAME_FPS = 24                      # the live view's frame rate; ffmpeg repeats a still screen, and repeats are dropped
FRAME_Q = 8                         # JPEG quality (2 best .. 31): about 42 KB a frame at 540x1200
# The live view's quality, chosen in the Android tab (2026-12-15, the user's request: a phone over a slow Wi-Fi lagged).
# width of the frames, screenrecord's bit rate, frames a second, JPEG quality; "medium" is what it was before.
QUALITIES = {"low": (360, 1_000_000, 15, 12), "medium": (FRAME_W, 4_000_000, FRAME_FPS, FRAME_Q), "high": (720, 8_000_000, 30, 5)}
KEYS = {"back": 4, "home": 3, "enter": 66, "tab": 61, "delete": 67, "backspace": 67, "recents": 187, "menu": 82,
        "up": 19, "down": 20, "left": 21, "right": 22, "escape": 111, "space": 62, "power": 26, "volume_up": 24,
        "volume_down": 25, "search": 84}
MAX_UI = 120                        # elements listed in a screen's text
TYPE_OK = re.compile(r"^[\x20-\x7e]*$")


class AndroidError(Exception):
    pass


def found_sdk(home):
    """The SDK's programs under home, or None when something is missing."""
    home = os.path.expanduser(home)
    paths = {"home": home, "sdk": os.path.join(home, "sdk"), "jdk": os.path.join(home, "jdk"),
             "avd": os.path.join(home, "avd"), "user": os.path.join(home, "user")}
    paths["adb"] = os.path.join(paths["sdk"], "platform-tools", "adb")
    paths["emulator"] = os.path.join(paths["sdk"], "emulator", "emulator")
    gradles = sorted((d for d in os.listdir(home) if re.match(r"gradle-\d", d)), key=lambda d: [int(n) for n in re.findall(r"\d+", d)]) if os.path.isdir(home) else []
    paths["gradle"] = os.path.join(home, gradles[-1], "bin") if gradles else ""
    need = [paths["adb"], paths["emulator"], os.path.join(paths["avd"], AVD_NAME + ".ini")]
    return paths if all(os.path.exists(p) for p in need) else None


ANDROID_VERSIONS = {36: "16", 35: "15", 34: "14", 33: "13", 32: "12L", 31: "12", 30: "11", 29: "10"}


def device_label(avd_dir, name=AVD_NAME):
    """What the emulator is, for the tab's header: "Pixel 7 · Android 16", from the AVD's config.ini; "" when unknown."""
    try:
        with open(os.path.join(avd_dir, name + ".avd", "config.ini"), encoding="utf-8", errors="replace") as fh:
            conf = dict(line.strip().split("=", 1) for line in fh if "=" in line)
    except OSError:
        return ""
    name = conf.get("hw.device.name", "").replace("_", " ").strip()
    name = " ".join(w.upper() if len(w) <= 2 and not w.isdigit() and w != "pro" else w.capitalize() for w in name.split())
    m = re.search(r"android-(\d+)", conf.get("target", "") + " " + conf.get("image.sysdir.1", ""))
    version = ("Android " + ANDROID_VERSIONS.get(int(m.group(1)), "API " + m.group(1))) if m else ""
    return " · ".join(x for x in (name, version) if x)


def build_env(paths):
    """What a command needs to build an app on this machine: the SDK, the JDK and Gradle."""
    if not paths:
        return {}
    extra = [os.path.join(paths["jdk"], "bin"), paths["gradle"], os.path.dirname(paths["adb"])]
    return {"ANDROID_HOME": paths["sdk"], "ANDROID_SDK_ROOT": paths["sdk"], "JAVA_HOME": paths["jdk"],
            "GRADLE_USER_HOME": os.path.join(paths["home"], "gradle-home"),
            "PATH": ":".join(p for p in extra if p) + ":" + os.environ.get("PATH", "")}


def check_point(lat, lon):
    try:
        if isinstance(lat, bool) or isinstance(lon, bool):
            raise ValueError
        lat, lon = float(lat), float(lon)
    except (TypeError, ValueError):
        raise AndroidError("latitude and longitude are numbers, such as 40.6401, 22.9444")
    if not (math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180):
        raise AndroidError("latitude is -90 to 90 and longitude -180 to 180")
    return lat, lon


def speed_number(value):
    """A route's speed in km/h: a finite number from 0.5 to 1000 ("fast", NaN, infinity and booleans refused)."""
    if isinstance(value, bool):
        raise AndroidError("speed is a number of km/h from 0.5 to 1000")
    try:
        speed = float(value)
    except (TypeError, ValueError):
        raise AndroidError("speed is a number of km/h from 0.5 to 1000")
    if not math.isfinite(speed) or not 0.5 <= speed <= 1000:
        raise AndroidError("speed is a number of km/h from 0.5 to 1000")
    return speed


def gpx_points(text):
    """The track, route or way points of a GPX file, in order, as (lat, lon)."""
    if re.search(r"<!DOCTYPE|<!ENTITY", text[:4000], re.I):
        raise AndroidError("a GPX file with a DOCTYPE is refused")
    try:
        root = ET.fromstring(text)
    except ET.ParseError as e:
        raise AndroidError(f"not a GPX file: {e}")
    pts = []
    for tag in ("trkpt", "rtept", "wpt"):
        pts = [n for n in root.iter() if n.tag.rsplit("}", 1)[-1] == tag]
        if pts:
            break
    out = [check_point(n.get("lat"), n.get("lon")) for n in pts[:MAX_ROUTE]]
    if not out:
        raise AndroidError("the GPX file has no track, route or way points")
    return out


def distance_m(a, b):
    """Metres between two points (haversine)."""
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371000 * math.asin(min(1.0, math.sqrt(h)))


def route_steps(points, speed_kmh, step_s=ROUTE_STEP_S):
    """Where a device moving along points at speed_kmh is every step_s seconds, ending on the last point."""
    step = max(0.1, speed_kmh / 3.6 * step_s)
    out, left = [points[0]], step
    for a, b in zip(points, points[1:]):
        d = distance_m(a, b)
        pos = 0.0
        while d - pos >= left:
            pos += left
            f = pos / d
            out.append((a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f))
            left = step
        left -= d - pos
        if len(out) > 100000:
            raise AndroidError("that route at that speed has too many steps; choose a higher speed")
    if out[-1] != points[-1]:
        out.append(points[-1])
    return out


BAR_RE = re.compile(r"action_?bar|tool_?bar|app_?bar|status_?bar|navigation_?bar", re.I)


def bar_name(node):
    """A bar that sits over the app's content (the action bar, a toolbar, an app bar), or ''."""
    rid, cls = (node.get("resource-id") or "").split("/")[-1], (node.get("class") or "").split(".")[-1]
    return rid if BAR_RE.search(rid) else cls if BAR_RE.search(cls) else ""


def inside(box, x, y):
    return box[0] <= x < box[2] and box[1] <= y < box[3]


def ui_elements(xml_text):
    """The useful elements of a uiautomator dump: [{text, desc, id, cls, clickable, bounds: [x1, y1, x2, y2], tap, covered}].
    A view later in the dump is drawn over the earlier ones, so an element whose centre lies under a later bar or a later
    view that takes taps is covered: a tap at its centre reaches that view instead (Android 15+ draws apps under the
    action bar unless the app makes room, which hid a chess board's top rank on 2026-12-13). `tap` is a point of the
    element nothing covers, or None; `covered` names what is over its centre."""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return []
    nodes, parents = [], {}
    for parent in root.iter("node"):
        for child in parent.findall("node"):
            parents[child] = parent
    for node in root.iter("node"):
        m = re.findall(r"\d+", node.get("bounds") or "")
        nodes.append((node, [int(v) for v in m] if len(m) == 4 else None))
    order = {id(n): i for i, (n, _) in enumerate(nodes)}

    def ancestors(node):
        out = set()
        while node in parents:
            node = parents[node]
            out.add(id(node))
        return out

    covers = []                                   # (index, bounds, name, ancestors) of what can cover others
    for node, box in nodes:
        if not box or box[2] <= box[0] or box[3] <= box[1]:
            continue
        bar = bar_name(node)
        click = node.get("clickable") == "true"
        if bar or click:
            what = bar or (node.get("text") or node.get("content-desc") or (node.get("resource-id") or "").split("/")[-1]
                           or (node.get("class") or "").split(".")[-1])
            covers.append((order[id(node)], box, what, ancestors(node)))
    out = []
    for node, box in nodes:
        text, desc = node.get("text") or "", node.get("content-desc") or ""
        click = node.get("clickable") == "true" or node.get("checkable") == "true"
        if not (text or desc or click) or not box:
            continue
        i = order[id(node)]
        over = [c for c in covers if c[0] > i and id(node) not in c[3]]   # drawn later, and not a view inside it

        def cover_at(x, y):
            return next((c[2] for c in over if inside(c[1], x, y)), "")

        x1, y1, x2, y2 = box
        cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
        covered = cover_at(cx, cy)
        tap = (cx, cy) if not covered else None
        if covered:                               # a part of it nothing covers, nearest the centre first
            pts = [(x1 + (x2 - x1) * a // 8, y1 + (y2 - y1) * b // 8) for a in range(1, 8) for b in range(1, 8)]
            pts.sort(key=lambda p: abs(p[0] - cx) + abs(p[1] - cy))
            tap = next((p for p in pts if not cover_at(*p)), None)
        out.append({"text": text, "desc": desc, "id": (node.get("resource-id") or "").split("/")[-1],
                    "cls": (node.get("class") or "").split(".")[-1], "clickable": click,
                    "checked": node.get("checked") == "true", "bounds": box, "tap": tap, "covered": covered,
                    "over": [(c[1], c[2]) for c in over if c[1][0] < x2 and c[1][2] > x1 and c[1][1] < y2 and c[1][3] > y1]})
    return out


COVERED_NOTE = ("{n} of these elements lie under {bar}, which is drawn over them: a tap there reaches it, not the element. "
                "Android 15 and later draw an app under the status and action bars unless the app makes room for them "
                "(apply the system bars' insets as padding, e.g. ViewCompat.setOnApplyWindowInsetsListener, or use a NoActionBar "
                "theme and your own layout).")


def ui_text(elements, limit=MAX_UI):
    """The screen as lines a model can read: what each element says and where to tap it."""
    lines = []
    for e in elements[:limit]:
        x1, y1, x2, y2 = e["bounds"]
        what = e["text"] or e["desc"] or ("(" + e["id"] + ")" if e["id"] else "")
        cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
        tap = e.get("tap", (cx, cy))
        if not e.get("covered"):
            where = f"at {cx},{cy}"
        elif tap:
            where = f"at {cx},{cy} (centre under {e['covered']}; tap {tap[0]},{tap[1]})"
        else:
            where = f"at {cx},{cy}, HIDDEN under {e['covered']} (a tap there reaches {e['covered']})"
        bits = [e["cls"] or "View", repr(what) if what else "", "tap" if e["clickable"] else "",
                "checked" if e["checked"] else "", where, f"size {x2 - x1}x{y2 - y1}"]
        lines.append(" ".join(b for b in bits if b))
    if len(elements) > limit:
        lines.append(f"... and {len(elements) - limit} more")
    covered = [e for e in elements if e.get("covered")]
    if covered:
        bars = sorted({e["covered"] for e in covered})
        lines.insert(0, COVERED_NOTE.format(n=len(covered), bar=", ".join(bars)))
    return "\n".join(lines) or "(no text or buttons on the screen)"


def at_point(elements, x, y):
    """The element a tap at x, y reaches: the last one in the dump whose box holds the point."""
    hit = [e for e in elements if inside(e["bounds"], x, y)]
    return hit[-1] if hit else None


def cover_of(elements, x, y):
    """What is drawn over the element at x, y right at that point, or ''."""
    hit = at_point(elements, x, y)
    return next((name for box, name in (hit or {}).get("over", []) if inside(box, x, y)), "")


def screen_key(elements):
    return [(e["text"], e["desc"], e["checked"], tuple(e["bounds"])) for e in elements]


ADDRESS_RE = re.compile(r"^[A-Za-z0-9.\-]{1,253}:\d{1,5}$")     # a phone's wireless-debugging address, host:port
PAIR_CODE_RE = re.compile(r"^\d{6}$")
QR_S = 180                          # a QR code for pairing is good for this long
QR_ALPHABET = "abcdefghijkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def mdns_list(text):
    """`adb mdns services` as [{name, type, address}]."""
    # A name may hold spaces: a phone announced again while an old announcement lingers is renamed "adb-XXXX-yyy (2)"
    # (2026-12-15: QR pairing went through but the connect address was never found, since the line was split on spaces).
    out = []
    for line in text.splitlines():
        m = re.match(r"\s*(.+?)\s+(_adb-tls-[\w-]+\._tcp)\.?\s+(\S+)\s*$", line)
        if m and ADDRESS_RE.match(m.group(3)):
            out.append({"name": m.group(1), "type": m.group(2), "address": m.group(3)})
    return out


def reach_problem(address, timeout=4.0):
    """Why this server cannot open a connection to host:port, or "" when it can. adb's own message for this is
    "protocol fault (couldn't read status message)", which says nothing (2026-12-15: the user's router kept Wi-Fi
    devices from wired ones, so the phone was seen by mDNS but not reachable)."""
    host, port = address.rsplit(":", 1)
    try:
        socket.create_connection((host, int(port)), timeout=timeout).close()
        return ""
    except OSError as e:
        return (f"Studio's server cannot reach {address} ({e.strerror or e}). The phone and this server must be on the same "
                "network, and the router must not keep Wi-Fi devices apart from the others (client or AP isolation, a guest "
                "network). A USB cable works without the network.")


def device_list(text):
    """`adb devices -l` as [{serial, state, model}]."""
    out = []
    for line in text.splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 2:
            model = next((p.split(":", 1)[1] for p in parts[2:] if p.startswith("model:")), "")
            out.append({"serial": parts[0], "state": parts[1], "model": model.replace("_", " ")})
    return out


class AndroidHub:
    """One emulator for Studio, or a phone the user connected (`target`). Every adb call names its serial, so another
    device plugged in is never touched."""

    def __init__(self, home, data_dir, fake=None, gpu="software", gpu_device="", container=None, folder=None, prepare=None, avd_dir=""):
        self.home, self.data_dir = os.path.expanduser(home), data_dir
        # A sandboxed folder's own emulator (the Sandbox's Android image): every adb, emulator and build-tools program
        # runs inside that folder's container through `docker exec`, so the app's 10.0.2.2 is the container, never this
        # machine. folder is the project's path here, which the container sees as /work; prepare() makes sure the
        # container is up (it may have been removed when the folder's sandbox settings changed). No phones there.
        self.container, self.folder, self.prepare = container, folder, prepare
        self.avd_dir = avd_dir                   # where the container's emulator device lies on this machine (its home)
        try:
            saved = json.load(open(os.path.join(data_dir, "android", "view.json")))
            saved = saved if isinstance(saved, dict) else {}
        except (OSError, ValueError):
            saved = {}
        self.quality = saved.get("quality") if saved.get("quality") in QUALITIES else "medium"
        self.device = saved.get("device") if saved.get("device") in DEVICES else "phone"     # which emulator device
        self.screen_size = ""                    # an override of the screen's size (wm size), "" none; lost at a restart
        self.location, self.route = None, None   # the position set last; a route moving along (its thread's id)
        self.gpu, self.gpu_device = gpu, gpu_device  # "host" draws on a graphics card; gpu_device picks one by PCI address
        self.fake = fake                         # tests: a folder of fake adb and emulator scripts
        self.lock = threading.RLock()
        self.proc, self.state, self.error, self.booted_at, self.used_at = None, "off", "", 0.0, 0.0
        self.frames = threading.Condition()
        self.frame, self.seq, self.size, self.stream, self.watchers = None, 0, None, None, 0.0
        self.target = ""                         # "" the emulator, else a phone's adb serial (USB, or host:port over Wi-Fi)
        self.phone_seen = (0.0, False)           # (when, connected) of the last look at the phone
        self.logfile = os.path.join(data_dir, "android", "emulator.log")
        threading.Thread(target=self.janitor, daemon=True).start()

    # ------------------------------------------------------------------ the device
    def cmd(self, argv):
        """argv as it is run: inside the folder's container, or here."""
        return ["docker", "exec", "-i", self.container, *argv] if self.container else list(argv)

    def in_container(self, path):
        """A path in the project as the container sees it (/work/...)."""
        if not self.container or not self.folder:
            return path
        rel = os.path.relpath(os.path.realpath(path), os.path.realpath(self.folder))
        if rel.startswith(".."):
            raise AndroidError("the APK must be inside the project")
        return "/work/" + rel.replace(os.sep, "/")

    def paths(self):
        if self.container:
            # the image's own layout (sandbox/images/android.Dockerfile); its PATH finds the programs
            return {"home": "/opt/android", "sdk": "/opt/android/sdk", "jdk": "/opt/android/jdk", "avd": "", "user": "",
                    "gradle": "/opt/android/gradle/bin", "adb": "adb", "emulator": "emulator"}
        if self.fake:
            return {"home": self.fake, "sdk": self.fake, "jdk": self.fake, "avd": self.fake, "user": self.fake, "gradle": "",
                    "adb": os.path.join(self.fake, "adb"), "emulator": os.path.join(self.fake, "emulator")}
        return found_sdk(self.home)

    def available(self):
        return bool(self.paths())

    def serial(self):
        return self.target or f"emulator-{PORT}"

    def is_phone(self):
        return bool(self.target)

    def adb_plain(self, *args, timeout=30, data=None):
        """adb without a device (devices, pair, connect, disconnect)."""
        p = self.paths()
        if not p:
            raise AndroidError("the Android SDK is not installed (Tools & setup → Android)")
        try:
            r = subprocess.run(self.cmd([p["adb"], *args]), input=data, capture_output=True, text=True, timeout=timeout, env=self.env())
        except subprocess.TimeoutExpired:
            raise AndroidError(f"adb {args[0]} took longer than {timeout} s")
        return r.returncode, (r.stdout + r.stderr).strip()

    def devices(self):
        """Phones adb sees (the emulator left out: it is chosen as the emulator)."""
        if self.container:
            return []                            # a folder's container sees no phones
        try:
            code, out = self.adb_plain("devices", "-l", timeout=15)
        except AndroidError:
            return []
        if code != 0:
            return []
        found = [d for d in device_list(out) if not d["serial"].startswith("emulator-")]
        # A phone paired over Wi-Fi is often listed twice: by the address it was connected at, and by the name adb's mDNS
        # connected it under ("adb-<serial>-xyz._adb-tls-connect._tcp"). The address is kept (2026-12-15, the user's phone).
        plain = {(d["model"], d["state"]) for d in found if not d["serial"].endswith("._adb-tls-connect._tcp")}
        return [d for d in found if not (d["serial"].endswith("._adb-tls-connect._tcp") and (d["model"], d["state"]) in plain)]

    def pair(self, address, code, qr=False):
        """Pairs with a phone's Wireless debugging (Developer options → Wireless debugging → Pair device with pairing code).
        The code goes to adb on its standard input, never on a command line."""
        if not ADDRESS_RE.match(address or "") or not (PAIR_CODE_RE.match(code or "") or (qr and re.fullmatch(r"\w{6,32}", code or ""))):
            raise AndroidError("pairing needs the address shown on the phone (such as 192.168.1.20:37099) and its 6-digit code")
        why = "" if self.fake else reach_problem(address)
        if why:
            raise AndroidError(why)
        rc, out = self.adb_plain("pair", address, data=code + "\n", timeout=30)
        if rc != 0 or "Successfully paired" not in out:
            raise AndroidError("pairing failed: " + (out[-300:] or "no answer"))
        return out

    def connect(self, address):
        if not ADDRESS_RE.match(address or ""):
            raise AndroidError("connect needs the phone's address and port as Wireless debugging shows it, such as 192.168.1.20:41543")
        why = "" if self.fake else reach_problem(address)
        if why:
            raise AndroidError(why)
        rc, out = self.adb_plain("connect", address, timeout=20)
        if rc != 0 or not re.search(r"connected to|already connected", out):
            raise AndroidError("could not connect: " + (out[-300:] or "no answer"))
        return out

    def connect_and_use(self, address):
        """Connect, then work on that phone. Right after `adb connect` the phone can be listed as offline for a moment,
        or only under its mDNS name; choosing it at once failed silently and the tab stayed on the emulator although the
        phone said it was connected (2026-12-15, the user's phone). It waits up to 10 s for it to be ready."""
        before = {d["serial"] for d in self.devices()}
        self.connect(address)
        end = time.time() + 10
        while True:
            ready = [d["serial"] for d in self.devices() if d["state"] == "device"]
            pick = address if address in ready else next((s for s in ready if s not in before and not s.startswith("emulator-")), None)
            if pick:
                self.use(pick)
                return pick
            if time.time() > end:
                raise AndroidError(f"connected to {address}, but the phone is not ready yet (allow debugging on the phone if it asks); choose it in the list once it shows")
            time.sleep(0.5)

    def mdns(self):
        try:
            code, out = self.adb_plain("mdns", "services", timeout=10)
        except AndroidError:
            return []
        return mdns_list(out) if code == 0 else []

    def qr_start(self):
        """A QR code for Wireless debugging → Pair device with QR code: the phone reads a service name and password, then
        announces itself by mDNS under that name, and adb pairs with it (Android Studio's way)."""
        name = "studio-" + "".join(secrets.choice(QR_ALPHABET) for _ in range(6))
        password = "".join(secrets.choice(QR_ALPHABET) for _ in range(12))
        self.qr = {"name": name, "password": password, "at": time.time(), "state": "waiting", "error": ""}
        return {"name": name, "text": f"WIFI:T:ADB;S:{name};P:{password};;", "seconds": QR_S}

    def qr_poll(self, name):
        """Where a QR pairing stands: waiting (the phone has not scanned it), pairing, connecting, then connected, or
        failed/expired. Pairing and connecting run in a thread, so each poll answers at once and the page can show the
        step and its time (2026-12-15: «Paired. Connecting…» sat still for about 30 s and looked stuck)."""
        qr = getattr(self, "qr", None)
        if not qr or qr["name"] != name:
            raise AndroidError("this QR code is no longer the current one; make a new one")
        if qr["state"] == "waiting":
            if time.time() - qr["at"] > QR_S:
                qr["state"] = "expired"
            else:
                mine = next((s for s in self.mdns() if s["name"] == name and s["type"] == "_adb-tls-pairing._tcp"), None)
                if mine:
                    qr.update(state="pairing", since=time.time(), address=mine["address"])
                    threading.Thread(target=self.qr_finish, args=(qr,), daemon=True).start()
        out = {k: v for k, v in qr.items() if k != "password"}
        out["elapsed"] = round(time.time() - qr.get("since", qr["at"]), 1)
        out["left"] = max(0, round(QR_S - (time.time() - qr["at"]))) if qr["state"] == "waiting" else None
        return out

    def qr_finish(self, qr):
        try:
            self.pair(qr["address"], qr["password"], qr=True)
            host = qr["address"].rsplit(":", 1)[0]
            qr.update(state="connecting", since=time.time())
            # the phone then announces its connect port under its own name, from the same address
            for _ in range(30):
                conn = next((s for s in self.mdns() if s["type"] == "_adb-tls-connect._tcp" and s["address"].rsplit(":", 1)[0] == host), None)
                if conn:
                    break
                time.sleep(1)
            else:
                raise AndroidError("the phone paired but did not announce its connect address; type it in step 2 below")
            self.connect(conn["address"])
            phone = next((d["serial"] for d in self.devices() if d["state"] == "device"
                          and (d["serial"] == conn["address"] or d["serial"].startswith(conn["name"]))), conn["address"])
            self.use(phone)
            qr.update(state="connected", serial=phone)
        except AndroidError as e:
            qr.update(state="failed", error=str(e))

    def disconnect(self, serial):
        if self.target == serial:
            self.use("")
        self.adb_plain("disconnect", serial, timeout=15)

    def use(self, serial):
        """Work on a phone (its serial) or on the emulator (""). The live view and the screen size start afresh."""
        with self.lock:
            if serial and self.container:
                raise AndroidError("a sandboxed folder has its own emulator only; phones connect in an admin's folder with the Sandbox off")
            if serial and serial.startswith("emulator-"):
                raise AndroidError("choose the emulator as the emulator, not by its serial")
            if serial and serial not in [d["serial"] for d in self.devices() if d["state"] == "device"]:
                raise AndroidError(f"{serial} is not connected (or not authorised: allow USB debugging on the phone)")
            self.stop_stream()
            self.target, self.size, self.phone_seen = serial or "", None, (0.0, False)
            with self.frames:
                self.frame, self.seq = None, self.seq + 1

    def phone_ready(self):
        """Whether the chosen phone answers, looked at most every 3 s."""
        when, ok = self.phone_seen
        if time.time() - when > 3:
            try:
                ok = self.adb("get-state", timeout=8).strip() == "device"
            except AndroidError:
                ok = False
            self.phone_seen = (time.time(), ok)
        return ok

    def live(self):
        """"ready" when the device can be used now; else the emulator's state, or "off" for a phone that is gone."""
        if self.is_phone():
            return "ready" if self.phone_ready() else "off"
        return self.state if (self.running() or self.state == "failed") else "off"

    def env(self):
        if self.container:
            return dict(os.environ)              # the image sets the SDK's variables itself
        p = self.paths() or {}
        return {**os.environ, "ANDROID_SDK_ROOT": p.get("sdk", ""), "ANDROID_HOME": p.get("sdk", ""),
                "ANDROID_AVD_HOME": p.get("avd", ""), "ANDROID_USER_HOME": p.get("user", ""), "JAVA_HOME": p.get("jdk", ""),
                **self.card_env()}

    def card_env(self):
        """With gpu "host" and a gpu_device (PCI address such as 0000:04:00.0), point Mesa's OpenGL (DRI_PRIME) and
        Vulkan (MESA_VK_DEVICE_SELECT) at that card, so the emulator draws there and leaves the model's card alone."""
        if self.gpu != "host" or not self.gpu_device:
            return {}
        env = {"DRI_PRIME": "pci-" + re.sub(r"[:.]", "_", self.gpu_device)}
        try:
            base = os.path.join(SYS_PCI, self.gpu_device)
            ids = [open(os.path.join(base, n)).read().strip().replace("0x", "") for n in ("vendor", "device")]
            env["MESA_VK_DEVICE_SELECT"] = ":".join(ids) + "!"
        except OSError:
            pass
        return env

    def gpu_args(self):
        if self.container:
            return ["-gpu", "swiftshader_indirect"]     # no graphics card in a sandbox
        return ["-gpu", "host"] if self.gpu == "host" else ["-gpu", "swiftshader_indirect"]

    def adb(self, *args, timeout=30, data=None, text=True):
        p = self.paths()
        if not p:
            raise AndroidError("the Android SDK is not installed (Tools & setup → Android)")
        try:
            r = subprocess.run(self.cmd([p["adb"], "-s", self.serial(), *args]), input=data, capture_output=True, timeout=timeout, env=self.env())
        except subprocess.TimeoutExpired:
            raise AndroidError(f"adb {args[0]} took longer than {timeout} s")
        out = r.stdout.decode("utf-8", "replace") if text else r.stdout
        if r.returncode != 0:
            raise AndroidError((r.stderr.decode("utf-8", "replace") or (out if text else "")).strip()[-400:] or f"adb {args[0]} failed")
        return out

    def running(self):
        return self.proc is not None and self.proc.poll() is None

    def start(self, wait=True):
        """Boot the emulator unless it runs; with wait, return when Android has finished booting."""
        with self.lock:
            self.used_at = time.time()
            if self.running() and self.state in ("booting", "ready"):
                pass
            else:
                p = self.paths()
                if not p:
                    raise AndroidError("the Android SDK is not installed (Tools & setup → Android)")
                if self.container:
                    self.start_in_container()
                elif not self.fake and not os.access("/dev/kvm", os.R_OK | os.W_OK):
                    raise AndroidError("this account cannot use /dev/kvm, so the emulator would be far too slow; "
                                       "add it to the kvm group (sudo usermod -aG kvm $USER) and log in again")
                os.makedirs(os.path.dirname(self.logfile), exist_ok=True)
                # software (default): Android draws on the processor, so the graphics card stays the model's;
                # host: it draws on the card config android_gpu_device names (a second, small card)
                self.make_avd()
                argv = [p["emulator"], "-avd", self.avd_name(), "-no-window", "-no-audio", "-no-snapshot", "-no-boot-anim",
                        *self.gpu_args(), "-port", str(PORT)]
                self.proc = subprocess.Popen(self.cmd(argv), stdout=open(self.logfile, "ab"), stderr=subprocess.STDOUT,
                                             stdin=subprocess.DEVNULL, env=self.env(), start_new_session=True)
                self.state, self.error, self.booted_at = "booting", "", time.time()
                threading.Thread(target=self.watch_boot, args=(self.proc,), daemon=True).start()
        if wait:
            end = time.time() + BOOT_S
            while time.time() < end:
                if self.state == "ready":
                    return
                if self.state == "failed":
                    raise AndroidError("the emulator did not start: " + self.error)
                time.sleep(0.5)
            raise AndroidError(f"Android did not finish booting in {BOOT_S} s")

    def avd_name(self):
        return DEVICES[self.device][2]

    def make_avd(self):
        """The chosen device's AVD, made from the installed Android 16 image the first time (a few seconds, no download)."""
        _, hw, name = DEVICES[self.device]
        if self.fake:
            return
        script = ('a="${ANDROID_AVD_HOME:-$HOME/.android/avd}"; [ -f "$a/$1.ini" ] && exit 0; mkdir -p "$a"; '
                  'echo no | avdmanager create avd -n "$1" -k "$2" -d "$3" --force >/dev/null')
        if self.container:
            argv = self.cmd(["sh", "-c", script, "_", name, SYSTEM_IMAGE, hw])
        else:
            p = self.paths()
            if os.path.exists(os.path.join(p["avd"], name + ".ini")):
                return
            tool = os.path.join(p["sdk"], "cmdline-tools", "latest", "bin", "avdmanager")
            argv = ["sh", "-c", script.replace("avdmanager", '"$4"'), "_", name, SYSTEM_IMAGE, hw, tool]
        try:
            r = subprocess.run(argv, capture_output=True, text=True, timeout=180, env=self.env())
        except subprocess.TimeoutExpired:
            raise AndroidError("making the emulator's device took longer than 3 minutes")
        if r.returncode != 0:
            raise AndroidError(f"could not make the {DEVICES[self.device][0]} device: " + (r.stderr or r.stdout).strip()[-300:])

    def save_view(self):
        folder = os.path.join(self.data_dir, "android")
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "view.json"), "w") as fh:
            json.dump({"quality": self.quality, "device": self.device}, fh)

    def set_device(self, key):
        """Another emulator device (a phone, a small phone, a tablet, a foldable): the emulator restarts as that device,
        which takes about half a minute; the caller starts it again (or it starts when next used)."""
        if key not in DEVICES:
            raise AndroidError("device is " + ", ".join(DEVICES))
        if self.is_phone():
            raise AndroidError("a connected phone is what it is; choose the emulator first")
        if key == self.device:
            return False
        was = self.running()
        self.stop()
        self.device, self.screen_size, self.size = key, "", None
        self.save_view()
        return was

    def set_screen(self, size="", density=0):
        """The screen's size (such as 1600x2560) and density in dpi, or "" to put both back: the same emulator shows
        apps as another screen would, at once, without a restart (Android 600 dp wide and over counts as a tablet)."""
        # every value is checked before anything changes on the device (a bad density once left the size changed)
        if size:
            m = SIZE_RE.match(str(size))
            if not m or not all(320 <= int(v) <= 4000 for v in m.groups()):
                raise AndroidError("size is width x height in pixels, such as 1600x2560, each 320 to 4000")
        if density:
            if isinstance(density, bool) or not isinstance(density, int) or not 120 <= density <= 640:
                raise AndroidError("density is a whole number of dpi from 120 to 640")
        self.ready()
        steps = [("size", size)] + ([("density", str(density))] if density else []) if size else [("size", "reset"), ("density", "reset")]
        # all or nothing: when one step fails after another worked (wm size done, wm density refused), the done ones
        # are put back as they were, so the device is never left half changed
        was = self.screen_override()
        done = []
        try:
            for kind, value in steps:
                self.adb("shell", "wm", kind, value, timeout=15)
                done.append(kind)
        except AndroidError as e:
            undo_failed = []
            for kind in reversed(done):
                try:
                    self.adb("shell", "wm", kind, was[kind] or "reset", timeout=15)
                except AndroidError as e2:
                    undo_failed.append(f"wm {kind}: {e2}")
            if done:
                self.shape_changed()
            if undo_failed:
                raise AndroidError(f"wm {steps[len(done)][0]} failed ({e}), and putting back what had changed failed too "
                                   f"({'; '.join(undo_failed)}): the screen may be half changed; try again or reset it")
            raise AndroidError(f"wm {steps[len(done)][0]} failed ({e})" + ("; what had changed was put back" if done else ""))
        self.screen_size = size
        self.shape_changed()

    def screen_override(self):
        """The size and density overrides now ("" where the device's own is in use), from wm's own answer."""
        found = {}
        for kind in ("size", "density"):
            out = self.adb("shell", "wm", kind, timeout=15)
            m = re.search(r"Override " + kind + r":\s*(\S+)", out)
            found[kind] = m[1] if m else ""
        return found

    def rotate(self, orientation):
        """Portrait, landscape, or turn (the other one), with automatic rotation off so it stays."""
        if orientation not in ORIENTATIONS:
            raise AndroidError("orientation is portrait, landscape or turn")
        self.ready()
        w, h = self.size_of_screen()
        if orientation == "turn":
            orientation = "portrait" if w > h else "landscape"
        if (orientation == "landscape") == (w > h):
            return orientation
        current = self.adb("shell", "settings", "get", "system", "user_rotation", timeout=10).strip()
        c = int(current) % 4 if current.isdigit() else 0
        turned = next(r for r in ((c + 1) % 4, (c + 3) % 4) if r in (0, 1))     # never upside down
        self.adb("shell", "settings", "put", "system", "accelerometer_rotation", "0", timeout=10)
        self.adb("shell", "settings", "put", "system", "user_rotation", str(turned), timeout=10)
        end, nw, nh = time.time() + 4, w, h
        while time.time() < end:                 # the turn takes a moment; wait for the new shape
            nw, nh = self.size_of_screen()
            if (nw > nh) == (orientation == "landscape"):
                self.shape_changed()
                return orientation
            time.sleep(0.3)
        # The app in front fixes its orientation (a phone's home screen is portrait only): Android keeps the setting
        # and turns as soon as an app that can turn comes to the front.
        self.shape_changed()
        return (f"{orientation} asked, but the app in front keeps its own orientation, so the screen stays {nw}x{nh}; "
                "an app that allows turning will show turned")

    def shape_changed(self):
        """The screen's shape changed: the live view starts again at the new size."""
        self.size = None
        self.stop_stream()
        with self.frames:
            self.frame, self.seq = None, self.seq + 1
        self.refresh_soon(0.5)

    def set_location(self, lat, lon, keep_route=False):
        """The emulator's GPS position (the emulator only: a phone's position is the phone's own)."""
        if self.is_phone():
            raise AndroidError("the position can be set on the emulator only, not on a phone")
        lat, lon = check_point(lat, lon)
        self.ready()
        if not keep_route:
            self.route = None
        self.adb("emu", "geo", "fix", f"{lon:.6f}", f"{lat:.6f}", timeout=15)
        self.location = (lat, lon)
        return self.location

    def start_route(self, points, speed_kmh=5.0):
        """Move the emulator's position along points at speed_kmh (5 walking, 50 driving), one step a second, in the
        background; a new position or route, or stopping the emulator, ends it. Returns (steps, seconds, metres)."""
        if self.is_phone():
            raise AndroidError("the position can be set on the emulator only, not on a phone")
        if not isinstance(points, (list, tuple)) or not 2 <= len(points) <= MAX_ROUTE:
            raise AndroidError(f"a route is a list of 2 to {MAX_ROUTE} points")
        speed = speed_number(speed_kmh)
        if not all(isinstance(p, (list, tuple)) and len(p) == 2 for p in points):
            raise AndroidError("each point of a route is [latitude, longitude]")
        points = [check_point(*p) for p in points]
        steps = route_steps(points, speed)
        self.set_location(*steps[0])
        rid = object()
        self.route = rid

        def run():
            for pt in steps[1:]:
                time.sleep(ROUTE_STEP_S)
                if self.route is not rid or not self.running():
                    return
                try:
                    self.adb("emu", "geo", "fix", f"{pt[1]:.6f}", f"{pt[0]:.6f}", timeout=10)
                    self.location = pt
                except AndroidError:
                    return
            if self.route is rid:
                self.route = None
        threading.Thread(target=run, daemon=True).start()
        metres = sum(distance_m(a, b) for a, b in zip(points, points[1:]))
        return len(steps), (len(steps) - 1) * ROUTE_STEP_S, metres

    def start_in_container(self):
        """The folder's container is up and can use /dev/kvm (make_avd then makes its device, on first use)."""
        if self.prepare:
            self.prepare()
        # An emulator started before Studio restarted lives on in the container (a docker exec's program is the
        # container's, not Studio's), and a second one on the same device refuses to start; this hub has no hold on it.
        subprocess.run(self.cmd(["sh", "-c", "pkill -f 'qemu-system|emulator/emulator' && sleep 2; true"]), capture_output=True, timeout=30)
        try:
            r = subprocess.run(self.cmd(["sh", "-c", "test -r /dev/kvm -a -w /dev/kvm"]), capture_output=True, text=True, timeout=120)
        except subprocess.TimeoutExpired:
            raise AndroidError("making the emulator's device took longer than 2 minutes")
        if r.returncode != 0:
            raise AndroidError("the folder's sandbox cannot run the emulator: " + ((r.stderr or r.stdout).strip()[-300:]
                               or "no /dev/kvm in it (is this the Android image, and is KVM on here?)"))
        self.make_avd()

    def watch_boot(self, proc):
        end = time.time() + BOOT_S
        while time.time() < end and proc.poll() is None:
            try:
                if self.adb("shell", "getprop", "sys.boot_completed", timeout=10).strip() == "1":
                    with self.lock:
                        if proc is self.proc:
                            self.state = "ready"
                    return
            except AndroidError:
                pass
            time.sleep(1.5)
        with self.lock:
            if proc is self.proc and self.state == "booting":
                self.state = "failed"
                self.error = "exited" if proc.poll() is not None else "boot timed out"
                try:
                    with open(self.logfile, "rb") as fh:
                        fh.seek(max(0, os.path.getsize(self.logfile) - 600))
                        tail = fh.read().decode("utf-8", "replace").strip().splitlines()
                    errs = [l for l in tail if "ERROR" in l or "FATAL" in l]
                    self.error += ": " + (errs or tail or ["no output"])[-1][:300]
                except OSError:
                    pass

    def stop(self):
        with self.lock:
            if not self.is_phone():
                self.stop_stream()
            proc, self.proc, self.state = self.proc, None, "off"
            self.route, self.location, self.screen_size = None, None, ""
        if proc and proc.poll() is None:
            try:
                self.adb("emu", "kill", timeout=10)
            except AndroidError:
                pass
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, 15)
            if self.container:
                # ending docker exec does not end what it started inside
                subprocess.run(self.cmd(["pkill", "-f", "qemu-system|emulator"]), capture_output=True, timeout=15)

    def janitor(self):
        while True:
            time.sleep(30)
            if self.running() and time.time() - max(self.used_at, self.watchers) > IDLE_S:
                self.stop()

    def ready(self):
        """Boot if needed; the agent's tools call this. A phone is never started: it must be connected."""
        if self.is_phone():
            self.phone_seen = (0.0, False)
            if not self.phone_ready():
                raise AndroidError(f"the phone {self.target} is not connected; connect it again in the Android tab")
            self.used_at = time.time()
            return
        if self.state != "ready" or not self.running():
            self.start(wait=True)
        self.used_at = time.time()

    def status(self, devices=False):
        phone = next((d for d in self.devices() if d["serial"] == self.target), None) if self.is_phone() and devices else None
        out = {"available": self.available(), "state": self.live(), "error": "" if self.is_phone() else self.error,
               "serial": self.serial(), "since": None if self.is_phone() else (self.booted_at if self.running() else None),
               "target": "phone" if self.is_phone() else "emulator", "emulator": self.state if (self.running() or self.state == "failed") else "off",
               "device": ((phone or {}).get("model") or self.target) if self.is_phone() else (
                   device_label(self.avd_dir if self.container else (self.paths() or {}).get("avd", ""), self.avd_name()) or DEVICES[self.device][0] + " · Android 16"),
               "quality": self.quality, "profile": self.device, "profiles": [[k, v[0]] for k, v in DEVICES.items()],
               "location": list(self.location) if self.location else None, "moving": self.route is not None,
               "screen_size": self.screen_size,
               # the screen's shape: as last read while it runs, else the chosen device's own (the tab draws the device by it)
               "screen": None if self.is_phone() else list(self.size or DEVICE_SCREENS[self.device])}
        if devices:
            out["phones"] = self.devices()
        return out

    # ------------------------------------------------------------------ apps
    def package_of(self, apk):
        """The application id inside an APK, read by the build tools' aapt2, else by apkanalyzer."""
        if self.container:
            script = ('a=$(ls -d /opt/android/sdk/build-tools/*/aapt2 | sort -V | tail -1); "$a" dump packagename "$1" 2>/dev/null '
                      '|| apkanalyzer manifest application-id "$1"')
            r = subprocess.run(self.cmd(["sh", "-c", script, "_", self.in_container(apk)]), capture_output=True, text=True, timeout=60)
            if r.returncode == 0 and r.stdout.strip():
                return r.stdout.strip().splitlines()[0]
            raise AndroidError("cannot read the app's package name from " + os.path.basename(apk))
        p = self.paths() or {}
        tools = sorted(os.listdir(os.path.join(p["sdk"], "build-tools"))) if os.path.isdir(os.path.join(p.get("sdk", ""), "build-tools")) else []
        if tools:
            aapt2 = os.path.join(p["sdk"], "build-tools", tools[-1], "aapt2")
            r = subprocess.run([aapt2, "dump", "packagename", apk], capture_output=True, text=True, timeout=30)
            if r.returncode == 0 and r.stdout.strip():
                return r.stdout.strip().splitlines()[0]
        r = subprocess.run([os.path.join(p.get("sdk", ""), "cmdline-tools", "latest", "bin", "apkanalyzer"), "manifest", "application-id", apk],
                           capture_output=True, text=True, timeout=60, env=self.env())
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.strip()
        raise AndroidError("cannot read the app's package name from " + os.path.basename(apk))

    def install(self, apk):
        self.ready()
        pkg = self.package_of(apk)
        out = self.adb("install", "-r", "-t", "-g", self.in_container(apk), timeout=180)
        if "Success" not in out:
            raise AndroidError("install failed: " + out.strip()[-300:])
        return pkg

    def launch(self, pkg):
        """Start the app's launcher activity, after clearing the crash log, so crashes after this are the app's."""
        self.ready()
        if self.is_phone():
            # the user's phone: its logs are theirs, so nothing is cleared; crashes and logcat are read for this app's uid
            # from the moment it started (2026-12-15: launch had cleared the phone's crash log, logcat read every app's)
            self.launched = {"pkg": pkg, "uid": self.app_uid(pkg), "since": self.adb("shell", "date", "+%s.%N", timeout=10).strip()[:14]}
        else:
            self.adb("logcat", "-b", "crash", "-c", timeout=15)
        self.adb("shell", "am", "force-stop", pkg, timeout=15)
        line = self.adb("shell", "cmd", "package", "resolve-activity", "--brief", "-c", "android.intent.category.LAUNCHER", pkg, timeout=15)
        activity = line.strip().splitlines()[-1] if line.strip() else ""
        if "/" not in activity:
            raise AndroidError(f"{pkg} has no launcher activity")
        out = self.adb("shell", "am", "start", "-W", "-n", activity, timeout=60)
        if "Error" in out:
            raise AndroidError(out.strip()[-300:])
        return activity

    def app_uid(self, pkg):
        out = self.adb("shell", "pm", "list", "packages", "-U", pkg, timeout=15)
        m = re.search(r"^package:" + re.escape(pkg) + r"\s+uid:(\d+)", out, re.M)
        if not m:
            raise AndroidError(f"{pkg} is not installed")
        return m.group(1)

    def own_log(self):
        """On a phone, the logcat options that keep to the launched app: its uid, since it started."""
        mine = getattr(self, "launched", None)
        if not mine:
            raise AndroidError("on the user's phone the log is read only for the app launched in this run; launch it first")
        return [f"--uid={mine['uid']}", "-T", mine["since"]]

    def crashes(self):
        """What the crash buffer holds since the app was launched (a Java exception's stack, a native crash)."""
        try:
            text = self.adb("logcat", "-b", "crash", "-d", *(self.own_log() if self.is_phone() else []), timeout=15)
        except AndroidError:
            return ""
        return text.strip()[-3000:]

    def logcat(self, lines=200, filt=""):
        args = ["logcat", "-d", "-t", str(max(10, min(2000, lines)))] + (self.own_log() if self.is_phone() else [])
        if filt:
            args += filt.split()
        return self.adb(*args, timeout=20)[-12000:]

    def foreground(self):
        try:
            out = self.adb("shell", "dumpsys", "activity", "activities", timeout=15)
        except AndroidError:
            return ""
        m = re.search(r"(?:mResumedActivity|topResumedActivity)[^{]*\{[^ ]+ [^ ]+ ([^ }]+)", out)
        return m.group(1) if m else ""

    # ------------------------------------------------------------------ looking and acting
    def screenshot(self):
        self.ready()
        data = self.adb("exec-out", "screencap", "-p", timeout=30, text=False)
        if not data.startswith(b"\x89PNG"):
            raise AndroidError("the screenshot was not a picture")
        return data

    def pixels(self):
        """The screen's raw pixels without the status bar (its clock changes by itself), or b'' when they cannot be read.
        screencap without -p gives a 12- or 16-byte header (width, height, format[, colour space]) and then RGBA rows."""
        try:
            raw = self.adb("exec-out", "screencap", timeout=30, text=False)
        except AndroidError:
            return b""
        if len(raw) < 16:
            return b""
        w, h = int.from_bytes(raw[0:4], "little"), int.from_bytes(raw[4:8], "little")
        head = len(raw) - w * h * 4
        if w <= 0 or h <= 0 or head not in (12, 16):
            return b""
        return raw[head + w * 4 * (h * 6 // 100):]

    def ui(self):
        self.ready()
        try:
            self.adb("shell", "uiautomator", "dump", "/sdcard/studio-ui.xml", timeout=30)
            return ui_elements(self.adb("exec-out", "cat", "/sdcard/studio-ui.xml", timeout=15))
        except AndroidError:
            return []

    def find(self, text):
        """The element whose text or description is the text (case aside), else the one that contains it."""
        want = text.strip().casefold()
        elements = self.ui()
        exact = [e for e in elements if want in (e["text"].casefold(), e["desc"].casefold(), e["id"].casefold())]
        part = [e for e in elements if want and (want in e["text"].casefold() or want in e["desc"].casefold())]
        hit = (exact or part)
        if not hit:
            raise AndroidError(f"nothing on the screen says {text!r}")
        clickable = [e for e in hit if e["clickable"]]
        ranked = sorted(clickable or hit, key=lambda e: e.get("tap") is None)
        e = ranked[0]
        if e.get("tap") is None and e.get("covered"):
            raise AndroidError(f"{text!r} is under {e['covered']}, which is drawn over it, so a tap reaches that instead. "
                               "Make the layout leave room for the bars (window insets) and build again")
        return e.get("tap") or ((e["bounds"][0] + e["bounds"][2]) // 2, (e["bounds"][1] + e["bounds"][3]) // 2)

    def tap(self, x, y):
        self.ready()
        self.adb("shell", "input", "tap", str(int(x)), str(int(y)), timeout=15)
        self.refresh_soon()

    def swipe(self, x1, y1, x2, y2, ms=300):
        self.ready()
        self.adb("shell", "input", "swipe", *(str(int(v)) for v in (x1, y1, x2, y2, ms)), timeout=20)
        self.refresh_soon(ms / 1000)

    # The stream's decoder hands a frame over only when the next one arrives, so after a single change (one tap)
    # the live view would show it seconds late. After input, a screenshot or two become frames straight away.
    REFRESH_FOR = 1.4          # seconds of screenshots, back to back (about 0.25 s each), after an input

    def refresh_soon(self, delay=0.0):
        if time.time() - self.watchers > 20 or self.fake or not shutil.which("ffmpeg") or self.is_phone():
            return                                  # nobody is looking at the tab (a phone: settle_loop shows the result)
        self.refresh_gen = getattr(self, "refresh_gen", 0) + 1
        gen = self.refresh_gen

        def run():
            end = time.time() + delay + self.REFRESH_FOR
            while time.time() < end and gen == self.refresh_gen:   # newer input: its own refresh takes over
                jpeg = self.snapshot_jpeg()
                if not jpeg:
                    return
                if jpeg != self.frame:
                    with self.frames:
                        self.frame, self.seq = jpeg, self.seq + 1
                        self.frames.notify_all()
        threading.Thread(target=run, daemon=True).start()

    def snapshot_jpeg(self):
        """The screen now as a JPEG the size of the stream's frames (raw screencap plus ffmpeg: about 0.25 s)."""
        try:
            if self.is_phone():
                # a phone's raw screen is 13 MB: 10 s over a Wi-Fi where its PNG (about 2 MB) took 3.4 s (2026-12-15)
                png = self.adb("exec-out", "screencap", "-p", timeout=20, text=False)
                if not png.startswith(b"\x89PNG"):
                    return b""
                r = subprocess.run([shutil.which("ffmpeg"), "-loglevel", "error", "-f", "png_pipe", "-i", "-", "-vf", f"scale={self.view()[0]}:-2",
                                    "-q:v", str(self.view()[3]), "-f", "image2pipe", "-vcodec", "mjpeg", "-"], input=png, capture_output=True, timeout=15)
                return r.stdout if r.stdout.startswith(b"\xff\xd8") else b""
            raw = self.adb("exec-out", "screencap", timeout=15, text=False)
            w, h = int.from_bytes(raw[0:4], "little"), int.from_bytes(raw[4:8], "little")
            head = len(raw) - w * h * 4
            if w <= 0 or h <= 0 or head not in (12, 16):
                return b""
            r = subprocess.run([shutil.which("ffmpeg"), "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{w}x{h}",
                                "-i", "-", "-vf", f"scale={self.view()[0]}:-2", "-q:v", str(self.view()[3]), "-f", "image2pipe", "-vcodec", "mjpeg", "-"],
                               input=raw[head:], capture_output=True, timeout=15)
            return r.stdout if r.stdout.startswith(b"\xff\xd8") else b""
        except (AndroidError, OSError, subprocess.TimeoutExpired):
            return b""

    def key(self, name):
        code = KEYS.get(str(name).lower()) if not str(name).isdigit() else int(name)
        if code is None:
            raise AndroidError(f"unknown key {name!r}; use one of: {', '.join(sorted(KEYS))}")
        self.ready()
        self.adb("shell", "input", "keyevent", str(code), timeout=15)
        self.refresh_soon()

    def type_text(self, text):
        """Typing into the focused field. adb's input types only plain ASCII."""
        if not TYPE_OK.match(text):
            raise AndroidError("Android's input command types only plain ASCII letters, digits and punctuation; "
                               "for other text, put it in the app's resources or fill it from code")
        self.ready()
        for part in re.split(r"( )", text):
            if part == " ":
                self.adb("shell", "input", "keyevent", "62", timeout=15)
            elif part:
                self.adb("shell", "input", "text", "'" + part.replace("'", "'\\''") + "'", timeout=15)
        self.refresh_soon()

    def size_of_screen(self):
        """The screen's size as it is shown now: turned in landscape, and after a size override."""
        try:
            cur = re.search(r"\bcur=(\d+)x(\d+)", self.adb("shell", "dumpsys", "window", "displays", timeout=10))
            if cur:
                return int(cur.group(1)), int(cur.group(2))
        except AndroidError:
            pass
        out = self.adb("shell", "wm", "size", timeout=10)
        m = re.findall(r"(\d+)x(\d+)", out)
        return (int(m[-1][0]), int(m[-1][1])) if m else (1080, 2400)

    # ------------------------------------------------------------------ the live screen
    def watch(self):
        """A viewer is looking: keep the stream going."""
        self.watchers = time.time()
        self.used_at = time.time()
        if self.live() == "ready" and (self.stream is None or self.stream.poll() is not None):
            self.start_stream()

    def start_stream(self):
        p = self.paths()
        ffmpeg = shutil.which("ffmpeg")
        if not p or not ffmpeg or self.fake:
            return
        with self.lock:
            self.stop_stream()
            if not self.size:
                self.size = self.size_of_screen()
            w, h = self.size
            fw, rate, fps, q = self.view()
            fh = (fw * h // w) // 2 * 2
            # screenrecord ends after 3 minutes; stream_loop starts it again while someone watches.
            # adb's bytes pass through Python on their way to ffmpeg, so a quiet stream can be noticed: ffmpeg's h264
            # reader hands a frame over only when the next one starts, and a still screen sends no next one, so the
            # tab showed the screen one change behind (2026-12-15, the user: a pawn's final square appeared only after
            # the next move). When adb has been quiet for SETTLE_AFTER, a screenshot is sent as the frame (settle_loop).
            src = subprocess.Popen(self.cmd([p["adb"], "-s", self.serial(), "exec-out", "screenrecord", "--output-format=h264",
                                             "--size", f"{fw}x{fh}", "--bit-rate", str(rate), "-"]),
                                   stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, env=self.env(), start_new_session=True)
            # passthrough, not an fps filter: the filter held one more frame back, waiting for the next one's time
            self.stream = subprocess.Popen([ffmpeg, "-loglevel", "error", "-f", "h264", "-i", "-", "-fps_mode", "passthrough", "-q:v", str(q),
                                            "-f", "image2pipe", "-vcodec", "mjpeg", "-"],
                                           stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=self.env(), start_new_session=True)
            self.stream_src, self.stream_bytes_at, self.settled_at, self.snap_at, self.bursts = src, 0.0, 0.0, 0.0, []
            threading.Thread(target=self.pump_stream, args=(src, self.stream), daemon=True).start()
            threading.Thread(target=self.read_stream, args=(self.stream,), daemon=True).start()
            threading.Thread(target=self.settle_loop, args=(self.stream,), daemon=True).start()

    SETTLE_AFTER = 0.35        # seconds without bytes from screenrecord before the screen counts as still

    def pump_stream(self, src, sink):
        try:
            while True:
                chunk = src.stdout.read1(65536)
                if not chunk:
                    break
                now = time.time()
                if now - self.stream_bytes_at > 0.05:        # a new burst: one encoded frame, more or less
                    self.bursts = (self.bursts + [now])[-4:]
                self.stream_bytes_at = now
                sink.stdin.write(chunk)
                sink.stdin.flush()
        except (OSError, ValueError):
            pass
        try:
            sink.stdin.close()
        except OSError:
            pass

    def settle_loop(self, proc):
        """Once the screen has gone still, show it as it is now (see start_stream)."""
        while proc is self.stream and proc.poll() is None:
            time.sleep(0.1)
            last = self.stream_bytes_at
            if last > self.settled_at and time.time() - last >= self.SETTLE_AFTER:
                self.settled_at = last
                taken = time.time()
                jpeg = self.snapshot_jpeg()
                # A phone's status bar (a network speed meter, the clock) changes every second or so, so the stream is
                # rarely quiet for the 3 s a snapshot takes over Wi-Fi; keeping a snapshot only when nothing came
                # meanwhile showed the board 25-30 s late (2026-12-15). It is the screen as of `taken`, newer than any
                # frame the stream had then; read_stream drops stream frames that show an older moment.
                if jpeg and jpeg != self.frame:
                    with self.frames:
                        self.snap_at = taken
                        self.frame, self.seq = jpeg, self.seq + 1
                        self.frames.notify_all()

    def read_stream(self, proc):
        buf = b""
        while True:
            chunk = proc.stdout.read1(65536) if hasattr(proc.stdout, "read1") else proc.stdout.read(65536)
            if not chunk:
                break
            buf += chunk
            while True:
                start = buf.find(b"\xff\xd8")
                end = buf.find(b"\xff\xd9", start + 2) if start >= 0 else -1
                if start < 0 or end < 0:
                    buf = buf[start:] if start > 0 else buf
                    break
                jpeg = buf[start:end + 2]
                # ffmpeg hands over a frame when the next one starts: this one is from the burst before the latest
                shows = self.bursts[-2] if len(self.bursts) >= 2 else time.time()
                if jpeg != self.frame and shows > getattr(self, "snap_at", 0.0):   # older than the snapshot shown: skip
                    with self.frames:
                        self.frame, self.seq = jpeg, self.seq + 1
                        self.frames.notify_all()
                buf = buf[end + 2:]
        with self.lock:
            if proc is self.stream:
                self.stream = None
        if time.time() - self.watchers < 20 and self.live() == "ready":
            time.sleep(0.5)
            self.watch()

    def stop_stream(self):
        for proc in (getattr(self, "stream_src", None), self.stream):     # screenrecord and ffmpeg, each in its own group
            if proc and proc.poll() is None:
                try:
                    os.killpg(proc.pid, 15)
                except OSError:
                    pass
        self.stream_src = None
        self.stream = None

    def wait_frame(self, after, timeout=10.0):
        """The newest frame after seq `after`, or None on timeout. Falls back to a screenshot when ffmpeg is missing."""
        self.watch()
        if self.frame is None and self.live() == "ready":
            # the stream's first frame takes a few seconds (ffmpeg reads ahead); a screenshot fills the tab meanwhile
            png = self.screenshot()
            with self.frames:
                if self.frame is None:
                    self.frame, self.seq = png, self.seq + 1
            if self.seq > after:
                return self.seq, self.frame
        if self.stream is None and self.live() == "ready":
            png = self.screenshot()
            with self.frames:
                self.frame, self.seq = png, self.seq + 1
            return self.seq, png
        end = time.time() + timeout
        with self.frames:
            while self.seq <= after and time.time() < end:
                self.frames.wait(min(1.0, end - time.time()))
            return (self.seq, self.frame) if self.seq > after else (self.seq, None)

    def view(self):
        return QUALITIES[self.quality]

    def set_quality(self, quality):
        """Low, medium or high for the live view; the stream starts again at the new size and kept for next time."""
        if quality not in QUALITIES:
            raise AndroidError("quality is low, medium or high")
        self.quality = quality
        self.save_view()
        self.stop_stream()
        with self.frames:
            self.frame, self.seq = None, self.seq + 1

    def frame_scale(self):
        """Device pixels per frame pixel, for the tab's taps."""
        if not self.size:
            try:
                self.size = self.size_of_screen()
            except AndroidError:
                return 2.0
        return self.size[0] / self.view()[0]

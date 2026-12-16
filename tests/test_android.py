#!/usr/bin/env python3
"""Studio's Android parts against a fake adb and emulator (tests/fake_android): android.py, the agent's android tool
through a private Studio and the mock gateway, and the /api/android routes. python3 tests/test_android.py"""
import fcntl
import json
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import android                                    # noqa: E402
from eidoloom_sdk import Studio                  # noqa: E402

FAKE = os.path.join(HERE, "fake_android")
passed, failed = 0, []


def check(name, ok, detail=""):
    global passed
    if ok:
        passed += 1
    else:
        failed.append(name)
        print("FAIL", name, str(detail)[:400])


def test_parsing():
    xml = ('<hierarchy><node text="" class="a.FrameLayout" bounds="[0,0][1080,2400]">'
           '<node text="Hello" class="android.widget.TextView" bounds="[0,10][100,50]"/>'
           '<node text="" content-desc="Send" resource-id="app:id/send" class="android.widget.ImageButton" clickable="true" bounds="[10,20][110,120]"/>'
           '<node text="" class="android.view.View" bounds="[0,0][5,5]"/></node></hierarchy>')
    els = android.ui_elements(xml)
    check("ui: only elements with words or a tap", len(els) == 2, els)
    check("ui: bounds and id", els[1]["bounds"] == [10, 20, 110, 120] and els[1]["id"] == "send" and els[1]["clickable"], els)
    text = android.ui_text(els)
    check("ui text: centre to tap", "ImageButton 'Send' tap at 60,70 size 100x100" in text, text)
    check("ui: broken XML gives nothing", android.ui_elements("<hier") == [])
    check("ui text: an empty screen says so", "no text" in android.ui_text([]))
    # a bar drawn after the content covers it (Android 15+ draws apps under the action bar)
    xml = ('<hierarchy><node class="a.FrameLayout" bounds="[0,0][1080,2400]">'
           '<node class="a.LinearLayout" bounds="[0,0][1080,1200]">'
           '<node text="Status" class="android.widget.TextView" bounds="[0,0][1080,100]"/>'
           '<node text="d8" class="android.widget.TextView" clickable="true" bounds="[400,100][540,240]"/>'
           '<node text="d7" class="android.widget.TextView" clickable="true" bounds="[400,240][540,380]"/>'
           '<node text="Tall" class="android.widget.Button" clickable="true" bounds="[0,150][300,400]"/></node>'
           '<node resource-id="android:id/action_bar_container" class="android.widget.FrameLayout" bounds="[0,0][1080,283]">'
           '<node resource-id="android:id/action_bar" class="android.view.ViewGroup" bounds="[0,136][1080,283]"/></node>'
           '</node></hierarchy>')
    els = {e["text"]: e for e in android.ui_elements(xml)}
    check("cover: a square under the action bar is covered", els["d8"]["covered"] == "action_bar_container" and els["d8"]["tap"] is None, els["d8"])
    check("cover: a square whose centre is free is not", not els["d7"]["covered"] and els["d7"]["tap"] == (470, 310), els["d7"])
    check("cover: a button partly under it gets a free point", els["Tall"]["covered"] and els["Tall"]["tap"] and els["Tall"]["tap"][1] >= 283, els["Tall"])
    text = android.ui_text(list(els.values()))
    check("cover: the listing warns and names the bar", text.startswith("3 of these elements lie under action_bar_container") and "insets" in text
          and "'d8' tap at 470,170, HIDDEN under action_bar_container" in text and "(centre under action_bar_container; tap " in text, text)
    check("cover: what covers a point", android.cover_of(list(els.values()), 470, 170) == "action_bar_container" and android.cover_of(list(els.values()), 470, 310) == "")
    check("found_sdk: a folder without the SDK is None", android.found_sdk(tempfile.mkdtemp()) is None)
    avd = tempfile.mkdtemp()
    os.makedirs(os.path.join(avd, android.AVD_NAME + ".avd"))
    open(os.path.join(avd, android.AVD_NAME + ".avd", "config.ini"), "w").write("hw.device.name=pixel_7\ntarget=android-36\n")
    check("device: named from the AVD", android.device_label(avd) == "Pixel 7 · Android 16", android.device_label(avd))
    check("device: none without a config", android.device_label(tempfile.mkdtemp()) == "")
    soft = android.AndroidHub("~/nowhere", tempfile.mkdtemp())
    check("gpu: software by default", soft.gpu_args() == ["-gpu", "swiftshader_indirect"] and soft.card_env() == {})
    pci = tempfile.mkdtemp()
    os.makedirs(os.path.join(pci, "0000:04:00.0"))
    open(os.path.join(pci, "0000:04:00.0", "vendor"), "w").write("0x1002\n")
    open(os.path.join(pci, "0000:04:00.0", "device"), "w").write("0x699f\n")
    old, android.SYS_PCI = android.SYS_PCI, pci
    try:
        card = android.AndroidHub("~/nowhere", tempfile.mkdtemp(), gpu="host", gpu_device="0000:04:00.0")
        env = card.card_env()
    finally:
        android.SYS_PCI = old
    check("gpu: host draws on the named card", card.gpu_args() == ["-gpu", "host"]
          and env == {"DRI_PRIME": "pci-0000_04_00_0", "MESA_VK_DEVICE_SELECT": "1002:699f!"}, env)
    check("gpu: host without a card leaves the choice to the drivers",
          android.AndroidHub("~/nowhere", tempfile.mkdtemp(), gpu="host").card_env() == {})


def test_settle():
    """The elements and the screenshot are read again until the screen holds still, and the reply says when it never did."""
    import types
    import studio as sm
    class Hub:
        def __init__(self, frames):
            self.frames, self.reads = list(frames), 0
        def pixels(self):
            self.reads += 1
            return self.frames.pop(0) if len(self.frames) > 1 else self.frames[0]
        def ui(self):
            return []
        def screenshot(self):
            return b""
        def crashes(self):
            return ""
        def foreground(self):
            return "com.example/.Main"
    run = types.SimpleNamespace(session=None, vision=False, emit=lambda *a, **k: None, pending_pictures=[])
    moving = Hub([b"a", b"b", b"b", b"b"])                  # changes during the first read, then holds still
    out = sm.android_screen(run, moving, "Tapped.")[2]
    check("settle: a screen that stops moving is read again, without a note", moving.reads == 4 and "still changing" not in out, out)
    never = Hub([bytes([i]) for i in range(20)])
    out = sm.android_screen(run, never, "Tapped.")[2]
    check("settle: a screen that never holds still is named", "still changing" in out and never.reads == 2 * sm.ANDROID_SETTLE_TRIES, out)


def test_mdns_list():
    text = ("List of discovered mdns services\nadb-FAKE0-QYZ5x3 (2)\t_adb-tls-connect._tcp\t192.168.1.40:43453\n"
            "adb-FAKE0-QYZ5x3\t_adb-tls-connect._tcp\t192.168.1.41:41887\nstudio-ab12cd _adb-tls-pairing._tcp. 192.168.1.40:40001\n")
    check("mdns: names with spaces (a phone announced again) are read whole",
          android.mdns_list(text) == [{"name": "adb-FAKE0-QYZ5x3 (2)", "type": "_adb-tls-connect._tcp", "address": "192.168.1.40:43453"},
                                      {"name": "adb-FAKE0-QYZ5x3", "type": "_adb-tls-connect._tcp", "address": "192.168.1.41:41887"},
                                      {"name": "studio-ab12cd", "type": "_adb-tls-pairing._tcp", "address": "192.168.1.40:40001"}], android.mdns_list(text))


def test_device_list():
    listed = ("List of devices attached\n192.168.1.40:41887    device product:tokay model:Pixel_9 device:tokay transport_id:4\n"
              "adb-FAKE0PHONE0SERIAL-QYZ5x3._adb-tls-connect._tcp device product:tokay model:Pixel_9 device:tokay transport_id:3\n"
              "adb-OTHER-a._adb-tls-connect._tcp device product:x model:Pixel_8 device:x transport_id:5\n")
    hub = android.AndroidHub("~/nowhere", tempfile.mkdtemp(), fake=FAKE)
    hub.adb_plain = lambda *a, **k: (0, listed)
    check("devices: a phone listed by address and by its mDNS name shows once, by address; another stays",
          [d["serial"] for d in hub.devices()] == ["192.168.1.40:41887", "adb-OTHER-a._adb-tls-connect._tcp"], hub.devices())


def test_hub(state):
    os.environ["FAKE_ANDROID_STATE"] = state
    hub = android.AndroidHub("~/nowhere", tempfile.mkdtemp(), fake=FAKE)
    check("hub: available with the fake", hub.available())
    hub.start()
    check("hub: boots", hub.status()["state"] == "ready", hub.status())
    pkg = hub.install(os.path.join(FAKE, "my-app.apk"))
    check("hub: package from aapt2", pkg == "gr.example.my_app", pkg)
    check("hub: launch finds the launcher activity", hub.launch(pkg) == "gr.example.my_app/.MainActivity")
    check("hub: foreground", hub.foreground() == "gr.example.my_app/.MainActivity", hub.foreground())
    x, y = hub.find("press ME")
    check("hub: find by words, case aside", (x, y) == (540, 361), (x, y))
    try:
        hub.find("nothing like this")
        check("hub: find refuses what is not there", False)
    except android.AndroidError as e:
        check("hub: find refuses what is not there", "nothing on the screen" in str(e))
    hub.tap(x, y)
    hub.type_text("hi there")
    hub.key("back")
    for bad, fn in (("type refuses Greek", lambda: hub.type_text("γεια")), ("key refuses an unknown key", lambda: hub.key("warp"))):
        try:
            fn()
            check(bad, False)
        except android.AndroidError:
            check(bad, True)
    st = json.load(open(state))
    check("hub: tap, text, space and key reached adb", st["taps"] == [[540, 361]] and st["typed"] == ["'hi'", "'there'"] and st["keys"] == ["62", "4"], st)
    check("hub: screenshot is a PNG", hub.screenshot()[:4] == b"\x89PNG")
    seq, data = hub.wait_frame(0, timeout=1)
    check("hub: a first frame without a stream", seq >= 1 and data[:4] == b"\x89PNG", seq)
    hub.stop()
    check("hub: stopped", hub.status()["state"] == "off" and not hub.running(), hub.status())


def test_studio(state):
    os.environ["FAKE_ANDROID_STATE"] = state
    if os.path.exists(state):
        os.remove(state)
    os.environ["STUDIO_ANDROID_FAKE"] = FAKE
    os.environ["PATH"] = FAKE + os.pathsep + os.environ["PATH"]      # its fake docker, for the Android sandbox
    work = tempfile.mkdtemp(prefix="android-test-")
    folder = os.path.join(work, "app")
    os.makedirs(folder)
    for name in ("app.apk", "crashy.apk"):
        open(os.path.join(folder, name), "wb").write(b"PK fake")
    port = 8873
    mock = subprocess.Popen([sys.executable, os.path.join(ROOT, "mock_gateway.py"), str(port)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.8)
    try:
        with Studio.private(f"http://127.0.0.1:{port}", folders=[work], data_dir=os.path.join(work, "data"),
                            features={"android": True, "energy_log": False}) as st:
            ws = st.open_folder(folder)
            check("route: status", st.call("GET", "/api/android/status")["available"] is True)
            try:
                st.call("GET", "/api/android/screenshot")
                check("route: no screenshot while stopped", False)
            except Exception as e:
                check("route: no screenshot while stopped", "409" in str(getattr(e, "status", "")) or "not running" in str(e), e)
            models = st.models()
            blind = next(m["name"] for m in models if not m.get("vision") and m.get("tools") is not False)
            events = []
            st.send(ws, "tap the android button", blind).wait(on_event=events.append)
            first = next((e for e in events if e.get("type") == "tool_result"), {})
            check("tool: a model that cannot see gets no android", first.get("ok") is False and "android" in json.dumps(first), first)
            model = next(m["name"] for m in models if m.get("vision") and m.get("tools") is not False)     # a model that sees
            events = []
            res = st.send(ws, "tap the android button", model).wait(on_event=events.append)
            results = [e for e in events if e.get("type") == "tool_result"]
            check("tool: install and tap ran", [r.get("ok") for r in results[:2]] == [True, True], [(r.get("summary"), r.get("ok")) for r in results])
            check("tool: the model reads the screen", "Button 'Press me' tap at 540,361" in res["summary"] and "Pressed 1 times" in res["summary"]
                  and "Tapped 'press me' at 540,361" in res["summary"], res["summary"])
            import urllib.request
            got = urllib.request.urlopen(urllib.request.Request(st.url + "/api/android/screenshot", headers={"Cookie": st.cookie}), timeout=30)
            check("route: a full-size screenshot to save", got.read()[:4] == b"\x89PNG" and "attachment" in (got.headers.get("Content-Disposition") or ""), dict(got.headers))
            check("tool: the chat opens the Android tab once", sum(e.get("type") == "open_android" for e in events) == 1)
            check("tool: a screen event per look", sum(e.get("type") == "android_view" for e in events) == 2)
            # without auto-run, install asks and says where the app runs
            events = []
            res = st.send(ws, "tap the android button", model, auto_commands=False).wait(on_event=events.append)
            cards = [e for e in events if e.get("type") == "approval"]
            check("tool: install asks without auto-run", cards and "android install app.apk" in (cards[0].get("command") or "") and "10.0.2.2" in cards[0].get("command", ""), cards[:1])
            check("tool: a rejected install is not done", any("rejected android install" in str(e.get("output") or e.get("text") or "") or e.get("summary") == "Not done"
                                                            for e in events if e.get("type") == "tool_result"), [e.get("summary") for e in events if e.get("type") == "tool_result"])
            # a crash: the result is not ok, the chat says so
            events = []
            res = st.send(ws, "tap the android button, it may crash", model).wait(on_event=events.append)
            first = next(e for e in events if e.get("type") == "tool_result")
            check("tool: a crash is not ok and shown", first.get("ok") is False and first.get("summary", "").startswith("crashed"), first)
            check("tool: android_view says crashed", any(e.get("type") == "android_view" and e.get("crashed") for e in events))
            # routes the tab uses
            frame = st.call("GET", "/api/android/frame?after=0&now=1")
            check("route: frame", frame.get("state") == "ready" and frame.get("data") and frame.get("mime") == "image/png", {k: frame.get(k) for k in ("state", "seq", "mime")})
            st.call("POST", "/api/android/input", {"events": [{"type": "tap", "x": 10, "y": 20}, {"type": "key", "key": "home"}]})
            sj = json.load(open(state))
            check("route: input reaches the phone", sj["taps"][-1] == [10, 20] and sj["keys"][-1] == "3", sj)
            for body, why in (({"events": [{"type": "fly"}]}, "unknown event"), ({"events": []}, "no events")):
                try:
                    st.call("POST", "/api/android/input", body)
                    check("route: input refuses " + why, False)
                except Exception as e:                       # StudioError 400
                    check("route: input refuses " + why, "400" in str(getattr(e, "status", "")) or "400" in str(e), e)
            out = st.call("POST", "/api/android/device", {"action": "quality", "quality": "low"})
            frame = st.call("GET", "/api/android/frame?after=0&now=1")
            check("route: the view's quality is kept and changes the frames' scale", out.get("quality") == "low" and abs(frame.get("scale", 0) - 1080 / 360) < 0.01,
                  (out.get("quality"), frame.get("scale")))
            check("route: and it is remembered", json.load(open(os.path.join(work, "data", "data", "android", "view.json")))["quality"] == "low")
            try:
                st.call("POST", "/api/android/device", {"action": "quality", "quality": "ultra"})
                check("route: an unknown quality is refused", False)
            except Exception as e:
                check("route: an unknown quality is refused", "low, medium or high" in str(e), e)
            st.call("POST", "/api/android/device", {"action": "quality", "quality": "medium"})
            shape_tests(st, ws, model, state, folder)
            phone_tests(st, ws, model, state)
            out = st.call("POST", "/api/android/power", {"action": "stop"})
            check("route: power stop", out["state"] == "off", out)
            try:
                st.call("POST", "/api/android/input", {"events": [{"type": "tap", "x": 1, "y": 1}]})
                check("route: input refused while stopped", False)
            except Exception as e:
                check("route: input refused while stopped", "409" in str(getattr(e, "status", "")) or "409" in str(e), e)
            sandbox_tests(st, model, state, work)
    finally:
        mock.terminate()


def sandbox_tests(st, model, state, work):
    """A folder on the Sandbox's Android image: its own emulator inside its container (a fake docker here), the APK
    passed by its path there, /dev/kvm given to that container only, and no phones."""
    folder = os.path.join(work, "droid")
    os.makedirs(folder)
    open(os.path.join(folder, "app.apk"), "wb").write(b"PK fake")
    ws = st.open_folder(folder)
    image = st.call("GET", "/api/config")["android_image"]
    out = st.call("POST", "/api/workspace/sandbox", {"ws": ws, "enabled": True, "image": image, "network": "off"})
    check("sandbox: the folder chooses the Android image", out["workspace"]["sandbox_image"] == image and out["workspace"]["sandbox"] is True, out)
    boxes = json.load(open(state + ".docker.json"))["containers"]
    box = next(v for k, v in boxes.items() if k.endswith(ws))
    has_kvm = os.path.exists("/dev/kvm")
    check("sandbox: its container gets /dev/kvm" if has_kvm else "sandbox: no /dev/kvm here, so none is passed",
          ("/dev/kvm" in box["args"]) == has_kvm, box["args"])
    status = st.call("GET", f"/api/android/status?ws={ws}")
    check("sandbox: the tab's status is the folder's own emulator", status.get("sandboxed") is True and status.get("phones") == [], status)
    try:
        st.call("POST", "/api/android/device", {"ws": ws, "action": "pair", "address": "192.168.1.20:37099", "code": "123456"})
        check("sandbox: no phones from a sandboxed folder", False)
    except Exception as e:
        check("sandbox: no phones from a sandboxed folder", "own emulator only" in str(e), e)
    events = []
    res = st.send(ws, "tap the android button", model, auto_commands=False).wait(on_approval=lambda ev: "accept", on_event=events.append)
    cards = [e for e in events if e.get("type") == "approval"]
    check("sandbox: install asks without auto-run and says the app stays in the folder's container",
          cards and "its sandbox container" in (cards[0].get("command") or "") and "this machine's own services" not in (cards[0].get("command") or ""), cards[:1])
    results = [e for e in events if e.get("type") == "tool_result"]
    check("sandbox: install and tap ran inside the container", [r.get("ok") for r in results[:2]] == [True, True], [(r.get("summary"), r.get("ok")) for r in results])
    log = json.load(open(state + ".docker.json"))["log"]
    check("sandbox: the emulator and adb ran through docker exec", any(l[:1] == ["exec"] for l in log), log[-5:])
    sj = json.load(open(state))
    check("sandbox: the APK went in by its path in the container", "Pressed 1 times" in res["summary"] or sj.get("installed"), sj.get("installed"))
    out = st.call("POST", "/api/android/power", {"ws": ws, "action": "stop"})
    check("sandbox: stopping its emulator", out["state"] == "off", out)
    users_apart(st, ws)


def users_apart(st, admin_ws):
    """Two users, each with a folder on the Android image: neither reaches the other's emulator (status, screen, input,
    power, settings) nor the machine's own, through any route."""
    from eidoloom_sdk import Studio as Client
    people = {}
    for name in ("ana", "ben"):
        token = st.call("POST", "/api/admin/invites", {"role": "user"})["token"]
        c = Client(st.url)
        c.call("POST", "/api/auth/signup", {"token": token, "username": name, "password": name + " password 123"})
        home = c.call("GET", "/api/config")["workspace_roots"][0]
        os.makedirs(os.path.join(home, "phoneapp"), exist_ok=True)
        ws = c.open_folder(os.path.join(home, "phoneapp"))
        image = c.call("GET", "/api/config")["android_image"]
        c.call("POST", "/api/workspace/sandbox", {"ws": ws, "enabled": True, "image": image, "network": "off"})
        people[name] = (c, ws)
    (ana, ana_ws), (ben, ben_ws) = people["ana"], people["ben"]
    check("users: each reaches their own folder's emulator", ana.call("GET", f"/api/android/status?ws={ana_ws}")["sandboxed"] is True
          and ben.call("GET", f"/api/android/status?ws={ben_ws}")["sandboxed"] is True)
    tries = [("GET", f"/api/android/status?ws={ana_ws}", None), ("GET", f"/api/android/frame?ws={ana_ws}&after=0&now=1", None),
             ("GET", f"/api/android/screenshot?ws={ana_ws}", None),
             ("POST", "/api/android/input", {"ws": ana_ws, "events": [{"type": "tap", "x": 1, "y": 1}]}),
             ("POST", "/api/android/power", {"ws": ana_ws, "action": "start"}),
             ("POST", "/api/android/device", {"ws": ana_ws, "action": "location", "lat": 1, "lon": 1}),
             ("POST", "/api/android/device", {"ws": admin_ws, "action": "rotate"}),
             ("GET", "/api/android/status", None), ("POST", "/api/android/input", {"events": [{"type": "key", "key": "home"}]})]
    refused = []
    for method, path, body in tries:
        try:
            ben.call(method, path, body)
            refused.append((path, "answered"))
        except Exception as e:
            code = str(getattr(e, "status", ""))
            refused.append((path, code if code in ("403", "404") else "other " + code + " " + str(e)[:80]))
    check("users: another user's emulator, an admin's folder and the machine's emulator are refused by every route",
          all(r[1] in ("403", "404") for r in refused), refused)


def shape_tests(st, ws, model, state, folder):
    """Turning the screen, the emulator's GPS position (a point, a route, a GPX file) and its devices (a tablet's screen
    size on the same device, or another device), by the agent and by the tab."""
    open(os.path.join(folder, "walk.gpx"), "w").write(
        '<?xml version="1.0"?><gpx xmlns="http://www.topografix.com/GPX/1/1"><trk><trkseg>'
        '<trkpt lat="40.6264" lon="22.9484"/><trkpt lat="40.6274" lon="22.9484"/><trkpt lat="40.6274" lon="22.9500"/>'
        '</trkseg></trk></gpx>')
    events = []
    res = st.send(ws, "turn and move the android app", model).wait(on_event=events.append)
    parts = res["summary"].split(" || ")
    sj = json.load(open(state))
    check("tool: rotate turns the screen to landscape", len(parts) == 5 and "now landscape" in parts[0] and "(2400x1080)" in parts[0]
          and sj.get("user_rotation") == "1" and sj.get("accelerometer_rotation") == "0", parts[:1])
    check("tool: location sets the emulator's GPS position", "40.626400, 22.948400" in parts[1] and [40.6264, 22.9484] in sj.get("geo", []), parts[1:2])
    check("tool: a GPX file moves it along the track", "along 3 points" in parts[2] and "36 km/h" in parts[2], parts[2:3])
    check("tool: a size makes the same device a tablet's screen, turned as before", "1600x2560 pixels at 320 dpi" in parts[3]
          and sj.get("wm_size") == "1600x2560" and sj.get("wm_density") == "320" and "(2560x1600)" in parts[3], parts[3:4])
    check("tool: a profile restarts the emulator as that device and says to install again", "Pixel Tablet" in parts[4] and "install the app again" in parts[4]
          and open(state + ".avd").read().strip() == "studio-36-tablet", parts[4:5])
    status = st.call("GET", "/api/android/status")
    check("route: status names the device and lists the others", status["profile"] == "tablet" and status["screen"][0] > status["screen"][1] and [p[0] for p in status["profiles"]] == ["phone", "small", "tablet", "fold"]
          and status["screen_size"] == "" and status["location"] is None, {k: status.get(k) for k in ("profile", "screen_size", "location")})
    check("route: and the choice is remembered", json.load(open(os.path.join(os.path.dirname(folder), "data", "data", "android", "view.json")))["device"] == "tablet")
    n = len(json.load(open(state))["geo"])
    out = st.call("POST", "/api/android/device", {"action": "location", "route": [[40.6264, 22.9484], [40.6274, 22.9484], [40.6274, 22.95]], "speed_kmh": 300})
    check("route: a route moves the position", out["moving"] is True, out.get("moving"))
    time.sleep(4.5)
    geo = json.load(open(state))["geo"][n:]
    check("route: once a second along the route, ending on its last point", len(geo) >= 4 and geo[-1] == [40.6274, 22.95]
          and st.call("GET", "/api/android/status")["moving"] is False, geo)
    st.call("POST", "/api/android/device", {"action": "location", "lat": 37.9755, "lon": 23.7348})
    out = st.call("POST", "/api/android/device", {"action": "rotate", "orientation": "turn"})
    sj = json.load(open(state))
    check("route: the tab sets a position and turns the screen", sj["geo"][-1] == [37.9755, 23.7348] and out["location"] == [37.9755, 23.7348], out.get("location"))
    for body, why in (({"action": "location", "lat": 91, "lon": 0}, "a latitude past 90"), ({"action": "profile", "profile": "watch"}, "an unknown device"),
                      ({"action": "screen", "size": "99x99"}, "a tiny screen")):
        try:
            st.call("POST", "/api/android/device", body)
            check("route: refuses " + why, False)
        except Exception as e:
            check("route: refuses " + why, "400" in str(getattr(e, "status", "")) or "400" in str(e), e)
    out = st.call("POST", "/api/android/device", {"action": "profile", "profile": "phone"})
    time.sleep(1.5)
    sj = json.load(open(state)); before = (sj.get("wm_size"), sj.get("wm_density"))
    for body, why in (({"action": "screen", "size": "1600x2560", "density": 9999}, "a density out of range"),
                      ({"action": "screen", "size": "1600x2560", "density": "lots"}, "a density that is not a number")):
        try:
            st.call("POST", "/api/android/device", body)
            check("route: refuses " + why, False)
        except Exception as e:
            sj = json.load(open(state))
            check("route: refuses " + why + ", and changes neither the size nor the density", ("400" in str(getattr(e, "status", "")) or "400" in str(e))
                  and (sj.get("wm_size"), sj.get("wm_density")) == before, (e, (sj.get("wm_size"), sj.get("wm_density"))))
    # a step that fails after another worked: wm size done, wm density refused by the device (fault injected in the fake
    # adb); the size goes back to what it was, with an override before it and without
    def fault(*cmds):
        with open(state + ".lock", "a") as lk:
            fcntl.flock(lk, fcntl.LOCK_EX)
            sj = json.load(open(state)); sj["fail_on"] = list(cmds); json.dump(sj, open(state, "w"))
    def screen(body):
        try:
            st.call("POST", "/api/android/device", dict(body, action="screen"))
            return None
        except Exception as e:
            return str(e)
    for start in ("", "1200x1920"):
        st.call("POST", "/api/android/device", {"action": "screen", "size": start, "density": 300 if start else 0})
        sj = json.load(open(state)); before = (sj.get("wm_size") or "", sj.get("wm_density") or "")
        fault("shell wm density 320")
        err = screen({"size": "1600x2560", "density": 320})
        sj = json.load(open(state))
        check(f"route: wm density failing after wm size worked puts the size back ({'an override' if start else 'the device own'} before)",
              err and "wm density failed" in err and "put back" in err and (sj.get("wm_size") or "", sj.get("wm_density") or "") == before
              and not sj.get("fail_on"), (err, sj.get("wm_size"), sj.get("wm_density"), before))
    fault("shell wm density reset")
    err = screen({"size": ""})
    sj = json.load(open(state))
    check("route: a reset whose density step fails puts the size override back too", err and "put back" in err
          and (sj.get("wm_size"), sj.get("wm_density")) == ("1200x1920", "300"), (err, sj.get("wm_size"), sj.get("wm_density")))
    fault("shell wm density 320", "shell wm size 1200x1920")
    err = screen({"size": "1600x2560", "density": 320})
    check("route: when putting back fails too, the answer says the screen may be half changed", err and "half changed" in err, err)
    fault()
    st.call("POST", "/api/android/device", {"action": "screen", "size": ""})
    sj = json.load(open(state))
    check("route: a reset afterwards clears both", (sj.get("wm_size") or "", sj.get("wm_density") or "") == ("", ""), (sj.get("wm_size"), sj.get("wm_density")))
    route = [[40.6264, 22.9484], [40.6274, 22.9484]]
    for speed in ("fast", float("nan"), float("inf"), -5, True):
        try:
            st.call("POST", "/api/android/device", {"action": "location", "route": route, "speed_kmh": speed})
            check(f"route: refuses the speed {speed!r}", False)
        except Exception as e:
            check(f"route: refuses the speed {speed!r} as a bad request", "400" in str(getattr(e, "status", "")) or "400" in str(e), e)
    for bad, why in (([[40.6, 22.9]], "one point"), ([[40.6, 22.9], "x"], "a point that is not a pair"), ("north", "a route that is not a list"),
                     ([[40.6, 22.9]] * 5001, "too many points"), ([[float("nan"), 22.9], [40.6, 22.9]], "a NaN latitude")):
        try:
            st.call("POST", "/api/android/device", {"action": "location", "route": bad, "speed_kmh": 5})
            check("route: refuses " + why, False)
        except Exception as e:
            check("route: refuses " + why + " as a bad request", "400" in str(getattr(e, "status", "")) or "400" in str(e), e)
    check("route: back to the phone device", out["profile"] == "phone" and open(state + ".avd").read().strip() == "studio-36", out.get("profile"))
    check("route: and the tab draws a phone again at once, before any frame of it", out.get("screen") == [1080, 2400], out.get("screen"))
    sj = json.load(open(state)); sj["user_rotation"] = "0"; sj["wm_size"] = ""; json.dump(sj, open(state, "w"))


def phone_tests(st, ws, model, state):
    """A real phone over Wireless debugging: pairing (the code on adb's standard input), connecting, the agent's installs
    that always ask, and its looks and taps only while its own app is in front."""
    address = "192.168.1.20:41543"
    for body, why in (({"action": "pair", "address": "192.168.1.20:37099", "code": "999999"}, "a wrong code"),
                      ({"action": "pair", "address": "nowhere", "code": "123456"}, "a bad address"),
                      ({"action": "connect", "address": address}, "a phone not paired")):
        try:
            st.call("POST", "/api/android/device", body)
            check("phone: refuses " + why, False)
        except Exception as e:
            check("phone: refuses " + why, "400" in str(getattr(e, "status", "")) or "400" in str(e), e)
    st.call("POST", "/api/android/device", {"action": "pair", "address": "192.168.1.20:37099", "code": "123456"})
    sj = json.load(open(state)); sj["offline_calls"] = 3; json.dump(sj, open(state, "w"))   # offline for a moment, as a real one
    out = st.call("POST", "/api/android/device", {"action": "connect", "address": address})
    check("phone: connecting makes it the device (also when it is listed offline for a moment first)", out.get("target") == "phone" and out.get("serial") == address and out.get("state") == "ready"
          and out.get("device") == "Pixel 7" and [p["serial"] for p in out.get("phones", [])] == [address], out)
    events, cards = [], []

    def answer(ev):
        cards.append(ev)
        return "accept"
    st.send(ws, "tap the android button", model).wait(on_approval=answer, on_event=events.append)   # auto-run on
    sj = json.load(open(state))
    check("phone: install asks even with auto-run, naming the phone", len(cards) == 1 and cards[0].get("must_ask") is True
          and "own phone" in (cards[0].get("command") or "") and "Pixel 7" in (cards[0].get("command") or ""), cards)
    check("phone: launching clears no log on the phone, and crashes are read for the app's uid since it started",
          not any("-c" in a for a in sj.get("logcat_args", [])[-4:]) and any("--uid=10123" in a and "1797330000.123" in a for a in sj.get("logcat_args", [])[-4:]),
          sj.get("logcat_args", [])[-4:])
    check("phone: the app went to the phone and the tap too", sj["installed_on"][-1] == address and sj["tapped_on"][-1] == address, sj)
    results = [e for e in events if e.get("type") == "tool_result"]
    check("phone: the screen says it is the phone", any("On screen of the phone" in str(r.get("output", "")) for r in results), [r.get("summary") for r in results])
    sj = json.load(open(state)); sj["tap_leaves"] = True; json.dump(sj, open(state, "w"))
    events = []
    st.send(ws, "tap the android button", model).wait(on_approval=lambda ev: "accept", on_event=events.append)
    tap = [e for e in events if e.get("type") == "tool_result"][1:2]
    check("phone: a tap that leaves the app does not hand over the screen it left for", tap and tap[0].get("summary") == "Not your app"
          and "Press me" not in tap[0].get("output", "") and "com.miui.home" in tap[0].get("output", ""), tap)
    sj = json.load(open(state)); sj["tap_leaves"] = False; json.dump(sj, open(state, "w"))
    events = []
    st.send(ws, "look at the android screen", model).wait(on_approval=lambda ev: "accept", on_event=events.append)
    first = next((e for e in events if e.get("type") == "tool_result"), {})
    check("phone: a look with no app of this run is refused", first.get("ok") is False and first.get("summary") == "Not your app"
          and "rest of the phone" in first.get("output", ""), first)
    check("phone: and the guard says so", any(e.get("type") == "guard_blocked" and e.get("case") == "phone_other_app" for e in events))
    events = []
    st.send(ws, "tap the android button", model).wait(on_approval=lambda ev: "reject", on_event=events.append)
    first = next((e for e in events if e.get("type") == "tool_result"), {})
    check("phone: a refused install is not done", first.get("summary") == "Not done", first)
    events, cards = [], []
    st.send(ws, "list the phone's packages", model).wait(on_approval=lambda ev: (cards.append(ev), "reject")[1], on_event=events.append)
    check("phone: an adb command asks even with auto-run while a phone is connected", len(cards) == 1 and cards[0].get("must_ask") is True
          and "own phone" in json.dumps(cards[0]), cards)
    # pairing by QR code: Studio makes the code, the phone (here the test) announces the name by mDNS, Studio pairs and connects
    qr = st.call("POST", "/api/android/device", {"action": "qr"})
    check("qr: a code for Wireless debugging", qr["text"].startswith("WIFI:T:ADB;S:" + qr["name"] + ";P:") and qr["name"].startswith("studio-"), qr)
    poll = st.call("POST", "/api/android/device", {"action": "qr_poll", "name": qr["name"]})
    check("qr: waiting until the phone scans it", poll["qr"]["state"] == "waiting" and "password" not in poll["qr"], poll["qr"])
    password = qr["text"].split(";P:")[1].rstrip(";")
    sj = json.load(open(state))
    sj["mdns"] = [[qr["name"], "_adb-tls-pairing._tcp", "192.168.1.30:40001"], ["adb-FAKE1-abc", "_adb-tls-connect._tcp", "192.168.1.30:40002"]]
    sj["mdns_password"] = password
    json.dump(sj, open(state, "w"))
    steps = []
    for _ in range(40):
        poll = st.call("POST", "/api/android/device", {"action": "qr_poll", "name": qr["name"]})
        steps.append(poll["qr"]["state"])
        if poll["qr"]["state"] in ("connected", "failed"):
            break
        time.sleep(0.25)
    check("qr: the steps show while it pairs and connects (each poll answers at once)", steps[0] in ("pairing", "connecting") and "elapsed" in poll["qr"], steps)
    check("qr: once the phone announces itself, Studio pairs, connects and chooses it", poll["qr"]["state"] == "connected"
          and poll.get("serial") == "192.168.1.30:40002" and poll.get("target") == "phone", poll)
    try:
        st.call("POST", "/api/android/device", {"action": "qr_poll", "name": "studio-other"})
        check("qr: an old code is refused", False)
    except Exception as e:
        check("qr: an old code is refused", "no longer the current one" in str(e), e)
    st.call("POST", "/api/android/device", {"action": "disconnect", "serial": "192.168.1.30:40002"})
    out = st.call("POST", "/api/android/device", {"action": "use", "serial": ""})
    check("phone: back to the emulator", out.get("target") == "emulator" and out.get("serial") == "emulator-5580", out)
    out = st.call("POST", "/api/android/device", {"action": "disconnect", "serial": address})
    check("phone: disconnected", out.get("phones") == [], out)
    cards = []
    st.send(ws, "list the phone's packages", model).wait(on_approval=lambda ev: (cards.append(ev), "accept")[1])
    check("phone: with no phone connected, adb runs as before under auto-run", cards == [], cards)
    try:
        st.call("POST", "/api/android/device", {"action": "use", "serial": address})
        check("phone: a phone that is gone cannot be chosen", False)
    except Exception as e:
        check("phone: a phone that is gone cannot be chosen", "not connected" in str(e), e)


def test_image_updates():
    """Updates and the Android image (2026-12-16): the image carries the SDK it was built from; a changed SDK offers a
    rebuild, which keeps the earlier image, tries the new one and puts the earlier back when the build or the try
    fails; idle Android sandboxes are made again from it, busy ones are left. With the fake docker, in process."""
    print("Updates: the Android image follows the SDK")
    tmp = tempfile.mkdtemp()
    home = os.path.join(tmp, "android")
    for rel, text in (("sdk/platform-tools/adb", ""), ("sdk/emulator/emulator", ""), ("avd/studio-36.ini", ""), ("jdk/release", "JAVA_VERSION=17"),
                      ("sdk/platforms/android-36/package.xml", "<revision>3</revision>"), ("gradle-9.9.4/bin/gradle", "")):
        os.makedirs(os.path.dirname(os.path.join(home, rel)), exist_ok=True)
        open(os.path.join(home, rel), "w").write(text)
    state = os.path.join(tmp, "state.json")
    dstate = state + ".docker.json"

    def fake(**change):
        st = json.load(open(dstate)) if os.path.exists(dstate) else {"containers": {}, "log": []}
        st.update(change)
        json.dump(st, open(dstate, "w"))
        return st
    fake(images={"strata-sandbox:universal": {"id": "sha256:base1", "created": "2026-12-01"},
                 "strata-sandbox:android": {"id": "sha256:old", "created": "2026-12-15T09:00:00Z"}})
    saved_env = {k: os.environ.get(k) for k in ("PATH", "FAKE_ANDROID_STATE")}
    os.environ["PATH"] = os.path.join(ROOT, "tests", "fake_android") + os.pathsep + os.environ["PATH"]
    os.environ["FAKE_ANDROID_STATE"] = state
    import types, threading
    import studio as sm
    import updates
    saved_app = getattr(sm, "APP", None)
    sm.APP = types.SimpleNamespace(cfg=dict(sm.DEFAULT_CONFIG, android_dir=home), data_dir=os.path.join(tmp, "data"), lock=threading.RLock(),
                                   runs={}, terminals={}, workspaces={})
    try:
        os.makedirs(sm.APP.data_dir)
        u = updates.Updates(sm.APP.data_dir, ROOT, {"busy": lambda: None, "android_image_state": sm.android_image_state,
                                                    "android_image_rebuild": sm.android_image_rebuild, "android_image_restore": sm.android_image_restore})
        item = u.items["android-image"]
        found = u.check_androidimage(item)
        check("an image built before the label is offered a rebuild, and says why", found["available"] and "before Studio recorded" in found["detail"], found)
        fake(containers={"strata-sandbox-idle": {"work": tmp, "args": [], "image": "strata-sandbox:android"},
                         "strata-sandbox-busy": {"work": tmp, "args": [], "image": "strata-sandbox:android"},
                         "strata-sandbox-plain": {"work": tmp, "args": [], "image": "strata-sandbox:universal"}})
        sm.APP.terminals = {"t1": types.SimpleNamespace(ws_id="busy")}
        message = u.update_androidimage(item)
        st = fake()
        check("the rebuild keeps the earlier image as -prev and labels the new one with the SDK",
              st["images"]["strata-sandbox:android-prev"]["id"] == "sha256:old" and st["images"]["strata-sandbox:android"]["label"], st["images"])
        check("an idle Android sandbox is made again from it; one with a terminal open and a universal one are left",
              set(st["containers"]) == {"strata-sandbox-busy", "strata-sandbox-plain"} and "1 idle" in message and "1 in use" in message, (message, list(st["containers"])))
        found = u.check_androidimage(item)
        check("then the same SDK: nothing offered", not found["available"] and found["latest"] == "same SDK", found)
        open(os.path.join(home, "sdk", "platforms", "android-36", "package.xml"), "w").write("<revision>4</revision>")
        found = u.check_androidimage(item)
        check("an SDK package updated in Tools & setup: a rebuild is offered", found["available"] and found["latest"] == "the SDK changed", found)
        u.update_androidimage(item)
        fake(images=dict(fake()["images"], **{"strata-sandbox:universal": {"id": "sha256:base2", "created": "2026-12-16"}}))
        found = u.check_androidimage(item)
        check("a rebuilt sandbox image (the base) offers a rebuild too", found["available"], found)
        built = fake()["images"]["strata-sandbox:android"]
        fake(fail_test=True)
        try:
            u.update_androidimage(item)
            check("a rebuilt image that fails its try is not kept", False)
        except Exception as e:
            st = fake(fail_test=False)
            check("a rebuilt image that fails its try is not kept: the earlier one is back and the reason given",
                  st["images"]["strata-sandbox:android"] == built and "put back" in str(e), (str(e), st["images"]["strata-sandbox:android"]))
        fake(fail_build=True)
        try:
            u.update_androidimage(item)
            check("a failed build leaves the earlier image", False)
        except Exception as e:
            st = fake(fail_build=False)
            check("a failed build leaves the earlier image in place", st["images"]["strata-sandbox:android"] == built and "put back" in str(e), str(e))
        u.update_androidimage(item)
        rebuilt = fake()["images"]["strata-sandbox:android"]
        message = u.rollback_androidimage(item, {})
        check("rolling back puts the image of before the rebuild back", fake()["images"]["strata-sandbox:android"] == built and rebuilt != built, message)
        fake(images={k: v for k, v in fake()["images"].items() if k != "strata-sandbox:android"})
        check("no Android image built here: Updates lists it as not installed", u.absent(item))
    finally:
        sm.APP = saved_app
        for k, v in saved_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


if __name__ == "__main__":
    test_image_updates()
    state = os.path.join(tempfile.mkdtemp(), "state.json")
    test_parsing()
    test_settle()
    test_mdns_list()
    test_device_list()
    test_hub(state)
    test_studio(state)
    print(f"{passed} passed, {len(failed)} failed" + ("" if not failed else ": " + ", ".join(failed)))
    sys.exit(1 if failed else 0)

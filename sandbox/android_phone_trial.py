"""Live trial: a seeing model installs and uses an app on the user's real phone through a private Studio.
Usage: python3 sandbox/android_phone_trial.py SERIAL FOLDER [MODEL]  (FOLDER/project holds the chess app with its debug APK built;
MODEL a model that can see, quartz:strata by default)."""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from eidoloom_sdk import Studio
SERIAL = sys.argv[1] if len(sys.argv) > 1 else ""      # the phone's adb serial (adb devices)
WORK = os.path.abspath(sys.argv[2]) if len(sys.argv) > 2 else os.path.expanduser("~/Projects/android-phone-" + time.strftime("%Y%m%d"))
OUT = os.path.join(WORK, "trial")
os.makedirs(OUT, exist_ok=True)
PROMPT = ("The chess app in this folder is already built: its debug APK is app/build/outputs/apk/debug/app-debug.apk "
          "(do not rebuild it). Install it on the Android device, start a new game, and play White's opening move "
          "e2 to e4 by tapping the pawn and then its square. Then play Black's reply e7 to e5 the same way. "
          "Tell me what the screen shows afterwards and whether both moves were made.")
log = open(os.path.join(OUT, "events.jsonl"), "w")
with Studio.private("http://127.0.0.1:8787", folders=[WORK], data_dir=os.path.join(OUT, "studio"),
                    features={"android": True, "energy_log": False, "android_dir": "~/.local/opt/android"}) as st:
    ws = st.open_folder(os.path.join(WORK, "project"))
    d = st.call("POST", "/api/android/device", {"action": "use", "serial": SERIAL})
    print("device:", d.get("device"), d.get("state"), flush=True)
    cards = []
    def on_event(ev):
        log.write(json.dumps(ev, ensure_ascii=False, default=str)[:4000] + "\n"); log.flush()
        if ev.get("type") == "tool_call":
            print(time.strftime("%H:%M:%S"), "call", ev.get("name"), json.dumps(ev.get("args"), ensure_ascii=False)[:160], flush=True)
        elif ev.get("type") == "tool_result":
            print("   ->", ev.get("ok"), (ev.get("summary") or "")[:160], flush=True)
        elif ev.get("type", "").startswith("guard_"):
            print("   guard", ev.get("type"), ev.get("guard"), ev.get("case"), flush=True)
    def on_approval(ev):
        cards.append(ev); print("CARD must_ask=%s: %s" % (ev.get("must_ask"), (ev.get("command") or ev.get("path") or "")[:200]), flush=True)
        return "accept"
    t0 = time.time()
    res = st.send(ws, PROMPT, sys.argv[3] if len(sys.argv) > 3 else "quartz:strata").wait(on_approval=on_approval, on_event=on_event, minutes=40)
    print("\nDONE in %.1f min" % ((time.time() - t0) / 60), flush=True)
    print("SUMMARY:", res.get("summary"), flush=True)
    json.dump({"cards": cards, "result": res, "minutes": (time.time() - t0) / 60}, open(os.path.join(OUT, "result.json"), "w"), ensure_ascii=False, default=str, indent=1)

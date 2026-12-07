"""This machine, read by Studio itself (2026-12-07, the user's request: the Ollama Manager's machine view inside Studio, so
Studio shows it with any model server, or none): every graphics card (memory, load, power, temperatures, which one drives
the screen and which computes), the processor (load, temperature, package power), memory, swap and the kernel's own stall
measures, one pressure score, and the energy the cards used with its cost.

Read from /sys and /proc with the standard library (AMD and Intel cards through the drm and hwmon files, NVIDIA through
nvidia-smi when it is there). The pressure score is the Manager's: max(memory, thermal, 35 % compute + 40 % memory + 25 %
thermal), each part rising between a level where it starts to matter and one where it is critical. Energy is sampled every
10 s into a SQLite table of minutes (the Manager's own layout, so its history can be taken over once), kept two years.

STUDIO_SYS_ROOT puts a folder in front of /sys and /proc (the tests' fake machine).
"""
import glob
import json
import os
import re
import shutil
import sqlite3
import subprocess
import threading
import time

ROOT = os.environ.get("STUDIO_SYS_ROOT", "")
SAMPLE_S = 10
KEEP_DAYS = 730
STATE = {"cpu": None, "swap": None, "pkg": None, "names": {}, "nvidia": (0, []), "rates": {}}
MIN_SPAN = {"cpu": 1.0, "swap": 5.0, "pkg": 1.0}     # several readers at once (the dashboard, this view, the energy log) must not
                                                      # make a rate from a few milliseconds: a swapped page then read as thousands a second
LOCK = threading.Lock()


def p(path):
    return ROOT + path


def text(path):
    try:
        with open(p(path)) as fh:
            return fh.read().strip()
    except OSError:
        return ""


def number(path):
    try:
        return float(text(path) or 0)
    except ValueError:
        return 0.0


def listdir(path):
    try:
        return sorted(os.listdir(p(path)))
    except OSError:
        return []


# ---------------------------------------------------------------- graphics cards

KNOWN = {"0x744c": "AMD Radeon RX 7900 XTX", "0x699f": "AMD Radeon RX 550", "0x73bf": "AMD Radeon RX 6900 XT",
         "0x73df": "AMD Radeon RX 6700 XT", "0x7480": "AMD Radeon RX 7600"}
VENDORS = {"0x1002": "AMD", "0x10de": "NVIDIA", "0x8086": "Intel"}


def card_name(device, pci, vendor, device_id):
    """The card's product name: the driver's file, lspci's name in brackets (asked once per card), or a known id."""
    name = text(device + "/product_name")
    if name:
        return name
    if pci in STATE["names"]:
        return STATE["names"][pci]
    found = KNOWN.get(device_id, "")
    if not found and shutil.which("lspci") and not ROOT:
        try:
            out = subprocess.run(["lspci", "-mm", "-s", pci], capture_output=True, text=True, timeout=5).stdout
            m = re.search(r"\[([^\]]+)\]\"", out) or re.search(r"\"[^\"]*\" \"[^\"]*\" \"([^\"]+)\"", out)
            found = m.group(1) if m else ""
        except (OSError, subprocess.TimeoutExpired):
            pass
    STATE["names"][pci] = found = (f"{VENDORS.get(vendor, '')} {found}".strip() if found and not found.startswith(VENDORS.get(vendor, "~"))
                                   else found) or f"{VENDORS.get(vendor, 'Unknown')} graphics card {device_id}"
    return found


def compute_minors():
    """Render minors of the cards ROCm can compute on (/sys/class/kfd), with their gfx target."""
    out = {}
    for node in listdir("/sys/class/kfd/kfd/topology/nodes"):
        values = {}
        for line in text(f"/sys/class/kfd/kfd/topology/nodes/{node}/properties").splitlines():
            key, _, value = line.partition(" ")
            values[key] = value.strip()
        try:
            if int(values.get("simd_count") or 0) > 0 and int(values.get("drm_render_minor") or 0) > 0:
                version = int(values.get("gfx_target_version") or 0)
                out[int(values["drm_render_minor"])] = (f"gfx{version // 10000}{(version // 100) % 100:x}{version % 100:x}"
                                                        if version else "")
        except ValueError:
            continue
    return out


def amd_cards():
    cards, kfd = [], compute_minors()
    drm = listdir("/sys/class/drm")
    for card in [c for c in drm if re.fullmatch(r"card\d+", c)]:
        device = f"/sys/class/drm/{card}/device"
        total = number(device + "/mem_info_vram_total")
        if not total:
            continue
        real = os.path.realpath(p(device))
        pci = os.path.basename(real)
        render = next((int(r[7:]) for r in drm if re.fullmatch(r"renderD\d+", r)
                       and os.path.realpath(p(f"/sys/class/drm/{r}/device")) == real), 0)
        outputs = [c[len(card) + 1:] for c in drm if c.startswith(card + "-") and text(f"/sys/class/drm/{c}/status") == "connected"]
        hw = next((f"{device}/hwmon/{h}" for h in listdir(device + "/hwmon") if text(f"{device}/hwmon/{h}/name") == "amdgpu"), "")
        temps, power, cap, fan = {}, 0.0, 0.0, 0.0
        if hw:
            power = (number(hw + "/power1_average") or number(hw + "/power1_input")) / 1e6
            cap = (number(hw + "/power1_cap") or number(hw + "/power1_cap_default")) / 1e6
            fan = number(hw + "/fan1_input")
            for i in range(1, 8):
                v = number(f"{hw}/temp{i}_input")
                if v:
                    temps[(text(f"{hw}/temp{i}_label") or f"sensor{i}").lower()] = round(v / 1000, 1)
        vendor, device_id = text(device + "/vendor").lower(), text(device + "/device").lower()
        cards.append({"card": card, "pci": pci, "render": f"renderD{render}" if render else "", "name": card_name(device, pci, vendor, device_id),
                      "vendor": VENDORS.get(vendor, vendor), "vram_total": total, "vram_used": number(device + "/mem_info_vram_used"),
                      "busy": number(device + "/gpu_busy_percent"), "power_w": round(power, 1), "power_cap_w": round(cap, 1),
                      "temps": temps, "fan_rpm": fan, "compute": render in kfd, "gfx": kfd.get(render, ""),
                      "outputs": outputs, "display": bool(outputs)})
    return cards


def nvidia_cards():
    """NVIDIA cards from nvidia-smi (asked at most once a second)."""
    if ROOT or not shutil.which("nvidia-smi"):
        return []
    at, cached = STATE["nvidia"]
    if time.time() - at < 1:
        return cached
    q = "name,pci.bus_id,memory.total,memory.used,utilization.gpu,power.draw,power.limit,temperature.gpu,display_active"
    cards = []
    try:
        out = subprocess.run(["nvidia-smi", f"--query-gpu={q}", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=5).stdout
        for n, line in enumerate(out.strip().splitlines()):
            f = [x.strip() for x in line.split(",")]
            num = lambda s: float(s) if re.fullmatch(r"[\d.]+", s or "") else 0.0
            cards.append({"card": f"nvidia{n}", "pci": f[1].lower(), "render": "", "name": f[0], "vendor": "NVIDIA",
                          "vram_total": num(f[2]) * 2 ** 20, "vram_used": num(f[3]) * 2 ** 20, "busy": num(f[4]),
                          "power_w": num(f[5]), "power_cap_w": num(f[6]), "temps": {"edge": num(f[7])}, "fan_rpm": 0,
                          "compute": True, "gfx": "", "outputs": ["active"] if f[8].lower() == "enabled" else [],
                          "display": f[8].lower() == "enabled"})
    except (OSError, subprocess.TimeoutExpired, IndexError):
        pass
    STATE["nvidia"] = (time.time(), cards)
    return cards


def cards():
    """Every graphics card, the model card (the largest that can compute) marked `role: compute`."""
    out = amd_cards() + nvidia_cards()
    main = max((c for c in out if c["compute"]), key=lambda c: c["vram_total"], default=None) or max(out, key=lambda c: c["vram_total"], default=None)
    for c in out:
        c["role"] = "compute" if c is main else "display" if c["display"] else "spare"
    return out


# ---------------------------------------------------------------- processor, memory, kernel

def cpu():
    """Load since the last call (from /proc/stat), temperature and package power."""
    parts = (text("/proc/stat").splitlines() or [""])[0].split()[1:]
    vals = [int(x) for x in parts if x.isdigit()]
    busy = 0.0
    if vals:
        idle, total = vals[3] + (vals[4] if len(vals) > 4 else 0), sum(vals)
        busy = rate("cpu", (idle, total), lambda a, b, dt: 100 * (1 - (b[0] - a[0]) / (b[1] - a[1])) if b[1] > a[1] else None)
    temp, label = 0.0, ""
    for h in listdir("/sys/class/hwmon"):
        name = text(f"/sys/class/hwmon/{h}/name")
        if name in ("k10temp", "coretemp", "zenpower", "cpu_thermal"):
            temp = number(f"/sys/class/hwmon/{h}/temp1_input") / 1000
            label = text(f"/sys/class/hwmon/{h}/temp1_label") or name
            break
    return {"percent": round(max(0.0, min(100.0, busy)), 1), "threads": os.cpu_count() or 0, "temp_c": round(temp, 1),
            "temp_label": label, **package_power(), "name": cpu_name()}


def rate(key, value, compute):
    """A rate from two readings at least MIN_SPAN[key] seconds apart; a reading sooner than that gives the last rate."""
    now = time.monotonic()
    with LOCK:
        prev = STATE[key]
        if prev and now - prev[1] < MIN_SPAN[key]:
            return STATE["rates"].get(key, 0.0)
        STATE[key] = (value, now)
        if not prev:
            return STATE["rates"].get(key, 0.0)
        got = compute(prev[0], value, now - prev[1])
        if got is not None:
            STATE["rates"][key] = got
        return STATE["rates"].get(key, 0.0)


def cpu_name():
    m = re.search(r"model name\s*:\s*(.+)", text("/proc/cpuinfo"))
    return m.group(1).strip() if m else ""


def package_power():
    """The processor package's power from powercap's energy counter (often readable by root only)."""
    zones = [z for z in listdir("/sys/class/powercap") if os.path.exists(p(f"/sys/class/powercap/{z}/energy_uj"))]
    zone = next((z for z in zones if text(f"/sys/class/powercap/{z}/name").startswith("package")), zones[0] if zones else "")
    if not zone:
        return {"power_w": None, "power_note": "not exposed by this machine"}
    try:
        with open(p(f"/sys/class/powercap/{zone}/energy_uj")) as fh:
            energy = int(fh.read().strip())
    except PermissionError:
        return {"power_w": None, "power_note": "readable by root only (powercap)"}
    except (OSError, ValueError):
        return {"power_w": None, "power_note": "could not be read"}
    wrap = number(f"/sys/class/powercap/{zone}/max_energy_range_uj")
    watts = rate("pkg", energy, lambda a, b, dt: ((b - a) + (wrap if b < a else 0)) / 1e6 / dt if dt > 0 else None)
    return {"power_w": round(watts, 1), "power_note": ""} if watts else {"power_w": None, "power_note": "measuring"}


def memory():
    info = {}
    for line in text("/proc/meminfo").splitlines():
        key, _, rest = line.partition(":")
        try:
            info[key] = int(rest.split()[0]) * 1024
        except (IndexError, ValueError):
            pass
    total, avail = info.get("MemTotal", 0), info.get("MemAvailable", 0)
    return {"total": total, "available": avail, "used": max(0, total - avail),
            "swap_total": info.get("SwapTotal", 0), "swap_used": max(0, info.get("SwapTotal", 0) - info.get("SwapFree", 0))}


def stalls():
    """Share of the last 10 s that tasks waited for memory, the disk or the processor (Linux PSI), in percent."""
    out = {}
    for res in ("memory", "io", "cpu"):
        for line in text(f"/proc/pressure/{res}").splitlines():
            kind, _, rest = line.partition(" ")
            m = re.search(r"avg10=([\d.]+)", rest)
            if m:
                out[f"{res}_{kind}"] = float(m.group(1))
    return out


def swapping():
    """Pages swapped in and out per second since the last call; swap that is only allocated is no problem."""
    counts = dict(line.split()[:2] for line in text("/proc/vmstat").splitlines() if line.startswith(("pswpin ", "pswpout ")))
    try:
        pages = int(counts.get("pswpin", 0)) + int(counts.get("pswpout", 0))
    except ValueError:
        return 0.0
    return max(0.0, rate("swap", pages, lambda a, b, dt: (b - a) / dt if dt > 0 else None))


def rise(value, start, critical):
    """0 below start, 100 at critical, linear between (the Manager's threshold_pressure)."""
    if value <= start:
        return 0.0
    return min(100.0, (value - start) / max(1e-9, critical - start) * 100)


def pressure(c, mem, main, card_fills_on_purpose):
    """The Manager's score: compute is productive work, memory and heat are the risks."""
    st, swap = stalls(), swapping()
    ram = mem["used"] / mem["total"] * 100 if mem["total"] else 0
    vram = main["vram_used"] / main["vram_total"] * 100 if main and main["vram_total"] else 0
    power = main["power_w"] / main["power_cap_w"] * 100 if main and main["power_cap_w"] else 0
    temps = main["temps"] if main else {}
    compute = {"processor load": c["percent"], "graphics card load": main["busy"] if main else 0, "graphics card power": power,
               "processes waiting for the processor": rise(st.get("cpu_some", 0), 30, 90)}
    memory_parts = {"free RAM": rise(ram, 75, 98),
                    "memory stalls": max(rise(st.get("memory_some", 0), 5, 40), rise(st.get("memory_full", 0), 2, 20)),
                    "disk stalls": rise(st.get("io_full", 0), 10, 60), "swapping now": rise(swap, 100, 5000)}
    if not card_fills_on_purpose:        # Strata fills the card on purpose; for others a full card spills to the processor
        memory_parts["free graphics memory"] = rise(vram, 88, 99)
    thermal = {"processor temperature": rise(c["temp_c"], 70, 90),
               "graphics junction temperature": rise(temps.get("junction", temps.get("edge", 0)), 80, 110),
               "graphics memory temperature": rise(temps.get("mem", 0), 85, 110)}
    groups = {"compute": max(compute.values()), "memory": max(memory_parts.values()), "thermal": max(thermal.values())}
    blended = groups["compute"] * .35 + groups["memory"] * .40 + groups["thermal"] * .25
    score = round(max(0.0, min(100.0, max(groups["memory"], groups["thermal"], blended))), 1)
    if max(groups["memory"], groups["thermal"]) >= blended and max(groups["memory"], groups["thermal"]) > 0:
        parts = memory_parts if groups["memory"] >= groups["thermal"] else thermal
        source = max(parts, key=parts.get)
    else:
        source = "load with headroom left"
    band = ("red", "Critical") if score >= 85 else ("orange", "High") if score >= 70 else ("yellow", "Raised") if score >= 45 \
        else ("blue", "Normal") if score >= 20 else ("green", "Low")
    return {"percent": score, "band": band[0], "label": band[1], "source": source,
            "groups": {k: round(v, 1) for k, v in groups.items()},
            "raw": {"ram_percent": round(ram, 1), "vram_percent": round(vram, 1), "swap_pages_per_s": round(swap, 1), **st}}


def snapshot(card_fills_on_purpose=False):
    """Everything the machine view shows, now."""
    gpus = cards()
    main = next((g for g in gpus if g["role"] == "compute"), None)
    c, mem = cpu(), memory()
    return {"at": time.time(), "cards": gpus, "cpu": c, "memory": mem, "pressure": pressure(c, mem, main, card_fills_on_purpose),
            "cards_power_w": round(sum(g["power_w"] for g in gpus), 1), "host": os.uname().nodename}


# ---------------------------------------------------------------- energy

RANGES = {"day": (86400, 900, "Last 24 hours"), "week": (7 * 86400, 3 * 3600, "Last 7 days"),
          "month": (30 * 86400, 86400, "Last 30 days"), "year": (365 * 86400, 7 * 86400, "Last 12 months")}
DEFAULT_SETTINGS = {"price_per_kwh": 0.0, "other_system_watts": 0.0, "currency": "EUR"}


class Energy:
    """The cards' power, sampled every SAMPLE_S into minutes (data/energy.sqlite3), and the settings for its cost."""

    def __init__(self, data_dir):
        self.path = os.path.join(data_dir, "energy.sqlite3")
        self.settings_path = os.path.join(data_dir, "energy_settings.json")
        self.lock = threading.Lock()
        self.last = None
        self.started = None

    def db(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        con = sqlite3.connect(self.path, timeout=10)
        con.execute("PRAGMA journal_mode=WAL")
        con.execute("CREATE TABLE IF NOT EXISTS energy_minutes (minute INTEGER PRIMARY KEY, samples INTEGER NOT NULL, "
                    "observed_seconds REAL NOT NULL, gpu_w_sum REAL NOT NULL, gpu_w_min REAL NOT NULL, gpu_w_max REAL NOT NULL, "
                    "gpu_wh REAL NOT NULL)")
        return con

    def record(self, watts, now=None):
        now = now or time.time()
        with self.lock:
            observed = min(SAMPLE_S * 2.5, max(0.0, now - self.last)) if self.last else 0.0
            self.last = now
            minute = int(now // 60) * 60
            with self.db() as con:
                con.execute("INSERT INTO energy_minutes VALUES (?, 1, ?, ?, ?, ?, ?) ON CONFLICT(minute) DO UPDATE SET "
                            "samples = samples + 1, observed_seconds = observed_seconds + excluded.observed_seconds, "
                            "gpu_w_sum = gpu_w_sum + excluded.gpu_w_sum, gpu_w_min = MIN(gpu_w_min, excluded.gpu_w_min), "
                            "gpu_w_max = MAX(gpu_w_max, excluded.gpu_w_max), gpu_wh = gpu_wh + excluded.gpu_wh",
                            (minute, observed, watts, watts, watts, watts * observed / 3600))
                con.execute("DELETE FROM energy_minutes WHERE minute < ?", (int(now - KEEP_DAYS * 86400),))

    def loop(self, stop):
        self.started = time.time()
        while not stop.is_set():
            began = time.monotonic()
            try:
                self.record(sum(g["power_w"] for g in cards()))
            except Exception as exc:          # noqa: BLE001 - a bad reading must not end the log
                print(f"energy log: {exc}", flush=True)
            stop.wait(max(1, SAMPLE_S - (time.monotonic() - began)))

    def take_over(self, manager_file):
        """Copies the Manager's history from before Studio's own first minute, once (data/energy.sqlite3 empty of it)."""
        if not manager_file or not os.path.exists(manager_file):
            return 0
        with self.lock, self.db() as con:
            first = con.execute("SELECT MIN(minute) FROM energy_minutes").fetchone()[0]
            if con.execute("SELECT name FROM sqlite_master WHERE name = 'taken_over'").fetchone():
                return 0
            src = sqlite3.connect(f"file:{manager_file}?mode=ro", uri=True, timeout=10)
            try:
                rows = src.execute("SELECT minute, samples, observed_seconds, gpu_w_sum, gpu_w_min, gpu_w_max, gpu_wh FROM energy_minutes "
                                   "WHERE minute < ?", (first if first is not None else int(time.time() // 60 * 60),)).fetchall()
            except sqlite3.Error:
                rows = []
            finally:
                src.close()
            con.executemany("INSERT OR IGNORE INTO energy_minutes VALUES (?, ?, ?, ?, ?, ?, ?)", rows)
            con.execute("CREATE TABLE taken_over (at REAL, source TEXT, minutes INTEGER)")
            con.execute("INSERT INTO taken_over VALUES (?, ?, ?)", (time.time(), manager_file, len(rows)))
            return len(rows)

    def settings(self):
        try:
            raw = json.load(open(self.settings_path))
        except (OSError, ValueError):
            raw = {}
        return {**DEFAULT_SETTINGS, **{k: raw[k] for k in DEFAULT_SETTINGS if k in raw}}

    def save_settings(self, values):
        def num(v):
            s = str(v if v is not None else "").strip().replace(" ", "").replace(" ", "")
            if "," in s and "." in s:
                s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
            return float(s.replace(",", ".") or 0)
        try:
            price, other = num(values.get("price_per_kwh")), num(values.get("other_system_watts"))
        except ValueError:
            raise ValueError("The price and the other watts must be numbers")
        currency = str(values.get("currency") or "EUR").strip().upper()
        if not 0 <= price <= 2:
            raise ValueError("The price must be between 0 and 2 per kWh")
        if not 0 <= other <= 2000:
            raise ValueError("The other watts must be between 0 and 2000")
        if not re.fullmatch(r"[A-Z€$£]{1,6}", currency):
            raise ValueError("The currency must be a short code or symbol")
        data = {"price_per_kwh": round(price, 6), "other_system_watts": round(other, 2), "currency": currency}
        tmp = self.settings_path + ".tmp"
        with open(tmp, "w") as fh:
            json.dump(data, fh, indent=1)
        os.replace(tmp, self.settings_path)
        return data

    def history(self, range_name="day", now_w=0.0, now=None):
        if range_name not in RANGES:
            raise ValueError("The range is day, week, month or year")
        span, bucket, label = RANGES[range_name]
        now = now or time.time()
        start = now - span
        with self.lock, self.db() as con:
            rows = con.execute("SELECT minute, samples, observed_seconds, gpu_w_sum, gpu_w_min, gpu_w_max, gpu_wh FROM energy_minutes "
                               "WHERE minute >= ? ORDER BY minute", (int(start),)).fetchall()
        s = self.settings()
        other, price = s["other_system_watts"], s["price_per_kwh"]
        buckets = {}
        for minute, samples, observed, wsum, wmin, wmax, wh in rows:
            key = int((minute - int(start)) // bucket) * bucket + int(start)
            b = buckets.setdefault(key, [0, 0.0, 0.0, 0.0])
            b[0] += samples
            b[1] += observed
            b[2] += wsum
            b[3] += wh
        points = [{"t": k, "gpu_w": round(b[2] / b[0], 1) if b[0] else 0, "total_w": round((b[2] / b[0] if b[0] else 0) + other, 1),
                   "gpu_wh": round(b[3], 3), "seconds": round(b[1])} for k, b in sorted(buckets.items())]
        observed = sum(r[2] for r in rows)
        gpu_kwh = sum(r[6] for r in rows) / 1000
        total_kwh = gpu_kwh + other * observed / 3.6e6
        average = (gpu_kwh * 3.6e6 / observed + other) if observed else 0
        per_day = average * 24 / 1000 * price
        return {"range": range_name, "label": label, "from": start, "to": now, "bucket_s": bucket, "settings": s, "points": points,
                "stats": {"gpu_now_w": round(now_w, 1), "system_now_w": round(now_w + other, 1), "average_w": round(average, 1),
                          "peak_w": round(max((r[5] for r in rows), default=0) + (other if rows else 0), 1),
                          "gpu_kwh": round(gpu_kwh, 3), "total_kwh": round(total_kwh, 3), "cost": round(total_kwh * price, 4),
                          "monitored_h": round(observed / 3600, 1), "coverage": round(min(100.0, observed / span * 100), 1),
                          "per_day": round(per_day, 4), "per_month": round(per_day * 30, 2), "per_year": round(per_day * 365, 2)}}

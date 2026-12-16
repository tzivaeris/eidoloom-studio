#!/usr/bin/env python3
"""Does the page do what was asked, not only open (2026-12-07, the user's review of the full benchmark: a synthesizer can
open without errors and make no sound). Each one-page prompt of fullbench.py gets checks a person would make, in
Chromium through Playwright, with evidence for each:

  synth     a key pressed on the computer keyboard, and one clicked on the page, make sound: an analyser on the audio
            output (every connection to the destination is also sent to it) reads a signal above silence
  solar     the canvas moves, and moving the time slider to its top makes it move faster than at its bottom
  aquarium  the canvas moves, and a click makes something happen: two copies of the page on one virtual clock (random
            numbers, time, timers and frames fixed) draw the same frames, and after a click in one they differ (food
            falling, fish coming); a page that draws differently anyway falls back on change near the spot

Motion is measured by comparing screenshots in the browser (a 2D canvas), so no image library is needed. The result is
JSON: {"checks": [{"name", "ok", "evidence"}], "errors": [...]}, and an unknown task gives no checks.

    python3 sandbox/web_checks.py synth path/to/run   (the folder with work/ or the page)
"""
import glob
import json
import os
import socket
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

JS = r"""
const [pw, url, task, gpu] = process.argv.slice(2);
const { chromium } = require(pw);
const sleep = ms => new Promise(r => setTimeout(r, ms));
(async () => {
  const args = ["--autoplay-policy=no-user-gesture-required",
    ...(gpu === "1" ? ["--use-angle=vulkan", "--enable-features=Vulkan", "--ignore-gpu-blocklist"]
                    : ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])];
  const browser = await chromium.launch({ args });
  const page = await browser.newPage({ viewport: { width: 1280, height: 800 } });
  const out = { checks: [], errors: [] };
  page.on("pageerror", e => out.errors.push(String(e).slice(0, 200)));
  // every connection to an audio output also feeds an analyser we can read
  await page.addInitScript(() => {
    window.__an = [];
    const C = window.AudioContext || window.webkitAudioContext;
    if (!C) return;
    const orig = AudioNode.prototype.connect;
    AudioNode.prototype.connect = function (target, ...rest) {
      const r = orig.call(this, target, ...rest);
      try {
        if (target instanceof AudioDestinationNode) {
          const ctx = target.context;
          if (!ctx.__an) { ctx.__an = ctx.createAnalyser(); ctx.__an.fftSize = 2048; window.__an.push(ctx.__an); }
          orig.call(this, ctx.__an);
        }
      } catch (e) {}
      return r;
    };
  });
  // kind "measured": the thing itself was read (a signal on the audio output); "visual": only pixels changed, a sign that
  // something happened, not proof that the right thing did (the user's review, 2026-12-07)
  const add = (name, ok, evidence, kind = "visual") => out.checks.push({ name, ok: !!ok, evidence, kind });
  async function level(ms) {          // the loudest sample over ms
    let peak = 0;
    for (let t = 0; t < ms; t += 50) {
      peak = Math.max(peak, await page.evaluate(() => {
        let m = 0;
        for (const a of window.__an || []) {
          const d = new Float32Array(a.fftSize); a.getFloatTimeDomainData(d);
          for (const v of d) m = Math.max(m, Math.abs(v));
        }
        return m;
      }));
      await sleep(50);
    }
    return peak;
  }
  // how much of an area changes between two screenshots `gap` ms apart (share of pixels that differ clearly)
  async function motion(gap, box) {
    const a = (await page.screenshot({ clip: box })).toString("base64");
    await sleep(gap);
    const b = (await page.screenshot({ clip: box })).toString("base64");
    return differ(a, b);
  }
  // the share of pixels that differ clearly between two PNG screenshots (base64)
  async function differ(a, b) {
    const p2 = await browser.newPage();
    const share = await p2.evaluate(async ([a, b]) => {
      const load = s => new Promise(r => { const i = new Image(); i.onload = () => r(i); i.src = "data:image/png;base64," + s; });
      const [x, y] = await Promise.all([load(a), load(b)]);
      const c = document.createElement("canvas"); c.width = x.width; c.height = x.height;
      const g = c.getContext("2d");
      g.drawImage(x, 0, 0); const da = g.getImageData(0, 0, c.width, c.height).data;
      g.drawImage(y, 0, 0); const db = g.getImageData(0, 0, c.width, c.height).data;
      let n = 0;
      for (let i = 0; i < da.length; i += 4) {
        if (Math.abs(da[i] - db[i]) + Math.abs(da[i + 1] - db[i + 1]) + Math.abs(da[i + 2] - db[i + 2]) > 40) n++;
      }
      return n / (da.length / 4);
    }, [a, b]);
    await p2.close();
    return share;
  }
  const full = { x: 0, y: 0, width: 1280, height: 800 };
  // a copy of the page on a virtual clock: Math.random seeded, performance.now, Date.now, timers and animation frames run
  // only when __advance(ms) moves the clock, so two copies draw the same frames and a click in one is the only difference
  // (the 3-rep benchmark: the old click check, change near the spot before and after, failed 9 of 10 reruns of working pages)
  const FROZEN = () => {
    let seed = 20261216, now = 0, next = 1, frames = [];
    const timers = new Map(), t0 = 1.7e12;
    Math.random = () => { seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0; return seed / 4294967296; };
    performance.now = () => now;
    Date.now = () => t0 + now;
    window.setTimeout = (f, ms, ...a) => { const id = next++; timers.set(id, { f, a, at: now + Math.max(0, +ms || 0) }); return id; };
    window.setInterval = (f, ms, ...a) => { const every = Math.max(1, +ms || 0), id = next++; timers.set(id, { f, a, at: now + every, every }); return id; };
    window.clearTimeout = window.clearInterval = id => { timers.delete(id); };
    window.requestAnimationFrame = f => { const id = next++; frames.push([id, f]); return id; };
    window.cancelAnimationFrame = id => { frames = frames.filter(x => x[0] !== id); };
    window.__advance = ms => {
      const end = now + ms;
      while (now < end) {
        now = Math.min(end, now + 16);
        for (let n = 0; n < 1000; n++) {
          let due = null;
          for (const [id, t] of timers) if (t.at <= now && (!due || t.at < due[1].at)) due = [id, t];
          if (!due) break;
          if (due[1].every) due[1].at += due[1].every; else timers.delete(due[0]);
          try { if (typeof due[1].f === "function") due[1].f(...due[1].a); } catch (e) {}
        }
        const run = frames; frames = [];
        for (const [, f] of run) { try { f(now); } catch (e) {} }
      }
      return now;
    };
  };
  async function frozenCopy() {
    const p = await browser.newPage({ viewport: { width: 1280, height: 800 } });
    await p.addInitScript(FROZEN);
    await p.goto(url, { waitUntil: "load", timeout: 30000 });
    await sleep(600);
    await p.evaluate(() => window.__advance(1500));
    return p;
  }
  const shot = async p => (await p.screenshot({ clip: full })).toString("base64");
  try {
    await page.goto(url, { waitUntil: "load", timeout: 30000 });
    await sleep(2500);
    if (task === "synth") {
      const silent = await level(300);
      // the usual layouts: a s d f g h j for white keys, z x c v... on some
      let peakKeys = 0, used = "";
      for (const key of ["a", "s", "d", "f", "g", "z", "x", "c", "q", "w"]) {
        await page.keyboard.down(key);
        const p = await level(400);
        await page.keyboard.up(key);
        await sleep(150);
        if (p > peakKeys) { peakKeys = p; used = key; }
        if (p > 0.01) break;
      }
      add("a computer key makes sound", peakKeys > 0.01, `peak ${peakKeys.toFixed(3)} on "${used}" (silence ${silent.toFixed(3)}, ${await page.evaluate(() => (window.__an || []).length)} audio outputs)`, "measured");
      // a key on the page: an element that looks like a piano key, or the lower part of the keyboard drawing
      const target = await page.evaluate(() => {
        const sel = ['[data-note]', '[data-key]', '.key.white', '.white-key', '.white', '.key', '[class*="key"]'];
        for (const s of sel) {
          const el = [...document.querySelectorAll(s)].find(e => { const r = e.getBoundingClientRect(); return r.width > 8 && r.height > 20; });
          if (el) { const r = el.getBoundingClientRect(); return { x: r.x + r.width / 2, y: r.y + r.height * 0.8, how: s }; }
        }
        return null;
      });
      if (target) {
        await page.mouse.move(target.x, target.y);
        await page.mouse.down();
        const p = await level(500);
        await page.mouse.up();
        add("a key clicked on the page makes sound", p > 0.01, `peak ${p.toFixed(3)} clicking ${target.how} at ${Math.round(target.x)},${Math.round(target.y)}`, "measured");
      } else {
        add("a key clicked on the page makes sound", false, "no element that looks like a piano key ([data-note], .key, .white-key…)", "measured");
      }
    } else if (task === "solar") {
      const moving = await motion(700, full);
      add("the scene moves", moving > 0.002, `${(100 * moving).toFixed(2)} % of pixels change in 0.7 s`);
      const slider = await page.$('input[type="range"]');
      if (!slider) {
        add("the time slider changes the speed", false, "no slider (input type=range)");
      } else {
        const set = v => slider.evaluate((el, v) => { el.value = v === "max" ? el.max || 100 : el.min || 0;
          el.dispatchEvent(new Event("input", { bubbles: true })); el.dispatchEvent(new Event("change", { bubbles: true })); }, v);
        await set("min"); await sleep(800);
        const slow = await motion(1000, full);
        await set("max"); await sleep(800);
        const fast = await motion(1000, full);
        add("the time slider changes the speed", fast > slow * 1.3 + 0.001,
            `${(100 * slow).toFixed(2)} % of pixels change per second at the slider's bottom, ${(100 * fast).toFixed(2)} % at its top`);
      }
    } else if (task === "aquarium") {
      const moving = await motion(700, full);
      add("the scene moves", moving > 0.002, `${(100 * moving).toFixed(2)} % of pixels change in 0.7 s`);
      const at = { x: 640, y: 300 };
      const [one, two] = [await frozenCopy(), await frozenCopy()];
      await one.mouse.move(at.x, at.y); await two.mouse.move(at.x, at.y);
      const apart = await differ(await shot(one), await shot(two));
      if (apart <= 0.0005) {
        await one.mouse.click(at.x, at.y);
        let most = 0, when = 0;
        for (const ms of [300, 700, 1000, 1000, 1000]) {
          await one.evaluate(m => window.__advance(m), ms);
          await two.evaluate(m => window.__advance(m), ms);
          when += ms;
          const d = await differ(await shot(one), await shot(two));
          if (d > most) { most = d; }
        }
        add("a click makes something happen (food, fish coming)", most > 0.0005,
            `two copies of the page on one virtual clock drew the same frames; clicked in one at ${at.x},${at.y}, they then differ in up to ${(100 * most).toFixed(2)} % of pixels over ${when / 1000} s`, "measured");
      } else {
        // the page draws differently in two copies anyway (new Date(), CSS animations, the network): the old sign
        const box = { x: at.x - 120, y: at.y - 80, width: 240, height: 260 };
        const before = (await motion(800, box) + await motion(800, box)) / 2;
        await page.mouse.click(at.x, at.y);
        await sleep(300);
        const after = (await motion(800, box) + await motion(800, box) + await motion(800, box)) / 3;
        add("a click makes something happen there (food, fish coming)", after > before * 1.3 + 0.002,
            `the page did not draw the same in two copies (${(100 * apart).toFixed(2)} % apart), so: ${(100 * before).toFixed(2)} % of pixels change around the spot before the click, ${(100 * after).toFixed(2)} % after`);
      }
      await one.close(); await two.close();
    }
  } catch (e) {
    out.failed = String(e).slice(0, 300);
  }
  await browser.close();
  console.log(JSON.stringify(out));
})();
"""


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def run(task, root):
    """The checks for one run's page; {"checks": [...]} (empty for a task without checks), or {"failed": why}."""
    root = os.path.abspath(root)
    work = next((d for d in (os.path.join(root, "work"), root) if os.path.isdir(d)), root)
    pages = [p for p in glob.glob(os.path.join(work, "**", "*.html"), recursive=True)
             if "node_modules" not in p and "/instance/" not in p and "/shots/" not in p]
    if not pages:
        return {"failed": "no html page", "checks": []}
    if task not in ("synth", "solar", "aquarium"):
        return {"checks": []}
    index = next((p for p in pages if os.path.basename(p) == "index.html"), max(pages, key=os.path.getsize))
    port = free_port()
    http = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1", "--directory", os.path.dirname(index)],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    js = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".web_checks.cjs")
    open(js, "w").write(JS)
    try:
        time.sleep(1.2)
        pw = os.path.join(ROOT, "tests", "browser", "node_modules", "playwright")
        res = {}
        for gpu in ("1", "0"):
            r = subprocess.run(["node", js, pw, f"http://127.0.0.1:{port}/{os.path.basename(index)}", task, gpu],
                               capture_output=True, text=True, timeout=300)
            try:
                res = json.loads((r.stdout.strip().splitlines() or ["{}"])[-1])
            except ValueError:
                res = {"failed": (r.stderr or "no answer")[-300:]}
            res["renderer"] = "vulkan" if gpu == "1" else "swiftshader"
            if not res.get("failed"):
                break
    finally:
        http.terminate()
    res.setdefault("checks", [])
    res["page"] = os.path.relpath(index, root)
    return res


if __name__ == "__main__":
    print(json.dumps(run(sys.argv[1], sys.argv[2]), indent=1, ensure_ascii=False))

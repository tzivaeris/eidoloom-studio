#!/usr/bin/env python3
"""Screenshots of a one-shot showcase result (2026-12-06): the page each model made, at a desktop and a phone width, at
two moments of its animation, and for the Rubik's cube during Scramble and Solve. Chromium draws WebGL in software
(SwiftShader), as a person's browser without a graphics card would; the page may load three.js from a CDN.

    python3 sandbox/showcase_shots.py sandbox/runs/showcase-20261206/globe-qwen4-visual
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
const [pw, url, out, cube, gpu] = process.argv.slice(2);
const { chromium } = require(pw);
(async () => {
  const args = gpu === "1" ? ["--use-angle=vulkan", "--enable-features=Vulkan", "--ignore-gpu-blocklist", "--enable-gpu-rasterization"]
                           : ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"];
  const browser = await chromium.launch({ args });
  const report = { shots: [], errors: [] };
  async function view(name, viewport, steps) {
    const ctx = await browser.newContext({ viewport, deviceScaleFactor: 1, isMobile: viewport.width < 500, hasTouch: viewport.width < 500 });
    const page = await ctx.newPage();
    page.on("console", m => { if (m.type() === "error") report.errors.push(`${name}: ${m.text()}`.slice(0, 300)); });
    page.on("pageerror", e => report.errors.push(`${name}: ${String(e)}`.slice(0, 300)));
    await page.goto(url, { waitUntil: "load", timeout: 60000 });
    for (const [label, wait, click] of steps) {
      if (click) {
        // a real button first (a container whose text starts with the word was clicked before, 2026-12-06), then anything
        const re = new RegExp("^\\s*" + click, "i");
        const tries = [page.getByRole("button", { name: re }), page.locator("button, [role=button], a").filter({ hasText: re }),
                       page.locator("div, span").filter({ hasText: re }).last()];
        let done = false;
        for (const b of tries) {
          try { if (await b.count()) { await b.first().click({ timeout: 4000 }); done = true; break; } } catch (e) {}
        }
        report.shots.push(`${name}-${label}: ${done ? "clicked" : "no"} ${click}`);
      }
      await page.waitForTimeout(wait);
      const file = `${out}/${name}-${label}.png`;
      await page.screenshot({ path: file, timeout: 120000 });
      report.shots.push(file.split("/").pop());
    }
    if (name === "desktop") report.fps = await page.evaluate(() => new Promise(r => { let n = 0; const t0 = performance.now();
      function f() { n++; if (performance.now() - t0 < 3000) requestAnimationFrame(f); else r(Math.round(n / 3)); } requestAnimationFrame(f); }));
    await ctx.close();
  }
  const desk = [["a", 3000], ["b", 7000]];
  if (cube === "1") desk.push(["scramble", 1200, "scramble"], ["scramble-later", 4000], ["solve", 1200, "solve"], ["solved", 8000]);
  await view("desktop", { width: 1280, height: 800 }, desk);
  await view("phone", { width: 390, height: 844 }, [["a", 5000]]);
  console.log(JSON.stringify(report));
  await browser.close();
})().catch(e => { console.log(JSON.stringify({ failed: String(e) })); process.exit(0); });
"""


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def main():
    root = os.path.abspath(sys.argv[1])
    work = next((d for d in (os.path.join(root, "work"), root) if os.path.isdir(d)), root)
    pages = [p for p in glob.glob(os.path.join(work, "**", "*.html"), recursive=True)
             if "node_modules" not in p and "/instance/" not in p and "/shots/" not in p]
    if not pages:
        print(json.dumps({"failed": "no html page"}))
        return
    index = next((p for p in pages if os.path.basename(p) == "index.html"), max(pages, key=os.path.getsize))
    out = os.path.join(root, "shots")
    os.makedirs(out, exist_ok=True)
    port = free_port()
    http = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1", "--directory", os.path.dirname(index)],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        time.sleep(1.5)
        js = os.path.join(out, "shots.cjs")
        open(js, "w").write(JS)
        pw = os.path.join(ROOT, "tests", "browser", "node_modules", "playwright")
        cube = "1" if "cube" in os.path.basename(root) else "0"
        report = {}
        for gpu in ("1", "0"):        # the graphics card first (heavy scenes), software when it fails
            r = subprocess.run(["node", js, pw, f"http://127.0.0.1:{port}/{os.path.basename(index)}", out, cube, gpu], capture_output=True, text=True, timeout=600)
            report = json.loads((r.stdout.strip().splitlines() or ["{}"])[-1])
            report["renderer"] = "vulkan" if gpu == "1" else "swiftshader"
            if not report.get("failed"):
                break
    finally:
        http.terminate()
    report["page"] = os.path.relpath(index, root)
    report["page_bytes"] = os.path.getsize(index)
    json.dump(report, open(os.path.join(out, "report.json"), "w"), indent=1)
    print(json.dumps(report)[:600])


if __name__ == "__main__":
    main()

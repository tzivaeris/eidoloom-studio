#!/usr/bin/env python3
"""Draws docs/benchmark-light.svg and docs/benchmark-dark.svg, the README's bars of the December benchmark
(40 tests × 3 runs per model, guards on, scored by the automatic checks). Edit MODELS and run it again:
python3 docs/make_benchmark.py"""
import os

HERE = os.path.dirname(os.path.abspath(__file__))

# name, server and context, pass, review, fail (of 120), minutes for one run of the 40 tests
MODELS = [
    ("Inkling 2 Mini", "PolyStrata · 256K", 105, 15, 0, 28),
    ("Swift 1.5", "Strata · 256K", 104, 15, 1, 52),
    ("Ornith 1.5 122B", "PolyStrata · 256K", 104, 14, 2, 112),
    ("Qwen3.8 27B", "Ollama · 128K", 102, 14, 4, 62),
    ("Qwen4 35B-A3B", "llama.cpp · 128K", 100, 15, 5, 29),
    ("Qwen3.6 35B-A3B", "Ollama · 128K", 86, 12, 22, 51),
]

THEMES = {
    "light": {"text": "#1f2328", "muted": "#59636e", "line": "#d1d9e0", "pass": "#1a7f37", "review": "#bf8700",
              "fail": "#cf222e", "on": "#ffffff"},
    "dark": {"text": "#e6edf3", "muted": "#9198a1", "line": "#3d444d", "pass": "#3fb950", "review": "#d29922",
             "fail": "#f85149", "on": "#0d1117"},
}

W, LEFT, BAR, RIGHT, ROW, TOP = 900, 170, 520, 190, 50, 56


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def draw(t):
    h = TOP + ROW * len(MODELS) + 34
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{h}" viewBox="0 0 {W} {h}" '
           'font-family="-apple-system,BlinkMacSystemFont,Segoe UI,Helvetica,Arial,sans-serif">']
    add = out.append

    def text(x, y, s, size=13, color=None, weight=400, anchor="start"):
        add(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" fill="{color or t["text"]}" '
            f'text-anchor="{anchor}">{esc(s)}</text>')

    # legend
    lx = LEFT
    for key, label in (("pass", "passed"), ("review", "for review"), ("fail", "failed")):
        add(f'<rect x="{lx}" y="14" width="12" height="12" rx="2" fill="{t[key]}"/>')
        text(lx + 18, 25, label, 12.5, t["muted"])
        lx += 30 + 7.2 * len(label)
    text(LEFT + BAR + 24, 25, "one run of the 40 tests", 12.5, t["muted"])
    for pct in (0, 25, 50, 75, 100):
        x = LEFT + BAR * pct / 100
        add(f'<line x1="{x}" y1="{TOP - 8}" x2="{x}" y2="{TOP + ROW * len(MODELS) - 6}" stroke="{t["line"]}"/>')
        text(x, TOP + ROW * len(MODELS) + 12, f"{pct}%", 11.5, t["muted"], anchor="middle")
    longest = max(m[5] for m in MODELS)
    for i, (name, server, p, r, f, minutes) in enumerate(MODELS):
        y = TOP + i * ROW
        runs = p + r + f
        text(LEFT - 12, y + 13, name, 13.5, weight=600, anchor="end")
        text(LEFT - 12, y + 29, server, 11.5, t["muted"], anchor="end")
        x = LEFT
        for key, n in (("pass", p), ("review", r), ("fail", f)):
            w = BAR * n / runs
            if not w:
                continue
            add(f'<rect x="{x:.1f}" y="{y}" width="{w:.1f}" height="30" fill="{t[key]}"/>')
            if w > 34:
                text(x + w / 2, y + 20, str(n), 12.5, t["on"], 600, "middle")
            x += w
        if f and BAR * f / runs <= 34:
            text(LEFT + BAR + 6, y + 20, str(f), 12.5, t["fail"], 600)
        bx = LEFT + BAR + 24
        bw = (RIGHT - 70) * minutes / longest
        add(f'<rect x="{bx}" y="{y + 8}" width="{bw:.1f}" height="14" rx="3" fill="{t["muted"]}" opacity="0.55"/>')
        text(bx + bw + 6, y + 20, f"{minutes} min", 12, t["muted"])
    text(LEFT, h - 6, "120 runs per model (40 tests × 3), guards on, one 24 GB AMD card, December 2026", 11.5,
         t["muted"])
    add("</svg>")
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    for name, theme in THEMES.items():
        with open(os.path.join(HERE, f"benchmark-{name}.svg"), "w") as fh:
            fh.write(draw(theme))

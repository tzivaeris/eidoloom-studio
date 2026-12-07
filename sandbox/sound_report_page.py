#!/usr/bin/env python3
"""A listening report for the sound trials (sound_report.py's measure.json files): every sound of the brief with each
version side by side as a player, its length against the target, what misses the brief, and its waveform and spectrum.

    python3 sandbox/sound_report_page.py OUT.html INTRO.json LABEL=TRIAL_DIR [LABEL=TRIAL_DIR ...] [--old LABEL]

The first trial gives the list of sounds; --old adds the older files sound_report.py compared against (its "old" entries).
INTRO.json holds {"title", "lead", "findings": [[heading, text], ...], "notes": [...]} written for this report.
"""
import html
import json
import sys


def esc(s):
    return html.escape(str(s if s is not None else ""))


CSS = """
:root{--bg:#f6f5f1;--panel:#fffdf8;--ink:#1f2328;--muted:#5f6670;--line:#e2ddd1;--accent:#2f6f5e;--ok:#2d7d4f;--bad:#b24a3a;--warn:#a26a12;--chip:#efe9dc}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#15181b;--panel:#1d2125;--ink:#e7e9ec;--muted:#a2a9b2;--line:#2e343a;--accent:#6fc2a8;--ok:#5cc489;--bad:#ef8a78;--warn:#e3b55a;--chip:#262b31;color-scheme:dark}}
:root[data-theme="dark"]{--bg:#15181b;--panel:#1d2125;--ink:#e7e9ec;--muted:#a2a9b2;--line:#2e343a;--accent:#6fc2a8;--ok:#5cc489;--bad:#ef8a78;--warn:#e3b55a;--chip:#262b31;color-scheme:dark}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 "Inter",system-ui,-apple-system,"Segoe UI",sans-serif}
.wrap{max-width:1180px;margin:0 auto;padding-block:28px 64px;padding-left:max(16px,env(safe-area-inset-left,0px));padding-right:max(16px,env(safe-area-inset-right,0px))}
h1{font:600 30px/1.2 "Space Grotesk",system-ui,sans-serif;margin:0 0 8px;text-wrap:balance}
h2{font:600 20px/1.3 "Space Grotesk",system-ui,sans-serif;margin:36px 0 12px;text-wrap:balance}
.lead{color:var(--muted);max-width:68ch;margin:0 0 20px}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:18px 0}
.stat{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:12px 14px}
.stat b{display:block;font:600 22px "Space Grotesk",system-ui,sans-serif}
.stat span{color:var(--muted);font-size:13px}
.find{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:14px 16px;margin:10px 0;max-width:90ch}
.find b{display:block;margin-bottom:4px}
.sound{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:16px;margin:14px 0}
.sound h3{margin:0;font:600 17px "Space Grotesk",system-ui,sans-serif}
.sound .brief{color:var(--muted);font-size:14px;margin:4px 0 12px;max-width:95ch}
.target{font:12px ui-monospace,Menlo,monospace;background:var(--chip);border-radius:6px;padding:1px 7px;margin-left:8px;color:var(--muted)}
.vers{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:12px}
.ver{border:1px solid var(--line);border-radius:10px;padding:10px;min-width:0}
.ver .lab{font:600 12px/1 ui-monospace,Menlo,monospace;letter-spacing:.06em;text-transform:uppercase;color:var(--accent)}
.ver audio{width:100%;margin:8px 0 6px;height:36px}
.ver img{width:100%;height:auto;border-radius:6px;display:block;margin-top:6px}
.meta{font:12px ui-monospace,Menlo,monospace;color:var(--muted);overflow-wrap:anywhere}
.ok{color:var(--ok)}.bad{color:var(--bad)}
ul.prob{margin:6px 0 0;padding-left:18px;font-size:13px;color:var(--bad)}
.none{color:var(--muted);font-size:13px;font-style:italic;padding:18px 0}
.tbl{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:14px}th,td{text-align:left;padding:7px 9px;border-bottom:1px solid var(--line);white-space:nowrap}
td.w{white-space:normal;min-width:220px}
footer{color:var(--muted);font-size:13px;margin-top:40px;max-width:90ch}
"""


def version_html(label, entry):
    if not entry or not entry.get("measure"):
        return f'<div class="ver"><div class="lab">{esc(label)}</div><div class="none">no file</div></div>'
    m = entry["measure"]
    probs = entry.get("problems") or []
    head = (f'{m.get("seconds")} s · {m.get("channels")} ch · {m.get("rate")} Hz · {m.get("bits")}-bit · peak {m.get("peak_db")} dB'
            + (f' · {esc(entry.get("tool"))}' if entry.get("tool") else ""))
    out = [f'<div class="ver"><div class="lab">{esc(label)}</div>']
    if entry.get("audio"):
        out.append(f'<audio controls preload="none" src="{entry["audio"]}"></audio>')
    out.append(f'<div class="meta">{esc(head)}</div>')
    out.append('<ul class="prob">' + "".join(f"<li>{esc(p)}</li>" for p in probs) + "</ul>" if probs else '<div class="meta ok">meets the delivery rules</div>')
    if entry.get("picture"):
        out.append(f'<img loading="lazy" alt="waveform and spectrum of {esc(label)}" src="{entry["picture"]}">')
    out.append("</div>")
    return "".join(out)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    old_label = sys.argv[sys.argv.index("--old") + 1] if "--old" in sys.argv else None
    if old_label in args:
        args.remove(old_label)
    out, intro = args[0], json.load(open(args[1]))
    trials = []
    for spec in args[2:]:
        label, _, path = spec.partition("=")
        trials.append((label, json.load(open(path.rstrip("/") + "/measure.json"))))
    by = [{s["name"]: s for s in t["sounds"]} for _, t in trials]
    names = [s["name"] for s in trials[0][1]["sounds"]]
    rows = []
    for label, t in trials:
        r = t.get("result") or {}
        sounds = t["sounds"]
        clean = sum(1 for s in sounds if not s.get("problems"))
        rows.append(f'<tr><td>{esc(label)}</td><td>{clean} / {len(sounds)}</td><td>{esc(r.get("minutes", "-"))} min</td>'
                    f'<td>{esc(r.get("turns") or "-")}</td><td>{f"{round(r["tokens_in"] / 1000)}K" if r.get("tokens_in") else "-"}</td>'
                    f'<td class="w">{esc(", ".join(f"{k.split("__")[-1]} {v}" for k, v in (r.get("tools") or {}).items()))}</td></tr>')
    parts = [f"<title>{esc(intro['title'])}</title>",
             '<meta name="claude:viewport-fit-sides" content="cover">',
             '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@400;600&family=Space+Grotesk:wght@600&display=swap">',
             f"<style>{CSS}</style>", '<div class="wrap">', f"<h1>{esc(intro['title'])}</h1>", f'<p class="lead">{esc(intro["lead"])}</p>']
    parts.append('<div class="stats">' + "".join(f'<div class="stat"><b>{esc(v)}</b><span>{esc(k)}</span></div>' for k, v in intro.get("stats", [])) + "</div>")
    parts.append("<h2>Τι βρήκαμε</h2>")
    parts += [f'<div class="find"><b>{esc(h)}</b>{esc(t)}</div>' for h, t in intro.get("findings", [])]
    parts.append('<h2>Οι δοκιμές</h2><div class="tbl"><table><tr><th>Εκδοχή</th><th>Χωρίς πρόβλημα</th><th>Χρόνος</th><th>Γύροι</th><th>Tokens</th><th>Εργαλεία</th></tr>'
                 + "".join(rows) + "</table></div>")
    parts.append("<h2>Ακούστε τους ήχους</h2>")
    for n in names:
        first = by[0].get(n) or {}
        vers = [version_html(label, b.get(n)) for (label, _), b in zip(trials, by)]
        if old_label:
            o = first.get("old")
            vers.append(version_html(old_label, o) if o else "")
        parts.append(f'<div class="sound"><h3>{esc(n)}<span class="target">{esc(first.get("target"))} s</span></h3>'
                     f'<div class="brief">{esc(first.get("create"))}</div><div class="vers">{"".join(v for v in vers if v)}</div></div>')
    parts.append('<footer>' + "".join(f"<p>{esc(x)}</p>" for x in intro.get("notes", [])) + "</footer></div>")
    open(out, "w").write("\n".join(parts))
    print(out, sum(len(p) for p in parts) // 1024, "KB")


if __name__ == "__main__":
    main()

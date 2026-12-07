#!/usr/bin/env python3
"""A listening page for audiofly_check.py: each raw 10 s clip as MP3 with its prompt, waveform and spectrum.

    python3 sandbox/audiofly_check_page.py CHECK_DIR OUT.html
"""
import base64
import html
import json
import os
import subprocess
import sys
import tempfile

CSS = """
:root{--bg:#f6f5f1;--panel:#fffdf8;--ink:#1f2328;--muted:#5f6670;--line:#e2ddd1;--accent:#2f6f5e}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#15181b;--panel:#1d2125;--ink:#e7e9ec;--muted:#a2a9b2;--line:#2e343a;--accent:#6fc2a8;color-scheme:dark}}
:root[data-theme="dark"]{--bg:#15181b;--panel:#1d2125;--ink:#e7e9ec;--muted:#a2a9b2;--line:#2e343a;--accent:#6fc2a8;color-scheme:dark}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 "Inter",system-ui,-apple-system,"Segoe UI",sans-serif}
.wrap{max-width:900px;margin:0 auto;padding-block:28px 64px;padding-left:max(16px,env(safe-area-inset-left,0px));padding-right:max(16px,env(safe-area-inset-right,0px))}
h1{font:600 28px/1.2 "Space Grotesk",system-ui,sans-serif;margin:0 0 8px;text-wrap:balance}
.lead{color:var(--muted);max-width:68ch}
.lead p{margin:0 0 10px}
.clip{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:14px 16px;margin:14px 0}
.clip h3{margin:0;font:600 16px "Space Grotesk",system-ui,sans-serif}
.clip .p{color:var(--muted);font-size:14px;margin:2px 0 8px}
.clip audio{width:100%;height:36px}
.clip img{width:100%;height:auto;border-radius:6px;display:block;margin-top:8px}
.meta{font:12px ui-monospace,Menlo,monospace;color:var(--accent);margin-top:4px}
"""


def ff(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", *args], check=True, capture_output=True)


def main():
    src, out = sys.argv[1], sys.argv[2]
    made = json.load(open(os.path.join(src, "made.json")))
    intro = json.load(open(os.path.join(src, "intro.json")))
    parts = [f"<title>{html.escape(intro['title'])}</title>", '<meta name="claude:viewport-fit-sides" content="cover">',
             '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@400;600&family=Space+Grotesk:wght@600&display=swap">',
             f"<style>{CSS}</style>", '<div class="wrap">', f"<h1>{html.escape(intro['title'])}</h1>",
             '<div class="lead">' + "".join(f"<p>{html.escape(p)}</p>" for p in intro["lead"]) + "</div>"]
    with tempfile.TemporaryDirectory() as work:
        for m in made:
            wav = os.path.join(src, m["name"] + ".wav")
            mp3, jpg = os.path.join(work, "a.mp3"), os.path.join(work, "p.jpg")
            ff("-i", wav, "-c:a", "libmp3lame", "-b:a", "160k", mp3)
            ff("-i", wav, "-filter_complex", "[0:a]asplit=2[a][b];[a]showwavespic=s=800x80:colors=0x4fc1c9[w];"
               "[b]showspectrumpic=s=800x140:legend=0:color=intensity:scale=log:fscale=log[s];[w][s]vstack", "-frames:v", "1", "-q:v", "4", jpg)
            a = base64.b64encode(open(mp3, "rb").read()).decode()
            p = base64.b64encode(open(jpg, "rb").read()).decode()
            note = intro.get("notes", {}).get(m["name"], "")
            parts.append(f'<div class="clip"><h3>{html.escape(m["name"])}</h3><div class="p">«{html.escape(m["prompt"])}»</div>'
                         f'<audio controls preload="none" src="data:audio/mpeg;base64,{a}"></audio>'
                         f'<div class="meta">10 s · ακατέργαστο · {m["seconds"]} s για να γίνει{(" · " + html.escape(note)) if note else ""}</div>'
                         f'<img loading="lazy" alt="κυματομορφή και φάσμα του {html.escape(m["name"])}" src="data:image/jpeg;base64,{p}"></div>')
    parts.append("</div>")
    open(out, "w").write("\n".join(parts))
    print(out, os.path.getsize(out) // 1024, "KB")


if __name__ == "__main__":
    main()

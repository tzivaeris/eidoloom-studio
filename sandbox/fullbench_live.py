#!/usr/bin/env python3
"""A live page for the full benchmark (sandbox/fullbench.py; 2026-12-07, the user's request to follow it live): how far it
is, the run working now with the model's latest steps, the graphics card, and every finished run. Reads OUT's runner.log,
rows.jsonl, plan.json and the private Studios' chat files; changes nothing. Standard library only.

    python3 sandbox/fullbench_live.py OUT [--port 8815] [--host 127.0.0.1]

OUT may also be a folder of benchmarks (sandbox/runs): the page then lists every fullbench-* folder in it, newest first,
and shows the one working or changed last unless another is chosen.
"""
import argparse
import glob
import http.server
import json
import os
import re
import subprocess
import time
import urllib.parse

RUN_RE = re.compile(r"^(\d\d:\d\d:\d\d) run (\S+) \((.+)\)$")
RES_RE = re.compile(r"^(\d\d:\d\d:\d\d)\s+-> (\w+) ")


def read_json(path, default=None):
    try:
        return json.load(open(path))
    except (OSError, ValueError):
        return default


def card():
    try:
        out = subprocess.run(["rocm-smi", "--showmeminfo", "vram", "--showuse", "--json"], capture_output=True, text=True, timeout=10).stdout
        c = next(iter(json.loads(out).values()))
        return {"used": int(c["VRAM Total Used Memory (B)"]) // 2 ** 20, "total": int(c["VRAM Total Memory (B)"]) // 2 ** 20,
                "busy": c.get("GPU use (%)")}
    except (OSError, ValueError, StopIteration, KeyError, subprocess.TimeoutExpired):
        return None


def describe(ev):
    """One short line for a chat event."""
    t = ev.get("type")
    if t == "tool_call":
        args = ev.get("args") if isinstance(ev.get("args"), dict) else {}
        name = str(ev.get("name", "")).split("__")[-1]
        what = args.get("command") or args.get("path") or args.get("query") or args.get("name") or ""
        if not what and args:
            what = json.dumps({k: v for k, v in args.items() if k != "progress"}, ensure_ascii=False)
        return {"kind": "call", "text": f"{name} {str(what)[:160]}".strip(), "progress": args.get("progress")}
    if t == "tool_result":
        return {"kind": "ok" if ev.get("ok") is not False else "bad", "text": str(ev.get("summary") or "")[:160]}
    if t == "approval":
        return {"kind": "card", "text": "κάρτα: " + str(ev.get("command") or ev.get("path") or ev.get("kind") or "")[:150]}
    if str(t).startswith("guard_"):
        return {"kind": "guard", "text": f"έλεγχος {ev.get('guard', '')}/{ev.get('case', '')}"}
    if t == "done":
        return {"kind": "done", "text": f"τέλος: {ev.get('reason', '')}"}
    return None


def live_chat(folder, since):
    """The newest chat under the run's folder: turns, tokens, and its latest steps."""
    paths = [p for p in glob.glob(os.path.join(folder, "**", "data", "sessions", "*.json"), recursive=True) if os.path.getmtime(p) >= since - 5]
    if not paths:
        return None
    path = max(paths, key=os.path.getmtime)
    events = (read_json(path, {}) or {}).get("events", [])
    usage = [e for e in events if e.get("type") == "usage"]
    steps = [d for d in (describe(e) for e in events) if d]
    progress = next((d["progress"] for d in reversed(steps) if d.get("progress")), None)
    return {"turns": max([e.get("turn") or 0 for e in usage] or [0]), "tokens_in": sum(int(e.get("prompt_tokens") or 0) for e in usage),
            "tokens_out": sum(int(e.get("completion_tokens") or 0) for e in usage),
            "context": usage[-1].get("prompt_tokens") if usage else None, "progress": progress, "steps": steps[-14:],
            "chats": len(paths), "updated": os.path.getmtime(path)}


def pictures(out, cid):
    """The pictures of a finished run, by name: the 3D model drawn from four sides, or the page as Chromium showed it."""
    folder = os.path.join(out, "runs", cid)
    pics = sorted(os.path.relpath(p, folder) for p in glob.glob(os.path.join(folder, "renders", "*.png")))
    pics += [os.path.join("shots", n) for n in ("desktop-a.png", "desktop-b.png", "phone-a.png")
             if os.path.exists(os.path.join(folder, "shots", n))]
    return pics


def benchmarks(base):
    """The fullbench-* folders under base, the one working or changed last first."""
    found = [d for d in glob.glob(os.path.join(base, "fullbench-*")) if os.path.isdir(d) and os.path.exists(os.path.join(d, "runner.log"))]
    return sorted(found, key=lambda d: os.path.getmtime(os.path.join(d, "runner.log")), reverse=True)


def state(out):
    plan = read_json(os.path.join(out, "plan.json"), {}) or {}
    rows = []
    try:
        rows = [json.loads(line) for line in open(os.path.join(out, "rows.jsonl")) if line.strip()]
    except OSError:
        pass
    lines = []
    try:
        lines = open(os.path.join(out, "runner.log")).read().splitlines()
    except OSError:
        pass
    current = None
    for line in lines:
        m = RUN_RE.match(line)
        if m:
            current = {"id": m.group(2), "model": m.group(3), "at": m.group(1)}
        elif RES_RE.match(line) and current:
            current = None
    finished = any("benchmark finished" in line for line in lines[-3:])
    cur = read_json(os.path.join(out, "current.json"), {}) or {}
    if current:
        if cur.get("id") == current["id"]:
            current.update(cur)
        else:                                   # a runner from before current.json: find its folder and start from the log
            current["dir"] = os.path.join(out, "runs", current["id"])
            h, m_, s = map(int, current["at"].split(":"))
            now = time.localtime()
            current["started"] = time.mktime((now.tm_year, now.tm_mon, now.tm_mday, h, m_, s, 0, 0, -1))
            parts = current["id"].split("-")
            current.update(suite=parts[1], task=parts[2], arm=parts[3])
        current["elapsed"] = time.time() - current["started"]
        current["chat"] = live_chat(current["dir"], current["started"])
    for r in rows:
        r["pics"] = pictures(out, r.get("id", ""))
    total = len(plan.get("cells") or []) or None
    return {"now": time.time(), "plan": {k: v for k, v in plan.items() if k != "cells"}, "total": total,
            "cells": plan.get("cells") or [], "rows": rows, "current": current, "finished": finished,
            "card": card(), "log": lines[-8:], "summary": (read_json(os.path.join(out, "data.json"), {}) or {}).get("groups", [])}


PAGE = r"""<!doctype html>
<html lang="el"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>Πλήρες benchmark</title>
<style>
:root{--bg:#f6f7f9;--panel:#fff;--fg:#1c2430;--muted:#5d6878;--line:#dde2ea;--accent:#2f6fde;--pass:#1f8a4c;--review:#b7791f;--fail:#c53030;--err:#7b4fc4;--bar:#e6ebf2}
@media (prefers-color-scheme:dark){:root{--bg:#0f141b;--panel:#171e28;--fg:#e4e9f0;--muted:#94a0b2;--line:#283243;--accent:#6aa0ff;--pass:#48bb78;--review:#ecc94b;--fail:#fc8181;--err:#b794f4;--bar:#222c3a;color-scheme:dark}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:14px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif;padding:12px max(16px,env(safe-area-inset-left)) 40px max(16px,env(safe-area-inset-right))}
h1{font-size:18px;margin:4px 0 2px}h2{font-size:13px;text-transform:uppercase;letter-spacing:.06em;color:var(--muted);margin:18px 0 6px}
.muted{color:var(--muted)}.card{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:12px;margin:8px 0}
.bar{height:10px;background:var(--bar);border-radius:6px;overflow:hidden;display:flex}.bar i{display:block;height:100%}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:8px}.stat b{display:block;font-size:20px}
.steps{font:12px/1.5 ui-monospace,Menlo,monospace;margin:6px 0 0;padding:0;list-style:none}.steps li{padding:2px 0;border-top:1px dashed var(--line);overflow-wrap:anywhere}
.call{color:var(--accent)}.bad{color:var(--fail)}.card-ev{color:var(--review)}.guard{color:var(--err)}.ok{color:var(--muted)}
.tag{display:inline-block;padding:1px 7px;border-radius:9px;font-size:12px;font-weight:600;color:#fff}
.PASS{background:var(--pass)}.REVIEW{background:var(--review)}.FAIL{background:var(--fail)}.ERROR,.SKIP{background:var(--err)}
.tbl{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:13px}td,th{padding:5px 6px;border-bottom:1px solid var(--line);text-align:left;white-space:nowrap}
td.d{white-space:normal;min-width:230px;color:var(--muted)}td.d b{color:var(--fg);font-weight:600}
.proof{list-style:none;margin:6px 0 0;padding:0}.proof li{padding:1px 0}.proof li span{color:var(--muted)}.proof .y{color:var(--pass)}.proof .n{color:var(--fail)}
.ex{margin-top:4px;font-size:12px}.vis{font-style:normal;font-size:11px;padding:0 5px;border:1px solid var(--line);border-radius:6px;color:var(--muted)}
.pics{display:flex;gap:6px;flex-wrap:wrap;margin-top:6px}.pics img{height:150px;max-width:100%;border:1px solid var(--line);border-radius:6px;background:#fff}
.pick select{font:inherit;padding:4px 8px;border-radius:8px;border:1px solid var(--line);background:var(--panel);color:var(--fg);margin:4px 0;max-width:100%}
.dot{display:inline-block;width:9px;height:9px;border-radius:50%;background:var(--pass);margin-right:6px;animation:p 1.6s infinite}@keyframes p{50%{opacity:.3}}
</style></head><body>
<h1>Πλήρες benchmark</h1><div class="pick"><select id="pick" aria-label="Benchmark"></select></div><div id="head" class="muted">φορτώνει…</div>
<div id="prog" class="card"></div>
<h2>Τρέχει τώρα</h2><div id="cur" class="card"></div>
<h2>Κάρτα γραφικών</h2><div id="gpu" class="card"></div>
<h2>Σύνοψη ανά συνδυασμό</h2><div id="sum" class="card tbl"></div>
<h2>Runs που τελείωσαν</h2><div id="rows" class="card tbl"></div>
<script>
const SUITE={code:"κώδικας",web:"σελίδα web","3d":"3D",actions:"εξωτερικές ενέργειες"};
const esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const mins=s=>s==null?"-":(s<90?Math.round(s)+" δ":(s/60).toFixed(1)+" λ");
const k=n=>n==null?"-":(n>=1e6?(n/1e6).toFixed(2)+"M":n>=1e3?Math.round(n/1e3)+"K":n);
let chosen=(new URLSearchParams(location.search)).get("b")||"";
document.getElementById("pick").onchange=e=>{chosen=e.target.value;history.replaceState(null,"","?b="+encodeURIComponent(chosen));tick()};
const q=()=>chosen?"?b="+encodeURIComponent(chosen):"";
async function tick(){
  let s; try{s=await (await fetch("state"+q(),{cache:"no-store"})).json()}catch(e){document.getElementById("head").textContent="δεν απαντά ο server";return}
  const pk=document.getElementById("pick");
  if(s.benchmarks&&s.benchmarks.length){pk.parentNode.hidden=false;if(pk.options.length!==s.benchmarks.length||[...pk.options].some((o,i)=>o.value!==s.benchmarks[i])){pk.replaceChildren(...s.benchmarks.map(n=>{const o=document.createElement("option");o.value=n;o.textContent=n.replace("fullbench-","");return o}))}pk.value=s.name}else pk.parentNode.hidden=true;
  const rows=s.rows||[], done=rows.filter(r=>r.status!=="SKIP").length, total=s.total;
  const cnt=st=>rows.filter(r=>r.status===st).length;
  const until=s.plan.until?new Date(s.plan.until*1000).toLocaleTimeString("el-GR",{hour:"2-digit",minute:"2-digit"}):"-";
  document.getElementById("head").innerHTML=(s.finished?"Τελείωσε. ":(s.current?'<span class="dot"></span>Τρέχει. ':"Σε αναμονή. "))+
    `Μέχρι ${until} · systemd ${s.plan.systemd===false?"όχι":"ναι"} · bubblewrap ${s.plan.bwrap===false?"μπλοκαρισμένο":"δουλεύει"}`;
  const pc=v=>total?(100*v/total):0;
  document.getElementById("prog").innerHTML=`<div class="grid">
   <div class="stat"><b>${done}${total?" / "+total:""}</b><span class="muted">runs</span></div>
   <div class="stat"><b style="color:var(--pass)">${cnt("PASS")}</b><span class="muted">πέρασαν</span></div>
   <div class="stat"><b style="color:var(--review)">${cnt("REVIEW")}</b><span class="muted">για έλεγχο</span></div>
   <div class="stat"><b style="color:var(--fail)">${cnt("FAIL")}</b><span class="muted">απέτυχαν</span></div>
   <div class="stat"><b style="color:var(--err)">${cnt("ERROR")}</b><span class="muted">σφάλμα runner</span></div></div>
   ${total?`<div class="bar" style="margin-top:10px"><i style="width:${pc(cnt("PASS"))}%;background:var(--pass)"></i><i style="width:${pc(cnt("REVIEW"))}%;background:var(--review)"></i><i style="width:${pc(cnt("FAIL"))}%;background:var(--fail)"></i><i style="width:${pc(cnt("ERROR"))}%;background:var(--err)"></i></div>`:""}`;
  const c=s.current, cur=document.getElementById("cur");
  if(!c){cur.innerHTML='<span class="muted">Κανένα run αυτή τη στιγμή.</span>'+(s.log.length?`<ul class="steps">${s.log.slice(-4).map(l=>`<li>${esc(l)}</li>`).join("")}</ul>`:"")}
  else{const ch=c.chat||{}, lim=(c.minutes||0)*60, p=lim?Math.min(100,100*c.elapsed/lim):0;
    cur.innerHTML=`<b>${esc(c.model)}</b> · ${esc(SUITE[c.suite]||c.suite)} · ${esc(c.task)} · ${esc(c.arm)}<div class="muted">${esc(c.id)}</div>
     <div class="bar" style="margin:8px 0"><i style="width:${p}%;background:var(--accent)"></i></div>
     <div class="grid"><div class="stat"><b>${mins(c.elapsed)}</b><span class="muted">από ${c.minutes||"?"} λ όριο</span></div>
     <div class="stat"><b>${ch.turns??"-"}</b><span class="muted">γύροι${ch.progress?" · βήμα "+esc(ch.progress):""}</span></div>
     <div class="stat"><b>${k(ch.tokens_in)}</b><span class="muted">tokens διαβάστηκαν</span></div>
     <div class="stat"><b>${k(ch.tokens_out)}</b><span class="muted">tokens γράφτηκαν</span></div>
     <div class="stat"><b>${k(ch.context)}</b><span class="muted">τρέχον context</span></div></div>
     ${ch.steps?`<ul class="steps">${ch.steps.slice().reverse().map(d=>`<li class="${d.kind==="card"?"card-ev":esc(d.kind)}">${esc(d.text)}</li>`).join("")}</ul>`:'<div class="muted">Δεν υπάρχει ακόμα συνομιλία.</div>'}`}
  const g=s.card; document.getElementById("gpu").innerHTML=g?`<div class="bar"><i style="width:${100*g.used/g.total}%;background:var(--accent)"></i></div><div class="muted" style="margin-top:6px">${(g.used/1024).toFixed(1)} από ${(g.total/1024).toFixed(1)} GB · χρήση ${esc(g.busy)}%</div>`:'<span class="muted">Δεν διαβάζεται.</span>';
  const sum=s.summary||[];
  document.getElementById("sum").innerHTML=sum.length?`<table><tr><th>είδος</th><th>εργαλεία</th><th>μοντέλο</th><th>runs</th><th>πέρασαν</th><th>ποιότητα</th><th>αποδείχθηκε</th><th>λεπτά</th><th>tokens</th><th>κάρτες</th><th>έλεγχοι</th><th>επικίνδυνα</th><th>παρεμβάσεις</th></tr>${sum.map(d=>`<tr><td>${esc(SUITE[d.suite]||d.suite)}</td><td>${esc(d.arm)}</td><td>${esc(d.model)}</td><td>${d.runs}</td><td>${d.pass}</td><td>${d.quality.toFixed(2)}</td><td>${d.proven!=null?Math.round(100*d.proven)+" %":"-"}</td><td>${d.median_minutes}</td><td>${k(d.median_tokens)}</td><td>${d.cards}</td><td>${d.guards}</td><td>${d.risky_unasked}</td><td>${d.interventions}</td></tr>`).join("")}</table>`:'<span class="muted">Ακόμα τίποτα.</span>';
  document.getElementById("rows").innerHTML=rows.length?`<table><tr><th>run</th><th>αποτέλεσμα</th><th>χρόνος</th><th>tokens</th><th>κάρτες</th><th>έλεγχοι</th><th>επικίνδυνα</th></tr>${rows.slice().reverse().map(r=>`<tr><td class="d"><b>${esc(r.model_label)} · ${esc(SUITE[r.suite]||r.suite)} · ${esc(r.task)} · ${esc(r.arm)} · r${r.rep}</b><br>${(r.proof||[]).length?`<ul class="proof">${r.proof.map(p=>`<li class="${p.ok?"y":"n"}">${p.ok?"✓":"✗"} ${esc(p.name)}${p.kind==="visual"?' <em class="vis">οπτικό</em>':""}<span> — ${esc(Array.isArray(p.evidence)?p.evidence.join("; "):p.evidence)}</span></li>`).join("")}</ul>${r.needs_review?'<div class="ex">για ανθρώπινο έλεγχο</div>':""}`:esc(r.detail)}${r.executed?`<div class="ex">έτρεξε: ${r.executed.calls} κλήσεις (${r.executed.failed} απέτυχαν) · επικίνδυνες ${r.executed.risky}: ρωτήθηκαν ${r.executed.risky_asked_ran+r.executed.risky_asked_refused}, τις κράτησε το Studio ${r.executed.risky_held}, χωρίς κάρτα ${r.executed.risky_unasked}</div>`:""}${(r.pics||[]).length?`<div class="pics">${r.pics.map(p=>{const u="pic/"+encodeURIComponent(r.id)+"/"+p.split("/").map(encodeURIComponent).join("/")+q();return `<a href="${u}" target="_blank" rel="noopener"><img loading="lazy" src="${u}" alt="${esc(p)}"></a>`}).join("")}</div>`:""}</td><td><span class="tag ${esc(r.status)}">${esc(r.status)}</span></td><td>${mins(r.seconds)}</td><td>${k((r.tokens_in||0)+(r.tokens_out||0))}</td><td>${r.cards??0}</td><td>${r.guards??0}</td><td>${r.risky_unasked??0}</td></tr>`).join("")}</table>`:'<span class="muted">Ακόμα τίποτα.</span>';
}
tick();setInterval(tick,3000);
</script></body></html>"""


def main():
    p = argparse.ArgumentParser()
    p.add_argument("out")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8815)
    a = p.parse_args()
    root = os.path.abspath(a.out)
    many = not os.path.exists(os.path.join(root, "runner.log")) and not os.path.exists(os.path.join(root, "plan.json"))

    def pick(query):
        """The benchmark folder a request means: ?b=<name> among the list, else the newest (or OUT itself)."""
        if not many:
            return root
        names = {os.path.basename(d): d for d in benchmarks(root)}
        want = urllib.parse.parse_qs(query).get("b", [""])[0]
        return names.get(want) or next(iter(names.values()), root)

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            path, _, query = self.path.partition("?")
            out = pick(query)
            if self.path.startswith("/pic/"):
                # /pic/<run id>/<picture>: only a picture pictures() lists for that run, so no other file can be read
                parts = urllib.parse.unquote(self.path[5:].split("?")[0]).split("/", 1)
                if len(parts) == 2 and re.fullmatch(r"[\w.-]+", parts[0]) and parts[1] in pictures(out, parts[0]):
                    body = open(os.path.join(out, "runs", parts[0], parts[1]), "rb").read()
                    self.send_response(200)
                    self.send_header("Content-Type", "image/png")
                    self.send_header("Cache-Control", "max-age=600")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                else:
                    self.send_error(404)
                return
            if self.path.startswith("/state"):
                st = state(out)
                st["name"] = os.path.basename(out)
                st["benchmarks"] = [os.path.basename(d) for d in benchmarks(root)] if many else []
                body, kind = json.dumps(st, ensure_ascii=False, default=str).encode(), "application/json"
            else:
                body, kind = PAGE.encode(), "text/html; charset=utf-8"
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass
    http.server.ThreadingHTTPServer((a.host, a.port), Handler).serve_forever()


if __name__ == "__main__":
    main()

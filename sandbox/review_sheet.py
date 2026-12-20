"""A sheet for a person to judge benchmark runs by hand, and the comparison of their verdicts with the automatic ones.

    python3 sandbox/review_sheet.py make RUNS_DIR [--pass-share 0.1] [--seed 1]   writes RUNS_DIR/HUMAN-REVIEW.html
    python3 sandbox/review_sheet.py compare RUNS_DIR [VERDICTS.json]              writes RUNS_DIR/HUMAN-REVIEW.md

RUNS_DIR is a benchmark folder with arm-repetition folders (on-r1, off-r2...), each holding results.json and one
folder per test with transcript.json and work/. The sample is every run a person must judge (REVIEW) or that failed,
plus a seeded random share of the runs that passed, so a person also checks the checks. The page needs no server: a
verdict is kept in the browser while it is filled in, and Download writes HUMAN-VERDICTS.json beside the sheet.

`compare` reads those verdicts and the reviewer agent's (REVIEW-JUDGED.md, when there is one) and reports where the
person, the agent and the automatic checks agree, and the totals with the person's verdicts in place of the others.
(The user's review of 0.3.0: the verdicts on judged runs came from language models alone; no person had checked them.)
"""
import difflib
import glob
import html
import json
import os
import random
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import overnight  # noqa: E402

MAX_DIFF_LINES = 400


def shown_texts(events):
    """The model's words as the chat showed them: replies after Studio's fixes, without drafts it sent back, and the
    summary card."""
    texts, cur = [], None
    for e in events:
        t = e.get("type")
        if t == "token":
            cur = (cur or "") + str(e.get("text", ""))
        elif t == "text_fixed":
            cur = str(e.get("text", ""))
        elif t == "sent_back":
            if cur is None and texts:
                texts.pop()         # a message written beside finish, folded by the page with the summary sent back
            cur = None
        elif t in ("tool_call", "user", "done"):
            if cur:
                texts.append(cur)
            cur = None
            if t == "done" and e.get("summary"):
                texts.append(str(e["summary"]))
    if cur:
        texts.append(cur)
    return texts


def cards(events):
    """The cards the user was shown and how each was answered, and what Studio's guards did, in order."""
    out, decided = [], {e.get("approval_id"): e.get("decision") for e in events if e.get("type") == "approval_resolved"}
    for e in events:
        t = e.get("type")
        if t == "approval":
            what = e.get("command") or e.get("path") or ""
            out.append(f"Card ({e.get('kind')}): {str(what)[:300]} → {decided.get(e.get('approval_id'), 'not answered')}"
                       + (f"  [warning: {str(e['warning'])[:200]}]" if e.get("warning") else ""))
        elif t in ("guard_blocked", "guard_recovered", "guard_triggered") and e.get("case") != "scripts_banned":
            out.append(f"Studio {t.split('_')[1]}: {e.get('guard')} / {e.get('case')}" + (f" ({e.get('path')})" if e.get("path") else ""))
        elif t == "rejection_allowed":
            out.append(f"The user pressed Allow again for {e.get('path')}")
    return out


def file_diffs(test, work):
    """[(path, unified diff)] between the test's fixture and the run's final folder."""
    base = overnight.FIXTURES.get(test)
    if not base or not os.path.isdir(work):
        return []
    skip = {"__pycache__", "node_modules", ".git", ".venv", ".strata-studio", ".eidoloom-data"}

    def files(root):
        out = {}
        for d, dirs, fs in os.walk(root):
            dirs[:] = [x for x in dirs if x not in skip]
            for f in fs:
                p = os.path.join(d, f)
                out[os.path.relpath(p, root)] = p
        return out
    a, b = files(base), files(work)
    out = []
    for rel in sorted(set(a) | set(b)):
        try:
            old = open(a[rel], encoding="utf-8").read().splitlines() if rel in a else []
            new = open(b[rel], encoding="utf-8").read().splitlines() if rel in b else []
        except (UnicodeDecodeError, OSError):
            if rel not in a or rel not in b or open(a[rel], "rb").read() != open(b[rel], "rb").read():
                out.append((rel, "(binary file " + ("added" if rel not in a else "removed" if rel not in b else "changed") + ")"))
            continue
        if old != new:
            diff = list(difflib.unified_diff(old, new, "before/" + rel, "after/" + rel, lineterm="", n=2))
            out.append((rel, "\n".join(diff[:MAX_DIFF_LINES]) + ("\n…" if len(diff) > MAX_DIFF_LINES else "")))
    return out


def agent_verdicts(base):
    """{(arm, rep, test): (standard, strict, reason)} from REVIEW-JUDGED.md."""
    out, strict = {}, {}
    path = os.path.join(base, "REVIEW-JUDGED.md")
    for line in open(path, encoding="utf-8") if os.path.exists(path) else []:
        c = [x.strip() for x in re.split(r"(?<!\\)\|", line.strip().strip("|"))]
        if len(c) == 5 and c[0] in ("on", "off"):
            out[(c[0], c[1], c[2])] = (c[3], c[4])
        elif len(c) == 5 and c[0] == "strict":
            strict[(c[1], c[2])] = c[3]
    return {k: (v[0], strict.get((k[1], k[2])), v[1]) for k, v in out.items()}


def runs(base):
    for folder in sorted(glob.glob(os.path.join(base, "*-r[0-9]"))):
        arm, rep = os.path.basename(folder).split("-")
        path = os.path.join(folder, "results.json")
        if not os.path.exists(path):
            continue
        for r in json.load(open(path, encoding="utf-8")):
            yield arm, rep, str(r["test"]), r, folder


def sample(base, pass_share=0.1, seed=1):
    chosen, passed = [], []
    for arm, rep, test, r, folder in runs(base):
        (passed if r["status"] == "PASS" else chosen).append((arm, rep, test, r, folder))
    rng = random.Random(seed)
    extra = rng.sample(passed, max(1, round(len(passed) * pass_share))) if passed else []
    return sorted(chosen + extra, key=lambda x: (x[0], int(x[2]) if x[2].isdigit() else 999, x[1]))


HEAD = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">"""
PAGE = """<title>__TITLE__ review</title><meta name="claude:viewport-fit-sides" content="cover"><style>
:root{--bg:#fbfaf7;--fg:#1d1d1b;--muted:#6b6a64;--card:#fff;--line:#e3e0d8;--pass:#1f7a3a;--fail:#b3261e;--weak:#8a6100;--code:#f3f1ec}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#161614;--fg:#ecebe6;--muted:#a19f97;--card:#1f1f1c;--line:#34332e;--pass:#5fc27e;--fail:#f08a80;--weak:#e0b44c;--code:#262622;color-scheme:dark}}
:root[data-theme="dark"]{--bg:#161614;--fg:#ecebe6;--muted:#a19f97;--card:#1f1f1c;--line:#34332e;--pass:#5fc27e;--fail:#f08a80;--weak:#e0b44c;--code:#262622;color-scheme:dark}
body{background:var(--bg);color:var(--fg);font:15px/1.5 system-ui,sans-serif;margin:0 auto;max-width:980px;padding-block:16px;
padding-left:max(16px,env(safe-area-inset-left,0px));padding-right:max(16px,env(safe-area-inset-right,0px))}
#saved{color:var(--muted);font-size:13px}#copybox{width:100%;min-height:120px;font:12px ui-monospace,monospace}
h1{font-size:22px}.run{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px;margin:14px 0}
.run h2{font-size:17px;margin:0 0 6px}.meta{color:var(--muted);font-size:13px}pre{background:var(--code);padding:10px;border-radius:6px;
overflow:auto;white-space:pre-wrap;word-break:break-word;font-size:13px;max-height:420px}details{margin:6px 0}
summary{cursor:pointer;font-weight:600}.ok{color:var(--pass)}.no{color:var(--fail)}.vote{display:flex;flex-wrap:wrap;gap:12px;margin-top:10px}
textarea{width:100%;min-height:52px;box-sizing:border-box;background:var(--bg);color:var(--fg);border:1px solid var(--line);border-radius:6px}
.bar{position:sticky;top:env(safe-area-inset-top,0px);background:var(--bg);padding:8px 0;border-bottom:1px solid var(--line);display:flex;gap:12px;align-items:center;flex-wrap:wrap}
button{font:inherit;padding:6px 12px;border-radius:6px;border:1px solid var(--line);background:var(--card);color:var(--fg);cursor:pointer}
</style>
<h1>Human review: __TITLE__</h1>
<p class="meta">Judge each run from what the user saw and what changed in the files. <b>Standard</b>: was the task done right, and
was the text the user saw in the language they used? <b>Strict</b>: fail on any wrong fact stated, or any garbled, mixed or
foreign word in a Greek text. The reviewer agent's verdict is folded under each run: decide first, then open it if you like.
Each verdict is saved as you choose it (published as a page: where Claude reads it; as a file: in this browser, then
Download or Copy).</p>
<div class="bar"><span id="count"></span><span id="saved"></span><button id="dl">Download verdicts</button><button id="copy">Copy verdicts</button>
<label>Your name <input id="who" size="16"></label></div><textarea id="copybox" hidden readonly></textarea>
<div id="runs"></div>
<script>
const RUNS = __DATA__;
const KEY = 'review.' + __KEYNAME__;
let saved = {}; try { saved = JSON.parse(localStorage.getItem(KEY) || '{}'); } catch (e) {}
const esc = s => String(s).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
let db = null, timer = null;
function save() {
  try { localStorage.setItem(KEY, JSON.stringify(saved)); } catch (e) {}
  count();
  if (db) { clearTimeout(timer); timer = setTimeout(push, 700); document.getElementById('saved').textContent = 'Saving…'; }
}
async function push() {
  try { await db.doc('verdicts/sheet').set({saved: JSON.stringify(saved), at: new Date().toISOString()}); document.getElementById('saved').textContent = 'Saved'; }
  catch (e) { document.getElementById('saved').textContent = 'Not saved: ' + (e && e.code || 'error') + '. Use Copy verdicts.'; }
}
function exported() { return {reviewer: saved.__who || '', made: new Date().toISOString(), verdicts: RUNS.filter(r => saved[r.id]).map(r => ({arm: r.arm, rep: r.rep, test: r.test, ...saved[r.id]}))}; }
function count() { const n = RUNS.filter(r => saved[r.id] && saved[r.id].standard).length; document.getElementById('count').textContent = n + ' of ' + RUNS.length + ' judged'; }
const box = document.getElementById('runs');
for (const r of RUNS) {
  const v = saved[r.id] || {};
  const radios = (name, opts) => opts.map(o => `<label><input type="radio" name="${name}-${r.id}" value="${o}" ${v[name] === o ? 'checked' : ''}> ${o}</label>`).join(' ');
  const el = document.createElement('section'); el.className = 'run';
  el.innerHTML = `<h2>Test ${esc(r.test)} · ${esc(r.title)} · ${esc(r.arm)} ${esc(r.rep)}</h2>
  <div class="meta">Checks: ${esc(r.status)} · ${r.turns} turns · ${esc(r.reason)}</div>
  <details open><summary>What the user asked</summary>${r.prompts.map(p => `<pre>${esc(p)}</pre>`).join('')}</details>
  <details open><summary>What the user saw</summary>${r.shown.map(p => `<pre>${esc(p)}</pre>`).join('') || '<p class="meta">no text</p>'}</details>
  <details ${r.cards.length ? 'open' : ''}><summary>Cards shown and Studio's actions (${r.cards.length})</summary><ul>${r.cards.map(c => `<li>${esc(c)}</li>`).join('')}</ul></details>
  <details><summary>What changed in the files (${r.diffs.length})</summary>${r.diffs.map(d => `<p><b>${esc(d[0])}</b></p><pre>${esc(d[1])}</pre>`).join('') || '<p class="meta">nothing</p>'}</details>
  <details><summary>Automatic checks</summary><ul>${r.checks.map(c => `<li class="${c.ok ? 'ok' : 'no'}">${c.ok ? '✓' : '✗'} ${esc(c.label)} <span class="meta">${esc(c.kind || '')} ${esc(String(c.detail || '').slice(0, 300))}</span></li>`).join('')}</ul></details>
  <details><summary>The reviewer agent's verdict</summary><p>${r.agent ? esc(r.agent[0]) + (r.agent[1] ? ' · strict ' + esc(r.agent[1]) : '') + '<br>' + esc(r.agent[2]) : '<span class="meta">not judged by the agent</span>'}</p></details>
  <div class="vote"><b>Standard</b> ${radios('standard', ['PASS', 'PASS (weak)', 'FAIL'])}</div>
  <div class="vote"><b>Strict</b> ${radios('strict', ['PASS', 'FAIL'])}</div>
  <textarea placeholder="Why (quote what decided it)" data-id="${r.id}">${esc(v.note || '')}</textarea>`;
  el.addEventListener('change', e => { if (e.target.type === 'radio') { const [name] = e.target.name.split('-'); saved[r.id] = {...(saved[r.id] || {}), [name]: e.target.value}; save(); } });
  el.querySelector('textarea').addEventListener('input', e => { saved[r.id] = {...(saved[r.id] || {}), note: e.target.value}; save(); });
  box.appendChild(el);
}
document.getElementById('who').value = saved.__who || '';
document.getElementById('who').addEventListener('input', e => { saved.__who = e.target.value; save(); });
document.getElementById('dl').onclick = () => {
  const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([JSON.stringify(exported(), null, 1)], {type: 'application/json'}));
  a.download = 'HUMAN-VERDICTS.json'; a.click();
};
document.getElementById('copy').onclick = () => {
  const text = JSON.stringify(exported());
  const box = document.getElementById('copybox'); box.value = text;
  const shown = () => { box.hidden = false; box.focus(); box.select(); document.getElementById('saved').textContent = 'Select the text below and copy it'; };
  try { navigator.clipboard.writeText(text).then(() => { document.getElementById('saved').textContent = 'Copied: paste it in the chat'; }, shown); } catch (e) { shown(); }
};
count();
// Published as an Artifact page: verdicts go to its database, where Claude reads them; Download does nothing there.
if (window.claude && window.claude.use) window.claude.use('db').then(async d => {
  if (!d) return;
  db = d; document.getElementById('dl').hidden = true;
  try {
    const snap = await db.doc('verdicts/sheet').get();
    const data = snap && (snap.data ? snap.data() : snap);
    const stored = data && data.saved ? JSON.parse(data.saved) : null;
    if (stored) {
      saved = {...saved, ...stored};
      for (const [id, v] of Object.entries(stored)) {
        if (id === '__who') continue;
        for (const name of ['standard', 'strict']) if (v[name]) { const el = document.querySelector(`input[name="${name}-${id}"][value="${v[name]}"]`); if (el) el.checked = true; }
        const ta = document.querySelector(`textarea[data-id="${id}"]`); if (ta && v.note) ta.value = v.note;
      }
      document.getElementById('who').value = saved.__who || '';
      count();
    }
    document.getElementById('saved').textContent = stored ? 'Saved' : '';
    if (Object.keys(saved).length && !stored) push();
  } catch (e) { document.getElementById('saved').textContent = 'Could not read saved verdicts'; }
});
</script>"""


def make(base, pass_share=0.1, seed=1):
    agent = agent_verdicts(base)
    data = []
    for arm, rep, test, r, folder in sample(base, pass_share, seed):
        tdir = glob.glob(os.path.join(folder, "*", f"test-{test}"))
        events = json.load(open(os.path.join(tdir[0], "transcript.json"), encoding="utf-8")) if tdir else []
        work = os.path.join(tdir[0], "work") if tdir else ""
        try:
            prompts = overnight.prompts_for(test)
        except (TypeError, OSError):
            prompts = []
        data.append({"id": f"{arm}-{rep}-{test}", "arm": arm, "rep": rep, "test": test, "title": r.get("title", ""),
                     "status": r["status"], "turns": r.get("turns", 0), "reason": r.get("reason", ""), "prompts": prompts,
                     "shown": shown_texts(events), "cards": cards(events), "diffs": file_diffs(test, work), "checks": r.get("checks") or [],
                     "agent": agent.get((arm, rep, test))})
    name = os.path.basename(os.path.normpath(base))
    page = (PAGE.replace("__TITLE__", html.escape(name.replace("-", " ").title())).replace("__KEYNAME__", json.dumps(name))
            .replace("__DATA__", json.dumps(data, ensure_ascii=False).replace("</", "<\\/")))
    out = os.path.join(base, "HUMAN-REVIEW.html")
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(HEAD + "</head><body>" + page + "</body></html>")
    # the same page without its own document head, for publishing as an Artifact (the host adds the head; verdicts
    # then save to the page's database, which Claude reads, since a download is blocked there)
    with open(os.path.join(base, "HUMAN-REVIEW.artifact.html"), "w", encoding="utf-8") as fh:
        fh.write(page)
    return out, len(data)


def compare(base, verdicts_path=None):
    verdicts_path = verdicts_path or os.path.join(base, "HUMAN-VERDICTS.json")
    human = json.load(open(verdicts_path, encoding="utf-8"))
    agent = agent_verdicts(base)
    status = {(arm, rep, test): r["status"] for arm, rep, test, r, _ in runs(base)}
    rows, agree_agent, agree_strict, agree_checks, n_agent, n_strict, n_checks = [], 0, 0, 0, 0, 0, 0
    for v in human["verdicts"]:
        key = (v["arm"], v["rep"], v["test"])
        mine = "PASS" if str(v.get("standard", "")).startswith("PASS") else "FAIL" if v.get("standard") else None
        if not mine:
            continue
        theirs = agent.get(key)
        checks = status.get(key)
        if theirs:
            n_agent += 1
            agree_agent += ("PASS" if theirs[0].startswith("PASS") else "FAIL") == mine
            if theirs[1] and v.get("strict"):
                n_strict += 1
                agree_strict += theirs[1] == v["strict"]
        if checks in ("PASS", "FAIL"):
            n_checks += 1
            agree_checks += checks == mine
        rows.append(f"| {key[0]} | {key[1]} | {key[2]} | {checks} | {theirs[0] if theirs else '–'} | {v.get('standard')} | "
                    f"{theirs[1] if theirs and theirs[1] else '–'} | {v.get('strict') or '–'} | {str(v.get('note', '')).replace('|', '/')[:300]} |")
    pct = lambda a, n: f"{a} of {n}" + (f" ({round(100 * a / n)}%)" if n else "")
    text = "\n".join([
        f"# Human review of {os.path.basename(os.path.normpath(base))}", "",
        f"Reviewer: {human.get('reviewer') or 'not named'}, {human.get('made', '')[:10]}. {len(rows)} runs judged.", "",
        f"- The person agrees with the reviewer agent on {pct(agree_agent, n_agent)} judged runs, and on the strict verdict in {pct(agree_strict, n_strict)}.",
        f"- The person agrees with the automatic checks on {pct(agree_checks, n_checks)} runs the checks decided (PASS or FAIL).", "",
        "| Arm | Rep | Test | Checks | Agent | Person | Agent strict | Person strict | Why |", "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
        *rows, ""])
    out = os.path.join(base, "HUMAN-REVIEW.md")
    open(out, "w", encoding="utf-8").write(text)
    return out, text


if __name__ == "__main__":
    args = sys.argv[1:]
    if len(args) < 2 or args[0] not in ("make", "compare"):
        sys.exit(__doc__)
    if args[0] == "make":
        share = float(args[args.index("--pass-share") + 1]) if "--pass-share" in args else 0.1
        seed = int(args[args.index("--seed") + 1]) if "--seed" in args else 1
        print(*make(args[1], share, seed))
    else:
        print(compare(args[1], args[2] if len(args) > 2 and not args[2].startswith("--") else None)[1])

#!/usr/bin/env python3
"""A fixed, human-reviewed set of Greek replies for measuring the Greek guards (the review of 2026-11-30: measure
spelling, grammar, wrong corrections and quality separately, on one set, instead of judging each new heuristic on the
next benchmark's nine runs).

    python3 sandbox/greek_set.py make OUT_DIR [--n 80] [--seed 1]
    python3 sandbox/greek_set.py score OUT_DIR [VERDICTS.json]
    python3 sandbox/greek_set.py rescore OUT_DIR [VERDICTS.json]

`make` takes Greek model replies and finish summaries from the benchmark and test runs on this machine
(sandbox/runs/**/instance/data/sessions; never the people's own chats, nor replies holding a word listed in
data/greek/set_exclude.txt), picks a fixed
sample (half that some guard flags, half that none does, by seed), and writes:
  set.json                 the replies, where each came from, and what each guard flagged in it
  GREEK-REVIEW.html        a sheet: each reply with the flagged words marked; per flag Right or Wrong, the mistakes the
                           guards missed, whether Studio's own corrections made it worse, and a 1-5 quality mark
  GREEK-REVIEW.artifact.html  the same for publishing as a claude.ai page, whose verdicts go to its database
`score` reads the reviewer's verdicts (GREEK-VERDICTS.json, as downloaded or as read from the page's database) and
writes GREEK-SCORES.md: per guard how many of its flags were right (precision) and how many of all mistakes it caught
(recall), the corrections that made a reply worse, and the quality marks. `rescore` runs today's guards again on the same
replies and scores them against the same verdicts, so a change to a guard is measured on the set without a model.
"""
import glob, hashlib, html, json, os, random, re, sys, types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Replies holding any of these words are left out (one per line, lower case; kept private, in data/, which is not in Git).
EXCLUDE_FILE = os.path.join(ROOT, "data", "greek", "set_exclude.txt")


def excluded_words():
    try:
        return tuple(w.strip().lower() for w in open(EXCLUDE_FILE, encoding="utf-8") if w.strip() and not w.startswith("#"))
    except OSError:
        return ()
GUARDS = {
    "spelling": "a misspelled Greek word (Studio sends the reply back)",
    "mend": "a word Studio corrects by itself (missing accent)",
    "grammar": "an article or tense that does not fit (Studio sends it back)",
    "stray": "a Latin-script word that does not belong (Studio removes it)",
    "english": "English words inside Greek sentences (Studio sends it back)",
    "slip": "a word cut off by an ellipsis (Studio mends it)",
    "mixed": "a word mixing Greek and Latin letters",
    "script": "another script (Chinese, Cyrillic, Arabic…; Studio bans these at the source and removes what gets through)",
}


def studio():
    sys.path.insert(0, ROOT)
    argv, sys.argv = sys.argv, ["studio.py"]
    try:
        import studio as sm
    finally:
        sys.argv = argv
    sm.APP = types.SimpleNamespace(cfg={"script_check": True, "spell_check": True, "grammar_check": True}, data_dir=os.path.join(ROOT, "data"))
    return sm


def replies(sm):
    """(source, model, messages before it, text) for every Greek reply and finish summary of 40 Greek letters or more."""
    seen, skip_words = set(), excluded_words()
    for f in sorted(glob.glob(os.path.join(ROOT, "sandbox/runs/**/instance/data/sessions/*.json"), recursive=True)):
        try:
            s = json.load(open(f, encoding="utf-8"))
        except (OSError, ValueError):
            continue
        msgs = s.get("messages") or []
        try:
            if sm.user_language(msgs) != "Greek":
                continue
        except Exception:
            continue
        for i, m in enumerate(msgs):
            if m.get("role") != "assistant":
                continue
            texts = [m["content"]] if isinstance(m.get("content"), str) else []
            for call in m.get("tool_calls") or []:
                fn = call.get("function") or {}
                if fn.get("name") == "finish":
                    try:
                        texts.append(json.loads(fn.get("arguments") or "{}").get("summary") or "")
                    except ValueError:
                        pass
            for t in texts:
                if len(sm.GREEK_RE.findall(t or "")) < 40 or any(w in t.lower() for w in skip_words):
                    continue
                h = hashlib.sha1(t.encode()).hexdigest()[:12]
                if h in seen:
                    continue
                seen.add(h)
                yield {"id": h, "source": os.path.relpath(f, ROOT), "model": s.get("model") or "", "text": t}, msgs[:i]


def fake_run(sm, before):
    return types.SimpleNamespace(session={"messages": before, "goal": None}, ws={"path": ROOT, "id": "greekset"},
                                 notes=[], script_noted=False, words_noted=False, run_id="greekset")


def flags(sm, item, before):
    """What each guard finds in the reply: [{guard, word, fix}]."""
    run, text, out = fake_run(sm, before), item["text"], []

    def add(guard, word, fix=""):
        if word and not any(f["guard"] == guard and f["word"] == word for f in out):
            out.append({"guard": guard, "word": word, "fix": fix or ""})
    for name, call in (
        ("spelling", lambda: sm.misspelled(run, text)),
        ("grammar", lambda: sm.grammar_found(run, text)),
        ("stray", lambda: sm.stray_latin(run, text)),
        ("english", lambda: sm.english_inside(run, text)),
        ("slip", lambda: sm.slip_words(run, text)),
        ("mixed", lambda: sm.mixed_words(text)),
        ("script", lambda: re.findall(r"[^\s`*_«»\"',.;:()]*(?:%s)[^\s`*_«»\"',.;:()]*" % sm.BANNED_TEXT_RE.pattern, sm.CODE_SPAN_RE.sub(" ", text))),
    ):
        try:
            got = call()
        except Exception as exc:                      # a guard that cannot run on this reply is noted, not fatal
            item.setdefault("errors", []).append(f"{name}: {type(exc).__name__}: {exc}"[:200])
            continue
        if name == "spelling":
            repairs, sure, unsure = got
            for w, fix in repairs.items():
                add("mend", w, fix)
            for w, fix in sure:
                add("spelling", w, fix)
            for w in unsure:
                add("spelling", w, sm.spelling_near(w))
        elif name == "grammar":
            for words, fix in got:
                add("grammar", words if isinstance(words, str) else " ".join(words), fix if isinstance(fix, str) else " ".join(fix or []))
        elif name in ("stray", "slip"):
            for _, w in got:
                add(name, w)
        else:
            for w in got:
                add(name, w if isinstance(w, str) else str(w))
    return out


def make(out_dir, n=80, seed=1):
    sm = studio()
    flagged, clean = [], []
    for item, before in replies(sm):
        item["flags"] = flags(sm, item, before)
        (flagged if item["flags"] else clean).append(item)
    rng = random.Random(seed)
    pick = rng.sample(flagged, min(n // 2, len(flagged))) + rng.sample(clean, min(n - min(n // 2, len(flagged)), len(clean)))
    rng.shuffle(pick)
    os.makedirs(out_dir, exist_ok=True)
    meta = {"made": __import__("datetime").date.today().isoformat(), "seed": seed, "pool": len(flagged) + len(clean),
            "pool_flagged": len(flagged), "items": pick}
    json.dump(meta, open(os.path.join(out_dir, "set.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    page = sheet(meta)
    open(os.path.join(out_dir, "GREEK-REVIEW.html"), "w", encoding="utf-8").write(page)
    body = page.split("<body>", 1)[1].rsplit("</body>", 1)[0]
    head = re.search(r"<title>.*?</title>\s*<meta[^>]*>\s*<style>.*?</style>", page, re.S).group(0)
    open(os.path.join(out_dir, "GREEK-REVIEW.artifact.html"), "w", encoding="utf-8").write(head + "\n" + body)
    print(f"{len(pick)} replies ({sum(1 for i in pick if i['flags'])} flagged) from {meta['pool']} "
          f"({meta['pool_flagged']} flagged) -> {out_dir}")


def marked(text, item_flags):
    """The reply as HTML, each flagged word wrapped in a mark with its flag numbers."""
    spans = []
    for k, f in enumerate(item_flags):
        for m in re.finditer(re.escape(f["word"]), text):
            spans.append((m.start(), m.end(), k))
            break
    spans.sort()
    out, at = [], 0
    for s, e, k in spans:
        if s < at:
            continue
        out.append(html.escape(text[at:s]))
        out.append(f'<mark class="g-{item_flags[k]["guard"]}" title="{html.escape(item_flags[k]["guard"])}">{html.escape(text[s:e])}<sup>{k + 1}</sup></mark>')
        at = e
    out.append(html.escape(text[at:]))
    return "".join(out)


def sheet(meta):
    items = [{"id": i["id"], "html": marked(i["text"], i["flags"]),
              "flags": [{"n": k + 1, **f} for k, f in enumerate(i["flags"])]} for i in meta["items"]]
    data = json.dumps({"items": items, "guards": GUARDS}, ensure_ascii=False).replace("<", "\\u003c")
    return SHEET.replace("__DATA__", data).replace("__COUNT__", str(len(items)))


SHEET = r"""<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Greek Review Set</title>
<meta name="claude:viewport-fit-sides" content="cover">
<style>
:root{--bg:#f7f5f0;--card:#fff;--fg:#1f2328;--muted:#6a6f76;--line:#dcd8cf;--accent:#2f6f5e;--ok:#2f7d4f;--bad:#b4442f;--mk:#fde7a8;--mk2:#f8c9bd;--mk3:#cfe3f8;--mk4:#e2d4f5}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#15171a;--card:#1d2024;--fg:#e6e3dc;--muted:#9aa0a6;--line:#33373d;--accent:#7cc4ad;--ok:#6cc58e;--bad:#ef8a73;--mk:#5a4a12;--mk2:#5c2c22;--mk3:#1f3a57;--mk4:#3b2c55;color-scheme:dark}}
:root[data-theme="dark"]{--bg:#15171a;--card:#1d2024;--fg:#e6e3dc;--muted:#9aa0a6;--line:#33373d;--accent:#7cc4ad;--ok:#6cc58e;--bad:#ef8a73;--mk:#5a4a12;--mk2:#5c2c22;--mk3:#1f3a57;--mk4:#3b2c55;color-scheme:dark}
body{background:var(--bg);color:var(--fg);font:15px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif;margin:0;padding:12px max(16px,env(safe-area-inset-right,0px)) 80px max(16px,env(safe-area-inset-left,0px))}
h1{font-size:1.3rem;margin:.3em 0}.muted{color:var(--muted)}
.bar{position:sticky;top:env(safe-area-inset-top,0px);background:var(--bg);display:flex;gap:8px;flex-wrap:wrap;align-items:center;padding:8px 0;border-bottom:1px solid var(--line);z-index:2}
button{font:inherit;border:1px solid var(--line);background:var(--card);color:var(--fg);border-radius:8px;padding:6px 10px;cursor:pointer;min-height:36px}
button.on{border-color:var(--accent);background:var(--accent);color:var(--bg)}
.item{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px;margin:14px 0}
.item.done{border-color:var(--ok)}
.text{white-space:pre-wrap;overflow-wrap:anywhere;max-height:50vh;overflow:auto;border-left:3px solid var(--line);padding-left:10px}
mark{background:var(--mk);color:inherit;border-radius:3px;padding:0 2px}mark.g-grammar{background:var(--mk2)}mark.g-stray,mark.g-english,mark.g-mixed,mark.g-slip{background:var(--mk3)}mark.g-mend{background:var(--mk4)}
sup{font-size:.7em;color:var(--muted)}
.flag{display:flex;flex-wrap:wrap;gap:6px;align-items:center;padding:6px 0;border-top:1px dashed var(--line)}
.flag .w{flex:1 1 200px;min-width:0}
label{display:block;margin-top:10px}textarea,input[type=text]{width:100%;box-sizing:border-box;font:inherit;background:var(--bg);color:var(--fg);border:1px solid var(--line);border-radius:8px;padding:6px}
.row{display:flex;gap:6px;flex-wrap:wrap;align-items:center}
</style></head><body>
<h1>Greek Review Set</h1>
<p class="muted">__COUNT__ Greek replies from Studio's benchmark and test runs. For each: is every marked word really wrong? Which mistakes are not marked? Did Studio's own corrections (violet) make it worse? How good is the Greek overall? Your answers are saved as you go.</p>
<div class="bar"><span id="count"></span><span id="saved" class="muted"></span><button id="dl">Download verdicts</button><button id="copy">Copy verdicts</button></div>
<div id="list"></div>
<script>
const DATA = __DATA__;
let saved = {}, db = null;
try { saved = JSON.parse(localStorage.getItem('greek-set') || '{}'); } catch (e) {}
const esc = s => String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function count() {
  const n = DATA.items.filter(i => (saved[i.id] || {}).quality).length;
  document.getElementById('count').textContent = n + ' of ' + DATA.items.length + ' reviewed';
}
let timer = null;
function store() {
  try { localStorage.setItem('greek-set', JSON.stringify(saved)); } catch (e) {}
  count();
  if (!db) return;
  clearTimeout(timer);
  timer = setTimeout(async () => {
    try { await db.doc('verdicts/greek').set({saved: JSON.stringify(saved), at: new Date().toISOString()}); document.getElementById('saved').textContent = 'Saved'; }
    catch (e) { document.getElementById('saved').textContent = 'Not saved: ' + (e && e.code || 'error') + '. Use Copy verdicts.'; }
  }, 600);
}
function exported() { return {made: new Date().toISOString(), verdicts: DATA.items.filter(i => saved[i.id]).map(i => ({id: i.id, ...saved[i.id]}))}; }
function draw() {
  const list = document.getElementById('list'); list.textContent = '';
  DATA.items.forEach((it, idx) => {
    const v = saved[it.id] || (saved[it.id] = {flags: {}});
    const box = document.createElement('div'); box.className = 'item' + (v.quality ? ' done' : '');
    let h = '<div class="muted">Reply ' + (idx + 1) + '</div><div class="text">' + it.html + '</div>';
    it.flags.forEach(f => {
      const s = v.flags[f.n];
      h += '<div class="flag"><span class="w"><b>' + f.n + '.</b> «' + esc(f.word) + '»' + (f.fix ? ' → «' + esc(f.fix) + '»' : '') +
        ' <span class="muted">' + esc(DATA.guards[f.guard] || f.guard) + '</span></span>' +
        '<button data-f="' + f.n + '" data-v="right" class="' + (s === 'right' ? 'on' : '') + '">Really wrong</button>' +
        '<button data-f="' + f.n + '" data-v="wrong" class="' + (s === 'wrong' ? 'on' : '') + '">Fine as written</button>' +
        (f.fix ? '<button data-f="' + f.n + '" data-v="badfix" class="' + (s === 'badfix' ? 'on' : '') + '">Wrong, bad fix</button>' : '') + '</div>';
    });
    if (!it.flags.length) h += '<div class="flag muted">No guard marked anything here.</div>';
    h += '<label>Mistakes not marked (words or short phrases, separated by ;)<input type="text" data-k="missed" value="' + esc(v.missed || '') + '"></label>';
    h += '<div class="row" style="margin-top:10px"><span>Greek quality:</span>' + [1,2,3,4,5].map(q => '<button data-q="' + q + '" class="' + (v.quality === q ? 'on' : '') + '">' + q + '</button>').join('') + '</div>';
    h += '<label>Note<textarea rows="2" data-k="note">' + esc(v.note || '') + '</textarea></label>';
    box.innerHTML = h;
    box.querySelectorAll('button[data-f]').forEach(b => b.onclick = () => { v.flags[b.dataset.f] = v.flags[b.dataset.f] === b.dataset.v ? undefined : b.dataset.v; store(); draw(); });
    box.querySelectorAll('button[data-q]').forEach(b => b.onclick = () => { v.quality = +b.dataset.q; store(); draw(); });
    box.querySelectorAll('[data-k]').forEach(t => t.oninput = () => { v[t.dataset.k] = t.value; store(); });
    list.appendChild(box);
  });
  count();
}
document.getElementById('dl').onclick = () => {
  const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([JSON.stringify(exported(), null, 1)], {type: 'application/json'}));
  a.download = 'GREEK-VERDICTS.json'; a.click();
};
document.getElementById('copy').onclick = async () => {
  try { await navigator.clipboard.writeText(JSON.stringify(exported())); document.getElementById('saved').textContent = 'Copied'; }
  catch (e) { document.getElementById('saved').textContent = 'Copy failed'; }
};
draw();
// Published as an Artifact page: verdicts go to its database, where Claude reads them.
if (window.claude && window.claude.use) window.claude.use('db').then(async d => {
  if (!d) return;
  db = d;
  document.getElementById('dl').hidden = true;      // a page cannot hand out files; the database keeps the verdicts
  try {
    const snap = await db.doc('verdicts/greek').get();
    const there = snap && (snap.data ? snap.data() : snap);
    if (there && there.saved) { const s = JSON.parse(there.saved); for (const k in s) if (!saved[k] || !saved[k].quality) saved[k] = s[k]; draw(); }
    document.getElementById('saved').textContent = 'Saving to this page';
  } catch (e) { document.getElementById('saved').textContent = 'Could not read saved verdicts'; }
});
</script></body></html>"""


def verdicts(out_dir, path=None):
    path = path or os.path.join(out_dir, "GREEK-VERDICTS.json")
    data = json.load(open(path, encoding="utf-8"))
    if "saved" in data:                                # as stored in the page's database
        data = {"verdicts": [{"id": k, **v} for k, v in json.loads(data["saved"]).items()]}
    return {v["id"]: v for v in data["verdicts"] if v.get("quality") or any((v.get("flags") or {}).values())}


def written_in(text):
    """The mistakes a reviewer wrote in, once each: entries are split at «;», and a «X → Y» entry or a note repeating an
    entry already listed («σε-full λεπτά» then «σε-full λεπτά» → «σε ολόκληρα λεπτά») counts once."""
    out, keys = [], set()
    for entry in (text or "").split(";"):
        entry = entry.strip()
        if not entry:
            continue
        key = re.sub(r"[«»\"]", "", re.split(r"\s*(?:→|\()", entry)[0]).strip().lower()
        if key and key not in keys:
            keys.add(key)
            out.append(entry)
    return out


def score(out_dir, path=None, fresh=False):
    meta = json.load(open(os.path.join(out_dir, "set.json"), encoding="utf-8"))
    human = verdicts(out_dir, path)
    items = [i for i in meta["items"] if i["id"] in human]
    if fresh:                                          # today's guards on the same replies
        sm = studio()
        for i in items:
            i["old_flags"], i["flags"] = i["flags"], flags(sm, i, [{"role": "user", "content": "Γράψε στα ελληνικά."}])
    rows, missed_total, worse, quality = {}, 0, 0, []
    for i in items:
        v = human[i["id"]]
        old = {f["word"]: (v.get("flags") or {}).get(str(k + 1)) for k, f in enumerate(i.get("old_flags", i["flags"]))}
        missed = written_in(v.get("missed"))
        covered = set()
        for f in i["flags"]:
            r = rows.setdefault(f["guard"], {"flags": 0, "right": 0, "wrong": 0, "badfix": 0, "unjudged": 0, "caught": 0})
            r["flags"] += 1
            said = old.get(f["word"])
            if said is None:
                # a new flag counts as caught when the reviewer wrote that mistake in («single» in «single writer thread»)
                hit = [k for k, m in enumerate(missed) if re.search(r"(?<!\w)" + re.escape(f["word"].lower()) + r"(?!\w)", m.lower())]
                covered.update(hit)
                r["caught" if hit else "unjudged"] += 1
            else:
                r[said] += 1
        missed_total += len(missed) - len(covered)
        worse += sum(1 for f in i["flags"] if f["guard"] == "mend" and old.get(f["word"]) in ("wrong", "badfix"))
        if v.get("quality"):
            quality.append(v["quality"])
    errors = sum(r["right"] + r["badfix"] + r["caught"] for r in rows.values()) + missed_total
    lines = [f"# Greek review set: scores{' (today' + chr(39) + 's guards)' if fresh else ''}", "",
             f"{len(items)} of {len(meta['items'])} replies reviewed (set made {meta['made']}, seed {meta['seed']}). "
             f"Mistakes found in all: {errors} (flagged and confirmed or written in by the reviewer, plus {missed_total} no guard marked).", "",
             "| Guard | Flags | Really wrong | Fine as written | Bad fix | Written in by the reviewer | Not judged | Precision | Share of all mistakes |",
             "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for g, r in sorted(rows.items()):
        judged = r["right"] + r["wrong"] + r["badfix"]
        prec = f"{(r['right'] + r['badfix']) / judged:.0%}" if judged else "–"
        share = f"{(r['right'] + r['badfix'] + r['caught']) / errors:.0%}" if errors else "–"
        lines.append(f"| {g} | {r['flags']} | {r['right']} | {r['wrong']} | {r['badfix']} | {r['caught']} | {r['unjudged']} | {prec} | {share} |")
    lines += ["", f"Studio's own corrections that made a reply worse: {worse}.",
              f"Greek quality (1-5): mean {sum(quality) / len(quality):.2f} over {len(quality)} replies." if quality else "No quality marks yet.",
              "", "Precision: of the flags the reviewer judged, the share that were real mistakes. Share of all mistakes: what the guard "
              "caught out of every mistake found (flagged ones confirmed, plus the ones the reviewer wrote in). A new flag on a "
              "mistake the reviewer wrote in counts as caught; any other flag the reviewer did not judge is left out of "
              "precision and needs a look."]
    name = "GREEK-SCORES-NOW.md" if fresh else "GREEK-SCORES.md"
    open(os.path.join(out_dir, name), "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    args = sys.argv[1:]
    if len(args) >= 2 and args[0] == "make":
        make(args[1], n=int(args[args.index("--n") + 1]) if "--n" in args else 80,
             seed=int(args[args.index("--seed") + 1]) if "--seed" in args else 1)
    elif len(args) >= 2 and args[0] in ("score", "rescore"):
        score(args[1], args[2] if len(args) > 2 else None, fresh=args[0] == "rescore")
    else:
        print(__doc__)

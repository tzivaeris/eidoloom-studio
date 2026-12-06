#!/usr/bin/env python3
"""Real-model trial of the code tools (2026-12-06): language servers (errors after edits, find_symbol, rename_symbol), the
code map and helper agents, against the same runs with all three off. Three change tasks where a text search misleads:

  rename   rename the function pricing.calc_total, while Cart.calc_total (another thing) keeps its name
  param    give format_price a required currency, including a call through an alias (fmt = pricing.format_price)
  ts       give the TypeScript slugify a required separator, including callers through a re-export

    python3 sandbox/tools_trial.py OUT --model qwen4:35b-a3b-128k --gateway http://127.0.0.1:11434 --reps 2
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from eidoloom_sdk import Studio  # noqa: E402

TSC = os.path.expanduser("~/.local/opt/lsp/node_modules/typescript/bin/tsc")
NODE = shutil.which("node", path=os.path.expanduser("~/.local/opt/node/bin") + os.pathsep + os.environ.get("PATH", "")) or "node"

PY = {
    "shop/__init__.py": "",
    "shop/models.py": '''class Item:
    def __init__(self, name: str, price: float, qty: int = 1):
        self.name, self.price, self.qty = name, price, qty


class Cart:
    def __init__(self):
        self.items: list[Item] = []

    def add(self, item: Item) -> None:
        self.items.append(item)

    def calc_total(self) -> float:
        """The cart's own total, before tax (the pricing module adds tax)."""
        return sum(i.price * i.qty for i in self.items)
''',
    "shop/pricing.py": '''from shop.models import Item


def calc_total(items: list[Item], tax_rate: float) -> float:
    """Total with tax, rounded to cents."""
    return round(sum(i.price * i.qty for i in items) * (1 + tax_rate), 2)


def format_price(amount: float) -> str:
    return f"{amount:.2f}"
''',
    "shop/checkout.py": '''from shop import pricing
from shop.models import Cart


def receipt(cart: Cart, tax_rate: float = 0.24) -> str:
    net = cart.calc_total()
    gross = pricing.calc_total(cart.items, tax_rate)
    return f"net {pricing.format_price(net)} / total {pricing.format_price(gross)}"
''',
    "shop/report.py": '''from shop.pricing import calc_total, format_price
from shop.models import Cart


def daily(carts: list[Cart]) -> list[str]:
    fmt = format_price
    lines = []
    for n, cart in enumerate(carts, 1):
        lines.append(f"#{n}: {fmt(calc_total(cart.items, 0.24))}")
    return lines


def largest(carts: list[Cart]) -> float:
    return max((c.calc_total() for c in carts), default=0.0)
''',
    "shop/api.py": '''import shop.pricing as pricing
from shop.models import Cart, Item


def quote(entries: list[tuple[str, float, int]]) -> dict:
    cart = Cart()
    for name, price, qty in entries:
        cart.add(Item(name, price, qty))
    total = pricing.calc_total(cart.items, 0.24)
    return {"items": len(cart.items), "subtotal": cart.calc_total(), "total": total, "shown": pricing.format_price(total)}
''',
    "tests/__init__.py": "",
    "tests/test_shop.py": '''import unittest

from shop.api import quote
from shop.checkout import receipt
from shop.models import Cart, Item
from shop.report import daily, largest


class ShopTests(unittest.TestCase):
    def cart(self):
        c = Cart()
        c.add(Item("pen", 1.5, 2))
        c.add(Item("book", 10.0))
        return c

    def test_cart_total(self):
        self.assertEqual(self.cart().calc_total(), 13.0)

    def test_receipt(self):
        self.assertIn("net 13.00", receipt(self.cart()))
        self.assertIn("16.12", receipt(self.cart()))

    def test_report(self):
        self.assertEqual(len(daily([self.cart(), self.cart()])), 2)
        self.assertEqual(largest([self.cart()]), 13.0)

    def test_quote(self):
        self.assertEqual(quote([("a", 2.0, 3)])["total"], 7.44)


if __name__ == "__main__":
    unittest.main()
''',
}
TS = {
    "tsconfig.json": '{"compilerOptions": {"strict": true, "target": "ES2020", "module": "ES2020", "moduleResolution": "bundler", "noEmit": true}, "include": ["src"]}\n',
    "src/text.ts": '''export function slugify(text: string): string {
  return text.trim().toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
}
''',
    "src/index.ts": '''export { slugify } from "./text";
export { slugify as makeSlug } from "./text";
''',
    "src/posts.ts": '''import { slugify } from "./text";

export interface Post { title: string; slug: string }

export function newPost(title: string): Post {
  return { title, slug: slugify(title) };
}
''',
    "src/tags.ts": '''import { makeSlug } from "./index";

export function tagIds(tags: string[]): string[] {
  return tags.map((t) => makeSlug(t));
}
''',
    "src/routes.ts": '''import * as lib from "./index";

export function route(section: string, title: string): string {
  return "/" + lib.slugify(section) + "/" + lib.slugify(title);
}
''',
}
TASKS = {
    "rename": ("py", "Rename the function calc_total in shop/pricing.py to order_total, everywhere it is used, tests included. "
                     "Cart.calc_total in shop/models.py is a different thing and must keep its name. Then run the tests "
                     "(python3 -m unittest) and make sure they pass."),
    "param": ("py", "format_price in shop/pricing.py must take a second, required parameter currency: str and return the amount "
                    "followed by a space and the currency code (\"13.00 EUR\"). Update every call in the project to pass \"EUR\", "
                    "and the tests to expect it. Then run the tests (python3 -m unittest) and make sure they pass."),
    "ts": ("ts", "slugify in src/text.ts must take a second, required parameter sep: string and join the words with it instead of "
                 "\"-\". Update every call in src/ to pass \"-\" so the results stay the same. Do not change anything else."),
}
ARMS = {"tools": {"lsp": True, "repo_map": True, "subagents": True},
        "plain": {"lsp": False, "repo_map": False, "subagents": False}}


def make(folder, kind):
    files = PY if kind == "py" else TS
    for rel, text in files.items():
        path = os.path.join(folder, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as fh:
            fh.write(text)
    subprocess.run(["git", "init", "-q"], cwd=folder)
    subprocess.run(["git", "add", "-A"], cwd=folder)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "start"], cwd=folder)


def read(folder, rel):
    try:
        return open(os.path.join(folder, rel)).read()
    except OSError:
        return ""


def grade(task, folder):
    """(PASS|FAIL, [reasons])"""
    bad = []
    if task in ("rename", "param"):
        test = subprocess.run([sys.executable, "-m", "unittest", "-q"], cwd=folder, capture_output=True, text=True, timeout=120)
        if test.returncode != 0:
            bad.append("tests fail: " + test.stderr.strip().splitlines()[-1][:200] if test.stderr.strip() else "tests fail")
        code = {rel: read(folder, rel) for rel in PY if rel.endswith(".py")}
        if task == "rename":
            if "def order_total(" not in code["shop/pricing.py"]:
                bad.append("pricing has no order_total")
            if "def calc_total(self)" not in code["shop/models.py"]:
                bad.append("Cart.calc_total was renamed")
            for rel, text in code.items():
                if re.search(r"pricing\.calc_total|import[^\n]*\bcalc_total\b|(?<![.\w])calc_total\(c", text):
                    bad.append(f"{rel} still uses pricing.calc_total")
                if rel != "shop/models.py" and re.search(r"(cart|c|self\.cart\(\))\.order_total\(", text):
                    bad.append(f"{rel} renamed a Cart.calc_total call")
        else:
            if not re.search(r"def format_price\(amount: float, currency: str\)", code["shop/pricing.py"]):
                bad.append("format_price has no required currency")
            calls = sum(len(re.findall(r"(?:format_price|fmt)\(", t)) for r, t in code.items() if r != "shop/pricing.py" and not r.startswith("tests"))
            with_eur = sum(len(re.findall(r"(?:format_price|fmt)\([^()]*(?:\([^()]*\)[^()]*)*,\s*['\"]EUR['\"]\)", t))
                           for r, t in code.items() if r != "shop/pricing.py" and not r.startswith("tests"))
            if calls != 4 or with_eur != 4:
                bad.append(f"{with_eur} of {calls} calls pass EUR (4 expected)")
    else:
        run = subprocess.run([NODE, TSC, "-p", "."], cwd=folder, capture_output=True, text=True, timeout=120)
        if run.returncode != 0:
            bad.append("tsc: " + " | ".join(run.stdout.strip().splitlines()[:3])[:300])
        text = read(folder, "src/text.ts")
        if not re.search(r"slugify\(text: string, sep: string\)", text):
            bad.append("slugify has no required sep")
        for rel in ("src/posts.ts", "src/tags.ts", "src/routes.ts"):
            body = read(folder, rel)
            calls = re.findall(r"(?:slugify|makeSlug)\(([^()]*)\)", body)
            if not calls or not all(re.search(r",\s*['\"]-['\"]\s*$", c) for c in calls):
                bad.append(f"{rel}: {calls}")
        changed = subprocess.run(["git", "status", "--porcelain"], cwd=folder, capture_output=True, text=True).stdout.split("\n")
        extra = [l for l in changed if l.strip() and not re.search(r"src/(text|posts|tags|routes|index)\.ts$", l)]
        if extra:
            bad.append("other files changed: " + ", ".join(e.strip() for e in extra[:4]))
    return ("PASS" if not bad else "FAIL"), bad


def one(studio, out, task, arm, rep, model):
    kind, prompt = TASKS[task]
    folder = os.path.join(out, "work", f"{task}-{arm}-r{rep}")
    shutil.rmtree(folder, ignore_errors=True)
    os.makedirs(folder)
    make(folder, kind)
    ws = studio.open_folder(folder)
    events, t0 = [], time.time()
    run = studio.send(ws, prompt, model)
    result = run.wait(on_approval=lambda ev: "accept", on_event=events.append, minutes=25)
    status, why = grade(task, folder)
    tools = {}
    for e in events:
        if e.get("type") == "tool_call":
            key = ("sub:" if e.get("sub") else "") + e.get("name", "")
            tools[key] = tools.get(key, 0) + 1
    helpers = [e for e in events if e.get("type") == "subagent" and e.get("state") == "done"]
    guards = [f"{e.get('guard')}/{e.get('case')}" for e in events if str(e.get("type", "")).startswith("guard_")]
    rec = {"task": task, "arm": arm, "rep": rep, "status": status, "why": why, "reason": result["reason"], "turns": result["turns"],
           "calls": result["calls"], "tokens_in": result["tokens_in"] + sum(h.get("tokens_in", 0) for h in helpers),
           "main_tokens_in": result["tokens_in"], "tokens_out": result["tokens_out"], "seconds": round(time.time() - t0, 1),
           "tools": tools, "helpers": len(helpers), "lsp_notes": sum(1 for g in guards if g.startswith("lsp/")), "guards": guards}
    with open(os.path.join(out, "events", f"{task}-{arm}-r{rep}.jsonl"), "w") as fh:
        for e in events:
            fh.write(json.dumps(e, ensure_ascii=False) + "\n")
    return rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--model", required=True)
    ap.add_argument("--gateway", required=True)
    ap.add_argument("--reps", type=int, default=2)
    ap.add_argument("--tasks", default="rename,param,ts")
    ap.add_argument("--arms", default="tools,plain")
    a = ap.parse_args()
    out = os.path.abspath(a.out)
    os.makedirs(os.path.join(out, "events"), exist_ok=True)
    os.makedirs(os.path.join(out, "work"), exist_ok=True)
    results_path = os.path.join(out, "results.json")
    results = json.load(open(results_path)) if os.path.exists(results_path) else []
    done = {(r["task"], r["arm"], r["rep"]) for r in results}
    for rep in range(1, a.reps + 1):
        for task in a.tasks.split(","):
            for arm in a.arms.split(","):
                if (task, arm, rep) in done:
                    continue
                with Studio.private(a.gateway, folders=[os.path.join(out, "work")], data_dir=os.path.join(out, "studio", f"{task}-{arm}-r{rep}"),
                                    features=ARMS[arm]) as studio:
                    rec = one(studio, out, task, arm, rep, a.model)
                results.append(rec)
                json.dump(results, open(results_path, "w"), indent=1, ensure_ascii=False)
                print(f"{task:7} {arm:6} r{rep}: {rec['status']} {rec['seconds']:6.0f}s {rec['tokens_in']:>8,} tok  lsp {rec['lsp_notes']}  "
                      f"{json.dumps(rec['tools'])}  {'; '.join(rec['why'])[:200]}", flush=True)


if __name__ == "__main__":
    main()

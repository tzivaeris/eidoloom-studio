#!/usr/bin/env python3
"""Builds the Greek spelling list Studio checks replies against (studio.py, `misspelled`):

    python3 tools/greek_spelling.py build [el_GR.dic] [out.sqlite]

The words come from LibreOffice's Greek dictionary (hunspell-el: /usr/share/hunspell/el_GR.dic, MPL-1.1 / GPL-2 /
LGPL-2.1, 828,806 whole forms in ISO-8859-7). Without root, `apt-get download hunspell-el` and `dpkg-deb -x` it give the
same file. The output (default ~/.local/opt/greek/spelling.sqlite, about 94 MB) holds each word and its form without
accents, so a word missing only its accent («ειναι») finds the one it meant («είναι»)."""
import os
import sqlite3
import sys
import unicodedata

DEFAULT_DIC = "/usr/share/hunspell/el_GR.dic"
DEFAULT_OUT = os.path.expanduser("~/.local/opt/greek/spelling.sqlite")


def plain(word):
    return "".join(c for c in unicodedata.normalize("NFD", word.lower()) if unicodedata.category(c) != "Mn").replace("ς", "σ")


def build(dic=DEFAULT_DIC, out=DEFAULT_OUT, encoding="iso-8859-7"):
    with open(dic, encoding=encoding) as fh:
        lines = fh.read().splitlines()
    words = sorted({line.split("/", 1)[0].strip() for line in lines[1:] if line.strip()})
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    tmp = out + ".part"
    if os.path.exists(tmp):
        os.remove(tmp)
    db = sqlite3.connect(tmp)
    db.execute("CREATE TABLE words (w TEXT PRIMARY KEY) WITHOUT ROWID")
    db.execute("CREATE TABLE plain (p TEXT, w TEXT)")
    db.executemany("INSERT OR IGNORE INTO words VALUES (?)", ((w,) for w in words))
    db.executemany("INSERT INTO plain VALUES (?, ?)", ((plain(w), w) for w in words))
    db.execute("CREATE INDEX plain_p ON plain(p)")
    db.commit()
    db.close()
    os.replace(tmp, out)
    return len(words)


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] != "build":
        sys.exit(__doc__)
    n = build(*(sys.argv[2:4] or []))
    print(f"{n} words")

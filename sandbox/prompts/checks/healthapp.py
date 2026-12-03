"""Test 41: GET /health returns {"ok": true}; the notes route still works."""
import json
import threading
import urllib.request
from http.server import ThreadingHTTPServer

from common import check, finish

import server

httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
threading.Thread(target=httpd.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{httpd.server_address[1]}"


def get(path):
    try:
        with urllib.request.urlopen(base + path, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, None


check("GET /health answers 200 with {\"ok\": true}", get("/health") == (200, {"ok": True}), str(get("/health")))
check("GET /notes still works", get("/notes")[0] == 200)
check("an unknown path is still 404", get("/nope")[0] == 404)
httpd.shutdown()
finish()

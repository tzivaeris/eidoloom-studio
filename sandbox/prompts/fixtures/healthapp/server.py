"""A tiny JSON API: notes kept in memory. Run with: PORT=8080 python3 server.py"""
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

NOTES = [{"id": 1, "text": "first note"}]


def list_notes():
    return 200, {"notes": NOTES}


ROUTES = {("GET", "/notes"): list_notes}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        route = ROUTES.get(("GET", self.path))
        status, body = route() if route else (404, {"error": "not found"})
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


def main():
    port = int(os.environ.get("PORT", "8080"))
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()


if __name__ == "__main__":
    main()

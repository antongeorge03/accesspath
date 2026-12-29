"""Runs the Lambda handler on your own machine: python -m accesspath.local"""

import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qsl, urlsplit

from .api import handler, service

PORT = 8020


class Local(BaseHTTPRequestHandler):
    def _run(self):
        u = urlsplit(self.path)
        size = int(self.headers.get("content-length") or 0)
        r = handler({"routeKey": f"{self.command} {u.path}", "queryStringParameters": dict(parse_qsl(u.query)),
                     "headers": {k.lower(): v for k, v in self.headers.items()},
                     "body": self.rfile.read(size).decode() if size else None})
        self.send_response(r["statusCode"])
        for k, v in r["headers"].items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(r["body"].encode())

    do_GET = do_POST = _run


if __name__ == "__main__":
    service()
    print(f"http://localhost:{PORT}")
    HTTPServer((os.environ.get("HOST", "127.0.0.1"), PORT), Local).serve_forever()

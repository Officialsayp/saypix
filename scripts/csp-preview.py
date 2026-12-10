"""Loopback-only static browser fixture. Never install on a production host."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

POLICY = "default-src 'self'; base-uri 'none'; object-src 'none'; frame-ancestors 'none'; form-action 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; connect-src 'self'; worker-src 'none'; frame-src 'none'"


class CandidateHandler(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Content-Security-Policy", POLICY)
        super().end_headers()


if __name__ == "__main__":
    dist = Path(__file__).resolve().parents[1] / "dist"
    if not (dist / "en/index.html").is_file() or not (dist / "ru/index.html").is_file():
        raise SystemExit("Build both languages before starting the CSP fixture")
    with ThreadingHTTPServer(
        ("127.0.0.1", 4173), partial(CandidateHandler, directory=str(dist))
    ) as server:
        server.serve_forever()

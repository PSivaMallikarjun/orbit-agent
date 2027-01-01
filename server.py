import json
import logging
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from agent import transact


def worker():
    while True:
        try:
            transact('tick')
        except Exception:
            logging.exception('Worker transaction failed')
        time.sleep(0.5)


class Handler(BaseHTTPRequestHandler):
    def respond(self, data, status=200, mime='application/json'):
        if not isinstance(data, bytes):
            data = json.dumps(data).encode()
        self.send_response(status)
        self.send_header('Content-Type', mime)
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def allowed(self):
        return self.headers.get('Host') in ('localhost:8765','127.0.0.1:8765')

    def do_GET(self):
        if not self.allowed():
            return self.send_error(403)
        if self.path == '/':
            return self.respond(Path(__file__).with_name('agent.html').read_bytes(), mime='text/html; charset=utf-8')
        if self.path == '/api':
            return self.respond(transact())
        self.send_error(404)

    def do_POST(self):
        if not self.allowed() or self.path != '/api' or self.headers.get('Content-Type') != 'application/json':
            return self.send_error(403)
        try:
            size = int(self.headers.get('Content-Length', 0))
            if not 0 < size <= 100000:
                raise ValueError('Invalid request size')
            body = json.loads(self.rfile.read(size))
            if not isinstance(body, dict) or body.get('action') not in ('queue','pause','resume','fund','reset'):
                raise ValueError('Unknown action')
            self.respond(transact(body['action'], body.get('text')))
        except (ValueError, RecursionError) as exc:
            self.respond({'error': str(exc)}, 400)


if __name__ == '__main__':
    transact('init')
    server = ThreadingHTTPServer(('127.0.0.1', 8765), Handler)
    threading.Thread(target=worker, daemon=True).start()
    server.serve_forever()

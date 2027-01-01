"""Small local JSON server for the example controllers."""
import json
from http.server import BaseHTTPRequestHandler, HTTPServer


def serve(act, port=4975, model=None):
    class Handler(BaseHTTPRequestHandler):
        timeout = 3

        def log_message(self, *args):
            pass

        def do_POST(self):
            handler = model if self.path == "/model" else act if self.path == "/act" else None
            if handler is None or self.headers.get_content_type() != "application/json":
                return self.send_error(404)
            try:
                size = int(self.headers.get("Content-Length", 0))
                if not 0 < size <= 1000000:
                    return self.send_error(413)
                result = json.dumps(handler(json.loads(self.rfile.read(size))), allow_nan=False).encode()
            except (ValueError, KeyError, TypeError):
                return self.send_error(400)
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(result)))
            self.end_headers()
            self.wfile.write(result)

    with HTTPServer(("127.0.0.1", port), Handler) as server:
        server.serve_forever()

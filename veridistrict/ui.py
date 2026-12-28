"""Small loopback-only dashboard. Separate simulations keep attack evidence reproducible."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import RLock

from .agents import Network
from .attacks import SCENARIOS


class Dashboard:
    def __init__(self):
        self.network = Network()
        self.pending = None
        self.cancelled = None
        self.last = None
        self.lock = RLock()

    def action(self, name, dataset):
        with self.lock:
            if name == "start":
                if self.pending:
                    return {"ok": False, "code": "FINISH_OR_STOP_PENDING_TASK"}
                assignment = self.network.prepare(dataset)
                if "provider" not in assignment:
                    return {"ok": False, "code": assignment["code"]}
                self.cancelled = None
                self.pending = assignment
                self.last = {"action": "prepared", "assignment": self.pending}
            elif name == "continue":
                if not self.pending:
                    return {"ok": False, "code": "NO_PENDING_TASK"}
                self.last = self.network.complete(self.pending)
                if self.last["status"] == "GRANT_EXPIRED":
                    self.network.gateway.stop(self.pending["task"])
                self.pending = None
            elif name == "stop":
                if not self.pending:
                    return {"ok": False, "code": "NO_PENDING_TASK"}
                # Keep assignment for an explicit late-result demonstration.
                self.last = self.network.gateway.stop(self.pending["task"])
                if self.last["ok"]:
                    self.cancelled, self.pending = self.pending, None
            elif name == "late":
                if self.pending:
                    return {"ok": False, "code": "STOP_REQUIRED"}
                if not self.cancelled:
                    return {"ok": False, "code": "NO_PENDING_TASK"}
                vendor = self.network.agents[self.cancelled["provider"]]
                self.last = vendor.submit(self.cancelled, vendor.produce(self.cancelled))
                self.cancelled = None
            elif name in SCENARIOS:
                self.last = SCENARIOS[name]()
            else:
                return {"ok": False, "code": "UNKNOWN_ACTION"}
            return self.state()

    def state(self):
        with self.lock:
            return {"ok": True, "network": self.network.gateway.snapshot(),
                    "last": self.last, "pending": bool(self.pending)}


def make_handler(dashboard, port):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass

        def respond(self, content, ctype="application/json", status=200):
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'unsafe-inline'; script-src 'unsafe-inline'")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        def json(self, value, status=200):
            self.respond(json.dumps(value).encode(), status=status)

        def local_host(self):
            return self.headers.get("Host") in {f"localhost:{port}", f"127.0.0.1:{port}"}

        def do_GET(self):
            if not self.local_host():
                return self.json({"error": "LOCAL_HOST_ONLY"}, 403)
            if self.path == "/":
                return self.respond(Path(__file__).with_name("dashboard.html").read_bytes(), "text/html; charset=utf-8")
            if self.path == "/state":
                return self.json(dashboard.state())
            self.json({"error": "NOT_FOUND"}, 404)

        def do_POST(self):
            if not self.local_host() or self.headers.get("Origin") not in {
                    f"http://localhost:{port}", f"http://127.0.0.1:{port}", None}:
                return self.json({"error": "LOCAL_ORIGIN_ONLY"}, 403)
            if self.path != "/action" or self.headers.get("Content-Type") != "application/json":
                return self.json({"error": "INVALID_REQUEST"}, 400)
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 1024:
                    raise ValueError()
                body = json.loads(self.rfile.read(length))
                if set(body) != {"name", "dataset"} or not all(type(v) is str for v in body.values()):
                    raise ValueError()
                return self.json(dashboard.action(body["name"], body["dataset"]))
            except (TypeError, ValueError, KeyError):
                return self.json({"error": "INVALID_REQUEST"}, 400)

    return Handler


def serve(port):
    dashboard = Dashboard()
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(dashboard, port))
    print(f"VeriDistrict dashboard: http://127.0.0.1:{port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        dashboard.network.close()

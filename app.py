"""Hosted scenario runner. Each scenario owns and closes its own Network."""
import json

from flask import Flask, render_template, request

from veridistrict.attacks import SCENARIOS

app = Flask(__name__, static_folder="public/assets")
app.config["MAX_CONTENT_LENGTH"] = 256
ALLOWED = ("normal", "impersonation", "fake-reviews", "bad-work", "human-stop")


@app.after_request
def response_headers(response):
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'"
    )
    return response


@app.get("/")
def dashboard():
    return render_template("index.html")


@app.get("/api/health")
def health():
    return {"status": "ok", "mode": "deterministic"}


@app.errorhandler(413)
def oversized(_error):
    return {"error": "Request too large"}, 413


@app.post("/api/scenario")
def scenario():
    if request.mimetype != "application/json" or request.headers.get("Content-Encoding"):
        return {"error": "Send uncompressed application/json"}, 415
    if request.query_string:
        return {"error": "Query parameters are not supported"}, 400
    try:
        # Preserve object entries to reject duplicate keys as well as extra fields.
        entries = json.loads(request.get_data().decode("utf-8"), object_pairs_hook=tuple)
    except ValueError:
        return {"error": "Invalid JSON"}, 400
    if not isinstance(entries, tuple) or len(entries) != 1 or entries[0][0] != "scenario":
        return {"error": "Expected one scenario field"}, 400
    name = entries[0][1]
    if not isinstance(name, str) or name not in ALLOWED:
        return {"error": "Unknown scenario"}, 400
    return SCENARIOS[name]()

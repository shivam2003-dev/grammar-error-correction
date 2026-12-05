"""Flask backend for the Grammar Error Detection and Correction application."""
import logging
import os
import time

from flask import Flask, jsonify, render_template, request

from gec.pipeline import MODES, GrammarCorrector
from gec.preprocess import MAX_CHARS, validate

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("gec")

app = Flask(__name__)
app.config["JSON_SORT_KEYS"] = False
app.json.sort_keys = False

log.info("Loading NLP engine (spaCy + ERRANT + T5) ...")
corrector = GrammarCorrector(load_model=os.environ.get("GEC_NO_MODEL") != "1")
log.info("Engine ready. T5 model: %s", corrector.t5.name if corrector.t5 else "disabled (rule-only)")


def error(message, status):
    return jsonify({"error": message}), status


@app.get("/")
def index():
    return render_template("index.html", max_chars=MAX_CHARS)


@app.get("/health")
def health():
    return jsonify({"status": "ok", "model": corrector.t5.name if corrector.t5 else None, "modes": MODES})


@app.post("/correct")
def correct():
    if not request.is_json:
        return error("Content-Type must be application/json.", 415)
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or "text" not in payload:
        return error("Request body must be a JSON object with a 'text' field.", 400)
    text, problem = validate(payload["text"])
    if problem:
        return error(problem, 400)
    mode = payload.get("mode", "hybrid")
    if mode not in MODES:
        return error("Unknown mode. Choose one of: %s." % ", ".join(MODES), 400)
    if mode != "rule" and corrector.t5 is None:
        mode = "rule"
    started = time.time()
    response = corrector.correct_text(text, mode)
    response["elapsed_ms"] = round((time.time() - started) * 1000)
    log.info("POST /correct mode=%s sentences=%d errors=%d %dms", mode, response["summary"]["sentences"],
             response["summary"]["total_errors"], response["elapsed_ms"])
    return jsonify(response)


@app.errorhandler(404)
def not_found(_):
    return error("Not found.", 404)


@app.errorhandler(405)
def bad_method(_):
    return error("Method not allowed. Use POST /correct.", 405)


@app.errorhandler(500)
def server_error(_):
    return error("Internal server error while processing the text.", 500)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=False)

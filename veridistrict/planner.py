"""Optional operand planning with one pre-submission revision. Only validated fractions cross into a pack."""
import json
from fractions import Fraction
from http.client import HTTPConnection, HTTPException
from socket import SHUT_RDWR
from threading import Timer
from time import monotonic

from .education import build_pack, pack_from_pairs, target_stats, verify_pack

BUDGET = 40
MODEL = "qwen2.5:1.5b"
ROW = {"type": "array", "minItems": 4, "maxItems": 4,
       "items": {"type": "integer", "minimum": 1, "maximum": 12}}
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["pairs"],
          "properties": {"pairs": {"type": "array", "minItems": 5, "maxItems": 5,
                                   "items": ROW}}}


def interrupt(sock):
    # A socket timeout alone restarts on each read. Stop slow replies at the deadline.
    try:
        sock.shutdown(SHUT_RDWR)
    except OSError:
        pass


def request_plan(summary, deadline, feedback):
    stat = target_stats(summary)
    level = ("Beginner: use small fractions, starting with halves and thirds."
             if 2 * stat["mastered"] < stat["total"] else
             "Intermediate: use unlike denominators and include improper fractions.")
    hint = {
        "fraction_add": "Start with like denominators. ",
        "fraction_subtract": "Choose a/b greater than c/d. Vary both numerators. ",
        "fraction_multiply": "Mix unit fractions with other proper fractions. ",
        "fraction_divide": "Choose a different unit fraction divisor for each problem. ",
    }[stat["skill"]]
    prompt = (
        f"Design 5 distinct {stat['skill']} problems for a class of {summary['class_size']}. "
        f"Mastery: {stat['mastered']}/{stat['total']}. {level} {hint}"
        "Increase difficulty by increasing the left denominator each row. "
        'JSON only: {"pairs":[[a,b,c,d], ...]} exactly 5 rows. '
        "a/b and c/d are the two operands. All four integers from 1 through 12. No answers."
    )
    prompt += " Reject repeated pairs even when fractions simplify to the same values."
    if feedback:
        prompt = (
            f"Revise your {stat['skill']} exercise plan. Validation error: {feedback}. "
            f"Class size {summary['class_size']}, mastery {stat['mastered']}/{stat['total']}. {level} "
            "Correct the error. Use five DIFFERENT left fractions in order of increasing "
            "denominator. Vary the right fractions too. Check for equivalent pairs. "
            'Return only {"pairs":[[a,b,c,d], ...]} with exactly five rows. '
            "a/b and c/d are operands. Use integers 1 to 12 only."
        )
    body = json.dumps({"model": MODEL, "prompt": prompt, "stream": False, "format": SCHEMA,
                       "options": {"temperature": 0, "num_predict": 160, "num_ctx": 1024}})
    # Direct numeric loopback connection. No environment proxies or redirects.
    remaining = deadline - monotonic()
    if remaining <= 0:
        raise TimeoutError()
    conn = HTTPConnection("127.0.0.1", 11434, timeout=remaining if feedback else BUDGET)
    conn.timeout = remaining
    timer = None
    try:
        conn.connect()
        remaining = deadline - monotonic()
        if remaining <= 0:
            raise TimeoutError()
        timer = Timer(remaining, interrupt, args=(conn.sock,))
        timer.start()
        conn.request("POST", "/api/generate", body, {"Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise HTTPException()
        raw = response.read(16385)
        if len(raw) > 16384:
            raise ValueError()
        envelope = json.loads(raw)
        if (not isinstance(envelope, dict) or envelope.get("done") is not True
                or envelope.get("model") != MODEL or type(envelope.get("response")) is not str):
            raise ValueError()
        return envelope["response"]
    finally:
        if timer:
            timer.cancel()
        conn.close()


class InvalidPlan(ValueError):
    """Only local labels, row numbers and bounded fractions can enter feedback."""


def parse_pairs(text):
    # Keep object entries so duplicate JSON keys cannot silently overwrite a plan.
    try:
        entries = json.loads(text, object_pairs_hook=tuple)
    except (ValueError, RecursionError):
        raise InvalidPlan("malformed JSON") from None
    if type(entries) is not tuple or len(entries) != 1 or entries[0][0] != "pairs":
        raise InvalidPlan("unexpected fields")
    rows = entries[0][1]
    if type(rows) is not list or len(rows) != 5:
        raise InvalidPlan("expected five rows")
    pairs = []
    for index, row in enumerate(rows, 1):
        if (type(row) is not list or len(row) != 4
                or any(type(n) is not int or not 1 <= n <= 12 for n in row)):
            raise InvalidPlan(f"row {index} needs four integers from 1 to 12")
        a, b, c, d = row
        pair = (Fraction(a, b), Fraction(c, d))
        if pair in pairs:
            raise InvalidPlan(f"row {index} duplicates row {pairs.index(pair) + 1} "
                              f"after reduction ({pair[0]}, {pair[1]})")
        pairs.append(pair)
    return pairs


class LocalPlanner:
    def __init__(self):
        self.mode = "fallback"
        self.reason = "not requested"
        self.attempts = []

    def plan(self, summary, variant, *, active):
        deadline = monotonic() + BUDGET
        self.attempts = []
        feedback = ""
        for stage in ("initial", "revision"):
            if not active():
                reason = "assignment no longer running"
                break
            if monotonic() >= deadline:
                reason = "Ollama timeout"
                break
            try:
                text = request_plan(summary, deadline, feedback)
                if monotonic() >= deadline:
                    raise TimeoutError()
                pairs = parse_pairs(text)
            except InvalidPlan as error:
                feedback = reason = str(error)
                self.attempts.append({"stage": stage, "error": reason})
                continue
            except TimeoutError:
                reason = "Ollama timeout"
            except (OSError, HTTPException):
                reason = "Ollama or model unavailable"
            except (ValueError, RecursionError):
                reason = "invalid Ollama response"
            else:
                pack = pack_from_pairs(summary, pairs)
                if not verify_pack(pack, summary):
                    self.attempts.append({"stage": stage, "valid": True})
                    self.mode, self.reason = "llm", "validated five distinct pairs"
                    return pack
                reason = "invalid artifact"
            if monotonic() >= deadline:
                reason = "Ollama timeout"
            self.attempts.append({"stage": stage, "error": reason})
            break
        self.mode, self.reason = "fallback", reason
        return build_pack(summary, variant)

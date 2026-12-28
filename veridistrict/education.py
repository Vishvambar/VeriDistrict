"""Small, synthetic school assessment workflow and deterministic artifact checker.

Only the district and trusted local gateway read student-level fixtures. Vendors see
the class aggregate; student records never enter the task message or audit log.
"""
from fractions import Fraction
from random import Random

from .crypto import digest

SKILLS = ("fraction_add", "fraction_subtract", "fraction_multiply", "fraction_divide")
OPERATIONS = dict(zip(SKILLS, ("add", "sub", "mul", "div")))
LESSON = {
    "fraction_add": "Use common denominators before adding numerators.",
    "fraction_subtract": "Use common denominators before subtracting numerators.",
    "fraction_multiply": "Multiply numerators and denominators, then simplify.",
    "fraction_divide": "Multiply by the reciprocal of the divisor, then simplify.",
}
STEPS = ["explain", "guided_practice", "independent_practice", "check_answers"]
FIXTURE_IDS = tuple(f"class-{i}" for i in range(1, 7))


def make_dataset(dataset_id):
    """Generate reproducible entirely fictional assessments (not downloaded data)."""
    if dataset_id not in FIXTURE_IDS:
        raise ValueError("unknown synthetic dataset")
    index = FIXTURE_IDS.index(dataset_id)
    rng = Random(20261228 + index)
    weakest = index % len(SKILLS)
    rows = []
    for i in range(30):
        scores = {}
        for j, skill in enumerate(SKILLS):
            # Fixture 6 intentionally ties add / subtract at a known mastery level.
            if index == 5 and j in (0, 1):
                scores[skill] = 50 if i < 20 else 85
            elif j == weakest:
                scores[skill] = rng.randint(30, 76)
            else:
                scores[skill] = rng.randint(67, 100)
        rows.append({"student_id": f"SYN-{index}-{i:03}", "name": f"FICTIONAL-{i:03}",
                     "email": f"synthetic{i}@example.invalid", "scores": scores})
    return rows


def aggregate(dataset_id, rows):
    if not rows:
        raise ValueError("empty assessment dataset")
    statistics = [{"skill": skill,
                   "mastered": sum(row["scores"][skill] >= 70 for row in rows),
                   "total": len(rows)} for skill in SKILLS]
    weakest = min(statistics, key=lambda item: (Fraction(item["mastered"], item["total"]),
                                                item["skill"]))
    return {"dataset_id": dataset_id, "source_hash": digest(rows), "class_size": len(rows),
            "statistics": statistics, "weakest_skill": weakest["skill"]}


def expected_aggregate(dataset_id):
    return aggregate(dataset_id, make_dataset(dataset_id))


def target_stats(summary):
    return next(row for row in summary["statistics"] if row["skill"] == summary["weakest_skill"])


def rational(value):
    """Strict finite grammar; no eval or code expression parsing."""
    if type(value) is not dict or set(value) != {"n", "d"}:
        raise ValueError("invalid fraction schema")
    n, d = value["n"], value["d"]
    if type(n) is not int or type(d) is not int or not -10000 <= n <= 10000 or not 1 <= d <= 10000:
        raise ValueError("fraction out of range")
    return Fraction(n, d)


def as_pair(value):
    return {"n": value.numerator, "d": value.denominator}


def calculate(op, left, right):
    if op == "add":
        return left + right
    if op == "sub":
        return left - right
    if op == "mul":
        return left * right
    if op == "div":
        if not right:
            raise ValueError("division by zero")
        return left / right
    raise ValueError("invalid operation")


def build_pack(summary, variant):
    """An offline vendor engine actually generates five rational exercises from its task."""
    # Stable, distinct exercise choices for the dataset and provider.
    seed = int(digest({"summary": summary, "variant": variant})[:16], 16)
    rng = Random(seed)
    pairs = []
    seen = set()
    while len(pairs) < 5:
        left = Fraction(rng.randint(1, 8), rng.randint(2, 12))
        right = Fraction(rng.randint(1, 8), rng.randint(2, 12))
        if (left, right) in seen:
            continue
        seen.add((left, right))
        pairs.append((left, right))
    return pack_from_pairs(summary, pairs)


def pack_from_pairs(summary, pairs):
    """Only Python assigns the operation, answers and lesson metadata."""
    skill = summary["weakest_skill"]
    stat = target_stats(summary)
    op = OPERATIONS[skill]
    exercises = []
    for left, right in pairs:
        exercises.append({"op": op, "left": as_pair(left), "right": as_pair(right),
                          "answer": as_pair(calculate(op, left, right))})
    return {"skill": skill, "aggregate_hash": digest(summary), "mastered": stat["mastered"],
            "total": stat["total"], "duration_minutes": 20, "steps": list(STEPS),
            "exercises": exercises}


PACK_KEYS = {"skill", "aggregate_hash", "mastered", "total", "duration_minutes", "steps",
             "exercises"}


def shape_errors(pack):
    """Allowlisted fields only; reject unexpected text or identifiers before auditor transfer."""
    if type(pack) is not dict or set(pack) != PACK_KEYS:
        return ["INVALID_ARTIFACT_FIELDS"]
    if type(pack["skill"]) is not str or pack["skill"] not in SKILLS:
        return ["INVALID_SKILL"]
    if (type(pack["aggregate_hash"]) is not str or len(pack["aggregate_hash"]) != 64
            or any(c not in "0123456789abcdef" for c in pack["aggregate_hash"])):
        return ["INVALID_AGGREGATE_HASH"]
    for key in ("mastered", "total", "duration_minutes"):
        if type(pack[key]) is not int or not 0 <= pack[key] <= 1000:
            return ["INVALID_NUMERIC_FIELD"]
    if type(pack["steps"]) is not list or pack["steps"] != STEPS:
        return ["INVALID_LESSON_STEPS"]
    items = pack["exercises"]
    if type(items) is not list or len(items) != 5:
        return ["INVALID_EXERCISE_COUNT"]
    for item in items:
        if type(item) is not dict or set(item) != {"op", "left", "right", "answer"}:
            return ["INVALID_EXERCISE_FIELDS"]
        if type(item["op"]) is not str or item["op"] not in OPERATIONS.values():
            return ["INVALID_OPERATION"]
        try:
            for field in ("left", "right", "answer"):
                rational(item[field])
        except ValueError:
            return ["INVALID_FRACTION"]
    return []


def verify_pack(pack, summary):
    """Objective audit: schema, source integrity, target stats, exact exercise answers."""
    errors = shape_errors(pack)
    if errors:
        return errors
    stat = target_stats(summary)
    if pack["aggregate_hash"] != digest(summary):
        errors.append("AGGREGATE_HASH_MISMATCH")
    if pack["skill"] != summary["weakest_skill"]:
        errors.append("WRONG_SKILL")
    if pack["mastered"] != stat["mastered"] or pack["total"] != stat["total"]:
        errors.append("STATISTICS_MISMATCH")
    if pack["duration_minutes"] != 20:
        errors.append("DURATION_MISMATCH")
    seen = set()
    for i, item in enumerate(pack["exercises"], 1):
        left, right, answer = (rational(item[key]) for key in ("left", "right", "answer"))
        identity = (item["op"], left, right)
        if identity in seen:
            errors.append(f"DUPLICATE_EXERCISE_{i}")
        seen.add(identity)
        if item["op"] != OPERATIONS[summary["weakest_skill"]]:
            errors.append(f"WRONG_OPERATION_{i}")
        try:
            if calculate(item["op"], left, right) != answer:
                errors.append(f"WRONG_ANSWER_{i}")
        except ValueError:
            errors.append(f"INVALID_CALCULATION_{i}")
    return errors

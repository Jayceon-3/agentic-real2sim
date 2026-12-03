"""Load and validate verifier feedback (see feedback.schema.json)."""
import json
from pathlib import Path

import jsonschema

SCHEMA_PATH = Path(__file__).with_name("feedback.schema.json")
_validator = jsonschema.Draft202012Validator(json.loads(SCHEMA_PATH.read_text()))


class FeedbackError(ValueError):
    pass


def validate(feedback):
    """Raise FeedbackError listing every problem; return feedback unchanged if valid."""
    problems = [f"{'/'.join(map(str, e.absolute_path)) or '<root>'}: {e.message}"
                for e in _validator.iter_errors(feedback)]
    seen = set()
    for obj in feedback.get("objects", []) if isinstance(feedback, dict) else []:
        oid = obj.get("object_id") if isinstance(obj, dict) else None
        if oid in seen:
            problems.append(f"objects: duplicate object_id {oid!r}")
        seen.add(oid)
    if problems:
        raise FeedbackError("invalid feedback:\n  " + "\n  ".join(problems))
    return feedback


def load(path):
    return validate(json.loads(Path(path).read_text()))

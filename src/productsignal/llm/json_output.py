"""
JSON extraction for long-form generated documents.

Unlike classification (which rejects anything but a bare JSON object), brief
and hypothesis generation tolerates one wrapping markdown code fence, which
models frequently add around long outputs. Surrounding prose is still rejected.
"""

import json
import re
from typing import Any, Dict

_FENCE = re.compile(r"^```[a-zA-Z]*\s*\n(.*)\n```$", re.DOTALL)


class JSONOutputError(ValueError):
    """The model output is not a single JSON object."""


def parse_json_object(text: str) -> Dict[str, Any]:
    if not isinstance(text, str) or not text.strip():
        raise JSONOutputError("model response is empty")
    body = text.strip()
    fenced = _FENCE.match(body)
    if fenced:
        body = fenced.group(1).strip()
    try:
        data = json.loads(body)
    except json.JSONDecodeError as exc:
        raise JSONOutputError(f"model response is not valid JSON ({exc.msg} at position {exc.pos})") from exc
    if not isinstance(data, dict):
        raise JSONOutputError(f"model response must be a JSON object, got {type(data).__name__}")
    return data

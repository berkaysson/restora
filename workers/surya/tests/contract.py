"""Validate worker messages against contracts/ocr-worker.v1.json."""

import json
from pathlib import Path

from jsonschema import Draft202012Validator

CONTRACT_PATH = Path(__file__).resolve().parents[3] / "contracts" / "ocr-worker.v1.json"
CONTRACT = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))

Draft202012Validator.check_schema(CONTRACT)


def validate(definition: str, message) -> None:
    """Raise jsonschema.ValidationError unless ``message`` matches ``$defs/<definition>``."""
    schema = {"$ref": f"#/$defs/{definition}", "$defs": CONTRACT["$defs"]}
    Draft202012Validator(schema).validate(message)


def validate_response(method: str, response: dict) -> None:
    """A success response must also match ``<method>_result``."""
    if "error" in response:
        validate("error_response", response)
    else:
        validate("success_response", response)
        validate(f"{method}_result", response["result"])


def validate_request(request: dict) -> None:
    validate("request", request)
    validate(f"{request['method']}_params", request.get("params", {}))

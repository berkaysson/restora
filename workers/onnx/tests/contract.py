"""Validate worker messages against contracts/ocr-worker.v1.json."""

import json
from pathlib import Path

from jsonschema import Draft202012Validator

CONTRACT = json.loads(
    (Path(__file__).resolve().parents[3] / "contracts" / "ocr-worker.v1.json").read_text("utf-8")
)


def validate(definition: str, message) -> None:
    schema = {"$ref": f"#/$defs/{definition}", "$defs": CONTRACT["$defs"]}
    Draft202012Validator(schema).validate(message)

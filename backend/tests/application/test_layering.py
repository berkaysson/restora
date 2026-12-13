"""E1–E3: Application katmanı yalnızca domain'e bağımlıdır.

Altyapıya (infrastructure), OCR motoruna (engine) veya global log_manager'a (logger)
doğrudan import kalmamalı; bunlar arayüzler üzerinden enjekte edilir.
"""

import ast
from pathlib import Path

import pytest

APPLICATION_DIR = Path(__file__).resolve().parents[2] / "application"
FORBIDDEN_ROOTS = {"infrastructure", "engine", "logger", "api", "database"}


def _imported_roots(path: Path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield alias.name.split(".")[0]
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            yield node.module.split(".")[0]


@pytest.mark.parametrize(
    "path",
    sorted(APPLICATION_DIR.rglob("*.py")),
    ids=lambda p: str(p.relative_to(APPLICATION_DIR)),
)
def test_application_module_does_not_import_outer_layers(path):
    assert not (set(_imported_roots(path)) & FORBIDDEN_ROOTS)

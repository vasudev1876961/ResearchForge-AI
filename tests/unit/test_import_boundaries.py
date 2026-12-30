"""Architectural import-boundary test (WP1.17)."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit


def _imported_rf_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    found: set[str] = set()
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.ImportFrom)
            and node.module
            and node.module.startswith("researchforge.")
        ):
            parts = node.module.split(".")
            if len(parts) >= 2:
                found.add(parts[1])
    return found


def test_layer_import_boundaries() -> None:
    src_root = Path(__file__).resolve().parents[2] / "src" / "researchforge"
    rules = {
        "security": {"core", "security"},
        "storage": {"core", "security", "storage"},
        "core": {"core", "security"},
        "literature": {"core", "security", "storage", "literature"},
        "llm": {"core", "security", "llm"},
        "tools": {"core", "security", "storage", "literature", "tools"},
        "agents": {"core", "security", "literature", "llm", "tools", "agents"},
        "orchestration": {
            "core",
            "security",
            "storage",
            "literature",
            "llm",
            "tools",
            "agents",
            "orchestration",
        },
        "codegen": {"core", "security", "llm", "agents", "codegen"},
        "execution": {"core", "security", "codegen", "execution"},
        "experiments": {"core", "security", "execution", "experiments"},
        "debugging": {
            "core",
            "security",
            "codegen",
            "execution",
            "experiments",
            "llm",
            "debugging",
        },
        "optimization": {"core", "security", "execution", "experiments", "optimization"},
        "evaluation": {"core", "security", "experiments", "literature", "evaluation"},
        "memory": {
            "core",
            "security",
            "experiments",
            "debugging",
            "optimization",
            "evaluation",
            "literature",
            "memory",
        },
        "training_data": {
            "core",
            "security",
            "experiments",
            "debugging",
            "optimization",
            "evaluation",
            "memory",
            "training_data",
        },
        "training": {
            "core",
            "security",
            "experiments",
            "execution",
            "training_data",
            "training",
        },
        "neural_training": {"core", "security", "neural_training"},
        "annotation": {"core", "security", "annotation"},
        "api": {"core", "security", "execution", "experiments", "annotation", "api"},
        "cli": {
            "core",
            "security",
            "storage",
            "literature",
            "llm",
            "tools",
            "agents",
            "orchestration",
            "codegen",
            "execution",
            "experiments",
            "debugging",
            "optimization",
            "evaluation",
            "memory",
            "training_data",
            "training",
            "cli",
        },
    }
    for pkg, allowed in rules.items():
        pkg_dir = src_root / pkg
        for py_file in pkg_dir.rglob("*.py"):
            imported = _imported_rf_modules(py_file)
            forbidden = imported - allowed
            assert not forbidden, (
                f"{py_file.name} in '{pkg}' imports forbidden layer(s): {forbidden}"
            )

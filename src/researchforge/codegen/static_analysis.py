"""Deterministic Python AST static validator (WP4.12, WP4.15).

NEVER imports or executes generated Python modules. Defense-in-depth only;
not a proof of program safety.
"""

from __future__ import annotations

import ast

from researchforge.codegen.contracts import (
    CodeValidationResult,
    FindingSeverity,
    GeneratedFile,
    GeneratedProject,
    StaticAnalysisFinding,
    ValidationStatus,
)
from researchforge.codegen.dependencies import is_import_allowed, validate_dependency_manifest

_BANNED_CALL_NAMES: dict[str, str] = {
    "eval": "Dynamic evaluation via eval() is prohibited.",
    "exec": "Dynamic execution via exec() is prohibited.",
    "compile": "Dynamic compilation via compile() is prohibited.",
    "__import__": "Dynamic importing via __import__() is prohibited.",
}

_BANNED_MODULE_ROOTS: dict[str, str] = {
    "subprocess": "Subprocess creation is prohibited in generated experiment code.",
    "os": "Direct os module access is prohibited (use pathlib for scoped paths).",
    "shutil": "Unrestricted filesystem ops via shutil are prohibited.",
    "socket": "Raw network access via socket is prohibited.",
    "urllib": "Network access via urllib is prohibited.",
    "http": "Network access via http is prohibited.",
    "requests": "Network access via requests is prohibited.",
    "httpx": "Network access via httpx is prohibited.",
    "pickle": "Unsafe deserialization via pickle is prohibited.",
    "marshal": "Unsafe deserialization via marshal is prohibited.",
    "shelve": "Unsafe deserialization via shelve is prohibited.",
    "ctypes": "Native library loading via ctypes is prohibited.",
    "cffi": "Native library loading via cffi is prohibited.",
    "importlib": "Dynamic module loading via importlib is prohibited.",
    "pip": "Autonomous package installation via pip is prohibited.",
}

_RISKY_ATTR_NAMES: frozenset[str] = frozenset({"system", "popen", "environ", "getenv"})


def _analyze_python_file(file: GeneratedFile) -> list[StaticAnalysisFinding]:
    findings: list[StaticAnalysisFinding] = []
    try:
        tree = ast.parse(file.content, filename=file.path)
    except SyntaxError as exc:
        return [
            StaticAnalysisFinding(
                severity=FindingSeverity.CRITICAL,
                category="syntax_error",
                file_path=file.path,
                line=exc.lineno or 1,
                message=f"Python syntax error: {exc.msg}",
                blocking=True,
            )
        ]

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if root in _BANNED_MODULE_ROOTS:
                    findings.append(
                        StaticAnalysisFinding(
                            severity=FindingSeverity.CRITICAL,
                            category="prohibited_import",
                            file_path=file.path,
                            line=node.lineno,
                            message=_BANNED_MODULE_ROOTS[root],
                            blocking=True,
                        )
                    )
                elif not is_import_allowed(root):
                    findings.append(
                        StaticAnalysisFinding(
                            severity=FindingSeverity.ERROR,
                            category="unapproved_import",
                            file_path=file.path,
                            line=node.lineno,
                            message=f"Import '{alias.name}' is not in the Phase 4 allowlist.",
                            blocking=True,
                        )
                    )
        elif isinstance(node, ast.ImportFrom) and node.module:
            root = node.module.split(".")[0]
            if root in _BANNED_MODULE_ROOTS:
                findings.append(
                    StaticAnalysisFinding(
                        severity=FindingSeverity.CRITICAL,
                        category="prohibited_import",
                        file_path=file.path,
                        line=node.lineno,
                        message=_BANNED_MODULE_ROOTS[root],
                        blocking=True,
                    )
                )
            elif not is_import_allowed(root):
                findings.append(
                    StaticAnalysisFinding(
                        severity=FindingSeverity.ERROR,
                        category="unapproved_import",
                        file_path=file.path,
                        line=node.lineno,
                        message=f"Import from '{node.module}' is not in the Phase 4 allowlist.",
                        blocking=True,
                    )
                )
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id in _BANNED_CALL_NAMES:
                findings.append(
                    StaticAnalysisFinding(
                        severity=FindingSeverity.CRITICAL,
                        category="dynamic_execution",
                        file_path=file.path,
                        line=node.lineno,
                        message=_BANNED_CALL_NAMES[node.func.id],
                        blocking=True,
                    )
                )
            elif isinstance(node.func, ast.Attribute) and node.func.attr in _RISKY_ATTR_NAMES:
                findings.append(
                    StaticAnalysisFinding(
                        severity=FindingSeverity.CRITICAL,
                        category="prohibited_call",
                        file_path=file.path,
                        line=node.lineno,
                        message=f"Call/access to '.{node.func.attr}' is prohibited.",
                        blocking=True,
                    )
                )
        elif isinstance(node, ast.Attribute) and node.attr in {"environ", "getenv"}:
            findings.append(
                StaticAnalysisFinding(
                    severity=FindingSeverity.ERROR,
                    category="env_access",
                    file_path=file.path,
                    line=node.lineno,
                    message=f"Environment variable access via '.{node.attr}' is prohibited.",
                    blocking=True,
                )
            )
    return findings


def validate_generated_project(project: GeneratedProject) -> CodeValidationResult:
    """Run deterministic AST + dependency allowlist validation across all project files."""
    findings: list[StaticAnalysisFinding] = []
    findings.extend(validate_dependency_manifest(project.dependencies))
    for file in project.files:
        if file.path.endswith(".py"):
            findings.extend(_analyze_python_file(file))

    has_blocking = any(f.blocking for f in findings)
    has_warnings = any(f.severity == FindingSeverity.WARNING for f in findings)
    status = (
        ValidationStatus.FAILED
        if has_blocking
        else ValidationStatus.PASSED_WITH_WARNINGS
        if has_warnings
        else ValidationStatus.PASSED
    )
    return CodeValidationResult(
        project_id=project.project_id,
        project_sha256=project.project_sha256,
        status=status,
        findings=tuple(findings),
    )

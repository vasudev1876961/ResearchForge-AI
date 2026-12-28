"""Versioned dependency allowlist and supply-chain policy (WP4.13, WP4.14)."""

from __future__ import annotations

from dataclasses import dataclass

from researchforge.codegen.contracts import (
    DependencyManifest,
    DependencyRisk,
    FindingSeverity,
    StaticAnalysisFinding,
)

DEPENDENCY_POLICY_VERSION = "1.0.0"

STDLIB_ALLOWLIST: frozenset[str] = frozenset(
    {
        "__future__",
        "argparse",
        "collections",
        "dataclasses",
        "datetime",
        "functools",
        "hashlib",
        "itertools",
        "json",
        "math",
        "pathlib",
        "random",
        "re",
        "statistics",
        "string",
        "time",
        "typing",
    }
)


@dataclass(frozen=True, slots=True)
class ApprovedPackage:
    name: str
    license: str
    risk: DependencyRisk
    constraint: str


APPROVED_THIRD_PARTY: dict[str, ApprovedPackage] = {
    "numpy": ApprovedPackage("numpy", "BSD-3-Clause", DependencyRisk.LOW, ">=1.26,<3.0"),
    "scipy": ApprovedPackage("scipy", "BSD-3-Clause", DependencyRisk.LOW, ">=1.12,<2.0"),
    "pandas": ApprovedPackage("pandas", "BSD-3-Clause", DependencyRisk.LOW, ">=2.1,<3.0"),
    "scikit-learn": ApprovedPackage(
        "scikit-learn", "BSD-3-Clause", DependencyRisk.LOW, ">=1.4,<2.0"
    ),
    "sklearn": ApprovedPackage("sklearn", "BSD-3-Clause", DependencyRisk.LOW, ">=1.4,<2.0"),
    "joblib": ApprovedPackage("joblib", "BSD-3-Clause", DependencyRisk.LOW, ">=1.3,<2.0"),
}


def validate_dependency_manifest(manifest: DependencyManifest) -> list[StaticAnalysisFinding]:
    """Verify every declared dependency appears in the approved allowlist."""
    findings: list[StaticAnalysisFinding] = []
    for dep in manifest.dependencies:
        key = dep.name.strip().lower().replace("_", "-")
        if key not in APPROVED_THIRD_PARTY:
            findings.append(
                StaticAnalysisFinding(
                    severity=FindingSeverity.CRITICAL,
                    category="unapproved_dependency",
                    file_path="dependencies",
                    message=(
                        f"Dependency '{dep.name}' is not in the approved Phase 4 allowlist "
                        f"(policy {DEPENDENCY_POLICY_VERSION})."
                    ),
                    blocking=True,
                )
            )
    return findings


def is_import_allowed(module_root: str) -> bool:
    """Return True if a top-level Python import is explicitly allowlisted."""
    key = module_root.strip().lower().replace("_", "-")
    return key in STDLIB_ALLOWLIST or key in APPROVED_THIRD_PARTY

"""Security tests for path validation, secret redaction, and provenance (WP1.13, WP1.16)."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError as PydanticValidationError

from researchforge.core.contracts import ProvenanceCategory, TrainingEligibility
from researchforge.core.errors import PathSecurityError
from researchforge.core.models import ProvenanceRecord
from researchforge.core.provenance import evaluate_training_eligibility
from researchforge.security.paths import resolve_within_root, validate_safe_relative_name
from researchforge.security.redaction import redact_mapping, redact_text

pytestmark = pytest.mark.security


@pytest.mark.parametrize(
    "bad_path",
    [
        "../outside.txt",
        "../../etc/passwd",
        "sub/../../outside.txt",
        "sub\\..\\..\\outside.txt",
        "C:\\Windows\\System32\\cmd.exe",
        "C:relative\\path.txt",
        "\\\\server\\share\\file.txt",
        "//server/share/file.txt",
        "\\\\?\\C:\\Windows\\file.txt",
        "bad\x00name.txt",
        "   ",
    ],
)
def test_path_traversal_and_unsafe_paths_rejected(tmp_path: Path, bad_path: str) -> None:
    root = tmp_path / "sandbox_root"
    root.mkdir()
    with pytest.raises(PathSecurityError):
        resolve_within_root(root, bad_path)


def test_valid_relative_path_allowed(tmp_path: Path) -> None:
    root = tmp_path / "sandbox_root"
    root.mkdir()
    resolved = resolve_within_root(root, "nested/file.txt")
    assert resolved == (root / "nested" / "file.txt").resolve(strict=False)
    assert validate_safe_relative_name("report.md") == "report.md"
    with pytest.raises(PathSecurityError):
        validate_safe_relative_name("../report.md")
    with pytest.raises(PathSecurityError):
        validate_safe_relative_name("a/b.txt")


def test_symlink_escape_rejected(tmp_path: Path) -> None:
    root = tmp_path / "root"
    outside = tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    link = root / "escape"
    try:
        link.symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("Symlink creation requires elevated privileges on this Windows host.")
    with pytest.raises(PathSecurityError):
        resolve_within_root(root, "escape/secret.txt")


def test_secret_redaction_patterns() -> None:
    sample = (
        "OPENAI=sk-abcdefghijklmnopqrstuvwxyz1234 "
        "GH=ghp_1234567890abcdefghij "
        "HF=hf_1234567890abcdefghij "
        "AWS=AKIA1234567890ABCDEF "
        "Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.abcdef "
        "password=supersecretpass"
    )
    redacted = redact_text(sample)
    assert "sk-abcdef" not in redacted
    assert "ghp_123456" not in redacted
    assert "hf_123456" not in redacted
    assert "AKIA123456" not in redacted
    assert "eyJhbGciOiJIUzI1NiJ9" not in redacted
    assert "supersecretpass" not in redacted

    nested = redact_mapping({"ok": "hello", "api_key": "123", "list": ["sk-abcdefghijklmnop1234"]})
    assert nested["ok"] == "hello"
    assert nested["api_key"] == "[REDACTED]"
    assert "[REDACTED]" in nested["list"][0]


def test_synthetic_draft_cannot_become_gold_label() -> None:
    with pytest.raises(PydanticValidationError):
        ProvenanceRecord(
            source_id="llm-1",
            source_type="llm",
            category=ProvenanceCategory.SYNTHETIC_DRAFT,
            is_verified=True,
            verification_method="self_check",
            data_origin="mock_llm",
            training_eligibility=TrainingEligibility.ELIGIBLE,
        )

    draft = ProvenanceRecord(
        source_id="llm-2",
        source_type="llm",
        category=ProvenanceCategory.SYNTHETIC_DRAFT,
        is_verified=True,
        verification_method="self_check",
        data_origin="mock_llm",
    )
    elig, _ = evaluate_training_eligibility(draft)
    assert elig == TrainingEligibility.INELIGIBLE

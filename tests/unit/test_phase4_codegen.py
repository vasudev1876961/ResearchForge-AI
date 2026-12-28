"""Unit tests for structured codegen, AST static analysis, dependency policy, and agents."""

from __future__ import annotations

import pytest
from pydantic import ValidationError as PydanticValidationError

from researchforge.agents.contracts import ExperimentPlanOutput
from researchforge.codegen import (
    CodeDraftAgent,
    CodeGenerationTrainingRecord,
    CodeReviewAgent,
    DebugTrainingRecord,
    DependencyManifest,
    DependencySpecification,
    EntrypointSpecification,
    GeneratedFile,
    GeneratedProject,
    PredictorTrainingRecord,
    ValidationStatus,
    run_bounded_revision,
    validate_dependency_manifest,
    validate_generated_project,
)
from researchforge.llm import BudgetTracker, MockLLMProvider

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    "bad_path",
    [
        "../escape.py",
        "/abs/path.py",
        "C:/Windows/evil.py",
        "sub/../../escape.py",
        "run.sh",
        "payload.exe",
        "script.ps1",
        "weird.bin",
    ],
)
def test_generated_file_rejects_unsafe_paths_and_extensions(bad_path: str) -> None:
    with pytest.raises(PydanticValidationError):
        GeneratedFile(path=bad_path, content="print('x')")


def test_generated_file_and_project_integrity_guards() -> None:
    with pytest.raises(PydanticValidationError):
        GeneratedFile(path="link.py", content="x = 1", is_symlink=True)
    with pytest.raises(PydanticValidationError):
        GeneratedFile(path="bin.py", content="abc\x00def")
    with pytest.raises(PydanticValidationError):
        GeneratedProject(
            plan_id="p1",
            files=(
                GeneratedFile(path="a.py", content="x=1"),
                GeneratedFile(path="a.py", content="x=2"),
            ),
            entrypoint=EntrypointSpecification(file_path="a.py"),
        )
    with pytest.raises(PydanticValidationError):
        GeneratedProject(
            plan_id="p1",
            files=(GeneratedFile(path="a.py", content="x=1"),),
            entrypoint=EntrypointSpecification(file_path="missing.py"),
        )


def test_ast_static_analysis_blocks_dangerous_code() -> None:
    clean = GeneratedProject(
        plan_id="p1",
        files=(
            GeneratedFile(
                path="train.py",
                content=(
                    "import json\nimport math\n"
                    "def main():\n    return json.dumps({'ok': math.sqrt(4)})\n"
                ),
            ),
        ),
        dependencies=DependencyManifest(
            dependencies=(DependencySpecification(name="scikit-learn", version_spec=">=1.4"),)
        ),
        entrypoint=EntrypointSpecification(file_path="train.py"),
    )
    res_clean = validate_generated_project(clean)
    assert res_clean.status == ValidationStatus.PASSED
    assert not res_clean.has_blocking_findings

    unsafe_samples = [
        "def broken(:\n",
        "import subprocess\n",
        "import os\nx = os.environ\n",
        "import socket\n",
        "import pickle\n",
        "import ctypes\n",
        "eval('1+1')\n",
        "exec('x=1')\n",
        "__import__('os')\n",
        "import unknown_evil_pkg\n",
    ]
    for code in unsafe_samples:
        bad = GeneratedProject(
            plan_id="p1",
            files=(GeneratedFile(path="bad.py", content=code),),
            entrypoint=EntrypointSpecification(file_path="bad.py"),
        )
        res = validate_generated_project(bad)
        assert res.status == ValidationStatus.FAILED, f"Should fail for: {code!r}"
        assert res.has_blocking_findings

    bad_deps = DependencyManifest(dependencies=(DependencySpecification(name="sketchy-pkg"),))
    assert validate_dependency_manifest(bad_deps)[0].blocking is True


def test_code_draft_review_and_bounded_revision() -> None:
    plan = ExperimentPlanOutput(
        title="Mock Study",
        objective="Test",
        baselines=("logreg",),
        proposed_methods=("mlp",),
        split_strategy="train/val/test",
        metrics=("f1",),
    )
    bad_proj = {
        "plan_id": "p1",
        "files": [{"path": "run.py", "content": "import subprocess\n"}],
        "entrypoint": {"file_path": "run.py"},
    }
    good_proj = {
        "plan_id": "p1",
        "files": [{"path": "run.py", "content": "import json\nprint(json.dumps({'f1': 0.5}))\n"}],
        "entrypoint": {"file_path": "run.py"},
    }
    mock = MockLLMProvider(responses=[bad_proj, good_proj])
    proj, val, revs = run_bounded_revision(
        plan=plan,
        plan_id="p1",
        provider=mock,
        model_id="mock-deterministic-v1",
        budget=BudgetTracker(),
        max_revisions=2,
    )
    assert val.status == ValidationStatus.PASSED
    assert len(revs) == 2
    assert proj.is_mock_generated is True
    assert proj.is_trusted is False

    # Review agent
    review_json = {
        "project_id": proj.project_id,
        "project_sha256": proj.project_sha256,
        "summary": "Looks structurally clean.",
        "findings": [],
    }
    rev = CodeReviewAgent().review(
        project=proj,
        validation=val,
        provider=MockLLMProvider(responses=[review_json]),
        model_id="mock-deterministic-v1",
        budget=BudgetTracker(),
    )
    assert rev.is_mock_review is True

    # Direct drafter & training contract DTOs
    d = CodeDraftAgent().draft(
        plan=plan,
        plan_id="p1",
        provider=MockLLMProvider(responses=[good_proj]),
        model_id="mock-deterministic-v1",
        budget=BudgetTracker(),
    )
    assert d.is_trusted is False
    assert (
        CodeGenerationTrainingRecord(
            plan_id="p1",
            project_sha256=d.project_sha256,
            model_id="mock",
            prompt_version="1.0.0",
            validation_status=ValidationStatus.PASSED,
        ).training_eligible
        is False
    )
    assert (
        DebugTrainingRecord(
            source_sha256=d.project_sha256, error_category="SYNTAX", error_message="bad"
        ).training_eligible
        is False
    )
    assert PredictorTrainingRecord(config_sha256=d.project_sha256, is_mock=True).is_mock is True

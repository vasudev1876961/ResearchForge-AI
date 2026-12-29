# Binary Verifier Training Plan (Task A) & Manual Commands — Phase 10.2.6

**Task A (`SUPPORTED` vs `CONTRADICTED`) IS READY** using **`564` `SOURCE_ANNOTATED_GOLD` full-abstract SciFact train records** (`370` `SUPPORTED`, `194` `CONTRADICTED`, **`0` empty evidence, `0` weak negatives**).

**Task B (3-class)** remains **blocked** until human review of the unreviewed `INSUFFICIENT_EVIDENCE` weak negatives completes (`1` annotation revision currently in live DB; `304` train weak negatives total).

### Ready-to-Paste Manual PowerShell Commands (Task A Only)
```powershell
Set-Location "c:\Users\vasud\OneDrive\Desktop\ResearchForge AI\ResearchForge-AI"

# 1. Dry-run verification (zero fitting)
uv run python scripts/train_binary_verifier.py --dry-run --mode cv --text-mode joint

# 2. Run Binary Entailment CV (joint + shortcut baselines; ~10s CPU each inside Docker sandbox)
uv run python scripts/train_binary_verifier.py --approved-by "vasud" --mode cv --text-mode joint
uv run python scripts/train_binary_verifier.py --approved-by "vasud" --mode cv --text-mode claim_only
uv run python scripts/train_binary_verifier.py --approved-by "vasud" --mode cv --text-mode evidence_only
```

### Launch Upgraded Annotation Workbench (Mode A Blind Default + Mode B Assisted Opt-In)
```powershell
uv run python scripts/launch_annotation_workbench.py
```
Open: `http://127.0.0.1:8765`

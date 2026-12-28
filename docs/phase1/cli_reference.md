# CLI Reference & Live Demonstration (WP1.15)

Executable: `researchforge` (installed inside the isolated `uv` `.venv`).

## Implemented Commands
- `researchforge --help` / `researchforge --version`
- `researchforge init [--config FILE] [--json]` (idempotent)
- `researchforge status [--config FILE] [--json]`
- `researchforge verify-env [--config FILE] [--json]`
- `researchforge config show [--config FILE] [--json|--text]`
- `researchforge project create NAME [--description/-d TEXT] [--domain TEXT] [--json]`
- `researchforge project list [--json]`
- `researchforge project show PROJECT_ID [--json]`
- `researchforge artifact add FILE_PATH [--kind TEXT] [--project-id ID] [--json]`
- `researchforge artifact list [--project-id ID] [--json]`
- `researchforge artifact verify SHA256 [--json]`

## Verbatim Live Demonstration (Isolated Temp Dir)
```text
---VERSION---
researchforge 0.1.0
---INIT---
Initialized ResearchForge AI v0.1.0 (schema 1.0.0) at
C:\Users\vasud\AppData\Local\Temp\rf_phase1_demo\data
---INIT_IDEMPOTENT---
Already Initialized ResearchForge AI v0.1.0 (schema 1.0.0) at
C:\Users\vasud\AppData\Local\Temp\rf_phase1_demo\data
---VERIFY_ENV---
python: available (3.12.8) | mandatory
git: available | optional
uv: available | optional
docker: missing | optional
ollama: missing | optional
nvidia_smi: missing | optional
wsl: available | optional
free_disk_gb: 116.08 | host
phase1_usable: True | summary
---PROJECT_CREATE---
{"created_at":"2026-12-27T14:47:54.641732Z","description":"","domain":"ml","name":"Phase1 Demo Study","project_id":"1dc3fd71-fd3f-4b2b-be3e-b0ddbf5ddab7","schema_version":"1.0.0","tags":[]}
---ARTIFACT_ADD---
{"artifact_id":"5c972f8d-050c-4ec8-b5b7-bfdd52c7b5de","created_at":"2026-12-27T14:47:58.177652Z","deduplicated":false,"kind":"note","media_type":"text/plain","original_name":"notes.txt","project_id":"1dc3fd71-fd3f-4b2b-be3e-b0ddbf5ddab7","schema_version":"1.0.0","sha256":"73c357e2b9682988b5317ec6968fd19f3027ec82049b007732f3595256c73977","size_bytes":48,"workflow_id":null}
---ARTIFACT_VERIFY---
OK SHA-256 verified: 73c357e2b9682988b5317ec6968fd19f3027ec82049b007732f3595256c73977
```

# Configuration Reference (WP1.5)

Implemented in `researchforge.core.config` (`AppConfig`, `RuntimePaths`, `load_config`).

## Precedence (lowest → highest)
1. Safe application defaults (`platformdirs` outside OneDrive)
2. Optional TOML config file (`--config path.toml`)
3. Environment variables (`RF_*`)
4. Explicit CLI / programmatic overrides

## Supported Environment Variables
| Variable | Field | Default |
|---|---|---|
| `RF_DATA_DIR` | `paths.data_dir` | OS user data dir (`%LOCALAPPDATA%\ResearchForgeAI`) |
| `RF_CACHE_DIR` | `paths.cache_dir` | OS user cache dir |
| `RF_LOG_DIR` | `paths.log_dir` | OS user log dir |
| `RF_ARTIFACT_DIR` | `paths.artifact_dir` | `$RF_DATA_DIR/artifacts` |
| `RF_CONFIG_DIR` | `paths.config_dir` | OS user config dir |
| `RF_ENVIRONMENT` | `environment` | `development` |
| `RF_LOG_LEVEL` | `log_level` | `INFO` |
| `RF_LOG_MAX_BYTES` | `log_max_bytes` | `5242880` |
| `RF_LOG_BACKUP_COUNT` | `log_backup_count` | `3` |
| `RF_ENABLE_AUDIT_LOG` | `enable_audit_log` | `true` |
| `RF_ALLOW_NETWORK` | `allow_network` | `false` |
| `RF_ALLOW_UNTRUSTED_EXECUTION` | `allow_untrusted_execution` | `false` (rejected if `true` in Phase 1) |
| `RF_MAX_STEPS` / `RF_MAX_WALL_SECONDS` / `RF_MAX_MEMORY_MB` / `RF_MIN_FREE_DISK_GB` / `RF_MAX_TOKENS` / `RF_MAX_COST_USD` | `budgets.*` | See `configs/default.toml` |

`AppConfig.to_redacted_dict()` masks secret-like keys and token patterns before display or logging.

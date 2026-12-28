"""Phase 5 scientific experiment management, registries & benchmark engine."""

from researchforge.experiments.aggregation import aggregate_experiment_runs
from researchforge.experiments.approvals import (
    APPROVED_IMAGE_ID,
    ExperimentGroupApproval,
    create_group_approval,
    verify_group_approval_for_run,
)
from researchforge.experiments.contracts import (
    AggregatedMetricSummary,
    AlgorithmSpec,
    DatasetMetadata,
    ExperimentConfiguration,
    ExperimentGroup,
    ExperimentPredictorRecord,
    ExperimentRunRecord,
    ExperimentStatus,
    MetricVerificationResult,
    canonical_sha256,
)
from researchforge.experiments.lifecycle import (
    ALLOWED_EXPERIMENT_TRANSITIONS,
    validate_experiment_transition,
)
from researchforge.experiments.matrix import (
    MVP_BENCHMARK_DATASETS,
    MVP_BENCHMARK_MODELS,
    MVP_BENCHMARK_SEEDS,
    expand_experiment_matrix,
)
from researchforge.experiments.metrics import (
    compute_binary_roc_auc,
    compute_classification_metrics,
    compute_confusion_matrix,
    compute_log_loss,
    compute_multiclass_roc_auc_ovr_macro,
    load_predictions_csv,
    validate_probabilities,
    verify_reported_metrics,
)
from researchforge.experiments.registries import (
    BUILTIN_DATASETS,
    SCIENTIFIC_ALGORITHMS,
    get_algorithm,
    get_dataset,
    validate_model_config,
)
from researchforge.experiments.runner import ExperimentRunner, default_runtime_root
from researchforge.experiments.scheduler import ScheduleResult, SequentialScheduler
from researchforge.experiments.storage import EXPERIMENTS_SCHEMA_VERSION, ExperimentStore
from researchforge.experiments.template import (
    EXPERIMENT_TEMPLATE_VERSION,
    TRUSTED_EXPERIMENT_TEMPLATE,
    template_sha256,
)

__all__ = [
    "ALLOWED_EXPERIMENT_TRANSITIONS",
    "APPROVED_IMAGE_ID",
    "BUILTIN_DATASETS",
    "EXPERIMENTS_SCHEMA_VERSION",
    "EXPERIMENT_TEMPLATE_VERSION",
    "MVP_BENCHMARK_DATASETS",
    "MVP_BENCHMARK_MODELS",
    "MVP_BENCHMARK_SEEDS",
    "SCIENTIFIC_ALGORITHMS",
    "TRUSTED_EXPERIMENT_TEMPLATE",
    "AggregatedMetricSummary",
    "AlgorithmSpec",
    "DatasetMetadata",
    "ExperimentConfiguration",
    "ExperimentGroup",
    "ExperimentGroupApproval",
    "ExperimentPredictorRecord",
    "ExperimentRunRecord",
    "ExperimentRunner",
    "ExperimentStatus",
    "ExperimentStore",
    "MetricVerificationResult",
    "ScheduleResult",
    "SequentialScheduler",
    "aggregate_experiment_runs",
    "canonical_sha256",
    "compute_binary_roc_auc",
    "compute_classification_metrics",
    "compute_confusion_matrix",
    "compute_log_loss",
    "compute_multiclass_roc_auc_ovr_macro",
    "create_group_approval",
    "default_runtime_root",
    "expand_experiment_matrix",
    "get_algorithm",
    "get_dataset",
    "load_predictions_csv",
    "template_sha256",
    "validate_experiment_transition",
    "validate_model_config",
    "validate_probabilities",
    "verify_group_approval_for_run",
    "verify_reported_metrics",
]

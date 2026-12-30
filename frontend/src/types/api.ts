export interface OverviewResponse {
  counts: Record<string, number>;
  annotation: AnnotationStats;
  recent_experiments: Array<{
    run_id: string;
    dataset_id: string;
    model_id: string;
    seed: number;
    status: string;
    updated_at: string;
  }>;
  models: Array<{
    model_id: string;
    component: string;
    model_family: string;
    version: string;
    status: string;
    is_promoted: number | boolean;
  }>;
  sandbox: SandboxStatus;
  mode_notice: string;
}

export interface AnnotationStats {
  total_queue: number;
  reviewed_count: number;
  remaining_count: number;
  completion_pct: number;
  mean_review_seconds?: number | null;
  estimated_remaining_minutes?: number | null;
}

export interface ExperimentRow {
  run_id: string;
  group_id: string;
  dataset_id: string;
  model_id: string;
  seed: number;
  status: string;
  config_sha256: string;
  accuracy: number | null;
  macro_f1: number | null;
  roc_auc: number | null;
  log_loss: number | null;
  train_seconds: number | null;
  wall_seconds: number | null;
  updated_at: string;
}

export interface ExperimentsResponse {
  total: number;
  datasets: string[];
  models: string[];
  items: ExperimentRow[];
}

export interface ModelEntry {
  model_id: string;
  component: string;
  model_family: string;
  version: string;
  artifact_sha256: string;
  dataset_version: string;
  feature_schema_version: string;
  metrics: Record<string, number>;
  status: string;
  is_promoted: boolean;
  registered_at: string;
}

export interface ModelsResponse {
  total: number;
  promoted: number;
  items: ModelEntry[];
}

export interface DatasetItem {
  name: string;
  version: string;
  license: string;
  total_records: number;
  gold_records: number;
  weak_records: number;
  empty_evidence: number | null;
  labels: Record<string, number>;
  provenance: Record<string, number>;
  readiness: string;
}

export interface MemoryItem {
  memory_id: string;
  memory_type: string;
  scope: string;
  status: string;
  dataset_id: string | null;
  model_id: string | null;
  title: string;
  created_at: string;
}

export interface GraphResponse {
  nodes: Array<{ id: string; label: string; kind: string }>;
  edges: Array<{ source: string; target: string; relation: string }>;
  total_nodes: number;
  total_edges: number;
}

export interface SandboxStatus {
  ready: boolean;
  image_id?: string;
  runtime_user?: string;
  network_disabled?: boolean;
  limits?: { cpus: number; memory_mb: number; pids_limit: number };
  reason?: string;
}

export interface AnnotationQueueItem {
  index: number;
  record_id: string;
  claim_id: string;
  document_id: string;
  claim_text: string;
  title: string;
  abstract_text: string;
  sentences: string[];
  dataset_source: string;
  review_status: string;
  latest_annotation: {
    revision_number: number;
    assigned_label: string;
  } | null;
}

export interface AssistanceReport {
  assistance_version: string;
  relevant_sentence_ids: number[];
  matched_terms: string[];
  missing_concepts: string[];
  numerical_agreements: string[];
  numerical_discrepancies: string[];
  contradiction_indicators: string[];
  review_priority: string;
  explanation: string;
  limitations: string;
}

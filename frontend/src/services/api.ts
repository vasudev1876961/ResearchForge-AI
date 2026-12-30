import type {
  AssistanceReport,
  AnnotationQueueItem,
  AnnotationStats,
  DatasetItem,
  ExperimentsResponse,
  GraphResponse,
  MemoryItem,
  ModelsResponse,
  OverviewResponse,
  SandboxStatus,
} from "../types/api";

async function getJson<T>(url: string): Promise<T> {
  const res = await fetch(url);
  const body = await res.json();
  if (!res.ok) throw new Error(body.detail || body.error || `HTTP ${res.status}`);
  return body as T;
}

export const api = {
  overview: () => getJson<OverviewResponse>("/api/v1/overview"),
  capabilities: () => getJson<Record<string, string>>("/api/v1/capabilities"),
  sandbox: () => getJson<SandboxStatus>("/api/v1/sandbox"),
  models: () => getJson<ModelsResponse>("/api/v1/models"),
  datasets: () => getJson<{ total: number; items: DatasetItem[] }>("/api/v1/datasets"),
  memory: (search = "") =>
    getJson<{ total: number; items: MemoryItem[] }>(
      `/api/v1/memory?search=${encodeURIComponent(search)}`
    ),
  knowledgeGraph: () => getJson<GraphResponse>("/api/v1/knowledge-graph"),
  experiments: (params: { dataset?: string; model?: string; search?: string } = {}) => {
    const qs = new URLSearchParams();
    if (params.dataset) qs.set("dataset", params.dataset);
    if (params.model) qs.set("model", params.model);
    if (params.search) qs.set("search", params.search);
    return getJson<ExperimentsResponse>(`/api/v1/experiments?${qs.toString()}`);
  },
  annotationQueue: (params: {
    filter?: string;
    search?: string;
    pilot?: boolean;
    strategy?: string;
    mode?: string;
  }) => {
    const qs = new URLSearchParams({
      filter: params.filter || "all",
      search: params.search || "",
      pilot: params.pilot ? "1" : "0",
      strategy: params.strategy || "sequential",
      mode: params.mode || "blind",
    });
    return getJson<{
      total_full_queue: number;
      stats: AnnotationStats;
      items: AnnotationQueueItem[];
    }>(`/api/v1/annotations/queue?${qs.toString()}`);
  },
  annotationAssist: (recordId: string) =>
    getJson<AssistanceReport>(`/api/v1/annotations/assist/${encodeURIComponent(recordId)}`),
  saveAnnotation: async (payload: {
    record_id: string;
    reviewer_id: string;
    assigned_label: string;
    selected_sentence_ids: number[];
    confidence: number;
    rationale: string;
    notes: string;
    review_duration_seconds: number;
  }) => {
    const res = await fetch("/api/v1/annotations", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const body = await res.json();
    if (!res.ok) throw new Error(body.detail || body.error || `HTTP ${res.status}`);
    return body as { saved: { revision_number: number; review_status: string; assigned_label: string }; stats: AnnotationStats };
  },
};

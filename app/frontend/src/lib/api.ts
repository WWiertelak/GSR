export const API_BASE = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

export type PipelineConfig = {
  median_kernel: number;
  scaling_enabled: boolean;
  scaling_method: "minmax";
  clean_filter_physiological_range: boolean;
  clean_filter_zscore: boolean;
  clean_filter_jump: boolean;
  clean_filter_iqr: boolean;
  clean_filter_butterworth: boolean;
  downsample_interval_seconds: number;
  segment_width: number;
  segment_k_override: number | null;
  segment_k_overrides: Record<string, number>;
  cluster_tolerance_seconds: number;
  downsample_factor: number;
  time_range_from: number | null;
  time_range_to: number | null;
  signal_colors: Record<string, string>;
};

export type Project = {
  id: string;
  name: string;
  description: string | null;
  ui_language: string;
  pipeline_config: PipelineConfig;
  created_at: string;
  updated_at: string;
};

export type Dataset = {
  id: string;
  project_id: string;
  alias: string;
  original_filename: string;
  stored_path: string;
  parsed_metadata: Record<string, unknown>;
  created_at: string;
};

export type ProjectDetails = Project & {
  datasets: Dataset[];
};

export type Point = {
  x: number | string;
  y: number;
};

export type PreviewResponse = {
  project_id: string;
  config: PipelineConfig;
  aliases: string[];
  range: {
    from: number;
    to: number;
  };
  cleaning_summary?: {
    per_alias: Array<{
      alias: string;
      synced_points: number;
      artifact_rejected_points: number;
      outside_time_window_points: number;
      in_time_window_points: number;
    }>;
    totals: {
      synced_points: number;
      artifact_rejected_points: number;
      outside_time_window_points: number;
      in_time_window_points: number;
      merged_points_before_downsampling: number;
      merged_points_after_downsampling: number;
      downsampled_points: number;
    };
  };
  datasets: Array<{
    alias: string;
    raw: Point[];
    clean: Point[];
    scaled: Point[];
  }>;
};

export type SegmentResponse = {
  run: {
    id: string;
    created_at: string;
    kind: string;
  };
  used_downsample_factor: number;
  breakpoints: number[];
  segments: Array<{
    segment_no: number;
    start_time: string;
    end_time: string;
    start_relative: number;
    end_relative: number;
    start_index: number;
    end_index: number;
    segment_reason?: {
      boundary_index: number;
      quality: string;
      support: number;
      source_aliases: string[];
      local_zscore: number;
      evidence: Record<string, number | null>;
    };
  }>;
  traces: Array<{
    alias: string;
    x: number[];
    y: number[];
  }>;
  signal_diagnostics: Array<{
    alias: string;
    tested_k: number[];
    costs: number[];
    bics: number[];
    k_elbow: number;
    k_bic: number;
    selected_k: number;
    breakpoints: number[];
    boundary_times: number[];
    signal: {
      x: number[];
      y: number[];
    };
    segments: Array<{
      segment_no: number;
      start_time: string;
      end_time: string;
      start_relative: number;
      end_relative: number;
      start_index: number;
      end_index: number;
    }>;
  }>;
  consensus_chart?: {
    x: number[];
    consensus: number[];
    per_alias: Array<{
      alias: string;
      y: number[];
    }>;
    breakpoint_times: number[];
  };
};

export type CorrelationResponse = {
  run: {
    id: string;
    created_at: string;
    kind: string;
  };
  aliases: string[];
  global_matrix: number[][];
  per_segment: Array<{
    segment_no: number;
    start_time: string;
    end_time: string;
    start_relative: number;
    end_relative: number;
    matrix: number[][];
  }>;
};

export type TrendResponse = {
  run: {
    id: string;
    created_at: string;
    kind: string;
  };
  aliases: string[];
  segments: Array<{
    segment_no: number;
    start_time: string;
    end_time: string;
    start_relative: number;
    end_relative: number;
    trends: Record<string, number>;
  }>;
};

export type ExportResponse = {
  run: {
    id: string;
    created_at: string;
    kind: string;
  };
  row_count: number;
  filename: string;
  download_url: string;
};

export type ReportChartImage = {
  title: string;
  data_url: string;
};

export type ReportPdfRequest = {
  config: PipelineConfig;
  dataset_aliases: string[];
  segment_numbers?: number[];
  project_name: string;
  project_description: string | null;
  ui_language: string;
  generated_at: string;
  preview: PreviewResponse | null;
  segments: SegmentResponse | null;
  correlations: CorrelationResponse | null;
  trends: TrendResponse | null;
  chart_images: ReportChartImage[];
};

export type ReportPdfResponse = {
  run: {
    id: string;
    created_at: string;
    kind: string;
  };
  filename: string;
  download_url: string;
};

const jsonHeaders = {
  "Content-Type": "application/json"
};

const noCacheHeaders = {
  "Cache-Control": "no-cache, no-store, must-revalidate",
  Pragma: "no-cache"
};

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    cache: "no-store",
    headers: {
      ...noCacheHeaders,
      ...(init?.headers ?? {})
    }
  });
  if (!response.ok) {
    let detail = response.statusText;
    try {
      const body = await response.json();
      detail = body.detail ?? detail;
    } catch {
      // ignore JSON parse failures and keep status text
    }
    throw new Error(detail);
  }
  const rawBody = await response.text();
  if (!rawBody) {
    return undefined as T;
  }
  return JSON.parse(rawBody) as T;
}

export function defaultPipelineConfig(): PipelineConfig {
  return {
    median_kernel: 0,
    scaling_enabled: true,
    scaling_method: "minmax",
    clean_filter_physiological_range: true,
    clean_filter_zscore: true,
    clean_filter_jump: true,
    clean_filter_iqr: true,
    clean_filter_butterworth: true,
    downsample_interval_seconds: 1,
    segment_width: 30,
    segment_k_override: null,
    segment_k_overrides: {},
    cluster_tolerance_seconds: 15.0,
    downsample_factor: 100,
    time_range_from: null,
    time_range_to: null,
    signal_colors: {}
  };
}

export function listProjects() {
  return request<Project[]>("/projects");
}

export function getProject(projectId: string) {
  return request<ProjectDetails>(`/projects/${projectId}`);
}

export function createProject(payload: {
  name: string;
  description: string;
  ui_language: string;
}) {
  return request<Project>("/projects", {
    method: "POST",
    headers: jsonHeaders,
    body: JSON.stringify(payload)
  });
}

export function patchProject(projectId: string, payload: Partial<Project>) {
  return request<Project>(`/projects/${projectId}`, {
    method: "PATCH",
    headers: jsonHeaders,
    body: JSON.stringify(payload)
  });
}

export function deleteProject(projectId: string) {
  return request<void>(`/projects/${projectId}`, {
    method: "DELETE"
  });
}

export function saveVersion(projectId: string, note: string) {
  return request<{ id: string }>(`/projects/${projectId}/save-version`, {
    method: "POST",
    headers: jsonHeaders,
    body: JSON.stringify({ note })
  });
}

export async function uploadDatasets(projectId: string, files: File[], aliases: string[]) {
  const formData = new FormData();
  files.forEach((file) => {
    formData.append("files", file);
  });
  formData.append("aliases", JSON.stringify(aliases));

  const response = await fetch(`${API_BASE}/projects/${projectId}/datasets/upload`, {
    method: "POST",
    body: formData,
    cache: "no-store",
    headers: noCacheHeaders
  });
  if (!response.ok) {
    const errorBody = await response.json().catch(() => ({}));
    throw new Error(errorBody.detail ?? "Upload failed");
  }
  return response.json() as Promise<Dataset[]>;
}

export function patchDataset(projectId: string, datasetId: string, payload: { alias: string }) {
  return request<Dataset>(`/projects/${projectId}/datasets/${datasetId}`, {
    method: "PATCH",
    headers: jsonHeaders,
    body: JSON.stringify(payload)
  });
}

export function deleteDataset(projectId: string, datasetId: string) {
  return request<void>(`/projects/${projectId}/datasets/${datasetId}`, {
    method: "DELETE"
  });
}

export function previewPipeline(projectId: string, payload: { config: PipelineConfig; dataset_aliases: string[] }) {
  return request<PreviewResponse>(`/projects/${projectId}/pipeline/preview`, {
    method: "POST",
    headers: jsonHeaders,
    body: JSON.stringify(payload)
  });
}

export function analyzeSegments(projectId: string, payload: { config: PipelineConfig; dataset_aliases: string[] }) {
  return request<SegmentResponse>(`/projects/${projectId}/analysis/segment`, {
    method: "POST",
    headers: jsonHeaders,
    body: JSON.stringify(payload)
  });
}

export function analyzeCorrelations(projectId: string, payload: { config: PipelineConfig; dataset_aliases: string[] }) {
  return request<CorrelationResponse>(`/projects/${projectId}/analysis/correlations`, {
    method: "POST",
    headers: jsonHeaders,
    body: JSON.stringify(payload)
  });
}

export function analyzeTrends(projectId: string, payload: { config: PipelineConfig; dataset_aliases: string[] }) {
  return request<TrendResponse>(`/projects/${projectId}/analysis/trends`, {
    method: "POST",
    headers: jsonHeaders,
    body: JSON.stringify(payload)
  });
}

export function exportSegments(projectId: string, payload: {
  config: PipelineConfig;
  dataset_aliases: string[];
  segment_numbers: number[];
}) {
  return request<ExportResponse>(`/projects/${projectId}/export/segments-csv`, {
    method: "POST",
    headers: jsonHeaders,
    body: JSON.stringify(payload)
  });
}

export function exportReportPdf(projectId: string, payload: ReportPdfRequest) {
  return request<ReportPdfResponse>(`/projects/${projectId}/export/report-pdf`, {
    method: "POST",
    headers: jsonHeaders,
    body: JSON.stringify(payload)
  });
}

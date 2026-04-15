export const API_BASE = import.meta.env.VITE_API_URL ?? "http://localhost:8000";
const jsonHeaders = {
    "Content-Type": "application/json"
};
const noCacheHeaders = {
    "Cache-Control": "no-cache, no-store, must-revalidate",
    Pragma: "no-cache"
};
async function request(path, init) {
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
        }
        catch {
            // ignore JSON parse failures and keep status text
        }
        throw new Error(detail);
    }
    const rawBody = await response.text();
    if (!rawBody) {
        return undefined;
    }
    return JSON.parse(rawBody);
}
export function defaultPipelineConfig() {
    return {
        median_kernel: 0,
        scaling_enabled: true,
        scaling_method: "minmax",
        segment_width: 30,
        cluster_tolerance_seconds: 15.0,
        downsample_factor: 100,
        time_range_from: null,
        time_range_to: null,
        signal_colors: {}
    };
}
export function listProjects() {
    return request("/projects");
}
export function getProject(projectId) {
    return request(`/projects/${projectId}`);
}
export function createProject(payload) {
    return request("/projects", {
        method: "POST",
        headers: jsonHeaders,
        body: JSON.stringify(payload)
    });
}
export function patchProject(projectId, payload) {
    return request(`/projects/${projectId}`, {
        method: "PATCH",
        headers: jsonHeaders,
        body: JSON.stringify(payload)
    });
}
export function deleteProject(projectId) {
    return request(`/projects/${projectId}`, {
        method: "DELETE"
    });
}
export function saveVersion(projectId, note) {
    return request(`/projects/${projectId}/save-version`, {
        method: "POST",
        headers: jsonHeaders,
        body: JSON.stringify({ note })
    });
}
export async function uploadDatasets(projectId, files, aliases) {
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
    return response.json();
}
export function patchDataset(projectId, datasetId, payload) {
    return request(`/projects/${projectId}/datasets/${datasetId}`, {
        method: "PATCH",
        headers: jsonHeaders,
        body: JSON.stringify(payload)
    });
}
export function deleteDataset(projectId, datasetId) {
    return request(`/projects/${projectId}/datasets/${datasetId}`, {
        method: "DELETE"
    });
}
export function previewPipeline(projectId, payload) {
    return request(`/projects/${projectId}/pipeline/preview`, {
        method: "POST",
        headers: jsonHeaders,
        body: JSON.stringify(payload)
    });
}
export function analyzeSegments(projectId, payload) {
    return request(`/projects/${projectId}/analysis/segment`, {
        method: "POST",
        headers: jsonHeaders,
        body: JSON.stringify(payload)
    });
}
export function analyzeCorrelations(projectId, payload) {
    return request(`/projects/${projectId}/analysis/correlations`, {
        method: "POST",
        headers: jsonHeaders,
        body: JSON.stringify(payload)
    });
}
export function analyzeTrends(projectId, payload) {
    return request(`/projects/${projectId}/analysis/trends`, {
        method: "POST",
        headers: jsonHeaders,
        body: JSON.stringify(payload)
    });
}
export function exportSegments(projectId, payload) {
    return request(`/projects/${projectId}/export/segments-csv`, {
        method: "POST",
        headers: jsonHeaders,
        body: JSON.stringify(payload)
    });
}
export function exportReportPdf(projectId, payload) {
    return request(`/projects/${projectId}/export/report-pdf`, {
        method: "POST",
        headers: jsonHeaders,
        body: JSON.stringify(payload)
    });
}

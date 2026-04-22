import { afterEach, describe, expect, it, vi } from "vitest";

import * as api from "./api";

describe("api exportReportPdf", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("calls backend report endpoint", async () => {
    const fetchMock = vi.fn(async () => ({
      ok: true,
      statusText: "OK",
      text: async () =>
        JSON.stringify({
          run: { id: "run-1", created_at: "2026-01-01T10:00:00Z", kind: "report_pdf" },
          filename: "report_1.pdf",
          download_url: "/projects/p1/exports/report_1.pdf",
        }),
    }));
    vi.stubGlobal("fetch", fetchMock);

    await api.exportReportPdf("p1", {
      config: {
        median_kernel: 0,
        scaling_enabled: true,
        scaling_method: "minmax",
        clean_filter_physiological_range: true,
        clean_filter_zscore: true,
        clean_filter_jump: true,
        clean_filter_iqr: true,
        clean_filter_butterworth: true,
        downsample_interval_seconds: 1,
        segment_width_mode: "auto",
        segment_width: 30,
        segment_k_override: null,
        segment_k_overrides: {},
        cluster_tolerance_seconds: 15,
        downsample_factor: 100,
        time_range_from: null,
        time_range_to: null,
        signal_colors: {},
      },
      dataset_aliases: ["A"],
      segment_numbers: [1, 2],
      project_name: "Demo",
      project_description: "desc",
      ui_language: "pl",
      generated_at: "2026-01-01T10:00:00Z",
      preview: null,
      segments: null,
      correlations: null,
      trends: null,
      chart_images: [],
    });

    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining("/projects/p1/export/report-pdf"),
      expect.objectContaining({ method: "POST" }),
    );
  });
});

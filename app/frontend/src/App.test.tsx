import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("echarts-for-react", () => ({
  default: () => null
}));

import App from "./App";

describe("App", () => {
  const baseConfig = {
    median_kernel: 0,
    scaling_enabled: true,
    scaling_method: "minmax" as const,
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
    signal_colors: { A: "#003049" },
  };

  const project = {
    id: "p1",
    name: "Demo Project",
    description: "demo",
    ui_language: "pl,en",
    pipeline_config: baseConfig,
    created_at: "2026-01-01T10:00:00Z",
    updated_at: "2026-01-01T10:00:00Z",
  };

  const projectDetails = {
    ...project,
    datasets: [
      {
        id: "d1",
        project_id: "p1",
        alias: "A",
        original_filename: "a.csv",
        stored_path: "projects/p1/uploads/a.csv",
        parsed_metadata: {},
        created_at: "2026-01-01T10:00:00Z",
      },
    ],
  };

  const previewPayload = {
    project_id: "p1",
    config: baseConfig,
    aliases: ["A"],
    range: { from: 0, to: 10 },
    cleaning_summary: {
      per_alias: [
        {
          alias: "A",
          synced_points: 100,
          artifact_rejected_points: 5,
          outside_time_window_points: 20,
          in_time_window_points: 80,
        },
      ],
      totals: {
        synced_points: 100,
        artifact_rejected_points: 5,
        outside_time_window_points: 20,
        in_time_window_points: 80,
        merged_points_before_downsampling: 80,
        merged_points_after_downsampling: 20,
        downsampled_points: 60,
      },
    },
    datasets: [
      {
        alias: "A",
        raw: [{ x: "2026-01-01T10:00:00Z", y: 1.1 }],
        clean: [{ x: 1, y: 1.0 }],
        scaled: [{ x: 1, y: 0.2 }],
      },
    ],
  };

  const jsonResponse = (payload: unknown) => ({
    ok: true,
    statusText: "OK",
    text: async () => JSON.stringify(payload),
  });

  beforeEach(() => {
    vi.stubGlobal("fetch", vi.fn(async () => jsonResponse([])));
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("renders analyzer title", async () => {
    render(<App />);
    expect(await screen.findByText("GSR Interactive Analyzer")).toBeTruthy();
  });

  it("renders cleaning filters and summary in clean step", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = input.toString();
        const method = (init?.method ?? "GET").toUpperCase();

        if (url.endsWith("/projects") && method === "GET") {
          return jsonResponse([project]);
        }
        if (url.endsWith("/projects/p1") && method === "GET") {
          return jsonResponse(projectDetails);
        }
        if (url.endsWith("/projects/p1") && method === "PATCH") {
          return jsonResponse(project);
        }
        if (url.endsWith("/projects/p1/pipeline/preview") && method === "POST") {
          return jsonResponse(previewPayload);
        }

        return jsonResponse({});
      })
    );

    render(<App />);

    fireEvent.click(await screen.findByRole("button", { name: "Otwórz" }));
    fireEvent.click(await screen.findByRole("button", { name: "Czyszczenie" }));

    expect(await screen.findByText("Filtry czyszczenia")).toBeTruthy();
    expect(screen.getByText("Zakres fizjologiczny")).toBeTruthy();
    expect(screen.getByText("Odchylenie Z-score")).toBeTruthy();
    expect(screen.getByText("Filtr Butterwortha")).toBeTruthy();

    expect(await screen.findByText("Podsumowanie odrzuceń")).toBeTruthy();
    expect(screen.getByText("Suma")).toBeTruthy();
    expect(screen.queryByText("Downsampling (wspólny): 80 -> 20 (pominięto 60)")).toBeNull();
  });
});

import { render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("echarts-for-react", () => ({
  default: () => null
}));

import App from "./App";

describe("App", () => {
  beforeEach(() => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => ({
        ok: true,
        json: async () => []
      }))
    );
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("renders analyzer title", async () => {
    render(<App />);
    expect(await screen.findByText("GSR Interactive Analyzer")).toBeTruthy();
  });
});

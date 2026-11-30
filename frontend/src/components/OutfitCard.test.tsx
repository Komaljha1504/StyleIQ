import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Outfit } from "../types/api";
import OutfitCard from "./OutfitCard";

const outfit: Outfit = {
  id: "o1",
  occasion: "office",
  occasion_label: "Office",
  score: 84.6,
  components: { occasion: 0.92, color: 0.88, comfort: 0.4 },
  explanation: ["Formality (4.3/5) suits office", "Sky blue adds a single accent against neutrals"],
  tips: ["Tuck the shirt in for a sharper silhouette."],
  items: [
    { id: "a", name: "Sky blue shirt", slot: "top", subcategory: "shirt_formal", subcategory_label: "Formal shirt", primary_color: "sky blue", primary_hex: "#8ec5e8", thumbnail_url: "/api/v1/media/1" },
    { id: "b", name: "Charcoal trousers", slot: "bottom", subcategory: "trousers_formal", subcategory_label: "Formal trousers", primary_color: "charcoal", primary_hex: "#36454f", thumbnail_url: null },
  ],
  saved: false,
  feedback: null,
  alternatives: [],
  created_at: null,
};

function renderCard() {
  const qc = new QueryClient({ defaultOptions: { mutations: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter><OutfitCard outfit={outfit} /></MemoryRouter>
    </QueryClientProvider>,
  );
}

afterEach(() => vi.restoreAllMocks());

describe("OutfitCard", () => {
  it("renders the engine's score, explanation, items and styling tips", () => {
    renderCard();
    expect(screen.getByText("85")).toBeInTheDocument();
    expect(screen.getByText("Formality (4.3/5) suits office")).toBeInTheDocument();
    expect(screen.getByText("Charcoal trousers")).toBeInTheDocument();
    expect(screen.getByText(/Tuck the shirt in/)).toBeInTheDocument();
  });

  it("shows the score breakdown on demand", async () => {
    renderCard();
    await userEvent.click(screen.getByRole("button", { name: /Why/ }));
    expect(screen.getByText("Score breakdown")).toBeInTheDocument();
    expect(screen.getByText("Occasion fit")).toBeInTheDocument();
  });

  it("saves via the API with the CSRF header and reflects the saved state", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ ...outfit, saved: true }), { status: 200, headers: { "Content-Type": "application/json" } }),
    );
    renderCard();
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByRole("button", { name: "Saved" })).toBeInTheDocument();
    const [url, init] = fetchMock.mock.calls[0];
    expect(String(url)).toContain("/api/v1/outfits/o1/save");
    expect((init?.headers as Record<string, string>)["X-StyleIQ-Client"]).toBe("web");
    expect(init?.credentials).toBe("include");
  });
});

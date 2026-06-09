import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import Dashboard from "../src/pages/Dashboard";

const mockInAppNudge = vi.fn();

vi.mock("../src/lib/api", () => ({
  api: {
    stats: {
      daily: vi.fn().mockResolvedValue([]),
      heatmap: vi.fn().mockResolvedValue([]),
    },
    entries: {
      list: vi.fn().mockResolvedValue([]),
    },
    nudges: {
      inApp: (...args: unknown[]) => mockInAppNudge(...args),
    },
  },
}));

function renderDashboard() {
  return render(
    <MemoryRouter>
      <Dashboard />
    </MemoryRouter>
  );
}

describe("Dashboard", () => {
  it("renders an in-app nudge banner when payload is present", async () => {
    mockInAppNudge.mockResolvedValue({
      nudge: {
        id: "in-app-checkin-reframe",
        channel: "in_app",
        title: "Quick reset",
        message: "One small reflection can shift your next hour.",
        cta: { label: "Log again", path: "/log" },
        generated_at: "2026-06-10T00:00:00Z",
      },
    });

    renderDashboard();

    await waitFor(() => {
      expect(screen.getByText("Quick reset")).toBeInTheDocument();
      expect(
        screen.getByText("One small reflection can shift your next hour.")
      ).toBeInTheDocument();
      expect(screen.getByRole("link", { name: "Log again" })).toHaveAttribute(
        "href",
        "/log"
      );
    });
  });

  it("does not render an in-app nudge banner when payload is empty", async () => {
    mockInAppNudge.mockResolvedValue({ nudge: null });

    renderDashboard();

    await waitFor(() => {
      expect(screen.getByText("Dashboard")).toBeInTheDocument();
    });

    expect(screen.queryByText("Quick reset")).not.toBeInTheDocument();
  });

  it("shows loading state initially", () => {
    mockInAppNudge.mockResolvedValue({ nudge: null });
    renderDashboard();
    expect(screen.getByText("Loading your pulse...")).toBeInTheDocument();
  });

  it("renders the dashboard heading after loading", async () => {
    mockInAppNudge.mockResolvedValue({ nudge: null });
    renderDashboard();
    await waitFor(() => {
      expect(screen.getByText("Dashboard")).toBeInTheDocument();
    });
  });

  it("shows 'No entries yet' message when no entries exist", async () => {
    mockInAppNudge.mockResolvedValue({ nudge: null });
    renderDashboard();
    await waitFor(() => {
      expect(
        screen.getByText("No entries yet. Start by logging your first mood!")
      ).toBeInTheDocument();
    });
  });

  it("shows summary cards after loading", async () => {
    mockInAppNudge.mockResolvedValue({ nudge: null });
    renderDashboard();
    await waitFor(() => {
      expect(screen.getByText("Today's Mood")).toBeInTheDocument();
      expect(screen.getByText("Today's Energy")).toBeInTheDocument();
      expect(screen.getByText("Entries Today")).toBeInTheDocument();
    });
  });
});

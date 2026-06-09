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
        id: "in-app-casual-consistency",
        channel: "in_app",
        segment: "casual",
        title: "Keep your rhythm warm",
        message: "A 60-second check-in today makes tomorrow easier.",
        cta: { label: "Log again", path: "/log" },
        generated_at: "2026-06-10T00:00:00Z",
      },
    });

    renderDashboard();

    await waitFor(() => {
      expect(screen.getByText("Keep your rhythm warm")).toBeInTheDocument();
      expect(
        screen.getByText("A 60-second check-in today makes tomorrow easier.")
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

    expect(screen.queryByText("Keep your rhythm warm")).not.toBeInTheDocument();
  });

  it("renders a different in-app nudge outcome for lapsing users", async () => {
    mockInAppNudge.mockResolvedValue({
      nudge: {
        id: "in-app-lapsing-restart",
        channel: "in_app",
        segment: "lapsing",
        title: "Welcome back, no pressure",
        message: "Even one line is a win today.",
        cta: { label: "Start a quick check-in", path: "/log" },
        generated_at: "2026-06-10T00:00:00Z",
      },
    });

    renderDashboard();

    await waitFor(() => {
      expect(screen.getByText("Welcome back, no pressure")).toBeInTheDocument();
      expect(screen.getByText("Even one line is a win today.")).toBeInTheDocument();
      expect(
        screen.getByRole("link", { name: "Start a quick check-in" })
      ).toHaveAttribute("href", "/log");
    });
  });

  it("renders mini-insight treatment for early insight nudges", async () => {
    mockInAppNudge.mockResolvedValue({
      nudge: {
        id: "in-app-early-insight",
        channel: "in_app",
        segment: "engaged",
        title: "Early pattern spotted",
        message: "You already have 3 check-ins across 2 days—nice momentum to build on.",
        cta: { label: "See your trend", path: "/insights" },
        generated_at: "2026-06-10T00:00:00Z",
      },
    });

    renderDashboard();

    await waitFor(() => {
      expect(screen.getByText("Mini insight")).toBeInTheDocument();
      expect(screen.getByText("Early pattern spotted")).toBeInTheDocument();
      expect(
        screen.getByText(
          "You already have 3 check-ins across 2 days—nice momentum to build on."
        )
      ).toBeInTheDocument();
      expect(screen.getByRole("link", { name: "See your trend" })).toHaveAttribute(
        "href",
        "/insights"
      );
    });
  });

  it("renders week-one habit treatment for fixed-cadence nudges", async () => {
    mockInAppNudge.mockResolvedValue({
      nudge: {
        id: "in-app-habit-day-5-lapsing",
        channel: "in_app",
        segment: "lapsing",
        title: "Day 5: Keep your restart gentle",
        message: "Fresh starts count. A tiny check-in helps you close week one.",
        cta: { label: "Do a 60-second check-in", path: "/log" },
        generated_at: "2026-06-10T00:00:00Z",
      },
    });

    renderDashboard();

    await waitFor(() => {
      expect(screen.getByText("Week 1 habit prompt")).toBeInTheDocument();
      expect(screen.getByText("Day 5: Keep your restart gentle")).toBeInTheDocument();
      expect(
        screen.getByText(
          "Fresh starts count. A tiny check-in helps you close week one."
        )
      ).toBeInTheDocument();
      expect(
        screen.getByRole("link", { name: "Do a 60-second check-in" })
      ).toHaveAttribute("href", "/log");
    });
  });

  it("renders depth-protection marker for depth-prompt nudges", async () => {    mockInAppNudge.mockResolvedValue({
      nudge: {
        id: "in-app-depth-prompt-casual",
        channel: "in_app",
        segment: "casual",
        title: "Richer entries unlock better insights",
        message: "Even a short note transforms a check-in into a useful insight.",
        cta: { label: "Add a note to your next check-in", path: "/log" },
        generated_at: "2026-06-10T00:00:00Z",
      },
    });

    renderDashboard();

    await waitFor(() => {
      expect(screen.getByText("Depth protection")).toBeInTheDocument();
      expect(
        screen.getByText("Richer entries unlock better insights")
      ).toBeInTheDocument();
      expect(
        screen.getByText(
          "Even a short note transforms a check-in into a useful insight."
        )
      ).toBeInTheDocument();
      expect(
        screen.getByRole("link", { name: "Add a note to your next check-in" })
      ).toHaveAttribute("href", "/log");
    });
  });

  it("renders recovery framing marker for policy-compliant nudges", async () => {    mockInAppNudge.mockResolvedValue({      nudge: {
        id: "in-app-casual-consistency",
        channel: "in_app",
        segment: "casual",
        title: "Keep your rhythm warm",
        message: "A 60-second check-in today makes tomorrow easier.",
        cta: { label: "Log again", path: "/log" },
        generated_at: "2026-06-10T00:00:00Z",
        policy: { framing: "recovery", rewritten: false },
      },
    });

    renderDashboard();

    await waitFor(() => {
      expect(screen.getByText("Recovery framing")).toBeInTheDocument();
      expect(screen.getByText("Keep your rhythm warm")).toBeInTheDocument();
    });
  });

  it("renders surprise-insight marker for surprise reward nudges", async () => {
    mockInAppNudge.mockResolvedValue({
      nudge: {
        id: "in-app-surprise-insight",
        channel: "in_app",
        segment: "casual",
        title: "Surprise: an early insight just unlocked",
        message: "Even a few check-ins are enough to spot an early trend. Keep going!",
        cta: { label: "See your trend", path: "/insights" },
        generated_at: "2026-06-10T00:00:00Z",
      },
    });

    renderDashboard();

    await waitFor(() => {
      expect(screen.getByText("Surprise insight")).toBeInTheDocument();
      expect(
        screen.getByText("Surprise: an early insight just unlocked")
      ).toBeInTheDocument();
      expect(
        screen.getByText(
          "Even a few check-ins are enough to spot an early trend. Keep going!"
        )
      ).toBeInTheDocument();
      expect(screen.getByRole("link", { name: "See your trend" })).toHaveAttribute(
        "href",
        "/insights"
      );
    });
  });

  it("renders experiment treatment marker when nudge includes experiment metadata", async () => {
    mockInAppNudge.mockResolvedValue({
      nudge: {
        id: "in-app-casual-consistency",
        channel: "in_app",
        segment: "casual",
        title: "Keep your rhythm warm",
        message: "A 60-second check-in today makes tomorrow easier.",
        cta: { label: "Log again", path: "/log" },
        generated_at: "2026-06-10T00:00:00Z",
        experiment: {
          holdout: false,
          variant: "surprise_reward",
          cohort_start: "2026-06-03",
          evaluation_window_end: "2026-06-16",
        },
      },
    });

    renderDashboard();

    await waitFor(() => {
      expect(screen.getByText("Experiment: surprise_reward")).toBeInTheDocument();
      expect(screen.getByText("Keep your rhythm warm")).toBeInTheDocument();
    });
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

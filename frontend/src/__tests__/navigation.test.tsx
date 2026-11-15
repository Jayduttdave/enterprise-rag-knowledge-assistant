import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { Sidebar } from "../components/layout/Sidebar";
import { TopNav } from "../components/layout/TopNav";
import { ThemeProvider } from "../components/theme/ThemeProvider";
import { ReactQueryProvider } from "../components/providers/ReactQueryProvider";

vi.mock("next/navigation", () => ({
  usePathname: () => "/overview",
  useRouter: () => ({ push: vi.fn() }),
}));

function renderWithProviders(ui: React.ReactElement) {
  return render(
    <ThemeProvider>
      <ReactQueryProvider>{ui}</ReactQueryProvider>
    </ThemeProvider>
  );
}

describe("Navigation & App Layout", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders all core navigation sections in the sidebar", () => {
    renderWithProviders(<Sidebar isCollapsed={false} onToggleCollapse={vi.fn()} />);

    expect(screen.getByText("Overview")).toBeInTheDocument();
    expect(screen.getByText("AI Assistant")).toBeInTheDocument();
    expect(screen.getByText("Knowledge Base")).toBeInTheDocument();
    expect(screen.getByText("Search Lab")).toBeInTheDocument();
    expect(screen.getByText("Evidence & Citations")).toBeInTheDocument();
    expect(screen.getByText("Evaluation")).toBeInTheDocument();
    expect(screen.getByText("Observability")).toBeInTheDocument();
    expect(screen.getByText("Settings")).toBeInTheDocument();
  });

  it("renders TopNav with brand, command shortcut, and theme toggle", () => {
    renderWithProviders(<TopNav />);

    expect(screen.getByText("Enterprise RAG")).toBeInTheDocument();
    expect(screen.getByText(/Search features, documents, actions/i)).toBeInTheDocument();
    expect(screen.getByTitle(/Switch to light mode/i)).toBeInTheDocument();
  });
});


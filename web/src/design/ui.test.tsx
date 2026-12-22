// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { Empty, ErrorState, formatNumber, Loading, Status } from "./ui";

afterEach(cleanup);

describe("console evidence states", () => {
  it("exposes loading, error retry and empty information with appropriate semantics", () => {
    const retry = vi.fn();
    const { rerender } = render(<Loading />);
    expect(screen.getByRole("status").textContent).toContain("Loading data");
    rerender(<ErrorState message="Observation unavailable" retry={retry} />);
    expect(screen.getByRole("alert").textContent).toContain(
      "Observation unavailable",
    );
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(retry).toHaveBeenCalledOnce();
    rerender(<Empty title="No local evidence" />);
    expect(screen.getByText("No local evidence")).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("distinguishes absent metrics, real zero and status text visually and semantically", () => {
    expect(formatNumber(null)).toBe("\u2014");
    expect(formatNumber(0)).toBe("0");
    const { rerender } = render(<Status state="reply dropped" />);
    expect(
      screen.getByText("reply dropped").classList.contains("negative"),
    ).toBe(true);
    rerender(<Status state="retry_wait" />);
    expect(screen.getByText("retry wait").classList.contains("neutral")).toBe(
      true,
    );
    rerender(<Status state="receipt observed" />);
    expect(
      screen.getByText("receipt observed").classList.contains("positive"),
    ).toBe(true);
  });
});

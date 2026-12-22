// @vitest-environment jsdom
import { afterEach, expect, it } from "vitest";
import { cleanup, render, screen, within } from "@testing-library/react";
import type { Models } from "../../api/client";
import { PairedLanes } from "./PairedLanes";

afterEach(cleanup);

it("renders independent effects and lost acknowledgments from the supplied data", () => {
  function call(number: number, receipt: string): Models["PairedCall"] {
    return {
      call: number,
      dropped: number === 1,
      committed: true,
      receipt_ref: receipt,
      reservation_ref: "reservation-" + receipt,
      elapsed_ms: 25,
    };
  }
  const demo: Models["PairedDemo"] = {
    event_ref: "synthetic-event",
    baseline: {
      variant: "same sender + naive receiver",
      effects: 2,
      claim_count: 2,
      calls: [call(1, "receipt-a"), call(2, "receipt-b")],
    },
    candidate: {
      variant: "RelayLedger candidate",
      effects: 1,
      claim_count: 2,
      calls: [call(1, "receipt-c"), call(2, "receipt-c")],
    },
  };
  const { rerender } = render(<PairedLanes demo={null} />);
  expect(screen.getByText("No matched lost-reply identity")).toBeTruthy();
  rerender(<PairedLanes demo={demo} />);
  const [baseline, candidate] = screen.getAllByRole("article");
  expect(within(baseline).getByText("2", { exact: true })).toBeTruthy();
  expect(within(baseline).getByText("attention")).toBeTruthy();
  expect(within(candidate).getByText("1", { exact: true })).toBeTruthy();
  expect(within(candidate).getByText("delivered")).toBeTruthy();
  expect(within(baseline).getByText("reply dropped")).toBeTruthy();
  expect(within(candidate).getByText("receipt observed")).toBeTruthy();
});

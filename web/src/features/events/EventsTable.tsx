import { useLayoutEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Check, Copy } from "lucide-react";
import type { Models } from "../../api/client";
import { formatDate, Status, Empty } from "../../design/ui";

export function CopyId({ value }: { value: string }) {
  const [copied, setCopied] = useState(false);
  async function copy() {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  }
  return (
    <button
      className="inline-icon"
      type="button"
      title={copied ? "Copied" : "Copy identifier"}
      aria-label={copied ? "Copied identifier" : "Copy identifier"}
      onClick={() => void copy()}
    >
      {copied ? <Check size={13} /> : <Copy size={13} />}
    </button>
  );
}
export function IdText({
  value,
  short = false,
}: {
  value: string;
  short?: boolean;
}) {
  return (
    <span className="id-cell" title={value}>
      <code>{short ? value.slice(0, 8) + "…" : value}</code>
      <CopyId value={value} />
    </span>
  );
}
export function EventsTable({
  items,
  scroll = false,
}: {
  items: Models["EventSummary"][];
  scroll?: boolean;
}) {
  const container = useRef<HTMLDivElement>(null);
  const position = useRef(0);
  useLayoutEffect(() => {
    if (scroll && container.current)
      container.current.scrollTop = position.current;
  }, [items, scroll]);
  if (!items.length)
    return (
      <Empty
        title="No matching events"
        message="Try another filter or submit a signed synthetic event."
      />
    );
  return (
    <div
      ref={container}
      className={"table-wrap " + (scroll ? "table-scroll" : "")}
      onScroll={() => {
        if (container.current) position.current = container.current.scrollTop;
      }}
    >
      <table className="data-table">
        <thead>
          <tr>
            <th>Event</th>
            <th>Booking</th>
            <th>Delivery</th>
            <th>Jobs</th>
            <th>Accepted</th>
          </tr>
        </thead>
        <tbody>
          {items.map((item) => (
            <tr key={item.event_ref}>
              <td>
                <Link className="table-link" to={"/events/" + item.event_ref}>
                  {item.event_id}
                </Link>
                <div className="muted small-text">
                  <IdText value={item.event_ref} short />
                </div>
              </td>
              <td>{item.booking_ref ?? "—"}</td>
              <td>
                <Status state={item.delivery_state} />
              </td>
              <td>
                <span className="tabular">
                  {item.delivered}/{item.jobs_total}
                </span>
              </td>
              <td className="nowrap">{formatDate(item.accepted_at)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

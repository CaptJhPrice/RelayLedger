import {
  AlertCircle,
  CheckCircle2,
  CircleDot,
  Clock3,
  Inbox,
  LoaderCircle,
} from "lucide-react";
import type { ReactNode } from "react";
export function PageHeader({
  title,
  subtitle,
  actions,
}: {
  title: string;
  subtitle?: string;
  actions?: ReactNode;
}) {
  return (
    <header className="page-header">
      <div>
        <h1>{title}</h1>
        {subtitle && <p>{subtitle}</p>}
      </div>
      {actions && <div className="page-actions">{actions}</div>}
    </header>
  );
}
export function Loading({ label = "Loading data" }: { label?: string }) {
  return (
    <div className="empty-state" role="status">
      <LoaderCircle className="spin" size={24} />
      <span>{label}</span>
    </div>
  );
}
export function ErrorState({
  message,
  retry,
}: {
  message: string;
  retry?: () => void;
}) {
  return (
    <div className="error-state" role="alert">
      <AlertCircle size={20} />
      <div>
        <strong>Unable to load</strong>
        <p>{message}</p>
        {retry && (
          <button className="button secondary small" onClick={retry}>
            Try again
          </button>
        )}
      </div>
    </div>
  );
}
export function Empty({
  title = "No records",
  message = "Records will appear here as activity is observed.",
}: {
  title?: string;
  message?: string;
}) {
  return (
    <div className="empty-state">
      <Inbox size={30} />
      <strong>{title}</strong>
      <p>{message}</p>
    </div>
  );
}
export function Status({ state }: { state: string }) {
  const delivered =
    state === "delivered" ||
    state === "ready" ||
    state === "active" ||
    state === "completed" ||
    state === "verified" ||
    state === "receipt observed";
  const attention =
    state === "dead" ||
    state === "attention" ||
    state === "failed" ||
    state === "stale" ||
    state === "disabled" ||
    state === "unverified" ||
    state === "incomplete" ||
    state === "reply dropped" ||
    state === "unresolved";
  const Icon = delivered
    ? CheckCircle2
    : attention
      ? AlertCircle
      : state === "retry_wait"
        ? Clock3
        : CircleDot;
  const kind = delivered ? "positive" : attention ? "negative" : "neutral";
  return (
    <span className={"status " + kind}>
      <Icon size={14} aria-hidden="true" />
      {state.replaceAll("_", " ")}
    </span>
  );
}
export function formatNumber(value: number | undefined | null) {
  return value == null ? "—" : new Intl.NumberFormat().format(value);
}
export function formatDate(value: string | undefined | null) {
  return value
    ? new Date(value).toLocaleString(undefined, {
        dateStyle: "medium",
        timeStyle: "short",
      })
    : "—";
}

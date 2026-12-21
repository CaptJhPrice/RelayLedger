import { useRef, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { RefreshCw, AlertTriangle } from "lucide-react";
import { useTenant } from "../../auth/context";
import { api, unwrap, errorMessage, type Models } from "../../api/client";
import { useResource } from "../../api/resource";
import {
  Empty,
  ErrorState,
  Loading,
  PageHeader,
  formatDate,
} from "../../design/ui";
import { IdText } from "../events/EventsTable";

function ReplayDialog({
  job,
  tenantId,
  close,
  complete,
}: {
  job: Models["DeadLetterInfo"];
  tenantId: string;
  close: () => void;
  complete: (result: Models["ReplayResponse"]) => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const command = useRef(crypto.randomUUID());
  const inFlight = useRef(false);
  const [reason, setReason] = useState("");
  const [confirmed, setConfirmed] = useState(false);
  const [pending, setPending] = useState(false);
  const [attempted, setAttempted] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (inFlight.current || !confirmed || !reason.trim()) return;
    inFlight.current = true;
    setPending(true);
    setAttempted(true);
    setError(null);
    try {
      const result = unwrap(
        await api.POST("/api/v1/jobs/{job_id}/replay", {
          params: {
            path: { job_id: job.id },
            query: { tenant_id: tenantId },
            header: { "Idempotency-Key": command.current },
          },
          body: { reason: reason.trim(), expected_version: job.row_version },
        }),
      );
      dialog.current?.close();
      complete(result);
    } catch (error) {
      setError(errorMessage(error));
    } finally {
      inFlight.current = false;
      setPending(false);
    }
  }
  return (
    <dialog
      className="operation-dialog"
      aria-labelledby="replay-title"
      ref={(element) => {
        if (element && !element.open) element.showModal();
        dialog.current = element;
      }}
      onCancel={(event) => {
        event.preventDefault();
        if (!pending) {
          dialog.current?.close();
          close();
        }
      }}
    >
      <form onSubmit={(event) => void submit(event)} className="page-stack">
        <h2 id="replay-title">Confirm replay</h2>
        <p>
          Schedule a new delivery cycle for this job. Prior delivery may have
          committed at the receiver.
        </p>
        <IdText value={job.id} />
        <label>
          Reason
          <textarea
            required
            maxLength={256}
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            disabled={pending || attempted}
            rows={3}
          />
        </label>
        <label className="check-label">
          <input
            type="checkbox"
            checked={confirmed}
            onChange={(e) => setConfirmed(e.target.checked)}
            disabled={pending}
          />
          I understand this schedules another delivery cycle.
        </label>
        {error && <ErrorState message={error} />}
        <div className="page-actions">
          <button
            className="button secondary"
            type="button"
            disabled={pending}
            onClick={() => {
              dialog.current?.close();
              close();
            }}
          >
            Cancel
          </button>
          <button
            type="submit"
            className="button primary"
            disabled={pending || !confirmed || !reason.trim()}
          >
            {pending ? "Scheduling…" : "Schedule replay"}
          </button>
        </div>
      </form>
    </dialog>
  );
}
export function DeadLetters() {
  const { tenant } = useTenant();
  const [page, setPage] = useState<{ tenant: string; cursor: string }>();
  const cursor = page?.tenant === tenant?.tenant_id ? page?.cursor : undefined;
  const [selected, setSelected] = useState<{
    job: Models["DeadLetterInfo"];
    tenantId: string;
  }>();
  const [receipt, setReceipt] = useState<{
    result: Models["ReplayResponse"];
    tenantId: string;
  }>();
  const result = useResource(
    async (signal) => {
      if (!tenant) throw new Error("Select a workspace");
      return unwrap(
        await api.GET("/api/v1/dead-letters", {
          params: { query: { tenant_id: tenant.tenant_id, cursor, limit: 25 } },
          signal,
        }),
      );
    },
    (tenant?.tenant_id ?? "") + ":" + (cursor ?? ""),
    cursor ? 0 : 2500,
  );
  const canReplay = tenant?.role === "operator" || tenant?.role === "admin";
  const data = result.data;
  return (
    <div className="page-stack">
      <PageHeader
        title="Dead letters"
        subtitle="Review quarantined jobs and schedule an audited replay."
        actions={
          <button
            className="icon-button"
            aria-label="Refresh dead letters"
            onClick={result.refresh}
          >
            <RefreshCw size={18} />
          </button>
        }
      />
      {tenant ? (
        <>
          <section className="notice">
            <AlertTriangle size={20} />
            <div>
              <strong>Receipt ambiguity</strong>
              <p>
                A quarantined job may already have committed at the receiver.
                Inspect independent receipt evidence before replaying.
              </p>
            </div>
          </section>
          {receipt?.tenantId === tenant.tenant_id && (
            <div className="success-message" role="status">
              Replay scheduled for cycle {receipt.result.cycle}. Audit entry{" "}
              {receipt.result.audit_id}.{" "}
              {tenant.role === "admin" && (
                <Link to={"/audit?target=" + receipt.result.job_id}>
                  View audit
                </Link>
              )}
            </div>
          )}
          {result.error && (
            <ErrorState message={result.error} retry={result.refresh} />
          )}
          {result.loading && !data ? (
            <Loading />
          ) : (
            data && (
              <section className="panel table-panel">
                {data.items.length ? (
                  <div className="table-wrap">
                    <table className="data-table">
                      <thead>
                        <tr>
                          <th>Job</th>
                          <th>Route</th>
                          <th>Quarantine reason</th>
                          <th>Cycle / claims</th>
                          <th>Quarantined</th>
                          <th>Action</th>
                        </tr>
                      </thead>
                      <tbody>
                        {data.items.map((job) => (
                          <tr key={job.id}>
                            <td>
                              <Link
                                to={"/events/" + job.event_id}
                                className="table-link"
                              >
                                Inspect event
                              </Link>
                              <div>
                                <IdText value={job.id} short />
                              </div>
                            </td>
                            <td>{job.consumer_id}</td>
                            <td>
                              <code>{job.last_error_code ?? "unknown"}</code>
                            </td>
                            <td>
                              {job.cycle} / {job.total_attempts}
                            </td>
                            <td>{formatDate(job.completed_at)}</td>
                            <td>
                              {canReplay ? (
                                <button
                                  className="button secondary small"
                                  onClick={() =>
                                    setSelected({
                                      job,
                                      tenantId: tenant.tenant_id,
                                    })
                                  }
                                >
                                  Replay
                                </button>
                              ) : (
                                <span className="muted">Operator required</span>
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <Empty title="No quarantined jobs" />
                )}
                <div className="pagination">
                  <span>
                    Observed {formatDate(data.observed_at)}
                    {result.stale ? " · Stale snapshot" : ""}
                  </span>
                  <div>
                    {cursor && (
                      <button
                        className="button secondary small"
                        onClick={() => setPage(undefined)}
                      >
                        First page
                      </button>
                    )}
                    <button
                      className="button secondary small"
                      disabled={!data.next_cursor}
                      onClick={() =>
                        setPage(
                          data.next_cursor && tenant
                            ? {
                                tenant: tenant.tenant_id,
                                cursor: data.next_cursor,
                              }
                            : undefined,
                        )
                      }
                    >
                      Next page
                    </button>
                  </div>
                </div>
              </section>
            )
          )}
          {selected?.tenantId === tenant.tenant_id && (
            <ReplayDialog
              job={selected.job}
              tenantId={selected.tenantId}
              close={() => setSelected(undefined)}
              complete={(value) => {
                setReceipt({ result: value, tenantId: selected.tenantId });
                setSelected(undefined);
                setPage(undefined);
                result.refresh();
              }}
            />
          )}
        </>
      ) : (
        <Empty title="Select a workspace" />
      )}
    </div>
  );
}

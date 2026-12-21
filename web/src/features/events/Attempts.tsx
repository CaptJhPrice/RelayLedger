import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import { api, unwrap } from "../../api/client";
import { useResource } from "../../api/resource";
import { useTenant } from "../../auth/context";
import {
  Empty,
  ErrorState,
  Loading,
  PageHeader,
  Status,
  formatDate,
} from "../../design/ui";
import { IdText } from "./EventsTable";

export function Attempts() {
  const { tenant } = useTenant();
  const { id } = useParams();
  const [cursor, setCursor] = useState<string | undefined>();
  const [timelineCursor, setTimelineCursor] = useState<string | undefined>();
  const result = useResource(
    async (signal) => {
      if (!tenant || !id) throw new Error("Missing event");
      const path = { event_ref: id };
      const query = { tenant_id: tenant.tenant_id };
      const [detail, attempts, timeline] = await Promise.all([
        api.GET("/api/v1/events/{event_ref}", {
          params: { path, query },
          signal,
        }),
        api.GET("/api/v1/events/{event_ref}/attempts", {
          params: { path, query: { ...query, cursor } },
          signal,
        }),
        api.GET("/api/v1/events/{event_ref}/timeline", {
          params: { path, query: { ...query, cursor: timelineCursor } },
          signal,
        }),
      ]);
      return {
        event: unwrap(detail),
        attempts: unwrap(attempts),
        timeline: unwrap(timeline),
      };
    },
    (tenant?.tenant_id ?? "") + ":" + id + ":" + cursor + ":" + timelineCursor,
    2000,
  );
  if (!tenant) return <Empty title="No tenant selected" />;
  if (result.loading) return <Loading />;
  if (!result.data)
    return (
      <ErrorState
        message={result.error ?? "Attempts unavailable"}
        retry={result.refresh}
      />
    );
  const { event, attempts, timeline } = result.data;
  return (
    <div className="page-stack">
      <Link className="text-link" to={"/events/" + id}>
        <ArrowLeft size={15} />
        Back to event
      </Link>
      <PageHeader
        title="Delivery attempts"
        subtitle={
          event.event_id + " · durable claim and transport observations"
        }
      />
      <section className="panel">
        <div className="panel-header">
          <h2>Attempt history</h2>
          <span className="muted small-text">
            {attempts.items.length} observations
          </span>
        </div>
        {attempts.items.length === 0 ? (
          <Empty
            title="No attempts yet"
            message="The job has been accepted but has no durable worker claim."
          />
        ) : (
          <div className="attempt-stack">
            {attempts.items.map((attempt) => (
              <details className="attempt-card" key={attempt.id}>
                <summary>
                  <span>
                    <strong>Generation {attempt.generation}</strong>
                    <small>
                      Cycle {attempt.cycle} · attempt {attempt.ordinal} ·{" "}
                      {formatDate(attempt.started_at)}
                    </small>
                  </span>
                  <Status state={attempt.outcome ?? "leased"} />
                  <span className="tabular">
                    {attempt.elapsed_ms === null
                      ? "—"
                      : attempt.elapsed_ms + " ms"}
                  </span>
                </summary>
                <dl className="detail-list">
                  <dt>Trace</dt>
                  <dd>
                    <IdText value={attempt.trace_id} />
                  </dd>
                  <dt>Worker boot</dt>
                  <dd>
                    <IdText value={attempt.worker_id} />
                  </dd>
                  <dt>Dispatched</dt>
                  <dd>{formatDate(attempt.dispatched_at)}</dd>
                  <dt>Finished</dt>
                  <dd>{formatDate(attempt.finished_at)}</dd>
                  <dt>HTTP</dt>
                  <dd>{attempt.http_status ?? "No response"}</dd>
                  <dt>Classification</dt>
                  <dd>{attempt.classification ?? "Unresolved"}</dd>
                  <dt>Retry due</dt>
                  <dd>{formatDate(attempt.retry_due)}</dd>
                </dl>
              </details>
            ))}
          </div>
        )}
        <div className="pagination">
          {cursor && (
            <button
              className="button secondary small"
              onClick={() => setCursor(undefined)}
            >
              Most recent
            </button>
          )}
          <button
            className="button secondary small"
            disabled={!attempts.next_cursor}
            onClick={() => setCursor(attempts.next_cursor ?? undefined)}
          >
            Older attempts
          </button>
        </div>
      </section>
      <section className="panel">
        <div className="panel-header">
          <h2>Authoritative timeline and late observations</h2>
        </div>
        {!timeline.items.length ? (
          <Empty />
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Recorded</th>
                  <th>Kind</th>
                  <th>Transition</th>
                  <th>Reason</th>
                  <th>Correlation</th>
                </tr>
              </thead>
              <tbody>
                {timeline.items.map((item) => (
                  <tr key={item.entry_id}>
                    <td>{formatDate(item.recorded_at)}</td>
                    <td>{item.kind.replaceAll("_", " ")}</td>
                    <td>
                      {item.from_state ? item.from_state + " → " : ""}
                      {item.to_state ?? "Observation"}
                    </td>
                    <td>{item.reason_code ?? "—"}</td>
                    <td>
                      {item.request_id ? (
                        <IdText value={item.request_id} short />
                      ) : (
                        "—"
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <div className="pagination">
          {timelineCursor && (
            <button
              className="button secondary small"
              onClick={() => setTimelineCursor(undefined)}
            >
              Most recent
            </button>
          )}
          <button
            className="button secondary small"
            disabled={!timeline.next_cursor}
            onClick={() => setTimelineCursor(timeline.next_cursor ?? undefined)}
          >
            Older history
          </button>
        </div>
      </section>
    </div>
  );
}

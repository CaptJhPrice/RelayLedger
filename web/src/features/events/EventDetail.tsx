import { Link, useParams } from "react-router-dom";
import { ArrowLeft, ArrowRight, Database, ShieldCheck } from "lucide-react";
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

export function EventDetail() {
  const { tenant } = useTenant();
  const { id } = useParams();
  const result = useResource(
    async (signal) => {
      if (!tenant || !id) throw new Error("Missing event");
      return unwrap(
        await api.GET("/api/v1/events/{event_ref}", {
          params: {
            path: { event_ref: id },
            query: { tenant_id: tenant.tenant_id },
          },
          signal,
        }),
      );
    },
    (tenant?.tenant_id ?? "") + ":" + id,
    2000,
  );
  if (!tenant) return <Empty title="No tenant selected" />;
  if (result.loading) return <Loading />;
  if (!result.data)
    return (
      <ErrorState
        message={result.error ?? "Event unavailable"}
        retry={result.refresh}
      />
    );
  const event = result.data;
  return (
    <div className="page-stack">
      <div>
        <Link className="text-link" to="/events">
          <ArrowLeft size={15} /> Back to events
        </Link>
      </div>
      <PageHeader
        title={event.event_id}
        subtitle={"Accepted " + formatDate(event.accepted_at)}
        actions={<Status state={event.delivery_state} />}
      />
      {result.stale && (
        <ErrorState
          message="Live feed unavailable; last observation displayed."
          retry={result.refresh}
        />
      )}
      <div className="dashboard-grid">
        <section className="panel">
          <div className="panel-header">
            <h2>Immutable event</h2>
            <ShieldCheck size={22} />
          </div>
          <dl className="detail-list">
            <dt>Event reference</dt>
            <dd>
              <IdText value={event.event_ref} />
            </dd>
            <dt>Type</dt>
            <dd>{event.type}</dd>
            <dt>Producer</dt>
            <dd>{event.producer_id}</dd>
            <dt>Booking reference</dt>
            <dd>{event.booking_ref ?? "—"}</dd>
            <dt>Payload SHA-256</dt>
            <dd>
              <IdText value={event.payload_sha256} />
            </dd>
          </dl>
        </section>
        <section className="panel">
          <div className="panel-header">
            <h2>Receiver evidence</h2>
            <Database size={22} />
          </div>
          {event.receiver_evidence.status !== "observed" ? (
            <ErrorState message="Independent receiver evidence is unavailable." />
          ) : (
            <>
              <div className="evidence-count">
                <strong>{event.receiver_evidence.reservations.length}</strong>
                <span>Committed reservations observed</span>
              </div>
              {event.receiver_evidence.reservations.map((receipt) => (
                <dl className="detail-list compact" key={receipt.receipt_id}>
                  <dt>Consumer</dt>
                  <dd>{receipt.consumer_id}</dd>
                  <dt>Receipt</dt>
                  <dd>
                    <IdText value={receipt.receipt_id} />
                  </dd>
                  <dt>Reservation</dt>
                  <dd>
                    <IdText value={receipt.reservation_id} />
                  </dd>
                </dl>
              ))}
              <p className="panel-note">
                Observed {formatDate(event.receiver_evidence.observed_at)}. A
                missing receipt observation alone cannot establish non-delivery.
              </p>
            </>
          )}
        </section>
      </div>
      <section className="panel">
        <div className="panel-header">
          <h2>Delivery jobs</h2>
          <Link
            className="button secondary small"
            to={"/events/" + id + "/attempts"}
          >
            Inspect attempts <ArrowRight size={16} />
          </Link>
        </div>
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Consumer</th>
                <th>Status</th>
                <th>Generation</th>
                <th>Cycle</th>
                <th>Claims</th>
                <th>Next available</th>
                <th>Receipt</th>
              </tr>
            </thead>
            <tbody>
              {event.jobs.map((job) => (
                <tr key={job.id}>
                  <td>
                    {job.consumer_id}
                    <div className="small-text">
                      <IdText value={job.id} short />
                    </div>
                  </td>
                  <td>
                    <Status state={job.state} />
                    {job.last_error_code && (
                      <div className="small-text muted">
                        {job.last_error_code}
                      </div>
                    )}
                  </td>
                  <td>{job.generation}</td>
                  <td>{job.cycle}</td>
                  <td>{job.total_attempts}</td>
                  <td>{formatDate(job.available_at)}</td>
                  <td>
                    {job.receipt_id ? (
                      <IdText value={job.receipt_id} short />
                    ) : (
                      "Unconfirmed"
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

import { Link, useSearchParams } from "react-router-dom";
import { RefreshCw, ArrowRight } from "lucide-react";
import { useTenant } from "../../auth/context";
import { api, unwrap } from "../../api/client";
import { useResource } from "../../api/resource";
import {
  Empty,
  ErrorState,
  Loading,
  PageHeader,
  Status,
  formatDate,
  formatNumber,
} from "../../design/ui";
import { IdText } from "../events/EventsTable";

export function Queues() {
  const { tenant } = useTenant();
  const [params, setParams] = useSearchParams();
  const availability = params.get("availability") ?? "due";
  const consumer = params.get("consumer") ?? "";
  const result = useResource(
    async (signal) => {
      if (!tenant) throw new Error("Select a workspace");
      const query = {
        tenant_id: tenant.tenant_id,
        consumer: consumer || undefined,
      };
      const [summary, jobs] = await Promise.all([
        api.GET("/api/v1/queues", { params: { query }, signal }),
        api.GET("/api/v1/queues/jobs", {
          params: { query: { ...query, availability } },
          signal,
        }),
      ]);
      return { summary: unwrap(summary), jobs: unwrap(jobs) };
    },
    (tenant?.tenant_id ?? "") + ":" + params.toString(),
    2000,
  );
  function update(key: string, value: string) {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    setParams(next);
  }
  const data = result.data;
  return (
    <div className="page-stack">
      <PageHeader
        title="Queues"
        subtitle="Inspect due, scheduled and in-flight delivery work."
        actions={
          <button
            className="icon-button"
            aria-label="Refresh queues"
            onClick={result.refresh}
          >
            <RefreshCw size={18} />
          </button>
        }
      />
      {tenant ? (
        <>
          <div className="filter-bar">
            <label>
              Consumer route
              <select
                value={consumer}
                onChange={(e) => update("consumer", e.target.value)}
              >
                <option value="">All routes</option>
                {Array.from(
                  new Set([
                    ...(data?.jobs.consumers ?? []),
                    ...(consumer ? [consumer] : []),
                  ]),
                ).map((value) => (
                  <option key={value}>{value}</option>
                ))}
              </select>
            </label>
            <label>
              Availability
              <select
                value={availability}
                onChange={(e) => update("availability", e.target.value)}
              >
                <option value="due">Due now</option>
                <option value="delayed">Delayed</option>
                <option value="leased">Leased</option>
              </select>
            </label>
          </div>
          {result.error && (
            <ErrorState message={result.error} retry={result.refresh} />
          )}
          {result.loading && !data ? (
            <Loading />
          ) : (
            data && (
              <>
                <div className="freshness">
                  <span
                    className={
                      "dot " + (result.stale ? "attention-dot" : "success-dot")
                    }
                  />
                  <span>
                    {result.stale ? "Stale snapshot" : "Live observation"}
                  </span>
                  <span>{formatDate(data.jobs.observed_at)}</span>
                </div>
                <div className="metric-grid four">
                  {(
                    [
                      [
                        "due",
                        "Due now",
                        data.summary.due,
                        "Eligible to be claimed",
                      ],
                      [
                        "delayed",
                        "Delayed",
                        data.summary.delayed,
                        "Available in the future",
                      ],
                      [
                        "leased",
                        "Leased",
                        data.summary.leased,
                        "Awaiting completion or expiry",
                      ],
                    ] as const
                  ).map(([key, label, value, description]) => (
                    <button
                      key={key}
                      className={
                        "metric-card selectable " +
                        (availability === key ? "selected" : "")
                      }
                      onClick={() => update("availability", key)}
                      aria-pressed={availability === key}
                    >
                      <div>
                        {label}
                        <ArrowRight size={16} />
                      </div>
                      <strong>{formatNumber(value)}</strong>
                      <small>{description}</small>
                    </button>
                  ))}
                  <article className="metric-card">
                    <div>Oldest due age</div>
                    <strong>
                      {data.summary.oldest_due_ms === null
                        ? "—"
                        : Math.round(data.summary.oldest_due_ms / 1000) + "s"}
                    </strong>
                    <small>
                      Tenant in-flight limit {data.summary.in_flight_limit}
                    </small>
                  </article>
                </div>
                <section className="panel table-panel">
                  <div className="panel-header table-heading">
                    <div>
                      <h2>
                        {availability === "delayed"
                          ? "Scheduled work"
                          : availability === "leased"
                            ? "Active leases"
                            : "Oldest due work"}
                      </h2>
                      <p className="small-text">
                        First 25 jobs by availability time
                      </p>
                    </div>
                  </div>
                  {data.jobs.items.length ? (
                    <div className="table-wrap">
                      <table className="data-table">
                        <thead>
                          <tr>
                            <th>Event / job</th>
                            <th>Route</th>
                            <th>State</th>
                            <th>Available at</th>
                            <th>Lease expiry</th>
                            <th>Claims</th>
                          </tr>
                        </thead>
                        <tbody>
                          {data.jobs.items.map((job) => (
                            <tr key={job.job_id}>
                              <td>
                                <Link
                                  className="table-link"
                                  to={"/events/" + job.event_ref}
                                >
                                  {job.event_id}
                                </Link>
                                <div>
                                  <IdText value={job.job_id} short />
                                </div>
                              </td>
                              <td>{job.consumer_id}</td>
                              <td>
                                <Status state={job.state} />
                              </td>
                              <td>{formatDate(job.available_at)}</td>
                              <td>{formatDate(job.lease_until)}</td>
                              <td>{job.total_attempts}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  ) : (
                    <Empty
                      title="No matching work"
                      message="Jobs will appear when they enter the selected availability window."
                    />
                  )}
                </section>
              </>
            )
          )}
        </>
      ) : (
        <Empty title="Select a workspace" />
      )}
    </div>
  );
}

import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  Activity,
  ArrowRight,
  Clock3,
  Layers,
  ShieldCheck,
  RefreshCw,
} from "lucide-react";
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  CartesianGrid,
  XAxis,
  YAxis,
  Tooltip,
  Legend,
} from "recharts";
import { useAuth, useTenant } from "../../auth/context";
import { api, unwrap, type Models } from "../../api/client";
import { useResource } from "../../api/resource";
import {
  PageHeader,
  Loading,
  ErrorState,
  Empty,
  formatNumber,
  formatDate,
} from "../../design/ui";
import { EventsTable } from "./EventsTable";

export function Overview() {
  const { user } = useAuth();
  const { tenant } = useTenant();
  const [minutes, setMinutes] = useState(60);
  const navigate = useNavigate();
  const result = useResource(
    async (signal) => {
      if (!tenant) throw new Error("Choose tenant");
      const tenant_id = tenant.tenant_id;
      const [summary, history, events] = await Promise.all([
        api.GET("/api/v1/metrics/summary", {
          params: { query: { tenant_id, minutes } },
          signal,
        }),
        api.GET("/api/v1/metrics/history", {
          params: { query: { tenant_id, minutes } },
          signal,
        }),
        api.GET("/api/v1/events", {
          params: { query: { tenant_id, limit: 5 } },
          signal,
        }),
      ]);
      return {
        summary: unwrap(summary),
        history: unwrap(history),
        events: unwrap(events),
      };
    },
    (tenant?.tenant_id ?? "") + ":" + minutes,
    tenant ? 2000 : 0,
  );
  if (!tenant)
    return (
      <>
        <PageHeader title="Overview" />
        <Empty
          title="No tenant selected"
          message={
            user?.platform_admin
              ? "Use tenant administration or sign in as a tenant member."
              : "Your account has no active tenant membership."
          }
        />
      </>
    );
  if (result.loading && !result.data)
    return (
      <>
        <PageHeader title="Overview" />
        <Loading />
      </>
    );
  if (!result.data)
    return (
      <>
        <PageHeader title="Overview" />
        <ErrorState
          message={result.error ?? "No data"}
          retry={result.refresh}
        />
      </>
    );
  const { summary, history, events } = result.data;
  const rate = summary.cohort_jobs_total
    ? (100 * summary.cohort_delivered) / summary.cohort_jobs_total
    : null;
  const queue = [
    ["Ready", summary.ready],
    ["Retry wait", summary.retry_wait],
    ["Leased", summary.leased],
    ["Dead", summary.dead],
  ] as const;
  const total = queue.reduce((sum, item) => sum + item[1], 0);
  function drill(sample: Models["MinuteSample"]) {
    const from = new Date(sample.bucket);
    const to = new Date(from.getTime() + 60000);
    void navigate(
      "/events?" +
        new URLSearchParams({
          from: from.toISOString(),
          to: to.toISOString(),
        }).toString(),
    );
  }
  return (
    <div className="page-stack">
      <PageHeader
        title="Overview"
        subtitle={
          "Delivery activity and recovery health for " + tenant.slug + "."
        }
        actions={
          <>
            <label className="range-control">
              Time range
              <select
                value={minutes}
                onChange={(e) => setMinutes(Number(e.target.value))}
              >
                <option value={15}>Last 15 minutes</option>
                <option value={60}>Last hour</option>
                <option value={360}>Last 6 hours</option>
                <option value={1440}>Last 24 hours</option>
              </select>
            </label>
            <button
              className="icon-button"
              aria-label="Refresh overview"
              onClick={result.refresh}
            >
              <RefreshCw size={18} />
            </button>
          </>
        }
      />
      {result.stale && (
        <ErrorState
          message="Feed unavailable. Showing last observed data."
          retry={result.refresh}
        />
      )}
      <div className="freshness">
        <span
          className={"dot " + (result.stale ? "attention-dot" : "success-dot")}
        />
        {result.stale ? "Stale snapshot" : "Live observation"}
        <span>{formatDate(summary.observed_at)}</span>
      </div>
      <div className="metric-grid four">
        <article className="metric-card">
          <div>
            <span>Accepted events</span>
            <Activity size={20} />
          </div>
          <strong>{formatNumber(summary.events)}</strong>
          <small>Within selected window</small>
        </article>
        <article className="metric-card">
          <div>
            <span>Delivery success</span>
            <ShieldCheck size={20} />
          </div>
          <strong>{rate === null ? "—" : rate.toFixed(1) + "%"}</strong>
          <small>
            {summary.cohort_delivered} / {summary.cohort_jobs_total} accepted
            jobs
          </small>
        </article>
        <article className="metric-card">
          <div>
            <span>Due work</span>
            <Layers size={20} />
          </div>
          <strong>{formatNumber(summary.due)}</strong>
          <small>
            {summary.leased} leased · {summary.retry_wait} delayed/retry
          </small>
        </article>
        <article className="metric-card">
          <div>
            <span>P95 transport</span>
            <Clock3 size={20} />
          </div>
          <strong>
            {summary.latency_p95_ms === null
              ? "—"
              : Math.round(summary.latency_p95_ms) + " ms"}
          </strong>
          <small>{summary.latency_samples} observed durations</small>
        </article>
      </div>
      <div className="dashboard-grid">
        <section className="panel">
          <div className="panel-header">
            <div>
              <h2>Queue activity</h2>
              <p className="small-text">Recorded UTC minute snapshots</p>
            </div>
            <Link to="/queues?availability=due" className="text-link">
              Inspect ready work <ArrowRight size={15} />
            </Link>
          </div>
          {history.length === 0 ? (
            <Empty
              title="No queue samples"
              message="Start a worker to collect real queue observations."
            />
          ) : (
            <>
              <div
                className="chart"
                aria-label="Queue history chart. Use the data table for accessible values."
              >
                <ResponsiveContainer width="100%" height={225}>
                  <BarChart
                    data={history}
                    margin={{ top: 8, right: 10, left: -15, bottom: 0 }}
                  >
                    <CartesianGrid
                      vertical={false}
                      stroke="var(--border)"
                      strokeDasharray="3 3"
                    />
                    <XAxis
                      dataKey="bucket"
                      tickFormatter={(value: string) =>
                        new Date(value).toLocaleTimeString([], {
                          hour: "2-digit",
                          minute: "2-digit",
                        })
                      }
                      stroke="var(--muted)"
                      tick={{ fontSize: 11 }}
                      minTickGap={24}
                    />
                    <YAxis
                      allowDecimals={false}
                      stroke="var(--muted)"
                      tick={{ fontSize: 11 }}
                    />
                    <Tooltip
                      contentStyle={{
                        background: "var(--surface)",
                        border: "1px solid var(--border)",
                        color: "var(--text)",
                        borderRadius: 8,
                      }}
                      labelFormatter={(value) => formatDate(String(value))}
                    />
                    <Legend />
                    <Bar
                      dataKey="ready"
                      name="Ready"
                      stackId="queue"
                      isAnimationActive={false}
                      fill="var(--accent)"
                      onClick={(entry) =>
                        drill(entry.payload as Models["MinuteSample"])
                      }
                    />
                    <Bar
                      dataKey="retry_wait"
                      name="Retry wait"
                      stackId="queue"
                      isAnimationActive={false}
                      fill="var(--chart-retry)"
                      onClick={(entry) =>
                        drill(entry.payload as Models["MinuteSample"])
                      }
                    />
                    <Bar
                      dataKey="leased"
                      name="Leased"
                      stackId="queue"
                      isAnimationActive={false}
                      fill="var(--chart-lease)"
                      onClick={(entry) =>
                        drill(entry.payload as Models["MinuteSample"])
                      }
                    />
                  </BarChart>
                </ResponsiveContainer>
              </div>
              <details className="table-alternative">
                <summary>View queue data table</summary>
                <div className="table-wrap">
                  <table className="data-table compact">
                    <thead>
                      <tr>
                        <th>Time</th>
                        <th>Ready</th>
                        <th>Retry wait</th>
                        <th>Leased</th>
                        <th>Dead</th>
                        <th>Events</th>
                      </tr>
                    </thead>
                    <tbody>
                      {history.map((sample) => (
                        <tr key={sample.bucket}>
                          <td>{formatDate(sample.bucket)}</td>
                          <td>{sample.ready}</td>
                          <td>{sample.retry_wait}</td>
                          <td>{sample.leased}</td>
                          <td>{sample.dead}</td>
                          <td>
                            <button
                              className="button secondary small"
                              onClick={() => drill(sample)}
                            >
                              Inspect
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </details>
            </>
          )}
        </section>
        <section className="panel">
          <div className="panel-header">
            <h2>Queue state</h2>
            <span className="muted small-text">Current</span>
          </div>
          <div className="queue-total">
            <strong>{total}</strong>
            <span>active and quarantined jobs</span>
          </div>
          <div className="queue-breakdown">
            {queue.map(([label, count], index) => (
              <div key={label}>
                <div className="queue-label">
                  <span>{label}</span>
                  <b>{count}</b>
                </div>
                <div className="progress-track">
                  <div
                    className={"progress-fill progress-" + index}
                    style={{ width: (total ? (100 * count) / total : 0) + "%" }}
                  />
                </div>
              </div>
            ))}
          </div>
          <div className="panel-note">
            Oldest due work:{" "}
            {summary.oldest_due_ms === null
              ? "—"
              : Math.round(summary.oldest_due_ms / 1000) + "s"}
            <br />
            Tenant inflight limit: {summary.in_flight_limit}
          </div>
        </section>
      </div>
      <section className="panel">
        <div className="panel-header">
          <h2>Recent accepted events</h2>
          <Link className="text-link" to="/events">
            All events <ArrowRight size={15} />
          </Link>
        </div>
        <EventsTable items={events.items} />
      </section>
    </div>
  );
}

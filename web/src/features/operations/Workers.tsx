import { useAuth, useTenant } from "../../auth/context";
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
import { RefreshCw } from "lucide-react";

export function Workers() {
  const { tenant } = useTenant();
  const { user } = useAuth();
  const result = useResource(
    async (signal) =>
      unwrap(
        await api.GET("/api/v1/workers", {
          params: { query: { tenant_id: tenant?.tenant_id } },
          signal,
        }),
      ),
    tenant?.tenant_id ?? "platform",
    2500,
  );
  const workers = result.data?.items ?? [];
  return (
    <div className="page-stack">
      <PageHeader
        title="Workers"
        subtitle="Observe worker heartbeats, active leases and claim history."
        actions={
          <button
            className="icon-button"
            aria-label="Refresh workers"
            onClick={result.refresh}
          >
            <RefreshCw size={18} />
          </button>
        }
      />
      {!tenant && !user?.platform_admin ? (
        <Empty title="No workspace selected" />
      ) : (
        <>
          {result.error && (
            <ErrorState message={result.error} retry={result.refresh} />
          )}
          {result.loading && !result.data ? (
            <Loading />
          ) : (
            result.data && (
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
                  <span>{formatDate(result.data.observed_at)}</span>
                </div>
                <div className="metric-grid three">
                  <article className="metric-card">
                    <div>Healthy workers</div>
                    <strong>
                      {workers.filter((w) => !w.stale && !w.draining).length}
                    </strong>
                    <small>Heartbeat within 15 seconds</small>
                  </article>
                  <article className="metric-card">
                    <div>Stale workers</div>
                    <strong>{workers.filter((w) => w.stale).length}</strong>
                    <small>Last heartbeat at least 15 seconds ago</small>
                  </article>
                  <article className="metric-card">
                    <div>Draining workers</div>
                    <strong>
                      {workers.filter((w) => !w.stale && w.draining).length}
                    </strong>
                    <small>No new claims during drain</small>
                  </article>
                </div>
                <section className="panel table-panel">
                  <div className="panel-header table-heading">
                    <h2>Worker observations</h2>
                  </div>
                  {workers.length ? (
                    <div className="table-wrap">
                      <table className="data-table">
                        <thead>
                          <tr>
                            <th>Worker</th>
                            <th>Health</th>
                            <th>Last heartbeat</th>
                            <th>{tenant ? "Tenant claims" : "Slots"}</th>
                            <th>
                              {tenant ? "Tenant leases" : "Process / memory"}
                            </th>
                          </tr>
                        </thead>
                        <tbody>
                          {workers.map((w) => (
                            <tr key={w.boot_id}>
                              <td>
                                <IdText value={w.boot_id} short />
                              </td>
                              <td>
                                <Status
                                  state={
                                    w.stale
                                      ? "stale"
                                      : w.draining
                                        ? "draining"
                                        : "active"
                                  }
                                />
                              </td>
                              <td>{formatDate(w.heartbeat_at)}</td>
                              <td>
                                {formatNumber(
                                  tenant ? w.scoped_claims : w.concurrency,
                                )}
                              </td>
                              <td>
                                {tenant
                                  ? formatNumber(w.scoped_in_flight)
                                  : (w.process_id ?? "—") +
                                    " / " +
                                    (w.rss_bytes
                                      ? Math.round(w.rss_bytes / 1048576) +
                                        " MB"
                                      : "—")}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  ) : (
                    <Empty
                      title="No observed workers"
                      message="Workers become visible after they claim work in this workspace."
                    />
                  )}
                </section>
                <section className="panel">
                  <h2>Recovery behavior</h2>
                  <p className="small-text">
                    A stale heartbeat indicates missing recent observation.
                    Leases expire independently, enabling another worker to
                    reclaim due work with a new generation.
                  </p>
                </section>
              </>
            )
          )}
        </>
      )}
    </div>
  );
}

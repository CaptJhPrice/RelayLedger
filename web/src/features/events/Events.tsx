import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  Search,
  Pause,
  Play,
  RefreshCw,
  Download,
  ChevronRight,
} from "lucide-react";
import { api, unwrap } from "../../api/client";
import { useResource } from "../../api/resource";
import { useTenant } from "../../auth/context";
import {
  Empty,
  ErrorState,
  Loading,
  PageHeader,
  formatDate,
} from "../../design/ui";
import { EventsTable } from "./EventsTable";

export function Events() {
  const { tenant } = useTenant();
  const [params, setParams] = useSearchParams();
  const [paused, setPaused] = useState(false);
  const externalId = params.get("external_id") ?? "";
  const [search, setSearch] = useState(externalId);
  useEffect(() => setSearch(externalId), [externalId]);
  function update(values: Record<string, string>) {
    const next = new URLSearchParams(params);
    delete values.cursor;
    next.delete("cursor");
    for (const [key, value] of Object.entries(values)) {
      if (value) next.set(key, value);
      else next.delete(key);
    }
    setParams(next);
  }
  const result = useResource(
    async (signal) => {
      if (!tenant) throw new Error("No tenant selected");
      return unwrap(
        await api.GET("/api/v1/events", {
          params: {
            query: {
              tenant_id: tenant.tenant_id,
              external_id: params.get("external_id") ?? undefined,
              state: params.get("state") ?? undefined,
              consumer: params.get("consumer") ?? undefined,
              from: params.get("from") ?? undefined,
              to: params.get("to") ?? undefined,
              cursor: params.get("cursor") ?? undefined,
              limit: 25,
            },
          },
          signal,
        }),
      );
    },
    (tenant?.tenant_id ?? "") + ":" + params.toString(),
    params.has("cursor") ? 0 : 2000,
    paused,
  );
  const data = result.data;
  return (
    <div className="page-stack">
      <PageHeader
        title="Events"
        subtitle="Explore accepted events and durable delivery jobs."
        actions={
          <>
            <button
              className="button secondary"
              onClick={() => setPaused((value) => !value)}
            >
              {paused ? <Play size={16} /> : <Pause size={16} />}{" "}
              {paused ? "Resume feed" : "Pause feed"}
            </button>
            <button
              className="icon-button"
              aria-label="Refresh events"
              onClick={result.refresh}
            >
              <RefreshCw size={18} />
            </button>
            {tenant && (
              <a
                className="button secondary"
                href={"/api/v1/events/export.csv?tenant_id=" + tenant.tenant_id}
              >
                <Download size={16} />
                Export
              </a>
            )}
          </>
        }
      />
      {!tenant ? (
        <Empty title="No tenant selected" />
      ) : (
        <>
          <form
            className="filter-bar"
            onSubmit={(event) => {
              event.preventDefault();
              update({ external_id: search });
            }}
          >
            <label className="search-box">
              <span>Event ID</span>
              <div>
                <Search size={17} />
                <input
                  aria-label="Search event ID"
                  placeholder="Exact external event ID"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                />
              </div>
            </label>
            <label>
              Job state
              <select
                value={params.get("state") ?? ""}
                onChange={(e) => update({ state: e.target.value })}
              >
                <option value="">All states</option>
                {["ready", "leased", "retry_wait", "delivered", "dead"].map(
                  (state) => (
                    <option key={state} value={state}>
                      {state.replaceAll("_", " ")}
                    </option>
                  ),
                )}
              </select>
            </label>
            <label>
              Consumer
              <input
                placeholder="Any consumer"
                value={params.get("consumer") ?? ""}
                onChange={(e) => update({ consumer: e.target.value })}
              />
            </label>
            <label>
              From date
              <input
                type="date"
                value={params.get("from")?.slice(0, 10) ?? ""}
                onChange={(e) =>
                  update({
                    from: e.target.value ? e.target.value + "T00:00:00Z" : "",
                  })
                }
              />
            </label>
            <label>
              To date
              <input
                type="date"
                value={params.get("to")?.slice(0, 10) ?? ""}
                onChange={(e) =>
                  update({
                    to: e.target.value
                      ? e.target.value + "T23:59:59.999999Z"
                      : "",
                  })
                }
              />
            </label>
            <button className="button primary" type="submit">
              Apply search
            </button>
            <button
              className="button secondary"
              type="button"
              onClick={() => {
                setSearch("");
                setParams({});
              }}
            >
              Clear
            </button>
          </form>
          <div className="freshness">
            <span
              className={
                "dot " +
                (!data || paused || result.stale
                  ? "attention-dot"
                  : "success-dot")
              }
            />
            <span>
              {paused
                ? "Feed paused"
                : result.stale
                  ? "Stale snapshot"
                  : data
                    ? "Observed data"
                    : result.error
                      ? "Observation unavailable"
                      : "Awaiting observation"}
            </span>
            <span>{formatDate(data?.observed_at)}</span>
          </div>
          {result.error && (
            <ErrorState message={result.error} retry={result.refresh} />
          )}
          <section className="panel table-panel">
            {result.loading && !data ? (
              <Loading />
            ) : (
              data && <EventsTable items={data.items} scroll />
            )}
            {data && (
              <div className="pagination">
                <span>{data.items.length} events on this page</span>
                <div>
                  {params.has("cursor") && (
                    <button
                      className="button secondary small"
                      onClick={() => {
                        const next = new URLSearchParams(params);
                        next.delete("cursor");
                        setParams(next);
                      }}
                    >
                      First page
                    </button>
                  )}
                  <button
                    disabled={!data.next_cursor}
                    className="button secondary small"
                    onClick={() => {
                      if (data.next_cursor) {
                        const next = new URLSearchParams(params);
                        next.set("cursor", data.next_cursor);
                        setParams(next);
                      }
                    }}
                  >
                    Next page <ChevronRight size={15} />
                  </button>
                </div>
              </div>
            )}
          </section>
        </>
      )}
    </div>
  );
}

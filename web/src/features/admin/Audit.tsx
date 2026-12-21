import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Download } from "lucide-react";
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
import { IdText } from "../events/EventsTable";
import { Denied } from "./shared";

function AuditRecords({ tenantId }: { tenantId: string }) {
  const [params, setParams] = useSearchParams();
  const [actor, setActor] = useState(params.get("actor") ?? "");
  const [target, setTarget] = useState(params.get("target") ?? "");
  const [reason, setReason] = useState(params.get("reason") ?? "");
  const [from, setFrom] = useState(params.get("from") ?? "");
  const [to, setTo] = useState(params.get("to") ?? "");
  const query = {
    tenant_id: tenantId,
    actor_id: params.get("actor") || undefined,
    target_id: params.get("target") || undefined,
    reason: params.get("reason") || undefined,
    date_from: params.get("from")
      ? params.get("from") + "T00:00:00Z"
      : undefined,
    date_to: params.get("to")
      ? params.get("to") + "T23:59:59.999999Z"
      : undefined,
  };
  const result = useResource(
    async (signal) =>
      unwrap(
        await api.GET("/api/v1/audit", {
          params: {
            query: {
              ...query,
              before_at: params.get("before_at") ?? undefined,
              before_id: params.get("before_id")
                ? Number(params.get("before_id"))
                : undefined,
              limit: 26,
            },
          },
          signal,
        }),
      ),
    tenantId + ":" + params.toString(),
  );
  const exportParams = new URLSearchParams();
  for (const [key, value] of Object.entries(query))
    if (value) exportParams.set(key, value);
  const items = result.data?.slice(0, 25) ?? [];
  return (
    <>
      <form
        className="filter-bar"
        onSubmit={(e) => {
          e.preventDefault();
          const next = new URLSearchParams();
          for (const [key, value] of Object.entries({
            actor,
            target,
            reason,
            from,
            to,
          }))
            if (value) next.set(key, value);
          setParams(next);
        }}
      >
        <label>
          Actor ID
          <input
            value={actor}
            onChange={(e) => setActor(e.target.value)}
            placeholder="Principal UUID"
          />
        </label>
        <label>
          Target ID
          <input
            value={target}
            onChange={(e) => setTarget(e.target.value)}
            placeholder="Resource UUID"
          />
        </label>
        <label>
          Reason
          <input
            maxLength={256}
            value={reason}
            onChange={(e) => setReason(e.target.value)}
          />
        </label>
        <label>
          From date
          <input
            type="date"
            value={from}
            onChange={(e) => setFrom(e.target.value)}
          />
        </label>
        <label>
          To date
          <input
            type="date"
            value={to}
            onChange={(e) => setTo(e.target.value)}
          />
        </label>
        <button className="button primary">Apply filters</button>
        <button
          className="button secondary"
          type="button"
          onClick={() => {
            setActor("");
            setTarget("");
            setReason("");
            setFrom("");
            setTo("");
            setParams({});
          }}
        >
          Clear
        </button>
        <a
          className="button secondary"
          href={"/api/v1/audit/export.csv?" + exportParams.toString()}
        >
          <Download size={16} />
          Export first 1,000
        </a>
      </form>
      {result.error && (
        <ErrorState message={result.error} retry={result.refresh} />
      )}
      {result.loading ? (
        <Loading />
      ) : (
        result.data && (
          <section className="panel">
            {items.length ? (
              <div className="attempt-stack">
                {items.map((item) => (
                  <details key={item.id} className="attempt-card">
                    <summary>
                      <div>
                        <strong>{item.action.replaceAll("_", " ")}</strong>
                        <small>{formatDate(item.recorded_at)}</small>
                      </div>
                      <span>{item.reason}</span>
                      <span>#{item.id}</span>
                    </summary>
                    <dl className="detail-list compact">
                      <dt>Actor</dt>
                      <dd>
                        <IdText value={item.actor_id} />
                      </dd>
                      <dt>Target</dt>
                      <dd>
                        <IdText value={item.target_id} />
                      </dd>
                      <dt>Request</dt>
                      <dd>
                        <IdText value={item.request_id} />
                      </dd>
                      <dt>Reason</dt>
                      <dd>{item.reason}</dd>
                    </dl>
                  </details>
                ))}
              </div>
            ) : (
              <Empty title="No matching audit actions" />
            )}
            <div className="pagination">
              <span>{items.length} actions on this page</span>
              <div>
                {params.has("before_id") && (
                  <button
                    className="button secondary small"
                    onClick={() => {
                      const next = new URLSearchParams(params);
                      next.delete("before_at");
                      next.delete("before_id");
                      setParams(next);
                    }}
                  >
                    First page
                  </button>
                )}
                <button
                  className="button secondary small"
                  disabled={result.data.length <= 25}
                  onClick={() => {
                    const last = items.at(-1);
                    if (last) {
                      const next = new URLSearchParams(params);
                      next.set("before_at", last.recorded_at);
                      next.set("before_id", String(last.id));
                      setParams(next);
                    }
                  }}
                >
                  Next page
                </button>
              </div>
            </div>
          </section>
        )
      )}
    </>
  );
}
export function Audit() {
  const { tenant } = useTenant();
  return (
    <div className="page-stack">
      <PageHeader
        title="Audit"
        subtitle="Filter and inspect recorded administrative actions."
      />
      {tenant?.role === "admin" ? (
        <AuditRecords key={tenant.tenant_id} tenantId={tenant.tenant_id} />
      ) : (
        <Denied />
      )}
    </div>
  );
}

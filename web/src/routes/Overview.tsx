import { useAuth, useTenant } from "../auth/context";
import { api, unwrap } from "../api/client";
import { useResource } from "../api/resource";
import {
  PageHeader,
  Loading,
  ErrorState,
  Empty,
  formatNumber,
} from "../design/ui";
import { Activity, Layers, ShieldCheck } from "lucide-react";

export function Overview() {
  const { user } = useAuth();
  const { tenant } = useTenant();
  const result = useResource(
    async (signal) => {
      if (!tenant) throw new Error("Choose tenant");
      return unwrap(
        await api.GET("/api/v1/metrics/summary", {
          params: { query: { tenant_id: tenant.tenant_id } },
          signal,
        }),
      );
    },
    tenant?.tenant_id ?? "",
    tenant ? 2000 : 0,
  );
  return (
    <>
      <PageHeader
        title="Overview"
        subtitle="Durable delivery and independent recovery evidence."
      />
      {!tenant ? (
        <Empty
          title="No tenant selected"
          message={
            user?.platform_admin
              ? "Platform administration is available from the tenant console."
              : "Your account has no active tenant membership."
          }
        />
      ) : result.loading ? (
        <Loading />
      ) : result.error && !result.data ? (
        <ErrorState message={result.error} retry={result.refresh} />
      ) : (
        result.data && (
          <div className="metric-grid">
            <article className="metric-card">
              <div>
                <span>Accepted events</span>
                <Activity size={20} />
              </div>
              <strong>{formatNumber(result.data.events)}</strong>
            </article>
            <article className="metric-card">
              <div>
                <span>Delivered jobs</span>
                <ShieldCheck size={20} />
              </div>
              <strong>{formatNumber(result.data.delivered)}</strong>
            </article>
            <article className="metric-card">
              <div>
                <span>Due work</span>
                <Layers size={20} />
              </div>
              <strong>{formatNumber(result.data.due)}</strong>
            </article>
          </div>
        )
      )}
    </>
  );
}

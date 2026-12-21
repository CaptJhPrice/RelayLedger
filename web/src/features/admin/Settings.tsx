import { useState } from "react";
import { useTenant } from "../../auth/context";
import { api, unwrap } from "../../api/client";
import { useResource } from "../../api/resource";
import { ErrorState, Loading, PageHeader, Status } from "../../design/ui";
import { ThemeButton } from "../../design/theme";
import { IdText } from "../events/EventsTable";
import { ActionFeedback, useAction } from "./shared";

function RouteSettings({ tenantId }: { tenantId: string }) {
  const result = useResource(
    async (signal) =>
      unwrap(
        await api.GET("/api/v1/tenants/{tenant_id}/routes", {
          params: { path: { tenant_id: tenantId } },
          signal,
        }),
      ),
    tenantId,
  );
  const action = useAction();
  const [producer, setProducer] = useState("");
  const [consumer, setConsumer] = useState("");
  const [key, setKey] = useState("");
  return (
    <section className="panel">
      <div className="panel-header">
        <div>
          <h2>Delivery routes</h2>
          <p className="small-text">
            New jobs use enabled routes. Existing jobs keep their pinned
            destination.
          </p>
        </div>
      </div>
      <form
        className="admin-form"
        onSubmit={(e) => {
          e.preventDefault();
          void action.run(async () => {
            unwrap(
              await api.POST("/api/v1/tenants/{tenant_id}/routes", {
                params: { path: { tenant_id: tenantId } },
                body: {
                  producer_id: producer,
                  consumer_id: consumer,
                  alias: "receiver",
                  event_type: "booking.created",
                  delivery_key: key,
                },
              }),
            );
            setProducer("");
            setConsumer("");
            setKey("");
            result.refresh();
          }, "Route created.");
        }}
      >
        <label>
          Producer
          <input
            required
            pattern="[A-Za-z0-9_\-]{1,64}"
            value={producer}
            onChange={(e) => setProducer(e.target.value)}
          />
        </label>
        <label>
          Consumer
          <input
            required
            pattern="[A-Za-z0-9_\-]{1,64}"
            value={consumer}
            onChange={(e) => setConsumer(e.target.value)}
          />
        </label>
        <label>
          Delivery key identifier
          <input
            required
            pattern="[A-Za-z0-9_\-]{1,64}"
            value={key}
            onChange={(e) => setKey(e.target.value)}
          />
        </label>
        <label>
          Destination
          <select disabled defaultValue="receiver">
            <option>receiver</option>
          </select>
        </label>
        <button className="button primary" disabled={action.pending}>
          Create route
        </button>
        {(producer || consumer || key) && (
          <span className="small-text">Unsaved route changes</span>
        )}
      </form>
      <ActionFeedback action={action} />
      {result.error && (
        <ErrorState message={result.error} retry={result.refresh} />
      )}
      {result.loading ? (
        <Loading />
      ) : (
        result.data && (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Producer / consumer</th>
                  <th>Destination</th>
                  <th>Version</th>
                  <th>Status</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {result.data.map((route) => (
                  <tr key={route.id}>
                    <td>
                      <strong>
                        {route.producer_id} → {route.consumer_id}
                      </strong>
                      <div>
                        <IdText value={route.id} short />
                      </div>
                    </td>
                    <td>{route.alias}</td>
                    <td>{route.version}</td>
                    <td>
                      <Status state={route.enabled ? "active" : "disabled"} />
                    </td>
                    <td>
                      <button
                        className="button secondary small"
                        disabled={action.pending}
                        onClick={() => {
                          if (
                            window.confirm(
                              (route.enabled ? "Pause" : "Enable") +
                                " this route for new events?",
                            )
                          )
                            void action.run(async () => {
                              unwrap(
                                await api.PATCH(
                                  "/api/v1/tenants/{tenant_id}/routes/{route_id}",
                                  {
                                    params: {
                                      path: {
                                        tenant_id: tenantId,
                                        route_id: route.id,
                                      },
                                    },
                                    body: {
                                      enabled: !route.enabled,
                                      expected_version: route.version,
                                    },
                                  },
                                ),
                              );
                              result.refresh();
                            }, "Route version updated.");
                        }}
                      >
                        {route.enabled ? "Pause" : "Enable"}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )
      )}
    </section>
  );
}
export function Settings() {
  const { tenant } = useTenant();
  return (
    <div className="page-stack">
      <PageHeader
        title="Settings"
        subtitle="Manage appearance and permitted workspace delivery configuration."
      />
      <section className="panel">
        <div className="panel-header">
          <div>
            <h2>Appearance</h2>
            <p className="small-text">
              Your chosen theme is saved on this browser.
            </p>
          </div>
          <ThemeButton />
        </div>
      </section>
      {tenant?.role === "admin" ? (
        <RouteSettings key={tenant.tenant_id} tenantId={tenant.tenant_id} />
      ) : (
        <section className="panel">
          <h2>Delivery routes</h2>
          <p className="small-text">
            Administrator access required to edit destination configuration.
          </p>
        </section>
      )}
    </div>
  );
}

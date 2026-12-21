import { useState } from "react";
import { api, unwrap, type Models } from "../../api/client";
import { useResource } from "../../api/resource";
import { useAuth, useTenant } from "../../auth/context";
import {
  Empty,
  ErrorState,
  Loading,
  PageHeader,
  Status,
  formatDate,
} from "../../design/ui";
import { IdText, CopyId } from "../events/EventsTable";
import { ActionFeedback, useAction } from "./shared";

function TenantRow({
  tenant,
  platform,
  refresh,
  pending,
  change,
}: {
  tenant: Models["TenantInfo"];
  platform: boolean;
  refresh: () => void;
  pending: boolean;
  change: (action: () => Promise<void>, success: string) => void;
}) {
  const [limit, setLimit] = useState(tenant.backlog_limit);
  return (
    <tr>
      <td>
        <strong>{tenant.slug}</strong>
        <div>
          <IdText value={tenant.tenant_id} short />
        </div>
      </td>
      <td>
        <Status state={tenant.state} />
      </td>
      <td>{tenant.role ?? "Platform"}</td>
      <td>
        {platform ? (
          <form
            className="inline-form"
            onSubmit={(e) => {
              e.preventDefault();
              change(async () => {
                unwrap(
                  await api.PATCH("/api/v1/tenants/{tenant_id}", {
                    params: { path: { tenant_id: tenant.tenant_id } },
                    body: { backlog_limit: limit },
                  }),
                );
                refresh();
              }, "Backlog limit saved.");
            }}
          >
            <input
              aria-label={"Backlog limit for " + tenant.slug}
              type="number"
              min={1}
              max={100000}
              required
              value={limit}
              onChange={(e) => setLimit(e.target.valueAsNumber)}
            />
            <button
              className="button secondary small"
              disabled={pending || limit === tenant.backlog_limit}
            >
              Save
            </button>
          </form>
        ) : (
          tenant.backlog_limit
        )}
      </td>
      {platform && (
        <td>
          <button
            className="button secondary small"
            disabled={pending}
            onClick={() => {
              const state = tenant.state === "active" ? "disabled" : "active";
              if (
                !window.confirm(
                  (state === "active" ? "Enable " : "Disable ") +
                    tenant.slug +
                    "?",
                )
              )
                return;
              change(async () => {
                unwrap(
                  await api.PATCH("/api/v1/tenants/{tenant_id}", {
                    params: { path: { tenant_id: tenant.tenant_id } },
                    body: { state },
                  }),
                );
                refresh();
              }, "Tenant state updated.");
            }}
          >
            {tenant.state === "active" ? "Disable" : "Enable"}
          </button>
        </td>
      )}
    </tr>
  );
}
function WorkspaceAdmin({ tenantId }: { tenantId: string }) {
  const members = useResource(
    async (signal) =>
      unwrap(
        await api.GET("/api/v1/tenants/{tenant_id}/members", {
          params: { path: { tenant_id: tenantId } },
          signal,
        }),
      ),
    tenantId,
  );
  const keys = useResource(
    async (signal) =>
      unwrap(
        await api.GET("/api/v1/tenants/{tenant_id}/keys", {
          params: { path: { tenant_id: tenantId } },
          signal,
        }),
      ),
    tenantId,
  );
  const memberAction = useAction(),
    keyAction = useAction();
  const [login, setLogin] = useState("");
  const [role, setRole] = useState<"viewer" | "operator" | "admin">("viewer");
  const [producer, setProducer] = useState("");
  const [days, setDays] = useState(30);
  const [newKey, setNewKey] = useState<Models["NewKey"]>();
  const [revealSecret, setRevealSecret] = useState(false);
  async function updateMember(
    member: Models["MemberInfo"],
    body: Models["MemberChange"],
  ) {
    await memberAction.run(async () => {
      unwrap(
        await api.PATCH("/api/v1/tenants/{tenant_id}/members/{member_id}", {
          params: { path: { tenant_id: tenantId, member_id: member.id } },
          body,
        }),
      );
      members.refresh();
    }, "Membership updated.");
  }
  return (
    <>
      <section className="panel">
        <div className="panel-header">
          <div>
            <h2>Members</h2>
            <p className="small-text">
              Assign existing local principals to workspace roles.
            </p>
          </div>
        </div>
        <form
          className="admin-form"
          onSubmit={(e) => {
            e.preventDefault();
            void memberAction.run(async () => {
              unwrap(
                await api.POST("/api/v1/tenants/{tenant_id}/members", {
                  params: { path: { tenant_id: tenantId } },
                  body: { login, role },
                }),
              );
              setLogin("");
              members.refresh();
            }, "Member assigned.");
          }}
        >
          <label>
            Principal login
            <input
              required
              maxLength={64}
              value={login}
              onChange={(e) => setLogin(e.target.value)}
            />
          </label>
          <label>
            Role
            <select
              value={role}
              onChange={(e) => setRole(e.target.value as typeof role)}
            >
              <option value="viewer">Viewer</option>
              <option value="operator">Operator</option>
              <option value="admin">Admin</option>
            </select>
          </label>
          <button className="button primary" disabled={memberAction.pending}>
            Assign member
          </button>
        </form>
        <ActionFeedback action={memberAction} />
        {members.error && (
          <ErrorState message={members.error} retry={members.refresh} />
        )}
        {members.loading ? (
          <Loading />
        ) : (
          members.data && (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Login</th>
                    <th>Role</th>
                    <th>State</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {members.data.map((member) => (
                    <tr key={member.id}>
                      <td>{member.login}</td>
                      <td>
                        <select
                          aria-label={"Role for " + member.login}
                          value={member.role}
                          disabled={memberAction.pending}
                          onChange={(e) => {
                            if (
                              window.confirm(
                                "Change role and invalidate this member's sessions?",
                              )
                            )
                              void updateMember(member, {
                                role: e.target.value as typeof role,
                              });
                          }}
                        >
                          <option value="viewer">Viewer</option>
                          <option value="operator">Operator</option>
                          <option value="admin">Admin</option>
                        </select>
                      </td>
                      <td>
                        <Status state={member.state} />
                      </td>
                      <td>
                        <button
                          className="button secondary small"
                          disabled={memberAction.pending}
                          onClick={() => {
                            if (
                              window.confirm(
                                "Change membership state and invalidate sessions?",
                              )
                            )
                              void updateMember(member, {
                                state:
                                  member.state === "active"
                                    ? "disabled"
                                    : "active",
                              });
                          }}
                        >
                          {member.state === "active" ? "Disable" : "Enable"}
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
      <section className="panel">
        <div className="panel-header">
          <div>
            <h2>Producer credentials</h2>
            <p className="small-text">
              Provision HMAC keys with bounded validity. Rotation allows at most
              five minutes of overlap.
            </p>
          </div>
        </div>
        <form
          className="admin-form"
          onSubmit={(e) => {
            e.preventDefault();
            void keyAction.run(async () => {
              const value = unwrap(
                await api.POST("/api/v1/tenants/{tenant_id}/keys", {
                  params: { path: { tenant_id: tenantId } },
                  body: { producer_id: producer, valid_days: days },
                }),
              );
              setNewKey(value);
              setProducer("");
              keys.refresh();
            }, "Credential created.");
          }}
        >
          <label>
            Producer identifier
            <input
              required
              pattern="[A-Za-z0-9_\-]{1,64}"
              value={producer}
              onChange={(e) => setProducer(e.target.value)}
            />
          </label>
          <label>
            Valid days
            <input
              type="number"
              min={1}
              max={90}
              required
              value={days}
              onChange={(e) => setDays(e.target.valueAsNumber)}
            />
          </label>
          <button
            className="button primary"
            disabled={keyAction.pending || !!newKey}
          >
            Create key
          </button>
        </form>
        <ActionFeedback action={keyAction} />
        {newKey && (
          <dialog
            className="operation-dialog"
            aria-labelledby="key-title"
            ref={(element) => {
              if (element && !element.open) element.showModal();
            }}
            onCancel={(event) => {
              event.preventDefault();
              setRevealSecret(false);
              setNewKey(undefined);
            }}
          >
            <div className="page-stack">
              <h2 id="key-title">New credential</h2>
              <p>
                Save the secret in your local producer's private credential
                store. It is displayed once.
              </p>
              <dl className="detail-list">
                <dt>Key identifier</dt>
                <dd>{newKey.key_id}</dd>
                <dt>Secret</dt>
                <dd>
                  {revealSecret ? (
                    <IdText value={newKey.secret_hex} />
                  ) : (
                    <>
                      <button
                        className="button secondary small"
                        onClick={() => setRevealSecret(true)}
                      >
                        Reveal secret
                      </button>{" "}
                      <CopyId value={newKey.secret_hex} />
                    </>
                  )}
                </dd>
              </dl>
              <button
                className="button primary"
                onClick={() => {
                  setRevealSecret(false);
                  setNewKey(undefined);
                }}
              >
                Close and clear secret
              </button>
            </div>
          </dialog>
        )}
        {keys.error && <ErrorState message={keys.error} retry={keys.refresh} />}
        {keys.loading ? (
          <Loading />
        ) : (
          keys.data &&
          (keys.data.length ? (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Key</th>
                    <th>Producer</th>
                    <th>Version</th>
                    <th>Valid until</th>
                    <th>State</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {keys.data.map((key) => {
                    const expired = Date.parse(key.valid_until) <= Date.now();
                    const latest = !keys.data?.some(
                      (item) =>
                        item.producer_id === key.producer_id &&
                        item.key_version > key.key_version,
                    );
                    return (
                      <tr key={key.id}>
                        <td>
                          <IdText value={key.key_id} />
                        </td>
                        <td>{key.producer_id}</td>
                        <td>{key.key_version}</td>
                        <td>{formatDate(key.valid_until)}</td>
                        <td>
                          <Status
                            state={
                              key.revoked_at
                                ? "revoked"
                                : expired
                                  ? "expired"
                                  : "active"
                            }
                          />
                        </td>
                        <td>
                          <div className="inline-form">
                            <button
                              className="button secondary small"
                              disabled={
                                keyAction.pending ||
                                !!newKey ||
                                !!key.revoked_at ||
                                expired ||
                                !latest
                              }
                              onClick={() => {
                                if (
                                  window.confirm(
                                    "Rotate this credential? The old key expires within five minutes.",
                                  )
                                )
                                  void keyAction.run(async () => {
                                    setNewKey(
                                      unwrap(
                                        await api.POST(
                                          "/api/v1/tenants/{tenant_id}/keys/{key_id}/rotate",
                                          {
                                            params: {
                                              path: {
                                                tenant_id: tenantId,
                                                key_id: key.id,
                                              },
                                            },
                                          },
                                        ),
                                      ),
                                    );
                                    keys.refresh();
                                  }, "Credential rotated.");
                              }}
                            >
                              Rotate
                            </button>
                            <button
                              className="button secondary small"
                              disabled={keyAction.pending || !!key.revoked_at}
                              onClick={() => {
                                if (
                                  window.confirm(
                                    "Revoke this credential? Signed requests with this key will be rejected.",
                                  )
                                )
                                  void keyAction.run(async () => {
                                    unwrap(
                                      await api.POST(
                                        "/api/v1/tenants/{tenant_id}/keys/{key_id}/revoke",
                                        {
                                          params: {
                                            path: {
                                              tenant_id: tenantId,
                                              key_id: key.id,
                                            },
                                          },
                                        },
                                      ),
                                    );
                                    keys.refresh();
                                  }, "Credential revoked.");
                              }}
                            >
                              Revoke
                            </button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          ) : (
            <Empty title="No producer keys" />
          ))
        )}
      </section>
    </>
  );
}
export function Tenants() {
  const { user } = useAuth();
  const { tenant } = useTenant();
  const result = useResource(
    async (signal) => unwrap(await api.GET("/api/v1/tenants", { signal })),
    user?.principal_id ?? "",
  );
  const action = useAction();
  const [slug, setSlug] = useState("");
  const [admin, setAdmin] = useState("");
  const [limit, setLimit] = useState(10000);
  const platform = !!user?.platform_admin;
  return (
    <div className="page-stack">
      <PageHeader
        title="Tenants"
        subtitle="Manage workspaces, membership and local producer credentials."
      />
      <section className="panel">
        <div className="panel-header">
          <h2>Workspaces</h2>
        </div>
        {platform && (
          <form
            className="admin-form"
            onSubmit={(e) => {
              e.preventDefault();
              void action.run(async () => {
                unwrap(
                  await api.POST("/api/v1/tenants", {
                    body: { slug, admin_login: admin, backlog_limit: limit },
                  }),
                );
                setSlug("");
                setAdmin("");
                result.refresh();
              }, "Workspace created.");
            }}
          >
            <label>
              Tenant slug
              <input
                required
                pattern="[a-z0-9][a-z0-9\-]{0,63}"
                value={slug}
                onChange={(e) => setSlug(e.target.value)}
              />
            </label>
            <label>
              Initial administrator
              <input
                required
                maxLength={64}
                value={admin}
                onChange={(e) => setAdmin(e.target.value)}
              />
            </label>
            <label>
              Backlog limit
              <input
                type="number"
                min={1}
                max={100000}
                required
                value={limit}
                onChange={(e) => setLimit(e.target.valueAsNumber)}
              />
            </label>
            <button className="button primary" disabled={action.pending}>
              Create tenant
            </button>
          </form>
        )}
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
                    <th>Workspace</th>
                    <th>State</th>
                    <th>Role</th>
                    <th>Backlog limit</th>
                    {platform && <th>Action</th>}
                  </tr>
                </thead>
                <tbody>
                  {result.data.map((item) => (
                    <TenantRow
                      key={item.tenant_id}
                      tenant={item}
                      platform={platform}
                      refresh={result.refresh}
                      pending={action.pending}
                      change={(work, message) => void action.run(work, message)}
                    />
                  ))}
                </tbody>
              </table>
            </div>
          )
        )}
      </section>
      {tenant?.role === "admin" ? (
        <WorkspaceAdmin key={tenant.tenant_id} tenantId={tenant.tenant_id} />
      ) : (
        <section className="panel">
          <p className="small-text">
            Workspace administrators can manage members and credentials in their
            selected workspace.
          </p>
        </section>
      )}
    </div>
  );
}

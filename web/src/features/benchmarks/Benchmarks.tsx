import { Link, useSearchParams } from "react-router-dom";
import { useState } from "react";
import { Download, Play, RefreshCw } from "lucide-react";
import { api, unwrap, type Models } from "../../api/client";
import { useResource } from "../../api/resource";
import { useAuth, useTenant } from "../../auth/context";
import { ActionFeedback, useAction } from "../admin/shared";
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

const statusLabel = (pair: Models["PairCard"]) =>
  pair.verified === true
    ? "verified"
    : pair.verified === false && pair.status === "completed"
      ? "unverified"
      : pair.status;
export function metric(value: number | null | undefined, unit = "") {
  return value == null
    ? "—"
    : new Intl.NumberFormat(undefined, { maximumFractionDigits: 2 }).format(
        value,
      ) + unit;
}
function LaneProgress({ lane }: { lane: Models["LaneCard"] }) {
  const p = lane.progress;
  return (
    <article className="panel lane-progress">
      <div className="panel-header">
        <div>
          <h3>
            {lane.profile === "baseline"
              ? "Same sender + naive receiver"
              : "RelayLedger candidate"}
          </h3>
          <IdText value={lane.run_id} short />
        </div>
        <Status state={lane.status} />
      </div>
      {p ? (
        <>
          <div className="progress-label">
            <strong>
              {formatNumber(p.submitted)} / {formatNumber(p.total)} submissions
              observed
            </strong>
            <span>{metric(p.elapsed_seconds, "s")}</span>
          </div>
          <progress
            className="playback-progress"
            value={p.submitted}
            max={p.total}
            aria-label={lane.profile + " submission progress"}
          />
          <dl className="detail-list compact">
            <dt>Due / delayed</dt>
            <dd>
              {p.due} / {p.delayed}
            </dd>
            <dt>Leased / dead</dt>
            <dd>
              {p.leased} / {p.dead}
            </dd>
            <dt>Delivered</dt>
            <dd>{p.delivered}</dd>
            <dt>Observed</dt>
            <dd>{formatDate(p.observed_at)}</dd>
          </dl>
        </>
      ) : (
        <p className="small-text">
          Progress observations unavailable while preparing or before
          measurement.
        </p>
      )}
    </article>
  );
}
function RunSummary({ report }: { report: Models["RunReport"] }) {
  const c = report.correctness,
    p = report.performance,
    r = report.resources;
  return (
    <article className="panel">
      <div className="panel-header">
        <h3>{report.variant}</h3>
        <Status state={report.verdict === "PASS" ? "completed" : "failed"} />
      </div>
      <div className="metric-grid four bench-compact">
        {[
          ["Extra effects", c?.extra_effects],
          ["Missing identities", c?.missing],
          ["Claims", c?.attempts],
          ["Accepted", c?.accepted],
        ].map(([name, value]) => (
          <div className="metric-card" key={String(name)}>
            <div>{name}</div>
            <strong>{formatNumber(value as number | undefined)}</strong>
          </div>
        ))}
      </div>
      <dl className="detail-list compact">
        <dt>Run status</dt>
        <dd>{report.status}</dd>
        <dt>Throughput</dt>
        <dd>{metric(p?.throughput, " jobs/s")}</dd>
        <dt>P95 delivery</dt>
        <dd>
          {metric(p?.end_to_end.p95_ms, " ms")} · {p?.end_to_end.samples ?? "—"}{" "}
          samples
        </dd>
        <dt>Faults assigned / realized</dt>
        <dd>
          {c?.assigned_losses ?? "—"} / {c?.injected_losses ?? "—"}
        </dd>
        <dt>Peak backlog</dt>
        <dd>{metric(r?.peak_active)}</dd>
        <dt>Peak app RSS</dt>
        <dd>{metric(r?.peak_app_rss_mib, " MiB")}</dd>
        <dt>Source revision</dt>
        <dd>
          {report.revision ? <IdText value={report.revision} short /> : "—"}{" "}
          {report.dirty ? "(dirty)" : ""}
        </dd>
      </dl>
      {report.findings.length > 0 && (
        <div className="error-state">
          <div>
            <strong>Findings</strong>
            <ul>
              {report.findings.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          </div>
        </div>
      )}
      <details className="attempt-card">
        <summary>Measurement limitations</summary>
        <ul className="detail-list">
          {report.limitations.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
      </details>
    </article>
  );
}
function PairDetails({
  id,
  tenantId,
  allowCancel,
}: {
  id: string;
  tenantId?: string;
  allowCancel: boolean;
}) {
  const action = useAction();
  const result = useResource(
    async (signal) =>
      unwrap(
        await api.GET("/api/v1/evaluation/pairs/{pair_id}", {
          params: { path: { pair_id: id }, query: { tenant_id: tenantId } },
          signal,
        }),
      ),
    id + ":" + tenantId,
    2000,
  );
  const data = result.data;
  if (result.loading && !data)
    return <Loading label="Loading evaluation pair" />;
  if (!data)
    return (
      <ErrorState
        message={result.error ?? "Evaluation unavailable"}
        retry={result.refresh}
      />
    );
  const pair = data.pair,
    report = data.report;
  const query = tenantId ? "?tenant_id=" + encodeURIComponent(tenantId) : "";
  return (
    <>
      <section className="panel">
        <div className="panel-header">
          <div>
            <h2>Pair detail</h2>
            <IdText value={pair.pair_id} />
          </div>
          <Status state={statusLabel(pair)} />
        </div>
        <div className="page-actions">
          {report && (
            <>
              <a
                className="button secondary"
                href={"/api/v1/evaluation/pairs/" + id + "/export.json" + query}
              >
                <Download size={16} />
                JSON report
              </a>
              <a
                className="button secondary"
                href={"/api/v1/evaluation/pairs/" + id + "/export.md" + query}
              >
                <Download size={16} />
                Markdown report
              </a>
            </>
          )}
          {report?.baseline && report.candidate && (
            <Link
              className="button primary"
              to={
                "/compare?baseline=" +
                report.baseline.run_id +
                "&candidate=" +
                report.candidate.run_id
              }
            >
              Compare lanes
            </Link>
          )}
          {allowCancel &&
            ["running", "preparing"].includes(pair.status) &&
            tenantId && (
              <button
                className="button secondary"
                disabled={action.pending}
                onClick={() => {
                  if (
                    window.confirm(
                      "Request a bounded stop of this owned evaluation? Partial evidence will be retained.",
                    )
                  )
                    void action.run(async () => {
                      const response = await api.POST(
                        "/api/v1/evaluation/pairs/{pair_id}/cancel",
                        {
                          params: {
                            path: { pair_id: id },
                            query: { tenant_id: tenantId },
                          },
                        },
                      );
                      if (!response.response.ok)
                        throw new Error("Stop unavailable");
                      result.refresh();
                    }, "Stop requested.");
                }}
              >
                Stop owned run
              </button>
            )}
        </div>
        <ActionFeedback action={action} />
        {result.error && (
          <ErrorState message={result.error} retry={result.refresh} />
        )}
        <dl className="detail-list compact">
          <dt>Preset / seed</dt>
          <dd>
            {pair.preset} / {pair.seed ?? "—"}
          </dd>
          <dt>Assigned drops</dt>
          <dd>{formatNumber(pair.assigned_losses)}</dd>
          <dt>Started</dt>
          <dd>{formatDate(pair.created_at)}</dd>
          <dt>Workload SHA-256</dt>
          <dd>
            {report ? (
              <IdText value={report.workload_sha256} />
            ) : (
              "Awaiting report"
            )}
          </dd>
        </dl>
        {report?.findings.length ? (
          <ul className="panel-note">
            {report.findings.map((finding) => (
              <li key={finding}>{finding}</li>
            ))}
          </ul>
        ) : null}
      </section>
      <div className="paired-grid">
        {pair.lanes.map((lane) => (
          <LaneProgress key={lane.run_id} lane={lane} />
        ))}
      </div>
      {report && (
        <div className="paired-grid">
          {[report.baseline, report.candidate]
            .filter((value): value is Models["RunReport"] => !!value)
            .map((lane) => (
              <RunSummary key={lane.run_id} report={lane} />
            ))}
        </div>
      )}
    </>
  );
}
export function Benchmarks() {
  const { tenant } = useTenant();
  const { user } = useAuth();
  const tenantId = tenant?.tenant_id;
  const [params, setParams] = useSearchParams();
  const selected = params.get("pair") ?? "";
  const [preset, setPreset] = useState<"smoke" | "reference">("smoke");
  const [seed, setSeed] = useState(41);
  const action = useAction();
  const key = tenantId ?? user?.principal_id ?? "";
  const capability = useResource(
    async (signal) =>
      unwrap(
        await api.GET("/api/v1/evaluation/capabilities", {
          params: { query: { tenant_id: tenantId } },
          signal,
        }),
      ),
    key,
    3000,
  );
  const list = useResource(
    async (signal) =>
      unwrap(
        await api.GET("/api/v1/evaluation/pairs", {
          params: { query: { tenant_id: tenantId } },
          signal,
        }),
      ),
    key,
    2000,
  );
  const canLaunch =
    !!capability.data?.launch_enabled &&
    !!tenantId &&
    (tenant?.role === "operator" || tenant?.role === "admin");
  async function start() {
    if (!tenantId) return;
    await action.run(async () => {
      const run = unwrap(
        await api.POST("/api/v1/evaluation/pairs", {
          params: { query: { tenant_id: tenantId } },
          body: { preset, seed },
        }),
      );
      setParams({ pair: run.pair_id });
      list.refresh();
      capability.refresh();
    }, "Paired evaluation requested.");
  }
  return (
    <div className="page-stack">
      <PageHeader
        title="Benchmarks"
        subtitle="Inspect measured local workloads and independently verified receiver effects."
        actions={
          <button
            className="icon-button"
            aria-label="Refresh benchmark pairs"
            onClick={list.refresh}
          >
            <RefreshCw size={18} />
          </button>
        }
      />
      <section className="panel">
        <div className="panel-header">
          <h2>Paired evaluation</h2>
          <Status
            state={
              capability.data?.busy
                ? "running"
                : canLaunch
                  ? "active"
                  : "disabled"
            }
          />
        </div>
        <form
          className="admin-form"
          onSubmit={(event) => {
            event.preventDefault();
            void start();
          }}
        >
          <label>
            Preset
            <select
              value={preset}
              onChange={(e) => setPreset(e.target.value as typeof preset)}
            >
              <option value="smoke">Smoke · 100 submissions</option>
              <option value="reference">Reference · 10,000 submissions</option>
            </select>
          </label>
          <label>
            Seed
            <input
              type="number"
              min={0}
              max={2147483647}
              required
              value={seed}
              onChange={(e) => setSeed(e.target.valueAsNumber)}
            />
          </label>
          <button
            className="button primary"
            disabled={!canLaunch || action.pending || capability.data?.busy}
          >
            <Play size={17} />
            Start paired run
          </button>
        </form>
        <p className="panel-note">
          {preset === "smoke"
            ? "90 unique events and 10 exact repeats per lane."
            : "9,000 unique events and 1,000 exact repeats per lane. A single repetition uses the reference pacing and bounded drain."}
        </p>
        {!canLaunch && (
          <p className="small-text">
            Live benchmark launch requires the explicitly enabled dedicated lab
            and an operator. Saved reports are available for inspection.
          </p>
        )}
        {capability.error && (
          <ErrorState message={capability.error} retry={capability.refresh} />
        )}
        <ActionFeedback action={action} />
      </section>
      {list.error && <ErrorState message={list.error} retry={list.refresh} />}
      {list.loading ? (
        <Loading />
      ) : list.data?.length ? (
        <section className="panel table-panel">
          <div className="panel-header table-heading">
            <h2>Evaluation history</h2>
          </div>
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Pair</th>
                  <th>Preset</th>
                  <th>Seed</th>
                  <th>Assigned drops</th>
                  <th>Execution / verification</th>
                </tr>
              </thead>
              <tbody>
                {list.data.map((pair) => (
                  <tr key={pair.pair_id}>
                    <td>
                      <Link
                        to={"/benchmarks?pair=" + pair.pair_id}
                        className="table-link"
                      >
                        {pair.pair_id.slice(0, 8)}
                      </Link>
                      <div className="small-text muted">
                        {formatDate(pair.created_at)}
                      </div>
                    </td>
                    <td>{pair.preset}</td>
                    <td>{pair.seed ?? "—"}</td>
                    <td>{formatNumber(pair.assigned_losses)}</td>
                    <td>
                      <Status state={statusLabel(pair)} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ) : (
        <Empty title="No local evaluation evidence" />
      )}
      {selected && (
        <PairDetails
          key={selected}
          id={selected}
          tenantId={tenantId}
          allowCancel={canLaunch}
        />
      )}
    </div>
  );
}

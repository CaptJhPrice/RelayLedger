import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { FlaskConical, Play, RefreshCw } from "lucide-react";
import { api, unwrap, type Models } from "../../api/client";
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
import { ActionFeedback, useAction } from "../admin/shared";
import { IdText } from "../events/EventsTable";
import { RunFacts } from "./RunFacts";
import { Playback } from "../replay/Playback";
import { validateRecording } from "../replay/recording";

const terminal = (status: string) =>
  ["completed", "failed", "cancelled"].includes(status);
function RecordedRun({ tenantId, runId }: { tenantId: string; runId: string }) {
  const result = useResource(
    async (signal) =>
      validateRecording(
        unwrap(
          await api.GET("/api/v1/lab/runs/{run_id}/recording", {
            params: { query: { tenant_id: tenantId }, path: { run_id: runId } },
            signal,
          }),
        ),
      ),
    tenantId + ":" + runId,
  );
  if (result.loading) return <Loading label="Verifying persisted recording" />;
  if (!result.data)
    return (
      <ErrorState
        message={result.error ?? "Recording unavailable"}
        retry={result.refresh}
      />
    );
  return <Playback key={result.data.sha256} envelope={result.data} />;
}
function RunDetails({
  tenantId,
  runId,
  onReset,
  resetPending,
}: {
  tenantId: string;
  runId: string;
  onReset: (run: Models["RunState"]) => void;
  resetPending: boolean;
}) {
  const [playback, setPlayback] = useState(false);
  const result = useResource(
    async (signal) =>
      unwrap(
        await api.GET("/api/v1/lab/runs/{run_id}", {
          params: { path: { run_id: runId }, query: { tenant_id: tenantId } },
          signal,
        }),
      ),
    tenantId + ":" + runId,
    1000,
  );
  const data = result.data;
  if (result.loading && !data) return <Loading label="Loading observed run" />;
  if (!data)
    return (
      <ErrorState
        message={result.error ?? "Run unavailable"}
        retry={result.refresh}
      />
    );
  return (
    <>
      <section className="panel">
        <div className="panel-header">
          <div>
            <h2>Run evidence</h2>
            <IdText value={data.run.run_id} />
          </div>
          <Status state={data.run.status} />
        </div>
        {terminal(data.run.status) && (
          <div className="page-actions lab-actions">
            <button
              className="button secondary"
              disabled={resetPending}
              onClick={() => onReset(data.run)}
            >
              Reset to new run
            </button>
            {data.run.status !== "cancelled" && (
              <>
                <button
                  className="button secondary"
                  aria-expanded={playback}
                  onClick={() => setPlayback((value) => !value)}
                >
                  {playback ? "Show observed timeline" : "Recorded playback"}
                </button>
                <a
                  className="button secondary"
                  href={
                    "/api/v1/lab/runs/" +
                    runId +
                    "/export.json?tenant_id=" +
                    tenantId
                  }
                >
                  Export JSON
                </a>
                <a
                  className="button secondary"
                  href={
                    "/api/v1/lab/runs/" +
                    runId +
                    "/export.md?tenant_id=" +
                    tenantId
                  }
                >
                  Export Markdown
                </a>
              </>
            )}
          </div>
        )}

        <div className="freshness">
          <span
            className={
              "dot " + (result.stale ? "attention-dot" : "success-dot")
            }
          />
          <span>
            {result.stale
              ? "Stale snapshot"
              : terminal(data.run.status)
                ? "Recorded run"
                : "Live observation"}
          </span>
          <span>{formatDate(data.observed_at)}</span>
        </div>
        {result.error && (
          <ErrorState message={result.error} retry={result.refresh} />
        )}
        <div className="metric-grid four lab-metrics">
          <article className="metric-card">
            <div>Events accepted</div>
            <strong>{data.events}</strong>
          </article>
          <article className="metric-card">
            <div>Claim attempts</div>
            <strong>{data.attempts}</strong>
          </article>
          <article className="metric-card">
            <div>Sender delivered</div>
            <strong>{data.delivered}</strong>
          </article>
          <article className="metric-card">
            <div>Receiver reservations</div>
            <strong>{data.reservations}</strong>
          </article>
        </div>
        {data.attempts > 0 && data.delivered === 0 && (
          <p className="panel-note">
            Sender outcome remains unresolved. Receiver reservations are
            observed independently.
          </p>
        )}
        {data.run.status === "failed" && (
          <ErrorState
            message="Controlled run failed. Partial observed evidence is retained."
            retry={result.refresh}
          />
        )}
        {!playback && (
          <>
            <div className="panel-header">
              <h2>Observed timeline</h2>
              <span className="small-text">{data.facts.length} facts</span>
            </div>
            <RunFacts facts={data.facts} />
          </>
        )}
      </section>
      {playback && <RecordedRun tenantId={tenantId} runId={runId} />}
    </>
  );
}
function LiveLab({
  tenantId,
  scenarios,
}: {
  tenantId: string;
  scenarios: Models["Scenario"][];
}) {
  const [params, setParams] = useSearchParams();
  const runId = params.get("run") ?? "";
  const [scenario, setScenario] = useState<Models["Scenario"]>("lost_ack");
  const [seed, setSeed] = useState(41);
  const action = useAction();
  const runs = useResource(
    async (signal) =>
      unwrap(
        await api.GET("/api/v1/lab/runs", {
          params: { query: { tenant_id: tenantId } },
          signal,
        }),
      ),
    tenantId,
    2000,
  );
  const activeRun = runs.data?.find((run) => !terminal(run.status));
  async function reset(run: Models["RunState"]) {
    if (
      !window.confirm(
        "Create a fresh run from " +
          run.run_id.slice(0, 8) +
          "? Existing evidence is retained.",
      )
    )
      return;
    await action.run(async () => {
      const created = unwrap(
        await api.POST("/api/v1/lab/runs/{run_id}/reset", {
          params: {
            path: { run_id: run.run_id },
            query: { tenant_id: tenantId },
          },
          body: { expected_version: run.control_version },
        }),
      );
      setParams({ run: created.run_id });
      runs.refresh();
    }, "Fresh owned namespace created.");
  }
  async function start() {
    await action.run(async () => {
      const run = unwrap(
        await api.POST("/api/v1/lab/runs", {
          params: { query: { tenant_id: tenantId } },
          body: { scenario, seed, timeout_seconds: 60 },
        }),
      );
      setParams({ run: run.run_id });
      runs.refresh();
    }, "Controlled run started.");
  }
  return (
    <>
      <section className="panel lab-intro">
        <div>
          <div className="lab-heading">
            <FlaskConical size={22} />
            <h2>Controlled failure laboratory</h2>
          </div>
          <p>
            Run an isolated synthetic scenario with real local processes and
            durable observations. A lost reply leaves the sender uncertain until
            a retry returns the stored receipt.
          </p>
        </div>
        <span className="status positive">Lab enabled</span>
      </section>
      <section className="panel">
        <div className="panel-header">
          <h2>New run</h2>
          <button
            className="icon-button"
            aria-label="Refresh runs"
            onClick={runs.refresh}
          >
            <RefreshCw size={18} />
          </button>
        </div>
        <form
          className="admin-form"
          onSubmit={(event) => {
            event.preventDefault();
            void start();
          }}
        >
          <label>
            Scenario
            <select
              value={scenario}
              onChange={(event) =>
                setScenario(event.target.value as Models["Scenario"])
              }
            >
              {scenarios.map((item) => (
                <option key={item} value={item}>
                  {item.replaceAll("_", " ")}
                </option>
              ))}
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
              onChange={(event) => setSeed(event.target.valueAsNumber)}
            />
          </label>
          <button
            className="button primary"
            disabled={
              action.pending || !!activeRun || runs.loading || !!runs.error
            }
          >
            <Play size={17} />
            {action.pending ? "Starting…" : "Start live run"}
          </button>
        </form>
        {activeRun && (
          <p className="small-text">
            An owned run is active. Real lease and retry timers continue until
            the runner completes.
          </p>
        )}
        <ActionFeedback action={action} />
        {runs.error && <ErrorState message={runs.error} retry={runs.refresh} />}
        <label className="run-select">
          Owned runs
          <select
            aria-label="Owned runs"
            value={runId}
            onChange={(event) =>
              setParams(event.target.value ? { run: event.target.value } : {})
            }
          >
            <option value="">Select a run</option>
            {runId && !runs.data?.some((run) => run.run_id === runId) && (
              <option value={runId}>{runId}</option>
            )}
            {runs.data?.map((run) => (
              <option key={run.run_id} value={run.run_id}>
                {run.scenario.replaceAll("_", " ")} · {run.status} ·{" "}
                {run.run_id.slice(0, 8)}
              </option>
            ))}
          </select>
        </label>
      </section>
      {runId ? (
        <RunDetails
          key={runId}
          tenantId={tenantId}
          runId={runId}
          onReset={(run) => void reset(run)}
          resetPending={action.pending}
        />
      ) : (
        <Empty
          title="Choose a run"
          message="Start a new scenario or inspect an owned run."
        />
      )}
    </>
  );
}
export function Lab() {
  const { tenant } = useTenant();
  const capability = useResource(
    async (signal) =>
      unwrap(await api.GET("/api/v1/lab/capabilities", { signal })),
    "lab-capability",
  );
  return (
    <div className="page-stack">
      <PageHeader
        title="Lab"
        subtitle="Explore observed delivery failures and recovery in an isolated local profile."
      />
      {capability.loading ? (
        <Loading />
      ) : capability.error ? (
        <ErrorState message={capability.error} retry={capability.refresh} />
      ) : !capability.data?.enabled ? (
        <section className="panel">
          <h2>Live lab disabled</h2>
          <p>
            Launch the dedicated local lab profile explicitly and sign in with a
            lab operator account.
          </p>
          <pre className="code-block" tabIndex={0}>
            {
              ".\\.venv\\Scripts\\python.exe -m tools.server --profile lab --lab"
            }
          </pre>
          <a className="button secondary" href="/replay.html">
            Open recorded replay
          </a>
        </section>
      ) : tenant && (tenant.role === "admin" || tenant.role === "operator") ? (
        <LiveLab
          key={tenant.tenant_id}
          tenantId={tenant.tenant_id}
          scenarios={capability.data.scenarios}
        />
      ) : (
        <Empty title="Lab operator or administrator required" />
      )}
    </div>
  );
}

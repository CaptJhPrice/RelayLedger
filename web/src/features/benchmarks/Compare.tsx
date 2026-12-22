import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Download } from "lucide-react";
import { api, unwrap } from "../../api/client";
import { useResource } from "../../api/resource";
import { useTenant, useAuth } from "../../auth/context";
import {
  Empty,
  ErrorState,
  Loading,
  PageHeader,
  Status,
  formatNumber,
} from "../../design/ui";
import { IdText } from "../events/EventsTable";
import { PairedLanes } from "./PairedLanes";
import { metric } from "./Benchmarks";

function ComparisonResult({
  baseline,
  candidate,
  tenantId,
}: {
  baseline: string;
  candidate: string;
  tenantId?: string;
}) {
  const result = useResource(
    async (signal) =>
      unwrap(
        await api.GET("/api/v1/evaluation/compare", {
          params: {
            query: {
              baseline_id: baseline,
              candidate_id: candidate,
              tenant_id: tenantId,
            },
          },
          signal,
        }),
      ),
    baseline + ":" + candidate + ":" + tenantId,
  );
  if (result.loading) return <Loading label="Validating matched workloads" />;
  if (!result.data)
    return (
      <ErrorState
        message={result.error ?? "Comparison unavailable"}
        retry={result.refresh}
      />
    );
  const report = result.data,
    b = report.baseline,
    c = report.candidate;
  const query = tenantId ? "?tenant_id=" + encodeURIComponent(tenantId) : "";
  const metrics = [
    [
      "Expected identities",
      b?.correctness?.expected,
      c?.correctness?.expected,
      "",
    ],
    [
      "Accepted identities",
      b?.correctness?.accepted,
      c?.correctness?.accepted,
      "",
    ],
    ["Receiver effects", b?.correctness?.effects, c?.correctness?.effects, ""],
    [
      "Extra effects",
      b?.correctness?.extra_effects,
      c?.correctness?.extra_effects,
      "",
    ],
    [
      "Missing identities",
      b?.correctness?.missing,
      c?.correctness?.missing,
      "",
    ],
    ["Claim attempts", b?.correctness?.attempts, c?.correctness?.attempts, ""],
    [
      "Realized reply losses",
      b?.correctness?.injected_losses,
      c?.correctness?.injected_losses,
      "",
    ],
    [
      "Delivery success",
      b?.performance?.delivery_success_pct,
      c?.performance?.delivery_success_pct,
      "%",
    ],
    [
      "Throughput",
      b?.performance?.throughput,
      c?.performance?.throughput,
      " jobs/s",
    ],
    [
      "P50 delivery",
      b?.performance?.end_to_end.p50_ms,
      c?.performance?.end_to_end.p50_ms,
      " ms",
    ],
    [
      "P95 delivery",
      b?.performance?.end_to_end.p95_ms,
      c?.performance?.end_to_end.p95_ms,
      " ms",
    ],
    [
      "P99 delivery",
      b?.performance?.end_to_end.p99_ms,
      c?.performance?.end_to_end.p99_ms,
      " ms",
    ],
    [
      "Latency samples",
      b?.performance?.end_to_end.samples,
      c?.performance?.end_to_end.samples,
      "",
    ],
    [
      "Retry amplification",
      b?.performance?.retry_amplification,
      c?.performance?.retry_amplification,
      " claims/job",
    ],
    [
      "Peak active queue",
      b?.resources?.peak_active,
      c?.resources?.peak_active,
      "",
    ],
    [
      "Peak application RSS",
      b?.resources?.peak_app_rss_mib,
      c?.resources?.peak_app_rss_mib,
      " MiB",
    ],
  ] as const;
  return (
    <>
      <section className="panel">
        <div className="panel-header">
          <div>
            <h2>Matched workload</h2>
            <p className="small-text">
              {report.preset} · seed {report.seed}
            </p>
          </div>
          <Status state={report.verified ? "verified" : "unverified"} />
        </div>
        <div className="page-actions">
          <a
            className="button secondary"
            href={
              "/api/v1/evaluation/pairs/" +
              report.pair_id +
              "/export.json" +
              query
            }
          >
            <Download size={16} />
            JSON report
          </a>
          <a
            className="button secondary"
            href={
              "/api/v1/evaluation/pairs/" +
              report.pair_id +
              "/export.md" +
              query
            }
          >
            <Download size={16} />
            Markdown report
          </a>
        </div>
        <dl className="detail-list compact">
          <dt>Workload digest</dt>
          <dd>
            <IdText value={report.workload_sha256} />
          </dd>
          <dt>Source build</dt>
          <dd>
            {b?.revision ? <IdText value={b.revision} /> : "—"}{" "}
            {b?.dirty ? "(dirty working tree)" : ""}
          </dd>
          <dt>Host</dt>
          <dd>
            {String(b?.host?.processor ?? "—")} ·{" "}
            {String(b?.host?.logical_threads ?? "—")} threads
          </dd>
        </dl>
        {report.findings.length > 0 && (
          <ul className="panel-note">
            {report.findings.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        )}
      </section>
      <div className="paired-grid">
        {[b, c].map((lane, index) => (
          <article key={index} className="metric-card comparison-hero">
            <div>{lane?.variant ?? "Missing lane"}</div>
            <strong>{formatNumber(lane?.correctness?.extra_effects)}</strong>
            <small>
              Extra receiver effects /{" "}
              {formatNumber(lane?.correctness?.expected)} expected identities
            </small>
          </article>
        ))}
      </div>
      <PairedLanes demo={report.demo} />
      <section className="panel table-panel">
        <div className="panel-header table-heading">
          <h2>Measured comparison</h2>
        </div>
        <div
          className="table-wrap"
          role="region"
          aria-label="Measured comparison table"
          tabIndex={0}
        >
          <table className="data-table">
            <thead>
              <tr>
                <th>Metric</th>
                <th>Same sender + naive receiver</th>
                <th>RelayLedger candidate</th>
              </tr>
            </thead>
            <tbody>
              {metrics.map(([name, base, actual, unit]) => (
                <tr key={name}>
                  <th scope="row">{name}</th>
                  <td>{metric(base, unit)}</td>
                  <td>{metric(actual, unit)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
      <section className="panel">
        <h2>Limitations</h2>
        <ul className="bench-limitations">
          {Array.from(
            new Set([...(b?.limitations ?? []), ...(c?.limitations ?? [])]),
          ).map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
      </section>
    </>
  );
}
export function Compare() {
  const { tenant } = useTenant();
  const { user } = useAuth();
  const tenantId = tenant?.tenant_id;
  const [params, setParams] = useSearchParams();
  const baseline = params.get("baseline") ?? "",
    candidate = params.get("candidate") ?? "";
  const [selectedBaseline, setBaseline] = useState(baseline),
    [selectedCandidate, setCandidate] = useState(candidate);
  useEffect(() => {
    setBaseline(baseline);
    setCandidate(candidate);
  }, [baseline, candidate]);
  const pairs = useResource(
    async (signal) =>
      unwrap(
        await api.GET("/api/v1/evaluation/pairs", {
          params: { query: { tenant_id: tenantId } },
          signal,
        }),
      ),
    tenantId ?? user?.principal_id ?? "",
  );
  const lanes = (pairs.data ?? []).flatMap((pair) =>
    pair.lanes.map((lane) => ({
      ...lane,
      seed: pair.seed,
      preset: pair.preset,
    })),
  );
  return (
    <div className="page-stack">
      <PageHeader
        title="Compare"
        subtitle="Compare the receiver variants against one matched workload and fault schedule."
      />
      <form
        className="filter-bar"
        onSubmit={(event) => {
          event.preventDefault();
          setParams({
            baseline: selectedBaseline,
            candidate: selectedCandidate,
          });
        }}
      >
        <label>
          Baseline run
          <select
            required
            value={selectedBaseline}
            onChange={(e) => setBaseline(e.target.value)}
          >
            <option value="">Select baseline</option>
            {lanes
              .filter((lane) => lane.profile === "baseline")
              .map((lane) => (
                <option key={lane.run_id} value={lane.run_id}>
                  {lane.preset} · seed {lane.seed ?? "—"} ·{" "}
                  {lane.run_id.slice(0, 8)} · {lane.status}
                </option>
              ))}
          </select>
        </label>
        <label>
          Candidate run
          <select
            required
            value={selectedCandidate}
            onChange={(e) => setCandidate(e.target.value)}
          >
            <option value="">Select candidate</option>
            {lanes
              .filter((lane) => lane.profile === "candidate")
              .map((lane) => (
                <option key={lane.run_id} value={lane.run_id}>
                  {lane.preset} · seed {lane.seed ?? "—"} ·{" "}
                  {lane.run_id.slice(0, 8)} · {lane.status}
                </option>
              ))}
          </select>
        </label>
        <button className="button primary">Compare runs</button>
      </form>
      {pairs.error && (
        <ErrorState message={pairs.error} retry={pairs.refresh} />
      )}
      {baseline && candidate ? (
        <ComparisonResult
          key={baseline + candidate}
          baseline={baseline}
          candidate={candidate}
          tenantId={tenantId}
        />
      ) : (
        <Empty
          title="No comparable baseline selected"
          message="Select both lanes from the same paired evaluation."
        />
      )}
    </div>
  );
}

import { Database, RadioTower } from "lucide-react";
import type { Models } from "../../api/client";
import { IdText } from "../events/EventsTable";
import { Empty, formatDate } from "../../design/ui";

export function RunFacts({
  facts,
}: {
  facts: (Models["DemoFact"] | Models["RecordedFact"])[];
}) {
  if (!facts.length)
    return (
      <Empty
        title="Awaiting observed facts"
        message="The first fact appears when the local runner records an observation."
      />
    );
  const start =
    "observed_at" in facts[0] ? Date.parse(facts[0].observed_at) : 0;
  return (
    <div className="lab-timeline">
      <div className="lab-lane-heading">
        <h2>
          <RadioTower size={18} />
          Sender and worker
        </h2>
        <h2>
          <Database size={18} />
          Proxy and receiver
        </h2>
      </div>
      {facts.map((fact, index) => {
        const recorded = "relative_ms" in fact;
        const elapsed = recorded
          ? fact.relative_ms / 1000
          : Math.max(0, (Date.parse(fact.observed_at) - start) / 1000);
        const receipt = recorded ? fact.receipt_ref : fact.receipt_id;
        const worker = recorded ? fact.worker_ref : fact.worker_id;
        const due = recorded
          ? fact.retry_due_ms != null
            ? "+" + (fact.retry_due_ms / 1000).toFixed(3) + "s"
            : undefined
          : fact.retry_due
            ? formatDate(fact.retry_due)
            : undefined;
        return (
          <div className="lab-fact-row" key={fact.key}>
            <article
              className={"lab-fact " + fact.track}
              aria-label={fact.title}
            >
              <div className="lab-fact-meta">
                <span>
                  {index + 1} · {fact.track}
                </span>
                <time
                  dateTime={recorded ? "PT" + elapsed + "S" : fact.observed_at}
                >
                  +{elapsed.toFixed(3)}s
                </time>
              </div>
              <h3>{fact.title}</h3>
              <p>{fact.detail}</p>
              {(fact.generation != null || receipt || due) && (
                <dl className="detail-list compact">
                  {fact.generation != null && (
                    <>
                      <dt>Generation</dt>
                      <dd>
                        {fact.generation} · attempt {fact.attempt ?? "—"}
                      </dd>
                    </>
                  )}
                  {worker && (
                    <>
                      <dt>Worker</dt>
                      <dd>
                        <IdText value={worker} short={!recorded} />
                      </dd>
                    </>
                  )}
                  {due && (
                    <>
                      <dt>Retry due</dt>
                      <dd>{due}</dd>
                    </>
                  )}
                  {receipt && (
                    <>
                      <dt>Receipt</dt>
                      <dd>
                        <IdText value={receipt} />
                      </dd>
                    </>
                  )}
                </dl>
              )}
            </article>
          </div>
        );
      })}
    </div>
  );
}

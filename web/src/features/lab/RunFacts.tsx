import { Database, RadioTower } from "lucide-react";
import type { Models } from "../../api/client";
import { IdText } from "../events/EventsTable";
import { Empty, formatDate } from "../../design/ui";

export function RunFacts({ facts }: { facts: Models["DemoFact"][] }) {
  if (!facts.length)
    return (
      <Empty
        title="Awaiting observed facts"
        message="The first fact appears when the local runner records an observation."
      />
    );
  const start = Date.parse(facts[0].observed_at);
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
      {facts.map((fact, index) => (
        <div className="lab-fact-row" key={fact.key}>
          <article className={"lab-fact " + fact.track} aria-label={fact.title}>
            <div className="lab-fact-meta">
              <span>
                {index + 1} · {fact.track}
              </span>
              <time dateTime={fact.observed_at}>
                +
                {Math.max(
                  0,
                  (Date.parse(fact.observed_at) - start) / 1000,
                ).toFixed(3)}
                s
              </time>
            </div>
            <h3>{fact.title}</h3>
            <p>{fact.detail}</p>
            {(fact.generation != null || fact.receipt_id || fact.retry_due) && (
              <dl className="detail-list compact">
                {fact.generation != null && (
                  <>
                    <dt>Generation</dt>
                    <dd>
                      {fact.generation} · attempt {fact.attempt ?? "—"}
                    </dd>
                  </>
                )}
                {fact.worker_id && (
                  <>
                    <dt>Worker</dt>
                    <dd>
                      <IdText value={fact.worker_id} short />
                    </dd>
                  </>
                )}
                {fact.retry_due && (
                  <>
                    <dt>Retry due</dt>
                    <dd>{formatDate(fact.retry_due)}</dd>
                  </>
                )}
                {fact.receipt_id && (
                  <>
                    <dt>Receipt</dt>
                    <dd>
                      <IdText value={fact.receipt_id} />
                    </dd>
                  </>
                )}
              </dl>
            )}
          </article>
        </div>
      ))}
    </div>
  );
}

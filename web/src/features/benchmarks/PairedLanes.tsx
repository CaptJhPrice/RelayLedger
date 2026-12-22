import type { Models } from "../../api/client";
import { IdText } from "../events/EventsTable";
import { Empty, Status } from "../../design/ui";

export function PairedLanes({
  demo,
}: {
  demo: Models["PairedDemo"] | null | undefined;
}) {
  if (!demo)
    return (
      <Empty
        title="No matched lost-reply identity"
        message="A paired demonstration requires an independently verified loss in both lanes."
      />
    );
  return (
    <section className="panel">
      <div className="panel-header">
        <div>
          <h2>Same lost reply, two receivers</h2>
          <p className="small-text">
            Recorded paired identity · {demo.event_ref}
          </p>
        </div>
      </div>
      <div className="paired-grid">
        {[demo.baseline, demo.candidate].map((lane) => (
          <article key={lane.variant} className="paired-lane">
            <div className="panel-header">
              <h3>{lane.variant}</h3>
              <Status state={lane.effects === 1 ? "delivered" : "attention"} />
            </div>
            <div className="evidence-count">
              <strong>{lane.effects}</strong>
              <span>
                independent reservation rows · {lane.claim_count} claims
              </span>
            </div>
            <div className="attempt-stack">
              {lane.calls.map((call) => (
                <div key={call.call} className="attempt-card">
                  <div className="panel-header">
                    <strong>Transport call {call.call}</strong>
                    <Status
                      state={
                        call.dropped
                          ? "reply dropped"
                          : call.committed
                            ? "receipt observed"
                            : "unresolved"
                      }
                    />
                  </div>
                  <dl className="detail-list compact">
                    <dt>Committed</dt>
                    <dd>{call.committed ? "Yes" : "Unknown"}</dd>
                    <dt>Receipt</dt>
                    <dd>
                      {call.receipt_ref ? (
                        <IdText value={call.receipt_ref} />
                      ) : (
                        "—"
                      )}
                    </dd>
                    <dt>Reservation</dt>
                    <dd>
                      {call.reservation_ref ? (
                        <IdText value={call.reservation_ref} />
                      ) : (
                        "—"
                      )}
                    </dd>
                    <dt>Proxy duration</dt>
                    <dd>{call.elapsed_ms.toFixed(1)} ms</dd>
                  </dl>
                </div>
              ))}
            </div>
          </article>
        ))}
      </div>
      <p className="panel-note">
        Both lanes use the same sender, workload and identity-triggered lost
        reply. The receiver rows establish the measured effect difference.
      </p>
    </section>
  );
}

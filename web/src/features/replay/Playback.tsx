import { useEffect, useState } from "react";
import { Pause, Play, SkipBack, ChevronLeft, ChevronRight } from "lucide-react";
import type { Models } from "../../api/client";
import { RunFacts } from "../lab/RunFacts";
import { IdText } from "../events/EventsTable";
import { Empty, Status } from "../../design/ui";

export function Playback({
  envelope,
}: {
  envelope: Models["RecordingEnvelope"];
}) {
  const recording = envelope.recording;
  const [index, setIndex] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(1);
  const last = recording.facts.length - 1;
  const visible = recording.facts.slice(0, index + 1);
  useEffect(() => {
    if (!playing || index >= last) return;
    const delay =
      (recording.facts[index + 1].relative_ms -
        recording.facts[index].relative_ms) /
      speed;
    const timer = setTimeout(
      () => {
        setIndex(index + 1);
        if (index + 1 === last) setPlaying(false);
      },
      Math.max(0, delay),
    );
    return () => clearTimeout(timer);
  }, [playing, index, last, recording.facts, speed]);
  const keys = new Set(visible.map((fact) => fact.key));
  const flagship = recording.scenario === "lost_ack";
  const sender = keys.has("success")
    ? "Delivered"
    : keys.has("uncertainty")
      ? "Unknown"
      : keys.has("claim")
        ? "In flight"
        : "Pending";
  return (
    <div className="page-stack">
      <section className="panel">
        <div className="panel-header">
          <div>
            <h2>{recording.label}</h2>
            <p className="small-text">
              {recording.scenario.replaceAll("_", " ")} · seed {recording.seed}{" "}
              · {recording.run_ref}
            </p>
          </div>
          <Status state={recording.status} />
        </div>
        <div
          className="playback-controls"
          aria-label="Recorded history controls"
        >
          <button
            className="button secondary"
            onClick={() => {
              setPlaying(false);
              setIndex(0);
            }}
            disabled={last < 0}
          >
            <SkipBack size={16} />
            Restart playback
          </button>
          <button
            className="button secondary"
            aria-label="Previous fact"
            disabled={index <= 0}
            onClick={() => {
              setPlaying(false);
              setIndex((value) => value - 1);
            }}
          >
            <ChevronLeft size={17} />
            Previous
          </button>
          <button
            className="button primary"
            disabled={last < 0}
            onClick={() => {
              if (index === last) {
                setIndex(0);
                setPlaying(true);
              } else setPlaying((value) => !value);
            }}
          >
            {playing ? <Pause size={17} /> : <Play size={17} />}{" "}
            {playing ? "Pause playback" : "Resume playback"}
          </button>
          <button
            className="button secondary"
            aria-label="Next fact"
            disabled={index >= last}
            onClick={() => {
              setPlaying(false);
              setIndex((value) => value + 1);
            }}
          >
            Next
            <ChevronRight size={17} />
          </button>
          <label>
            Speed
            <select
              value={speed}
              onChange={(e) => setSpeed(Number(e.target.value))}
            >
              <option value={0.5}>0.5×</option>
              <option value={1}>1×</option>
              <option value={2}>2×</option>
              <option value={4}>4×</option>
            </select>
          </label>
        </div>
        <div className="freshness">
          <span role="status">
            {visible.length} / {recording.facts.length} facts
          </span>
          <span>{playing ? "Playback running" : "Playback paused"}</span>
        </div>
        <progress
          className="playback-progress"
          value={visible.length}
          max={Math.max(1, recording.facts.length)}
          aria-label="Recorded history progress"
        />
        {flagship && (
          <div className="metric-grid three lab-metrics">
            <article className="metric-card">
              <div>Events observed</div>
              <strong>{keys.has("acceptance") ? recording.events : 0}</strong>
            </article>
            <article className="metric-card">
              <div>Sender outcome</div>
              <strong className="playback-outcome">{sender}</strong>
            </article>
            <article className="metric-card">
              <div>Receiver effects observed</div>
              <strong>
                {keys.has("booking") ? recording.reservations : 0}
              </strong>
            </article>
          </div>
        )}
        <p className="panel-note">
          Recorded playback follows observed order. No live workers or lease
          timers are controlled here.
        </p>
        {visible.length ? (
          <RunFacts facts={visible} />
        ) : (
          <Empty title="No recorded facts" />
        )}
      </section>
      <section className="panel">
        <div className="panel-header">
          <h2>Measured final outcome</h2>
        </div>
        <div className="metric-grid four lab-metrics">
          {[
            ["Accepted events", recording.events],
            ["Claims", recording.attempts],
            ["Delivered", recording.delivered],
            ["Reservations", recording.reservations],
          ].map(([label, value]) => (
            <article className="metric-card" key={label}>
              <div>{label}</div>
              <strong>{value}</strong>
            </article>
          ))}
        </div>
        <details className="attempt-card">
          <summary>Recording provenance</summary>
          <dl className="detail-list compact">
            <dt>Revision</dt>
            <dd>
              <IdText value={recording.revision} />
              {recording.dirty ? " (working tree changes recorded)" : ""}
            </dd>
            <dt>Source manifest</dt>
            <dd>
              <IdText value={recording.source_manifest_sha256} />
            </dd>
            <dt>Source report</dt>
            <dd>
              <IdText value={recording.source_report_sha256} />
            </dd>
            <dt>Recording digest</dt>
            <dd>
              <IdText value={envelope.sha256} />
            </dd>
          </dl>
        </details>
      </section>
    </div>
  );
}

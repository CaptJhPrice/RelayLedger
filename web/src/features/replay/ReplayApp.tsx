import { useEffect, useState } from "react";
import { ThemeButton, ThemeProvider } from "../../design/theme";
import { Mark } from "../../design/brand";
import { ErrorState, Loading, PageHeader } from "../../design/ui";
import type { Models } from "../../api/client";
import { Playback } from "./Playback";
import { validateRecording, recordingDigest } from "./recording";
import bundled from "./flagship.recording.json";
import paired from "./paired.recording.json";
import { PairedLanes } from "../benchmarks/PairedLanes";
import { IdText } from "../events/EventsTable";

export function ReplayApp() {
  const [recording, setRecording] = useState<Models["RecordingEnvelope"]>();
  const [error, setError] = useState<string | null>(null);
  const [pairedVisible, setPairedVisible] = useState(false);
  const [pairedValid, setPairedValid] = useState(false);
  useEffect(() => {
    let active = true;
    void recordingDigest(paired.recording).then((hash) => {
      if (active) setPairedValid(hash === paired.sha256);
    });
    void validateRecording(bundled)
      .then((value) => {
        if (active) setRecording(value);
      })
      .catch(() => {
        if (active) setError("Bundled recording integrity check failed.");
      });
    return () => {
      active = false;
    };
  }, []);
  async function load(file: File | undefined) {
    if (!file) return;
    setError(null);
    try {
      if (file.size > 2000000)
        throw new Error("Recording exceeds the 2 MB local limit");
      setRecording(await validateRecording(JSON.parse(await file.text())));
    } catch (error) {
      setError(
        error instanceof Error
          ? error.message
          : "Recording could not be opened",
      );
    }
  }
  return (
    <ThemeProvider>
      <div className="public-layout">
        <a className="skip-link" href="#main">
          Skip to content
        </a>
        <header className="public-nav">
          <div className="brand">
            <Mark size={34} />
            <span>RelayLedger</span>
          </div>
          <ThemeButton />
        </header>
        <main id="main" className="docs-main page-stack">
          <PageHeader
            title="Recorded replay"
            subtitle="Explore a real captured synthetic run entirely in this browser."
          />
          <section className="panel">
            <label className="run-select">
              Open a local recording JSON
              <input
                type="file"
                accept=".json,application/json"
                onChange={(e) => void load(e.target.files?.[0])}
              />
            </label>
            {error && <ErrorState message={error} />}
          </section>
          <section className="panel">
            <div className="panel-header">
              <div>
                <h2>Recorded paired smoke</h2>
                <p className="small-text">
                  Matched synthetic receiver evidence from a verified completed
                  pair.
                </p>
              </div>
              <button
                className="button secondary"
                aria-expanded={pairedVisible}
                disabled={!pairedValid}
                onClick={() => setPairedVisible((value) => !value)}
              >
                {pairedVisible
                  ? "Hide paired evidence"
                  : "View paired evidence"}
              </button>
            </div>
          </section>
          {pairedVisible && pairedValid && (
            <>
              <PairedLanes demo={paired.recording.demo} />
              <section className="panel">
                <h2>Paired recording provenance</h2>
                <dl className="detail-list compact">
                  <dt>Workload hash</dt>
                  <dd>
                    <IdText value={paired.recording.workload_sha256} />
                  </dd>
                  <dt>Source report</dt>
                  <dd>
                    <IdText
                      value={paired.recording.source_pair_report_sha256}
                    />
                  </dd>
                  <dt>Recording digest</dt>
                  <dd>
                    <IdText value={paired.sha256} />
                  </dd>
                </dl>
              </section>
            </>
          )}
          {recording ? (
            <Playback key={recording.sha256} envelope={recording} />
          ) : (
            !error && <Loading label="Verifying bundled recording" />
          )}
        </main>
      </div>
    </ThemeProvider>
  );
}

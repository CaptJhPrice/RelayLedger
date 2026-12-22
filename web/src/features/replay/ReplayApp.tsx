import { useEffect, useState } from "react";
import { ThemeButton, ThemeProvider } from "../../design/theme";
import { Mark } from "../../design/brand";
import { ErrorState, Loading, PageHeader } from "../../design/ui";
import type { Models } from "../../api/client";
import { Playback } from "./Playback";
import { validateRecording } from "./recording";
import bundled from "./flagship.recording.json";

export function ReplayApp() {
  const [recording, setRecording] = useState<Models["RecordingEnvelope"]>();
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let active = true;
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

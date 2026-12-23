# Recorded replay and evidence export

## Local preview

From the repository root in PowerShell, build the locked frontend and start its static preview.

    npm.cmd --prefix web run build
    npm.cmd --prefix web run preview -- --port 5174 --strictPort

Open http://127.0.0.1:5174/replay.html. The preview serves local files. The bundled recording comes from an actual lost-acknowledgment run and includes its source report digest, manifest digest, revision, dirty flag, and a canonical recording digest. It contains pseudonymous references and relative timestamps. The offline browser test disables network access after loading and verifies playback and integrity without API calls.

For the standalone replay distribution, export the already-built replay page and only its referenced static assets:

```powershell
.\.venv\Scripts\python.exe -m tools.export_replay export
.\.venv\Scripts\python.exe -m tools.export_replay verify
.\.venv\Scripts\python.exe -m tools.export_replay serve
```

Open the same local URL. The verified ZIP and manifest are retained under `runs/replay-bundles`. They contain the replay entry point and its required assets. To independently inspect the export, run `npm.cmd --prefix web run test:e2e -- --config playwright.bundle.config.ts` while the preview port is free. The browser starts its own local static server, checks playback and rejects a tampered digest with the context offline. The flagship recording SHA-256 is `63df1b563e53c033821f5b3d017c54a61ad72b3463e04414d91885fc1ca8faa0`. The paired recording SHA-256 is `c6df321f68b5b466f46e329ce2bf4b7573d5b0f6afa15c136eaec4d350ef8ca5`. See the [case study](case-study.md) for context and limits.

Observed P15-004 bundle `1a3932d3934456bf4cae`, ZIP SHA-256 `d7c3af0dc786d3ff9ce7203212df0e639be935d024e40682c21951964d32b06c`. The standalone server returned exactly the replay HTML, entry script, shared script and stylesheet. The offline Chromium spec passed in 6.5 seconds, with no API or external requests. Bundle and archive hashes were verified again after playback.

Use Previous, Next, Pause, Resume and the speed selector to inspect the same immutable sequence. Restart playback returns to the first fact. The sender remains unknown during recorded uncertainty while the receiver has independently observed an effect. Final totals are measured from the source run.

## Live lab

Stop any owned ordinary API on the configured port using its own terminal. Run the dedicated lab profile in one terminal and the web development server in another.

    .\.venv\Scripts\python.exe -m tools.server --profile lab --lab
    npm.cmd --prefix web run dev

Authenticate using a locally provisioned lab operator account. In Lab, choose a scenario and start a run. Observe the actual records. When its owned processes finish, Recorded playback, Export JSON and Export Markdown use its persisted report. Reset to new run requires confirmation and a terminal run. It starts a fresh namespace using the selected run's scenario and seed. Prior evidence is retained.

A failed run may contain partial evidence. If the report is missing or fails its integrity checks, the export reports recording unavailable. Unresolved lab work must be recovered through the existing owned runner protocol before another scenario can proceed.

The normal profile exposes a disabled lab capability. No external server or paid service is required.

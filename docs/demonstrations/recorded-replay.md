# Recorded replay and evidence export

## Local preview

From the repository root in PowerShell, build the locked frontend and start its static preview.

    npm.cmd --prefix web run build
    npm.cmd --prefix web run preview -- --port 5174 --strictPort

Open http://127.0.0.1:5174/replay.html. The preview serves local files. The bundled recording comes from an actual lost-acknowledgment run and includes its source report digest, manifest digest, revision, dirty flag, and a canonical recording digest. It contains pseudonymous references and relative timestamps. The offline browser test disables network access after loading and verifies playback and integrity without API calls.

Use Previous, Next, Pause, Resume and the speed selector to inspect the same immutable sequence. Restart playback returns to the first fact. The sender remains unknown during recorded uncertainty while the receiver has independently observed an effect. Final totals are measured from the source run.

## Live lab

Stop any owned ordinary API on the configured port using its own terminal. Run the dedicated lab profile in one terminal and the web development server in another.

    .\.venv\Scripts\python.exe -m tools.server --profile lab --lab
    npm.cmd --prefix web run dev

Authenticate using a locally provisioned lab operator account. In Lab, choose a scenario and start a run. Observe the actual records. When its owned processes finish, Recorded playback, Export JSON and Export Markdown use its persisted report. Reset to new run requires confirmation and a terminal run. It starts a fresh namespace using the selected run's scenario and seed. Prior evidence is retained.

A failed run may contain partial evidence. If the report is missing or fails its integrity checks, the export reports recording unavailable. Unresolved lab work must be recovered through the existing owned runner protocol before another scenario can proceed.

The normal profile exposes a disabled lab capability. No external server or paid service is required.

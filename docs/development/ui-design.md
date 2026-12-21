# Console visual system

RelayLedger uses a restrained teal accent, neutral light and dark surfaces, precise borders and an original SVG mark representing receipt lines and a return path. System typefaces and local packages avoid external runtime assets. IDs use monospace text. CSS defines typography, spacing, border, focus, status colors and reduced motion.

The landing page explains the ambiguous reply and previews actual service and transaction boundaries. The shell provides active tenant selection, authenticated navigation, keyboard theme toggle and logout. The typed browser client is generated from the actual FastAPI OpenAPI document and stores no session token in browser storage; authenticated requests use the server-managed cookie and CSRF header.

Regenerate types from the repository root after any backend contract change:

```powershell
.\.venv\Scripts\python.exe -m tools.export_openapi
& web/node_modules/.bin/openapi-typescript.cmd runs/openapi.json --output web/src/api/schema.ts
& web/node_modules/.bin/prettier.cmd --write web/src/api/schema.ts
```

Start the developer console in separate terminals after the demo profile is provisioned:

```powershell
.\.venv\Scripts\python.exe tools/rl.py start --profile demo
npm.cmd --prefix web run dev
```

Open http://127.0.0.1:5173. The Vite proxy uses the local API. Local account passwords are in the provisioned ignored console credential file. Sign in through the browser, and never expose these values in screenshots.

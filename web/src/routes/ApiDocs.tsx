import { Link } from "react-router-dom";
import { BookOpen, Copy, Check } from "lucide-react";
import { useEffect, useState } from "react";
import { Brand } from "../design/brand";
import { ThemeButton } from "../design/theme";
import { useAuth } from "../auth/context";
import { ErrorState, Loading, PageHeader } from "../design/ui";

export function ApiDocs({ embedded = false }: { embedded?: boolean }) {
  const { user } = useAuth();
  const [paths, setPaths] = useState<Record<
    string,
    Record<string, unknown>
  > | null>(null);
  const [error, setError] = useState(false);
  const [revision, setRevision] = useState(0);
  const [copied, setCopied] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    setError(false);
    fetch("/openapi.json", { signal: controller.signal })
      .then((response) => {
        if (!response.ok) throw new Error("API unavailable");
        return response.json() as Promise<{
          paths: Record<string, Record<string, unknown>>;
        }>;
      })
      .then((schema) => setPaths(schema.paths))
      .catch(() => {
        if (!controller.signal.aborted) setError(true);
      });
    return () => controller.abort();
  }, [revision]);
  const example =
    '{"event_id":"evt_demo_1","type":"booking.created","schema_version":1,"occurred_at":"2026-12-21T08:00:00Z","data":{"booking_ref":"B-1","check_in":"2027-02-01","check_out":"2027-02-03","guest_ref":"fictional-1"}}';
  async function copy() {
    try {
      await navigator.clipboard.writeText(example);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  }
  const content = (
    <>
      <PageHeader
        title="API reference"
        subtitle="Signed local requests and the current OpenAPI contract."
        actions={
          <a
            className="button secondary"
            href="/openapi.json"
            target="_blank"
            rel="noreferrer"
          >
            <BookOpen size={17} />
            Open schema
          </a>
        }
      />
      <section className="panel">
        <div className="panel-header">
          <h2>Signed booking event</h2>
          <button
            className="button secondary small"
            onClick={() => void copy()}
          >
            {copied ? <Check size={16} /> : <Copy size={16} />}{" "}
            {copied ? "Copied" : "Copy JSON"}
          </button>
        </div>
        <pre className="code-block" tabIndex={0}>
          {JSON.stringify(JSON.parse(example), null, 2)}
        </pre>
        <p className="panel-note">
          202 acknowledges the committed event and jobs. Re-sign the original
          bytes with a fresh nonce for a legitimate transport retry.
        </p>
      </section>
      <section className="panel">
        <div className="panel-header">
          <h2>Signing a local request</h2>
        </div>
        <p>
          The native producer reads the local profile key, computes SHA-256 over
          the exact request bytes and creates a fresh HMAC signature for each
          submission.
        </p>
        <pre className="code-block" tabIndex={0}>
          {
            ".\\.venv\\Scripts\\python.exe -m tools.producer --profile demo --event-id evt_demo_1"
          }
        </pre>
        <dl className="detail-list">
          <dt>Canonical input</dt>
          <dd>
            v1, purpose, method, path, key ID, Unix timestamp, nonce, body
            SHA-256 (newline separated)
          </dd>
          <dt>202</dt>
          <dd>Durably accepted event and jobs</dd>
          <dt>200</dt>
          <dd>Existing acceptance or authorized status read</dd>
          <dt>401 / 403</dt>
          <dd>Authentication or authorization denied</dd>
          <dt>409</dt>
          <dd>Conflicting identity, route or version</dd>
          <dt>429 / 503</dt>
          <dd>
            Rate limit or temporary unavailability. Observe retry guidance.
          </dd>
        </dl>
      </section>
      <section className="panel">
        <div className="panel-header">
          <h2>Endpoint inventory</h2>
        </div>
        {error ? (
          <ErrorState
            message="OpenAPI schema unavailable."
            retry={() => setRevision((value) => value + 1)}
          />
        ) : paths === null ? (
          <Loading />
        ) : (
          <div className="endpoint-list">
            {Object.entries(paths).map(([path, methods]) => (
              <details key={path} className="attempt-card">
                <summary>
                  <span className="method">
                    {Object.keys(methods)
                      .filter((method) => method !== "parameters")
                      .join(" / ")
                      .toUpperCase()}
                  </span>
                  <code>{path}</code>
                </summary>
                <pre className="code-block" tabIndex={0}>
                  {JSON.stringify(methods, null, 2)}
                </pre>
              </details>
            ))}
          </div>
        )}
      </section>
    </>
  );
  return embedded ? (
    <div className="page-stack">{content}</div>
  ) : (
    <div className="public-layout">
      <header className="public-nav">
        <Brand />
        <nav>
          <Link
            className="button secondary small"
            to={user ? "/overview" : "/login"}
          >
            {user ? "Console" : "Sign in"}
          </Link>
          <ThemeButton />
        </nav>
      </header>
      <main id="main" className="docs-main page-stack">
        {content}
      </main>
    </div>
  );
}

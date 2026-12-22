import {
  ArrowRight,
  Database,
  RadioTower,
  ShieldCheck,
  Workflow,
} from "lucide-react";
import { Link } from "react-router-dom";
import { Brand, Mark } from "../design/brand";
import { ThemeButton } from "../design/theme";
import { useAuth } from "../auth/context";

export function Landing() {
  const { user } = useAuth();
  return (
    <div className="public-layout">
      <header className="public-nav">
        <Brand />
        <nav aria-label="Public navigation">
          <Link to="/api-docs">API reference</Link>
          <ThemeButton />
          <Link
            className="button primary small"
            to={user ? "/overview" : "/login"}
          >
            {user ? "Open console" : "Sign in"}
            <ArrowRight size={16} />
          </Link>
        </nav>
      </header>
      <main id="main" className="landing-main">
        <section className="hero">
          <div className="hero-copy">
            <div className="hero-mark">
              <Mark size={50} />
            </div>
            <h1>
              Delivery you can <span>account for.</span>
            </h1>
            <p>
              A booking can commit even when its HTTP reply is lost. RelayLedger
              makes the retry, durable work and independent receipt visible.
            </p>
            <div className="hero-actions">
              <Link
                className="button primary large"
                to={user ? "/overview" : "/login"}
              >
                Open operator console
                <ArrowRight size={19} />
              </Link>
              <a className="button secondary large" href="/replay.html">
                Watch recorded run
              </a>
            </div>
            <div className="local-note">
              <ShieldCheck size={17} />
              Local synthetic environment �{" "}
              <Link to="/api-docs">API reference</Link>
            </div>
          </div>
          <div className="architecture" aria-label="Architecture preview">
            <div className="architecture-title">
              <span>Delivery path</span>
              <span className="architecture-caption">
                Transaction boundaries
              </span>
            </div>
            <div className="architecture-row">
              <div className="flow-node">
                <RadioTower size={21} />
                <b>Producer</b>
                <small>Signed event</small>
              </div>
              <span className="flow-arrow">
                <ArrowRight size={17} />
              </span>
              <div className="flow-node">
                <Database size={21} />
                <b>Sender</b>
                <small>Durable queue</small>
              </div>
            </div>
            <div className="flow-line">
              <span>Claim + dispatch</span>
              <Workflow size={17} />
            </div>
            <div className="architecture-row">
              <div className="flow-node worker-node">
                <Workflow size={21} />
                <b>Worker</b>
                <small>Fenced attempts</small>
              </div>
              <span className="flow-arrow">
                <ArrowRight size={17} />
              </span>
              <div className="flow-node receipt-node">
                <Database size={21} />
                <b>Receiver</b>
                <small>Atomic receipt</small>
              </div>
            </div>
            <div className="architecture-footer">
              <span className="dot attention-dot" /> Lost reply{" "}
              <span className="architecture-separator" />
              <span className="dot success-dot" /> Same receipt on retry
            </div>
          </div>
        </section>
        <section
          className="landing-principles"
          aria-label="Reliability boundaries"
        >
          <article>
            <h2>Durable acceptance</h2>
            <p>Accepted events and routing jobs are committed together.</p>
          </article>
          <article>
            <h2>Recoverable delivery</h2>
            <p>
              Expiring leases and bounded retries keep unfinished work
              observable.
            </p>
          </article>
          <article>
            <h2>Independent effects</h2>
            <p>
              Receiver receipts reconcile actual bookings with sender state.
            </p>
          </article>
        </section>
      </main>
      <footer className="public-footer">
        RelayLedger · Local webhook reliability lab
      </footer>
    </div>
  );
}

import { useState, type FormEvent } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { ArrowRight, LockKeyhole } from "lucide-react";
import { Brand } from "../design/brand";
import { ThemeButton } from "../design/theme";
import { useAuth } from "../auth/context";
import { errorMessage } from "../api/client";

export function Login() {
  const { user, signIn } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [login, setLogin] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  if (user) return <Navigate to="/overview" replace />;
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPending(true);
    setError(null);
    try {
      await signIn(login, password);
      const from: unknown = location.state?.from;
      void navigate(
        typeof from === "string" &&
          from.startsWith("/") &&
          !from.startsWith("//")
          ? from
          : "/overview",
        { replace: true },
      );
    } catch (error) {
      setError(errorMessage(error));
    } finally {
      setPending(false);
    }
  }
  return (
    <div className="public-layout login-layout">
      <header className="public-nav">
        <Brand />
        <ThemeButton />
      </header>
      <main id="main" className="login-main">
        <div className="login-context">
          <div className="login-illustration">
            <LockKeyhole size={36} />
          </div>
          <h1>Operate with confidence.</h1>
          <p>
            Inspect delivery attempts, isolate tenant activity and recover
            durable work.
          </p>
          <Link to="/api-docs">
            View signing and API reference <ArrowRight size={15} />
          </Link>
        </div>
        <section className="login-card">
          <h2>Sign in</h2>
          <p>Use your provisioned local account.</p>
          <form
            onSubmit={(event) => {
              void submit(event);
            }}
            className="form-stack"
          >
            <label>
              Login
              <input
                autoComplete="username"
                value={login}
                onChange={(event) => setLogin(event.target.value)}
                required
                maxLength={64}
              />
            </label>
            <label>
              Password
              <input
                autoComplete="current-password"
                type="password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                required
                maxLength={128}
              />
            </label>
            {error && (
              <div className="inline-error" role="alert">
                {error}
              </div>
            )}
            <button
              className="button primary large full-width"
              disabled={pending}
              type="submit"
            >
              {pending ? "Signing in…" : "Sign in"}
              <ArrowRight size={18} />
            </button>
          </form>
        </section>
      </main>
      <footer className="public-footer">Local synthetic environment</footer>
    </div>
  );
}

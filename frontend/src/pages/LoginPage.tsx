import { useEffect, useId, useState, type FormEvent } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { ApiError } from "../api/client";
import { StatusBanner } from "../components/StatusBanner";
import { useAuth } from "../context/AuthContext";
import { useLiveAnnouncer } from "../context/LiveAnnouncerContext";
import { useDocumentTitle } from "../hooks/useDocumentTitle";

export default function LoginPage() {
  useDocumentTitle("Sign In");
  const { user, sessionMessage, clearSessionMessage, login } = useAuth();
  const { announce } = useLiveAnnouncer();
  const navigate = useNavigate();
  const usernameId = useId();
  const passwordId = useId();
  const errorId = useId();

  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    if (sessionMessage) {
      announce(sessionMessage);
    }
  }, [sessionMessage, announce]);

  if (user) {
    return <Navigate to="/" replace />;
  }

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (!username.trim() || !password) {
      setErrorMsg("Enter both username and password to sign in.");
      return;
    }
    setSubmitting(true);
    setErrorMsg(null);
    clearSessionMessage();
    try {
      await login(username.trim(), password);
      navigate("/", { replace: true });
    } catch (err) {
      const msg =
        err instanceof ApiError ? err.message : "Unable to sign in. Check credentials and retry.";
      setErrorMsg(msg);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <section className="login-wrapper card" aria-labelledby="login-heading">
      <h1 id="login-heading">Sign in to MedFlow AI</h1>
      <p className="page-subtitle">
        Medicine Supply Intelligence Platform (simulated data only; no patient data).
      </p>

      {sessionMessage && !errorMsg && <StatusBanner kind="info" message={sessionMessage} />}
      {errorMsg && (
        <div id={errorId}>
          <StatusBanner kind="error" message={errorMsg} />
        </div>
      )}

      <form onSubmit={(e) => void handleSubmit(e)} noValidate>
        <div className="field-group">
          <label className="field-label" htmlFor={usernameId}>
            Username
          </label>
          <input
            id={usernameId}
            name="username"
            type="text"
            className="field-input"
            autoComplete="username"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            aria-invalid={errorMsg ? true : undefined}
            aria-describedby={errorMsg ? errorId : undefined}
            required
          />
        </div>

        <div className="field-group">
          <label className="field-label" htmlFor={passwordId}>
            Password
          </label>
          <input
            id={passwordId}
            name="password"
            type="password"
            className="field-input"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            aria-invalid={errorMsg ? true : undefined}
            aria-describedby={errorMsg ? errorId : undefined}
            required
          />
        </div>

        <div className="action-row form-actions">
          <button type="submit" className="btn" disabled={submitting}>
            {submitting ? "Signing in..." : "Sign in"}
          </button>
        </div>
      </form>

      <p className="kpi-detail">
        Demo accounts (<code>officer_1</code>, <code>officer_2</code>, <code>manager_a</code>,{" "}
        <code>viewer_1</code>) use passwords generated once during seeding or provided via
        environment variables.
      </p>
    </section>
  );
}

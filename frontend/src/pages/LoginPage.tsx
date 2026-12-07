import { useId } from "react";
import { Navigate } from "react-router-dom";
import { LoginForm } from "../components/LoginForm";
import { StatusBanner } from "../components/StatusBanner";
import { useDocumentTitle } from "../hooks/useDocumentTitle";
import { useLoginForm } from "../hooks/useLoginForm";

export default function LoginPage() {
  useDocumentTitle("Sign In");
  const errorId = useId();
  const state = useLoginForm();

  if (state.user) {
    return <Navigate to="/" replace />;
  }

  return (
    <section className="login-wrapper card" aria-labelledby="login-heading">
      <h1 id="login-heading">Sign in to MedFlow AI</h1>
      <p className="page-subtitle">
        Medicine Supply Intelligence Platform (simulated data only; no patient data).
      </p>

      {state.sessionMessage && !state.errorMsg && (
        <StatusBanner kind="info" message={state.sessionMessage} />
      )}
      {state.errorMsg && (
        <div id={errorId}>
          <StatusBanner kind="error" message={state.errorMsg} />
        </div>
      )}

      <LoginForm
        username={state.username}
        password={state.password}
        submitting={state.submitting}
        hasError={Boolean(state.errorMsg)}
        errorId={errorId}
        onUsernameChange={state.setUsername}
        onPasswordChange={state.setPassword}
        onSubmit={(e) => void state.handleSubmit(e)}
      />

      <p className="kpi-detail">
        Demo accounts (<code>officer_1</code>, <code>officer_2</code>, <code>manager_a</code>,{" "}
        <code>viewer_1</code>) use passwords generated once during seeding or provided via
        environment variables.
      </p>
    </section>
  );
}

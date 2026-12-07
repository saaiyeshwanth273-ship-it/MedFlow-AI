import { useId, type FormEvent } from "react";

interface LoginFormProps {
  username: string;
  password: string;
  submitting: boolean;
  hasError: boolean;
  errorId: string;
  onUsernameChange: (val: string) => void;
  onPasswordChange: (val: string) => void;
  onSubmit: (event: FormEvent) => void;
}

export function LoginForm(props: LoginFormProps) {
  const usernameId = useId();
  const passwordId = useId();

  return (
    <form onSubmit={props.onSubmit} noValidate>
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
          value={props.username}
          onChange={(e) => props.onUsernameChange(e.target.value)}
          aria-invalid={props.hasError ? true : undefined}
          aria-describedby={props.hasError ? props.errorId : undefined}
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
          value={props.password}
          onChange={(e) => props.onPasswordChange(e.target.value)}
          aria-invalid={props.hasError ? true : undefined}
          aria-describedby={props.hasError ? props.errorId : undefined}
          required
        />
      </div>

      <div className="action-row form-actions">
        <button type="submit" className="btn" disabled={props.submitting}>
          {props.submitting ? "Signing in..." : "Sign in"}
        </button>
      </div>
    </form>
  );
}

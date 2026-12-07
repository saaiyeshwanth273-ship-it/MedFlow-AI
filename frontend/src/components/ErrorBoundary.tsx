import { Component, type ReactNode } from "react";

interface Props {
  children: ReactNode;
  onReset?: () => void;
}

interface State {
  hasError: boolean;
}

export class ErrorBoundary extends Component<Props, State> {
  override state: State = { hasError: false };

  static getDerivedStateFromError(): State {
    return { hasError: true };
  }

  private readonly handleRetry = () => {
    this.setState({ hasError: false });
    this.props.onReset?.();
  };

  override render() {
    if (this.state.hasError) {
      return (
        <section className="card" role="alert" aria-labelledby="error-boundary-heading">
          <h1 id="error-boundary-heading">Something went wrong</h1>
          <p className="page-subtitle">
            An unexpected display error prevented this view from loading. Your inventory records are
            unaffected.
          </p>
          <div className="action-row">
            <button type="button" className="btn" onClick={this.handleRetry}>
              Try again
            </button>
          </div>
        </section>
      );
    }
    return this.props.children;
  }
}

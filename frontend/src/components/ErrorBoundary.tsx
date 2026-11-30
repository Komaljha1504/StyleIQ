import { Component, type ErrorInfo, type ReactNode } from "react";

interface State {
  error: Error | null;
}

/** Catches render errors so one broken view never blanks the whole app. */
export default class ErrorBoundary extends Component<{ children: ReactNode }, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("StyleIQ view crashed", error, info.componentStack);
  }

  render() {
    if (!this.state.error) return this.props.children;
    return (
      <div className="min-h-[50vh] grid place-items-center px-6 text-center" role="alert">
        <div>
          <p className="eyebrow">Something went wrong</p>
          <h1 className="display text-4xl mt-2">This view couldn't be displayed.</h1>
          <p className="text-sm text-muted mt-3">Your wardrobe data is safe. Try reloading the page.</p>
          <button className="mt-6 h-10 px-4 rounded-md bg-ink text-paper text-sm cursor-pointer" onClick={() => window.location.reload()}>
            Reload
          </button>
        </div>
      </div>
    );
  }
}

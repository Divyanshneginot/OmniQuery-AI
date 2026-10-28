import { Component, type ErrorInfo, type ReactNode } from 'react';
import { AlertCircle, RefreshCw } from 'lucide-react';

interface Props {
  children: ReactNode;
  fallbackTitle?: string;
}

interface State {
  hasError: boolean;
  error: Error | null;
}

export class ErrorBoundary extends Component<Props, State> {
  public state: State = {
    hasError: false,
    error: null,
  };

  public static getDerivedStateFromError(error: Error): State {
    return { hasError: true, error };
  }

  public componentDidCatch(error: Error, errorInfo: ErrorInfo) {
    console.error('ErrorBoundary caught an unhandled rendering error:', error, errorInfo);
  }

  public handleRetry = () => {
    this.setState({ hasError: false, error: null });
  };

  public render() {
    if (this.state.hasError) {
      return (
        <div className="border border-[var(--coral)] bg-[var(--panel-card)] p-6 my-4 text-center flex flex-col items-center justify-center space-y-3">
          <div className="p-3 border border-[var(--coral)]/30 bg-[var(--coral)]/10 text-[var(--coral)]">
            <AlertCircle className="h-6 w-6" />
          </div>
          <div className="space-y-1 max-w-md">
            <h4 className="text-sm font-semibold text-[var(--ink-bright)]">
              {this.props.fallbackTitle || 'Visualization Rendering Exception'}
            </h4>
            <p className="text-xs text-[var(--muted)] leading-relaxed font-mono-tech">
              {this.state.error?.message || 'An error occurred while rendering the chart canvas.'}
            </p>
          </div>
          <button
            onClick={this.handleRetry}
            className="px-3 py-1.5 border border-[var(--line-strong)] hover:border-[var(--accent)] bg-[var(--panel-input)] hover:bg-[var(--panel-card)] text-[var(--ink-bright)] font-mono-tech text-[10px] uppercase tracking-wider flex items-center gap-1.5 transition-all"
          >
            <RefreshCw className="h-3 w-3 text-[var(--accent)]" />
            <span>Reset View</span>
          </button>
        </div>
      );
    }

    return this.props.children;
  }
}

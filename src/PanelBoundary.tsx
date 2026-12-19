import { Component, Fragment, type ComponentType, type ReactNode } from 'react';
import './ux.css';

type Props = { label: string; children: ReactNode };
type State = { error: Error | null; attempt: number };

// Keeps one broken panel from blanking the whole view: shows an inline message with a retry button.
export class PanelBoundary extends Component<Props, State> {
  state: State = { error: null, attempt: 0 };
  static getDerivedStateFromError(error: Error) { return { error }; }
  componentDidCatch(error: Error, info: { componentStack?: string | null }) { console.error(`Folio panel "${this.props.label}" failed`, error, info.componentStack); }
  render() {
    const { error, attempt } = this.state;
    if (!error) return <Fragment key={attempt}>{this.props.children}</Fragment>;
    return <section className="panel ux-panel-error" role="alert">
      <h3>{this.props.label} could not be shown</h3>
      <p>Something in this panel failed to display. The rest of Folio is unaffected and your saved data was not changed.</p>
      <details><summary>Technical detail</summary><p>{error.message || 'Unknown error'}</p></details>
      <button type="button" className="button secondary" onClick={() => this.setState({ error: null, attempt: attempt + 1 })}>Try again</button>
    </section>;
  }
}

export function withPanelBoundary<P extends object>(Panel: ComponentType<P>, label: string): ComponentType<P> {
  const Wrapped = (props: P) => <PanelBoundary label={label}><Panel {...props}/></PanelBoundary>;
  Wrapped.displayName = `PanelBoundary(${label})`;
  return Wrapped;
}

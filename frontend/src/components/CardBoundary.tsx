import { Component, type ReactNode } from "react";
import ErrorMessage from "./ErrorMessage";

type Props = { children: ReactNode; label: string };

/** Keeps one card that cannot be drawn from blanking the whole page. Give it a `key` that
 * changes with the card, so the next card gets a fresh start. */
export default class CardBoundary extends Component<Props, { error: Error | null }> {
  state = { error: null as Error | null };

  static getDerivedStateFromError(error: Error) {
    return { error };
  }

  componentDidCatch(error: Error) {
    console.error(`${this.props.label} could not be shown:`, error);
  }

  render() {
    if (!this.state.error) return this.props.children;
    return (
      <ErrorMessage
        message={`${this.props.label} could not be shown (${this.state.error.message}). You can skip it, or reload the page.`}
      />
    );
  }
}

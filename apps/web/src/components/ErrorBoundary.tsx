import { Component, type ComponentType, type ErrorInfo, type ReactNode } from 'react'

export interface FallbackProps {
  error: Error
  /** Clear the error and render the children again. */
  reset: () => void
}

interface ErrorBoundaryProps {
  /** What to show instead of the children once they have thrown. */
  FallbackComponent: ComponentType<FallbackProps>
  /** Called before a reset, to fix whatever failed (for example, to load code again). */
  onReset?: () => void
  children: ReactNode
}

interface ErrorBoundaryState {
  error: Error | null
}

/**
 * Keeps a failure in one part of the page (the map, say) from blanking the rest. React only
 * offers this as a class component.
 */
export class ErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
  override state: ErrorBoundaryState = { error: null }

  static getDerivedStateFromError(error: unknown): ErrorBoundaryState {
    return { error: error instanceof Error ? error : new Error(String(error)) }
  }

  override componentDidCatch(error: Error, info: ErrorInfo) {
    console.error(error, info.componentStack)
  }

  reset = () => {
    this.props.onReset?.()
    this.setState({ error: null })
  }

  override render() {
    const { FallbackComponent, children } = this.props
    return this.state.error ? (
      <FallbackComponent error={this.state.error} reset={this.reset} />
    ) : (
      children
    )
  }
}

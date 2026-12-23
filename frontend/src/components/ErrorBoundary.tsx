import { Component, type ReactNode } from 'react'
import { storedLanguage } from '../i18n/stored'
import { STRINGS } from '../i18n/strings'
import { Button } from './ui'

interface ErrorBoundaryProps {
  children: ReactNode
  onReload?: () => void
}

export class ErrorBoundary extends Component<ErrorBoundaryProps, { failed: boolean }> {
  override state = { failed: false }

  static getDerivedStateFromError() {
    return { failed: true }
  }

  override render() {
    if (!this.state.failed) {
      return this.props.children
    }
    const strings = STRINGS[storedLanguage()]
    return (
      <main role="alert" className="flex min-h-dvh flex-col items-center justify-center px-6 text-center">
        <h1 className="text-2xl font-extrabold tracking-tight text-ink-strong">{strings.crashTitle}</h1>
        <p className="mt-2 max-w-sm text-[15px] text-muted">{strings.crashBody}</p>
        <Button autoFocus className="mt-6" onClick={this.props.onReload ?? (() => window.location.reload())}>
          {strings.crashReload}
        </Button>
        <a href="/" className="mt-2 px-3 py-2 text-sm font-bold text-brand-deep">
          {strings.crashHome}
        </a>
      </main>
    )
  }
}

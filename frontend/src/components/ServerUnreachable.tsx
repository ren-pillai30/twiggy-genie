import { useLanguage } from '../i18n/context'
import { Button } from './ui'

export function ServerUnreachable({ onRetry, onSignOut }: { onRetry: () => void; onSignOut: () => void }) {
  const { strings } = useLanguage()
  return (
    <main role="alert" className="flex min-h-dvh flex-col items-center justify-center px-6 text-center">
      <h1 className="text-2xl font-extrabold tracking-tight text-ink-strong">{strings.unreachableTitle}</h1>
      <p className="mt-2 max-w-sm text-[15px] text-muted">{strings.unreachableBody}</p>
      <Button className="mt-6" onClick={onRetry}>
        {strings.retry}
      </Button>
      <Button variant="ghost" className="mt-2" onClick={onSignOut}>
        {strings.signOut}
      </Button>
    </main>
  )
}

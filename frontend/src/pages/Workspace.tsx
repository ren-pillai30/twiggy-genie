import { CartPane } from '../components/CartPane'
import { GeniePane } from '../components/GeniePane'
import { TracePane } from '../components/TracePane'
import { Button, Eyebrow } from '../components/ui'
import { useAuth } from '../auth/context'
import { useGenie } from '../hooks/useGenie'
import { useLanguage } from '../i18n/context'

export function Workspace({ token }: { token: string }) {
  const { user, logout } = useAuth()
  const { strings, language, toggle } = useLanguage()
  const genie = useGenie(token)
  const { state } = genie

  return (
    <div className="flex h-full flex-col">
      <header className="flex items-center justify-between gap-4 border-b border-paper px-5 py-3">
        <div className="flex items-baseline gap-3">
          <span className="font-serif text-2xl italic">Twiggy Genie</span>
          <span className="hidden font-mono text-[11px] uppercase tracking-[0.2em] text-faint sm:inline">
            {strings.tagline}
          </span>
        </div>
        <div className="flex items-center gap-3">
          {user && (
            <Eyebrow>
              {user.is_eval ? strings.guest : (user.name ?? user.email)} · {user.diet}
              {user.allergens.length > 0 ? ` · no ${user.allergens.join(', ')}` : ''}
            </Eyebrow>
          )}
          <Button variant="ghost" onClick={toggle}>
            {language === 'en' ? 'Hinglish' : 'English'}
          </Button>
          <Button variant="outline" onClick={logout}>
            {strings.signOut}
          </Button>
        </div>
      </header>
      <main className="grid min-h-0 flex-1 grid-cols-1 overflow-y-auto lg:grid-cols-[1.25fr_1fr_1fr] lg:overflow-hidden">
        <GeniePane
          entries={state.entries}
          streaming={state.streaming}
          onSend={(message) => void genie.send(message)}
          onStop={genie.stop}
        />
        <CartPane
          token={token}
          cart={state.cart}
          preview={state.preview}
          busy={state.streaming}
          onCart={genie.setCart}
          onPreview={genie.requestPreview}
          onDismissPreview={genie.dismissPreview}
          onConfirm={genie.confirmOrder}
          onError={genie.report}
        />
        <TracePane token={token} trace={state.trace} order={state.order} usage={state.usage} />
      </main>
    </div>
  )
}

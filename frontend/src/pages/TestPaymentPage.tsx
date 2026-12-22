import { useParams } from 'react-router'
import { Wordmark } from '../components/Wordmark'
import { useLanguage } from '../i18n/context'
import { isOrderReference } from '../payment'

export function TestPaymentPage() {
  const { reference = '' } = useParams()
  const { strings } = useLanguage()
  return (
    <main className="flex min-h-dvh items-center justify-center bg-canvas p-4">
      <section className="w-full max-w-[420px] rounded-2xl border border-line bg-canvas p-8 text-center shadow-[var(--shadow-card)]">
        <div className="flex justify-center">
          <Wordmark />
        </div>
        <h1 className="mt-6 text-2xl font-extrabold tracking-tight text-ink-strong">This is a test to pay using UPI</h1>
        <p className="mt-3 text-sm text-muted">{strings.testPaymentNote}</p>
        {isOrderReference(reference) && (
          <p className="mt-4 text-sm font-semibold text-ink tabular-nums">
            {strings.bill} #{reference}
          </p>
        )}
      </section>
    </main>
  )
}

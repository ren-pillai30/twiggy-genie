import { QRCodeSVG } from 'qrcode.react'
import { useLanguage } from '../i18n/context'

export function PaymentQr({ path, person }: { path: string; person?: string }) {
  const { strings } = useLanguage()
  const suffix = person ? `: ${person}` : ''
  return (
    <div className="mx-auto w-40 shrink-0 text-center">
      <a
        href={path}
        target="_blank"
        rel="noopener noreferrer"
        aria-label={`${strings.openTestPayment}${suffix}`}
        className="block rounded-xl border border-line bg-white p-2"
      >
        <QRCodeSVG
          value={`${window.location.origin}${path}`}
          title={`${strings.scanToPay}${suffix}`}
          marginSize={4}
          className="h-auto w-full"
        />
      </a>
      <p className="mt-2 text-sm font-bold text-ink-strong">{strings.scanToPay}</p>
      <p className="text-xs text-muted">{strings.testPaymentNote}</p>
    </div>
  )
}

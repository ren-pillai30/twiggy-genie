import { useState } from 'react'
import { Link } from 'react-router'
import type { GroupOrderControls } from '../hooks/useGroupOrder'
import { rupees } from '../format'
import { useLanguage } from '../i18n/context'
import { ICONS } from './icons'
import { OrderSplitBill, SplitBill } from './SplitBill'
import { Button, Icon, SectionTitle } from './ui'

interface GroupPanelProps {
  token: string
  controls: GroupOrderControls
  restaurantId: string | null
  restaurantName: string | null
  onError: (error: unknown) => void
}

export function GroupPanel({ token, controls, restaurantId, restaurantName, onError }: GroupPanelProps) {
  const { strings } = useLanguage()
  const { group, shareUrl, placed, start, checkout } = controls
  const [copied, setCopied] = useState(false)

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(shareUrl)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 1500)
    } catch (error) {
      onError(error)
    }
  }

  return (
    <section
      className="rounded-2xl border border-line bg-canvas p-5 shadow-[var(--shadow-card)]"
      aria-label={strings.group}
    >
      <SectionTitle
        title={strings.group}
        aside={
          <span className="flex h-9 w-9 items-center justify-center rounded-full bg-brand-soft text-brand">
            <Icon path={ICONS.group} />
          </span>
        }
      />
      {!group ? (
        <div className="mt-4 space-y-4">
          {restaurantId ? (
            <p className="text-sm text-muted">
              <span className="font-bold text-ink-strong">{restaurantName}</span>
            </p>
          ) : (
            <p className="text-sm text-muted">
              {strings.groupHint}{' '}
              <Link to="/" className="font-bold text-brand">
                {strings.continueBrowsing}
              </Link>
            </p>
          )}
          <Button disabled={!restaurantId} onClick={() => void (restaurantId ? start(restaurantId) : undefined)}>
            {strings.startGroup}
          </Button>
        </div>
      ) : (
        <div className="mt-4 space-y-4">
          <p className="text-base font-bold text-ink-strong">{group.restaurant_name}</p>
          <div className="flex items-center gap-2">
            <code className="flex-1 truncate rounded-xl bg-strip px-3 py-2.5 font-mono text-xs text-muted">
              {shareUrl}
            </code>
            <Button variant="outline" onClick={() => void copy()}>
              {copied ? strings.copied : strings.copyLink}
            </Button>
          </div>
          {group.items.length > 0 && (
            <ul className="divide-y divide-line text-sm">
              {group.items.map((item, index) => (
                <li key={`${item.dish_id}-${index}`} className="flex justify-between gap-2 py-2">
                  <span className="text-ink">
                    <span className="font-semibold text-muted">{item.participant_name}:</span>{' '}
                    <span className="tabular-nums">{item.quantity} ×</span> {item.dish_name}
                  </span>
                  <span className="font-medium tabular-nums">{rupees(item.line_total)}</span>
                </li>
              ))}
            </ul>
          )}
          {placed ? <OrderSplitBill token={token} order={placed} /> : <SplitBill lines={group.items} />}
          <Button
            className="w-full py-3"
            disabled={group.status !== 'OPEN' || group.items.length === 0}
            onClick={() => void checkout()}
          >
            {strings.checkoutGroup}
          </Button>
        </div>
      )}
    </section>
  )
}

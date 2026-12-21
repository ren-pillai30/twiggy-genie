import { useCallback, useEffect, useState } from 'react'
import { api } from '../api/endpoints'
import type { CartView, GroupOrder } from '../api/types'
import { rupees } from '../format'
import { useLanguage } from '../i18n/context'
import { Button, Eyebrow } from './ui'

const POLL_MS = 5000

interface GroupPanelProps {
  token: string
  restaurantId: string | null
  onCart: (cart: CartView) => void
  onError: (error: unknown) => void
}

export function GroupPanel({ token, restaurantId, onCart, onError }: GroupPanelProps) {
  const { strings } = useLanguage()
  const [group, setGroup] = useState<GroupOrder | null>(null)
  const [copied, setCopied] = useState(false)
  const shareUrl = group ? `${window.location.origin}/g/${encodeURIComponent(group.share_code)}` : ''

  const refresh = useCallback(async () => {
    if (!group) {
      return
    }
    try {
      setGroup(await api.group(token, group.id))
    } catch (error) {
      onError(error)
    }
  }, [group, token, onError])

  useEffect(() => {
    if (!group || group.status !== 'OPEN') {
      return
    }
    const timer = window.setInterval(() => void refresh(), POLL_MS)
    return () => window.clearInterval(timer)
  }, [group, refresh])

  const start = async () => {
    if (!restaurantId) {
      return
    }
    try {
      setGroup(await api.createGroup(token, restaurantId))
    } catch (error) {
      onError(error)
    }
  }

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(shareUrl)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 1500)
    } catch (error) {
      onError(error)
    }
  }

  const checkout = async () => {
    if (!group) {
      return
    }
    try {
      onCart(await api.checkoutGroup(token, group.id))
      setGroup({ ...group, status: 'CHECKED_OUT' })
    } catch (error) {
      onError(error)
    }
  }

  return (
    <section className="space-y-3 border-t border-line px-5 py-4" aria-label={strings.group}>
      <Eyebrow>{strings.group}</Eyebrow>
      {!group ? (
        <>
          {!restaurantId && <p className="text-sm text-dim">{strings.groupHint}</p>}
          <Button variant="outline" disabled={!restaurantId} onClick={() => void start()}>
            {strings.startGroup}
          </Button>
        </>
      ) : (
        <div className="space-y-3">
          <p className="font-serif text-lg italic">{group.restaurant_name}</p>
          <div className="flex items-center gap-2">
            <code className="flex-1 truncate border border-line bg-panel px-2 py-1.5 font-mono text-xs text-dim">
              {shareUrl}
            </code>
            <Button variant="outline" onClick={() => void copy()}>
              {copied ? strings.copied : strings.copyLink}
            </Button>
          </div>
          <ul className="divide-y divide-line text-sm">
            {group.items.map((item, index) => (
              <li key={`${item.dish_id}-${index}`} className="flex justify-between gap-2 py-1.5">
                <span>
                  <span className="text-dim">{item.participant_name}:</span> {item.quantity}× {item.dish_name}
                </span>
                <span className="font-mono">{rupees(item.line_total)}</span>
              </li>
            ))}
          </ul>
          <Button
            className="w-full"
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

import { useEffect, useState } from 'react'
import { useParams } from 'react-router'
import { ApiError } from '../api/client'
import { api } from '../api/endpoints'
import type { PublicGroupMenu, PublicGroupOrder } from '../api/types'
import { Button, Eyebrow, Field, inputClass } from '../components/ui'
import { rupees } from '../format'

const POLL_MS = 5000
const SHARE_CODE = /^[A-Za-z0-9_-]{8,32}$/

export function GroupPage() {
  const { code = '' } = useParams()
  const valid = SHARE_CODE.test(code)
  const [menu, setMenu] = useState<PublicGroupMenu | null>(null)
  const [group, setGroup] = useState<PublicGroupOrder | null>(null)
  const [name, setName] = useState('')
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!valid) {
      return
    }
    let active = true
    const load = () =>
      Promise.all([api.publicGroupMenu(code), api.publicGroup(code)])
        .then(([nextMenu, nextGroup]) => {
          if (active) {
            setMenu(nextMenu)
            setGroup(nextGroup)
          }
        })
        .catch((caught: unknown) => {
          if (active) {
            setError(caught instanceof ApiError ? caught.message : 'Could not load this group order.')
          }
        })
    void load()
    const timer = window.setInterval(() => void load(), POLL_MS)
    return () => {
      active = false
      window.clearInterval(timer)
    }
  }, [code, valid])

  const add = async (dishId: string) => {
    setError(null)
    try {
      setGroup(await api.addGroupItem(code, name.trim(), dishId, 1))
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Could not add that dish.')
    }
  }

  const open = group?.status === 'OPEN'

  return (
    <main className="mx-auto max-w-3xl px-6 py-12">
      <Eyebrow>Twiggy · Group order</Eyebrow>
      <h1 className="mt-2 font-serif text-5xl italic">{menu?.restaurant_name ?? 'Group order'}</h1>
      {!valid && <p className="mt-6 text-dim">This invite link is not valid.</p>}
      {error && (
        <p role="alert" className="mt-6 border-l-2 border-paper pl-3 text-sm">
          {error}
        </p>
      )}
      {valid && menu && group && (
        <div className="mt-10 grid gap-10 md:grid-cols-[1.4fr_1fr]">
          <section className="space-y-4">
            <Field label="Your name">
              <input className={inputClass} value={name} maxLength={40} onChange={(event) => setName(event.target.value)} />
            </Field>
            {!open && <p className="text-sm text-dim">The host has closed this group order.</p>}
            <ul className="divide-y divide-line border-y border-line">
              {menu.dishes.map((dish) => (
                <li key={dish.id} className="flex items-start gap-4 py-3">
                  <div className="min-w-0 flex-1">
                    <p>{dish.name}</p>
                    {dish.untrusted_vendor_description && (
                      <p className="mt-0.5 text-xs text-faint">{dish.untrusted_vendor_description}</p>
                    )}
                  </div>
                  <span className="font-mono text-sm">{rupees(dish.price)}</span>
                  <Button variant="outline" disabled={!open || !name.trim()} onClick={() => void add(dish.id)}>
                    Add
                  </Button>
                </li>
              ))}
            </ul>
          </section>
          <aside className="space-y-3">
            <Eyebrow>So far</Eyebrow>
            <ul className="divide-y divide-line text-sm">
              {group.items.map((item, index) => (
                <li key={`${item.dish_id}-${index}`} className="flex justify-between gap-2 py-2">
                  <span>
                    <span className="text-dim">{item.participant_name}:</span> {item.quantity}× {item.dish_name}
                  </span>
                  <span className="font-mono">{rupees(item.line_total)}</span>
                </li>
              ))}
            </ul>
            <p className="flex justify-between border-t border-paper pt-2 font-mono">
              <span>Total</span>
              <span>{rupees(group.subtotal)}</span>
            </p>
          </aside>
        </div>
      )}
    </main>
  )
}

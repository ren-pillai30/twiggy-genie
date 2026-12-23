import { useEffect, useState } from 'react'
import { useParams } from 'react-router'
import { ApiError } from '../api/client'
import { api } from '../api/endpoints'
import type { PublicGroupMenu, PublicGroupOrder } from '../api/types'
import { BouncingDotsLoader } from '../components/BouncingDotsLoader'
import { DishRow } from '../components/DishRow'
import { SplitBill } from '../components/SplitBill'
import { ThemeToggle } from '../components/ThemeToggle'
import { Button, Field, Label, Notice, inputClass } from '../components/ui'
import { Wordmark } from '../components/Wordmark'
import { rupees } from '../format'
import { displayVendorText } from '../vendorText'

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
    <div className="min-h-full bg-canvas">
      <header className="sticky top-0 z-30 border-b border-line bg-canvas">
        <div className="mx-auto flex h-[var(--header-h)] max-w-[1360px] items-center justify-between px-4 sm:px-6">
          <Wordmark />
          <ThemeToggle className="-mr-2.5 h-11 w-11 justify-center" />
        </div>
      </header>
      <main className="mx-auto max-w-[1360px] px-4 py-8 sm:px-6">
        <Label>Group order</Label>
        <h1 className="mt-1 text-2xl font-extrabold tracking-tight text-ink-strong">
          {menu?.restaurant_name ?? 'Group order'}
        </h1>
        {!valid && <p className="mt-6 text-muted">This invite link is not valid.</p>}
        {error && (
          <div className="mt-6 max-w-[800px]">
            <Notice tone="error">{error}</Notice>
          </div>
        )}
        {valid && !error && !(menu && group) && <BouncingDotsLoader className="py-20" />}
        {valid && menu && group && (
          <div className="mt-6 grid items-start gap-8 lg:grid-cols-[minmax(0,800px)_1fr]">
            <section>
              <div className="rounded-2xl border border-line bg-canvas p-4 shadow-[var(--shadow-card)]">
                <Field label="Your name">
                  <input className={inputClass} value={name} maxLength={40} onChange={(event) => setName(event.target.value)} />
                </Field>
                {!open && <p className="mt-3 text-sm font-semibold text-alert">The host has closed this group order.</p>}
              </div>
              <ul className="mt-2">
                {menu.dishes.map((dish) => (
                  <DishRow
                    key={dish.id}
                    name={dish.name}
                    price={dish.price}
                    dietType={dish.diet_type}
                    isJain={dish.is_jain}
                    description={displayVendorText(dish.untrusted_vendor_description)}
                    meta={dish.category}
                    action={
                      <Button
                        variant="add"
                        className="h-10 w-full"
                        disabled={!open || !name.trim()}
                        aria-label={`Add ${dish.name}`}
                        onClick={() => void add(dish.id)}
                      >
                        Add
                      </Button>
                    }
                  />
                ))}
              </ul>
            </section>
            <aside className="rounded-2xl border border-line bg-canvas p-5 shadow-[var(--shadow-card)] lg:sticky lg:top-24">
              <h2 className="text-lg font-extrabold tracking-tight text-ink-strong">So far</h2>
              <ul className="mt-2 divide-y divide-line text-sm">
                {group.items.map((item, index) => (
                  <li key={`${item.dish_id}-${index}`} className="flex justify-between gap-2 py-2.5">
                    <span className="text-ink">
                      <span className="font-semibold text-muted">{item.participant_name}:</span>{' '}
                      <span className="tabular-nums">{item.quantity} ×</span> {item.dish_name}
                    </span>
                    <span className="font-medium tabular-nums">{rupees(item.line_total)}</span>
                  </li>
                ))}
              </ul>
              <p className="mt-2 flex justify-between border-t-2 border-ink-strong pt-3 text-base font-extrabold text-ink-strong">
                <span>Total</span>
                <span className="tabular-nums">{rupees(group.subtotal)}</span>
              </p>
              <div className="mt-5">
                <SplitBill lines={group.items} />
              </div>
            </aside>
          </div>
        )}
      </main>
    </div>
  )
}

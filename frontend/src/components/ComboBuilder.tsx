import { useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import { ApiError } from '../api/client'
import { api } from '../api/endpoints'
import type { CartView, ComboList, ComboOut } from '../api/types'
import { rupees } from '../format'
import { useLanguage } from '../i18n/context'
import { Dialog } from './Dialog'
import { ICONS } from './icons'
import { Button, Chip, DietMark, Field, Icon, Notice, inputClass } from './ui'

const CONFLICT = 'RESTAURANT_CONFLICT'
const PEOPLE = [1, 2] as const
const MAX_BUDGET = 100_000

interface ComboBuilderProps {
  token: string
  budget: number | null
  onCart: (cart: CartView) => void
}

function emptyMessage(result: ComboList, strings: ReturnType<typeof useLanguage>['strings']): string {
  return result.open_restaurants === 0 ? strings.comboNoneOpen : strings.comboNoneFit
}

function ComboDialog({ token, budget, onCart, onClose }: ComboBuilderProps & { onClose: () => void }) {
  const { strings } = useLanguage()
  const [amount, setAmount] = useState(budget === null ? '' : String(budget))
  const [people, setPeople] = useState<(typeof PEOPLE)[number]>(1)
  const [result, setResult] = useState<ComboList | null>(null)
  const [conflict, setConflict] = useState<ComboOut | null>(null)
  const [added, setAdded] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const value = Number(amount)
  const valid = amount.trim() !== '' && value >= 1 && value <= MAX_BUDGET

  const run = async (action: () => Promise<void>, combo: ComboOut | null = null) => {
    setBusy(true)
    setError(null)
    try {
      await action()
    } catch (caught) {
      if (combo && caught instanceof ApiError && caught.code === CONFLICT) {
        setConflict(combo)
      } else {
        setConflict(null)
        setError(caught instanceof ApiError ? caught.message : strings.loadFailed)
      }
    } finally {
      setBusy(false)
    }
  }

  const find = (event: FormEvent) => {
    event.preventDefault()
    setAdded(false)
    void run(async () => setResult(await api.combos(token, value, people)))
  }

  const add = (combo: ComboOut, replaceCart: boolean) =>
    void run(async () => {
      onCart(await api.addCombo(token, combo.items, replaceCart))
      setConflict(null)
      setAdded(true)
    }, combo)

  if (conflict) {
    return (
      <Dialog
        key="conflict"
        title={strings.replaceTitle}
        onClose={() => setConflict(null)}
        actions={
          <>
            <Button variant="outline" onClick={() => setConflict(null)}>
              {strings.replaceNo}
            </Button>
            <Button disabled={busy} onClick={() => add(conflict, true)}>
              {strings.replaceYes}
            </Button>
          </>
        }
      >
        {strings.comboReplaceBody.replace('{name}', () => conflict.restaurant_name)}
      </Dialog>
    )
  }

  return (
    <Dialog key="builder" title={strings.comboTitle} onClose={onClose}>
      <form onSubmit={find} className="space-y-4">
        <Field label={strings.comboBudget}>
          <input
            type="number"
            inputMode="numeric"
            min={1}
            max={MAX_BUDGET}
            step="any"
            required
            className={inputClass}
            value={amount}
            onChange={(event) => {
              setAmount(event.target.value)
              setResult(null)
            }}
          />
        </Field>
        <div className="flex flex-wrap items-center gap-2">
          {PEOPLE.map((count) => (
            <Chip
              key={count}
              active={people === count}
              onClick={() => {
                setPeople(count)
                setResult(null)
              }}
            >
              {count === 1 ? strings.onePerson : strings.twoPeople}
            </Chip>
          ))}
        </div>
        <Button type="submit" className="w-full" disabled={!valid || busy}>
          {strings.comboFind}
        </Button>
      </form>
      <div className="mt-4 space-y-3" aria-live="polite">
        {error && <Notice tone="error">{error}</Notice>}
        {added && (
          <Notice tone="normal">
            {strings.comboAdded}{' '}
            <Link to="/cart" className="whitespace-nowrap font-bold text-ink-strong underline underline-offset-2">
              {strings.viewCart}
            </Link>
          </Notice>
        )}
        {result?.combos.length === 0 && <Notice tone="normal">{emptyMessage(result, strings)}</Notice>}
        {!added &&
          result?.combos.map((combo) => (
            <article key={combo.restaurant_id} className="rounded-xl border border-line p-3.5">
              <div className="flex items-baseline justify-between gap-3">
                <h3 className="min-w-0 break-words font-bold text-ink-strong">{combo.restaurant_name}</h3>
                <span className="shrink-0 text-xs tabular-nums">
                  {combo.eta_minutes} {strings.minutes}
                </span>
              </div>
              <ul className="mt-2 space-y-1.5">
                {combo.items.map((item) => (
                  <li key={item.dish_id} className="flex items-center gap-2 text-ink">
                    <DietMark dietType={item.diet_type} />
                    <span className="min-w-0 flex-1 break-words">
                      {item.quantity} × {item.name}
                    </span>
                    <span className="tabular-nums">{rupees(item.line_total)}</span>
                  </li>
                ))}
              </ul>
              <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
                <span className="text-base font-extrabold text-ink-strong tabular-nums">{rupees(combo.total_amount)}</span>
                <Button disabled={busy} onClick={() => add(combo, false)}>
                  {strings.comboAdd}
                </Button>
              </div>
            </article>
          ))}
      </div>
    </Dialog>
  )
}

export function ComboBuilder(props: ComboBuilderProps) {
  const { strings } = useLanguage()
  const [open, setOpen] = useState(false)
  return (
    <>
      <section className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-line px-4 py-3">
        <div className="min-w-0">
          <h2 className="text-[15px] font-bold text-ink-strong">{strings.comboTitle}</h2>
          <p className="text-[13px] text-muted">{strings.comboHint}</p>
        </div>
        <Button variant="outline" onClick={() => setOpen(true)}>
          <Icon path={ICONS.combo} className="h-4 w-4" />
          {strings.comboOpen}
        </Button>
      </section>
      {open && <ComboDialog {...props} onClose={() => setOpen(false)} />}
    </>
  )
}

import { Link } from 'react-router'
import type { ApiError } from '../api/client'
import type { SkippedItem } from '../api/types'
import { twelveHour } from '../format'
import type { ReorderControls, ReorderOutcome } from '../hooks/useReorder'
import { useLanguage } from '../i18n/context'
import type { Strings } from '../i18n/strings'
import { Dialog } from './Dialog'
import { Button, Notice } from './ui'

function skipReason(item: SkippedItem, strings: Strings): string {
  switch (item.code) {
    case 'DIET_VIOLATION':
      return strings.skippedDiet
    case 'ALLERGEN_VIOLATION':
      return strings.skippedAllergen
    case 'DISH_UNAVAILABLE':
      return strings.skippedUnavailable
    default:
      return item.message
  }
}

function failure(error: ApiError, name: string, strings: Strings): string {
  if (error.code !== 'RESTAURANT_CLOSED') {
    return error.message || strings.loadFailed
  }
  const closed = strings.reorderClosed.replace('{name}', () => name)
  const hours = error.details?.['hours']
  const [open, close] = typeof hours === 'string' ? hours.split('-') : []
  return open && close
    ? `${closed} ${strings.reorderHours.replace('{open}', twelveHour(open)).replace('{close}', twelveHour(close))}`
    : closed
}

export function ReorderNotice({ outcome }: { outcome: ReorderOutcome }) {
  const { strings } = useLanguage()
  const { target, addedCount, skipped, error } = outcome
  if (error) {
    return <Notice tone="error">{failure(error, target.restaurant_name, strings)}</Notice>
  }
  const summary =
    skipped.length === 0 ? strings.reorderAdded : addedCount > 0 ? strings.reorderPartly : strings.reorderNothing
  return (
    <Notice tone={addedCount > 0 ? 'normal' : 'error'}>
      {summary}{' '}
      {skipped.length > 0 && `${skipped.map((item) => `${item.name} (${skipReason(item, strings)})`).join(', ')}. `}
      {addedCount > 0 && (
        <Link to="/cart" className="whitespace-nowrap font-bold text-ink-strong underline underline-offset-2">
          {strings.viewCart}
        </Link>
      )}
    </Notice>
  )
}

export function ReorderConflict({ controls }: { controls: ReorderControls }) {
  const { strings } = useLanguage()
  const { conflict, pendingId, reorder, dismissConflict } = controls
  if (!conflict) {
    return null
  }
  return (
    <Dialog
      title={strings.replaceTitle}
      onClose={dismissConflict}
      actions={
        <>
          <Button variant="outline" onClick={dismissConflict}>
            {strings.replaceNo}
          </Button>
          <Button disabled={pendingId !== null} onClick={() => void reorder(conflict, true)}>
            {strings.replaceYes}
          </Button>
        </>
      }
    >
      {strings.reorderReplaceBody.replace('{name}', () => conflict.restaurant_name)}
    </Dialog>
  )
}

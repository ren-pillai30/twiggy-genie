import { useSlowWait } from '../hooks/useSlowWait'
import { useLanguage } from '../i18n/context'

const BLOCK = 'animate-pulse bg-strip'

function CardSkeleton() {
  return (
    <li>
      <div className={`h-[170px] rounded-2xl ${BLOCK}`} />
      <div className="space-y-2 px-2 pt-3">
        <div className={`h-5 w-3/4 rounded ${BLOCK}`} />
        <div className={`h-4 w-1/3 rounded ${BLOCK}`} />
        <div className={`h-4 w-1/2 rounded ${BLOCK}`} />
      </div>
    </li>
  )
}

function RowSkeleton() {
  return (
    <li className="flex items-center gap-4 border-b border-line py-5 last:border-b-0">
      <div className="min-w-0 flex-1 space-y-2">
        <div className={`h-5 w-1/2 rounded ${BLOCK}`} />
        <div className={`h-4 w-1/4 rounded ${BLOCK}`} />
        <div className={`h-4 w-3/4 rounded ${BLOCK}`} />
      </div>
      <div className={`h-10 w-[112px] shrink-0 rounded-lg ${BLOCK}`} />
    </li>
  )
}

const SHAPES = {
  cards: { count: 8, Item: CardSkeleton, list: 'grid grid-cols-1 gap-4 sm:grid-cols-2 sm:gap-5 lg:grid-cols-3 xl:grid-cols-4' },
  rows: { count: 5, Item: RowSkeleton, list: '' },
} as const

export function Skeletons({ shape, className = '' }: { shape: keyof typeof SHAPES; className?: string }) {
  const { strings } = useLanguage()
  const slow = useSlowWait()
  const { count, Item, list } = SHAPES[shape]
  return (
    <div role="status" aria-label={slow ? strings.wakingServer : strings.loading} className={className}>
      {slow && <p className="mb-4 text-center text-sm font-medium text-muted">{strings.wakingServer}</p>}
      <ul aria-hidden="true" className={list}>
        {Array.from({ length: count }, (_, index) => (
          <Item key={index} />
        ))}
      </ul>
    </div>
  )
}

import { useLanguage } from '../i18n/context'
import type { MenuFilterKey, MenuFilters, MenuSort } from '../menu/filters'
import { ICONS } from './icons'
import { Chip, DietMark, Icon } from './ui'

interface SearchProps {
  search: string
  sort: MenuSort
  onSearch: (value: string) => void
  onSort: (value: MenuSort) => void
}

export function MenuSearch({ search, sort, onSearch, onSort }: SearchProps) {
  const { strings } = useLanguage()
  const sorts: Record<MenuSort, string> = {
    recommended: strings.sortRecommended,
    price: strings.sortPriceLow,
    prep: strings.sortPrep,
    rating: strings.sortRating,
  }
  return (
    <div className="flex h-[60px] items-center gap-2 px-4 sm:px-6 lg:px-0">
      <label className="relative min-w-0 flex-1">
        <span className="sr-only">{strings.menuSearch}</span>
        <input
          type="search"
          value={search}
          maxLength={100}
          onChange={(event) => onSearch(event.target.value)}
          placeholder={strings.menuSearch}
          className="h-11 w-full rounded-xl bg-strip pl-10 pr-3 text-base font-medium text-ink placeholder:text-muted focus:outline-none focus:ring-2 focus:ring-brand sm:text-[15px]"
        />
        <span className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-muted">
          <Icon path={ICONS.search} className="h-4 w-4" />
        </span>
      </label>
      <label className="relative flex w-[132px] shrink-0 items-center sm:w-auto">
        <span className="sr-only">{strings.sortBy}</span>
        <select
          value={sort}
          onChange={(event) => onSort(event.target.value as MenuSort)}
          className="h-11 w-full appearance-none truncate rounded-xl border border-line bg-canvas pl-3 pr-8 text-sm font-semibold text-ink"
        >
          {(Object.keys(sorts) as MenuSort[]).map((key) => (
            <option key={key} value={key}>
              {sorts[key]}
            </option>
          ))}
        </select>
        <span className="pointer-events-none absolute right-2.5 text-muted">
          <Icon path={ICONS.chevron} className="h-4 w-4" />
        </span>
      </label>
    </div>
  )
}

interface ChipsProps {
  filters: MenuFilters
  onToggle: (key: MenuFilterKey) => void
}

export function MenuFilterChips({ filters, onToggle }: ChipsProps) {
  const { strings } = useLanguage()
  const labels: Record<MenuFilterKey, string> = {
    veg: strings.vegOnly,
    jain: strings.jainOnly,
    mild: strings.mildOnly,
    budget: strings.underBudget,
    rated: strings.ratedChip,
  }
  return (
    <div
      role="group"
      aria-label={strings.filters}
      className="scrollbar-none fade-right flex h-[52px] items-center gap-2 overflow-x-auto pl-4 pr-12 sm:pl-6 lg:pl-0"
    >
      {(Object.keys(labels) as MenuFilterKey[]).map((key) => (
        <Chip key={key} active={filters[key]} onClick={() => onToggle(key)}>
          {key === 'veg' && <DietMark dietType="veg" />}
          {labels[key]}
        </Chip>
      ))}
    </div>
  )
}

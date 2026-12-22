import { useEffect, useRef } from 'react'
import { useLanguage } from '../i18n/context'
import type { MenuSectionData } from '../menu/categories'

interface CategoryNavProps {
  sections: MenuSectionData[]
  active: string | null
  onSelect: (id: string) => void
}

export function CategoryIndex({ sections, active, onSelect }: CategoryNavProps) {
  const { strings } = useLanguage()
  return (
    <nav aria-label={strings.categories}>
      <ul className="border-l border-line">
        {sections.map((section) => {
          const current = section.id === active
          return (
            <li key={section.id}>
              <button
                type="button"
                aria-current={current ? 'true' : undefined}
                onClick={() => onSelect(section.id)}
                className={`relative flex w-full items-center justify-between gap-2 rounded-r-lg py-2.5 pl-4 pr-2 text-left text-sm transition-colors ${
                  current ? 'bg-brand-soft font-bold text-brand-deep' : 'font-medium text-ink hover:text-brand'
                }`}
              >
                <span
                  aria-hidden="true"
                  className={`absolute inset-y-0 -left-px w-0.5 origin-center bg-brand transition-transform ${
                    current ? 'scale-y-100' : 'scale-y-0'
                  }`}
                />
                {section.name}
                <span className="text-xs tabular-nums">{section.dishes.length}</span>
              </button>
            </li>
          )
        })}
      </ul>
    </nav>
  )
}

export function CategoryStrip({ sections, active, onSelect }: CategoryNavProps) {
  const { strings } = useLanguage()
  const strip = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const container = strip.current
    const pill = container?.querySelector<HTMLElement>('[aria-current="true"]')
    if (container && pill) {
      container.scrollTo({ left: pill.offsetLeft - container.clientWidth / 2 + pill.clientWidth / 2 })
    }
  }, [active])

  return (
    <nav aria-label={strings.categories} className="lg:hidden">
      <div
        ref={strip}
        className="scrollbar-none fade-right relative flex h-12 items-center gap-2 overflow-x-auto pl-4 pr-12 sm:pl-6"
      >
        {sections.map((section) => {
          const current = section.id === active
          return (
            <button
              key={section.id}
              type="button"
              aria-current={current ? 'true' : undefined}
              onClick={() => onSelect(section.id)}
              className={`h-9 shrink-0 whitespace-nowrap rounded-full border px-3.5 text-[13px] font-semibold tabular-nums transition-colors ${
                current ? 'border-brand bg-brand-soft text-brand-deep' : 'border-line bg-canvas text-ink'
              }`}
            >
              {section.name} ({section.dishes.length})
            </button>
          )
        })}
      </div>
    </nav>
  )
}

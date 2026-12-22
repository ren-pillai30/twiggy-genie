import type { ReactNode } from 'react'
import type { MenuDish } from '../api/types'
import type { MenuSectionData } from '../menu/categories'
import { ICONS } from './icons'
import { Icon } from './ui'

interface MenuSectionProps {
  section: MenuSectionData
  open: boolean
  onToggle: () => void
  renderDish: (dish: MenuDish) => ReactNode
}

export function MenuSection({ section, open, onToggle, renderDish }: MenuSectionProps) {
  return (
    <section
      id={section.id}
      className="scroll-mt-[calc(var(--header-h)+var(--menu-bar-h))] border-b-8 border-strip last:border-b-0"
    >
      <h3 className="sticky top-[calc(var(--header-h)+var(--menu-bar-h)-1px)] z-10 border-b border-line bg-canvas">
        <button
          type="button"
          aria-expanded={open}
          aria-controls={`${section.id}-dishes`}
          onClick={onToggle}
          className="flex min-h-12 w-full items-center justify-between gap-3 px-3 text-left sm:px-4"
        >
          <span className="text-base font-extrabold tracking-tight text-ink-strong tabular-nums sm:text-lg">
            {section.name} ({section.dishes.length})
          </span>
          <Icon path={ICONS.chevron} className={`h-5 w-5 text-ink transition-transform ${open ? 'rotate-180' : ''}`} />
        </button>
      </h3>
      <ul id={`${section.id}-dishes`} hidden={!open}>
        {open && section.dishes.map(renderDish)}
      </ul>
    </section>
  )
}

import { useCallback, useEffect, useRef, useState } from 'react'

const RELEASE_EVENTS = ['wheel', 'touchmove', 'keydown', 'pointerdown'] as const
const TOLERANCE = 4

function currentSection(ids: readonly string[]): string | null {
  const atEnd = window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - TOLERANCE
  if (atEnd && window.scrollY > 0) {
    return ids.at(-1) ?? null
  }
  let active = ids[0] ?? null
  for (const id of ids) {
    const element = document.getElementById(id)
    if (!element) {
      continue
    }
    const offset = Number.parseFloat(getComputedStyle(element).scrollMarginTop) || 0
    if (element.getBoundingClientRect().top <= offset + TOLERANCE) {
      active = id
    }
  }
  return active
}

export function useScrollSpy(ids: readonly string[]): { active: string | null; jumpTo: (id: string) => void } {
  const [spied, setSpied] = useState<string | null>(null)
  const pinned = useRef(false)

  useEffect(() => {
    let frame = 0
    const update = () => {
      frame = 0
      if (!pinned.current) {
        setSpied(currentSection(ids))
      }
    }
    const schedule = () => {
      frame ||= window.requestAnimationFrame(update)
    }
    const release = () => {
      pinned.current = false
    }
    schedule()
    window.addEventListener('scroll', schedule, { passive: true })
    window.addEventListener('resize', schedule)
    RELEASE_EVENTS.forEach((name) => window.addEventListener(name, release, { passive: true }))
    return () => {
      window.cancelAnimationFrame(frame)
      window.removeEventListener('scroll', schedule)
      window.removeEventListener('resize', schedule)
      RELEASE_EVENTS.forEach((name) => window.removeEventListener(name, release))
    }
  }, [ids])

  const jumpTo = useCallback((id: string) => {
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    pinned.current = true
    setSpied(id)
    document.getElementById(id)?.scrollIntoView({ behavior: reduced ? 'auto' : 'smooth', block: 'start' })
  }, [])

  const active = spied !== null && ids.includes(spied) ? spied : (ids[0] ?? null)
  return { active, jumpTo }
}

import { useEffect, useRef, type RefObject } from 'react'

const FOCUSABLE =
  'a[href], button:not(:disabled), input:not(:disabled), textarea:not(:disabled), select:not(:disabled)'
const openPanels: RefObject<HTMLElement | null>[] = []

export function useModalFocus(panel: RefObject<HTMLElement | null>, onClose: () => void) {
  const close = useRef(onClose)

  useEffect(() => {
    close.current = onClose
  }, [onClose])

  useEffect(() => {
    const opener = document.activeElement
    const { overflow } = document.body.style
    const onKey = (event: KeyboardEvent) => {
      if (openPanels.at(-1) !== panel) {
        return
      }
      if (event.key === 'Escape') {
        event.stopImmediatePropagation()
        close.current()
        return
      }
      if (event.key !== 'Tab' || !panel.current) {
        return
      }
      const focusable = [...panel.current.querySelectorAll<HTMLElement>(FOCUSABLE)]
      const edge = event.shiftKey ? focusable[0] : focusable.at(-1)
      const inside = panel.current.contains(document.activeElement)
      if (!inside || document.activeElement === edge || document.activeElement === panel.current) {
        event.preventDefault()
        const target = event.shiftKey ? focusable.at(-1) : focusable[0]
        target?.focus()
      }
    }
    openPanels.push(panel)
    document.body.style.overflow = 'hidden'
    if (!panel.current?.contains(document.activeElement)) {
      panel.current?.focus()
    }
    window.addEventListener('keydown', onKey)
    return () => {
      openPanels.splice(openPanels.indexOf(panel), 1)
      document.body.style.overflow = overflow
      window.removeEventListener('keydown', onKey)
      if (opener instanceof HTMLElement) {
        opener.focus({ preventScroll: true })
      }
    }
  }, [panel])
}

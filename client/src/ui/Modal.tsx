import { useEffect, useId, useRef, type ReactNode } from "react"

type Props = {
  open: boolean
  title: string
  variant?: "dialog" | "drawer"
  onClose: () => void
  children: ReactNode
}

function focusable(root: HTMLElement) {
  return [...root.querySelectorAll<HTMLElement>("button, [href], input, select, textarea, [tabindex]:not([tabindex='-1'])")].filter(
    (node) => !node.hasAttribute("disabled") && node.tabIndex !== -1,
  )
}

export function Modal({ open, title, variant = "dialog", onClose, children }: Props) {
  const titleId = useId()
  const panelRef = useRef<HTMLDivElement>(null)
  const lastFocus = useRef<HTMLElement | null>(null)

  useEffect(() => {
    if (!open) return
    lastFocus.current = document.activeElement instanceof HTMLElement ? document.activeElement : null
    const panel = panelRef.current
    const first = panel ? focusable(panel)[0] : null
    first?.focus()
    document.body.style.overflow = "hidden"

    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") {
        event.preventDefault()
        onClose()
        return
      }
      if (event.key !== "Tab" || !panel) return
      const items = focusable(panel)
      if (!items.length) return
      const firstItem = items[0]
      const lastItem = items[items.length - 1]
      if (event.shiftKey && document.activeElement === firstItem) {
        event.preventDefault()
        lastItem.focus()
      } else if (!event.shiftKey && document.activeElement === lastItem) {
        event.preventDefault()
        firstItem.focus()
      }
    }

    document.addEventListener("keydown", onKey)
    return () => {
      document.removeEventListener("keydown", onKey)
      document.body.style.overflow = ""
      lastFocus.current?.focus()
    }
  }, [open, onClose])

  if (!open) return null

  return (
    <>
      <button type="button" className="scrim" aria-label="Close panel" onClick={onClose} />
      <div
        ref={panelRef}
        className={variant === "drawer" ? "drawer" : "confirm"}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
      >
        <h2 id={titleId}>{title}</h2>
        {children}
      </div>
    </>
  )
}

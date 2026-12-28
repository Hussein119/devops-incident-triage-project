import type { ReactNode } from "react"

type Props = {
  label: string
  children: ReactNode
}

export function Sidebar({ label, children }: Props) {
  return (
    <aside className="side-stack" aria-label={label}>
      {children}
    </aside>
  )
}

import type { ReactNode } from "react"

type Props = {
  title: string
  description?: string
  actions?: ReactNode
  status?: ReactNode
}

export function Navbar({ title, description, actions, status }: Props) {
  return (
    <header className="mast">
      <div>
        <h1>{title}</h1>
        {description ? <p className="lede">{description}</p> : null}
      </div>
      <div className="mast-aside">
        {actions}
        {status}
      </div>
    </header>
  )
}

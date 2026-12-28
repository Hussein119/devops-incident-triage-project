import type { HTMLAttributes, ReactNode } from "react"

type Props = HTMLAttributes<HTMLElement> & {
  title?: string
  description?: string
  children: ReactNode
}

export function Card({ title, description, className = "", children, ...props }: Props) {
  return (
    <section className={["card", className].filter(Boolean).join(" ")} {...props}>
      {title ? <h2>{title}</h2> : null}
      {description ? <p>{description}</p> : null}
      {children}
    </section>
  )
}

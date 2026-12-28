import type { ButtonHTMLAttributes, ReactNode } from "react"

type Props = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "default" | "primary" | "danger" | "ghost"
  children: ReactNode
}

export function Button({ variant = "default", className = "", type = "button", children, ...props }: Props) {
  const classes = ["btn", variant === "default" ? "" : variant, className].filter(Boolean).join(" ")
  return (
    <button type={type} className={classes} {...props}>
      {children}
    </button>
  )
}

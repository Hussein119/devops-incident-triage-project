import type { ReactNode, TableHTMLAttributes } from "react"

type Props = TableHTMLAttributes<HTMLTableElement> & {
  children: ReactNode
}

export function Table({ children, className = "", ...props }: Props) {
  return (
    <div className="table-wrap">
      <table className={className} {...props}>
        {children}
      </table>
    </div>
  )
}

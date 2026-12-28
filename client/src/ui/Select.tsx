import type { SelectHTMLAttributes } from "react"

type Props = SelectHTMLAttributes<HTMLSelectElement> & {
  label?: string
  hint?: string
  error?: string
}

export function Select({ label, hint, error, id, className = "", children, ...props }: Props) {
  const fieldId = id || props.name
  const describedBy = [hint ? `${fieldId}-hint` : "", error ? `${fieldId}-error` : ""].filter(Boolean).join(" ") || undefined
  const control = (
    <select
      id={fieldId}
      className={["control", error ? "is-invalid" : "", className].filter(Boolean).join(" ")}
      aria-invalid={error ? true : undefined}
      aria-describedby={describedBy}
      {...props}
    >
      {children}
    </select>
  )

  if (!label) return control

  return (
    <label className="field" htmlFor={fieldId}>
      <span>{label}</span>
      {control}
      {hint ? (
        <span className="hint" id={`${fieldId}-hint`}>
          {hint}
        </span>
      ) : null}
      {error ? (
        <span className="field-error" id={`${fieldId}-error`}>
          {error}
        </span>
      ) : null}
    </label>
  )
}

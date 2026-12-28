import type { InputHTMLAttributes, TextareaHTMLAttributes } from "react"

type Common = {
  label?: string
  hint?: string
  error?: string
  wide?: boolean
}

type InputProps = Common & InputHTMLAttributes<HTMLInputElement> & { multiline?: false }
type AreaProps = Common & TextareaHTMLAttributes<HTMLTextAreaElement> & { multiline: true }

export function Input(props: InputProps | AreaProps) {
  const { label, hint, error, wide, id, className = "", multiline, ...rest } = props
  const fieldId = id || rest.name
  const describedBy = [hint ? `${fieldId}-hint` : "", error ? `${fieldId}-error` : ""].filter(Boolean).join(" ") || undefined
  const controlClass = ["control", error ? "is-invalid" : "", className].filter(Boolean).join(" ")

  const control = multiline ? (
    <textarea
      id={fieldId}
      className={controlClass}
      aria-invalid={error ? true : undefined}
      aria-describedby={describedBy}
      {...(rest as TextareaHTMLAttributes<HTMLTextAreaElement>)}
    />
  ) : (
    <input
      id={fieldId}
      className={controlClass}
      aria-invalid={error ? true : undefined}
      aria-describedby={describedBy}
      {...(rest as InputHTMLAttributes<HTMLInputElement>)}
    />
  )

  if (!label) return control

  return (
    <label className={wide ? "field wide" : "field"} htmlFor={fieldId}>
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

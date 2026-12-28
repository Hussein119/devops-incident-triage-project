import { forwardRef, type InputHTMLAttributes, type Ref, type TextareaHTMLAttributes } from "react"

type Common = {
  label?: string
  hint?: string
  error?: string
  wide?: boolean
}

type InputProps = Common & InputHTMLAttributes<HTMLInputElement> & { multiline?: false }
type AreaProps = Common & TextareaHTMLAttributes<HTMLTextAreaElement> & { multiline: true }

export const Input = forwardRef<HTMLInputElement | HTMLTextAreaElement, InputProps | AreaProps>(function Input(
  props,
  ref,
) {
  const { label, hint, error, wide, id, className = "", multiline, ...rest } = props
  const fieldId = id || rest.name
  const describedBy = [hint ? `${fieldId}-hint` : "", error ? `${fieldId}-error` : ""].filter(Boolean).join(" ") || undefined
  const controlClass = ["control", error ? "is-invalid" : "", className].filter(Boolean).join(" ")

  const control = multiline ? (
    <textarea
      id={fieldId}
      ref={ref as Ref<HTMLTextAreaElement>}
      className={controlClass}
      aria-invalid={error ? true : undefined}
      aria-describedby={describedBy}
      {...(rest as TextareaHTMLAttributes<HTMLTextAreaElement>)}
    />
  ) : (
    <input
      id={fieldId}
      ref={ref as Ref<HTMLInputElement>}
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
})
